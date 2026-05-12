import io
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Conversor Base Etiquetas", layout="wide")

st.title("Conversor automático a Base Etiquetas")
st.caption("Sube solo la planilla del cliente. La base maestra de direcciones ya viene incorporada en la app.")

BASE_DIR = Path(__file__).parent
DIRECCIONES_PATH = BASE_DIR / "data" / "direcciones_base.csv"

# -----------------------------
# Utilidades
# -----------------------------

def limpiar_codigo(valor):
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    texto = re.sub(r"\.0$", "", texto)
    return texto.upper()


def extraer_codigo_numerico(valor):
    texto = limpiar_codigo(valor)
    numeros = re.findall(r"\d+", texto)
    if not numeros:
        return ""
    return numeros[0]


def detectar_columnas_base(df):
    columnas = {str(c).strip().upper(): c for c in df.columns}
    col_local = None
    col_nombre = None
    for candidato in ["LOCAL", "CODIGO", "CÓDIGO", "COD LOCAL", "CODIGO LOCAL", "CÓDIGO LOCAL"]:
        if candidato in columnas:
            col_local = columnas[candidato]
            break
    for candidato in ["NOMBRE LOCAL", "LOCAL NOMBRE", "NOMBRE", "TIENDA", "SUCURSAL"]:
        if candidato in columnas:
            col_nombre = columnas[candidato]
            break
    return col_local, col_nombre


def preparar_cliente(archivo):
    xls = pd.ExcelFile(archivo)
    hoja = xls.sheet_names[0]
    df = pd.read_excel(archivo, sheet_name=hoja)
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]

    col_local, col_nombre = detectar_columnas_base(df)
    if col_local is None:
        raise ValueError("No pude detectar la columna LOCAL/CÓDIGO en la planilla del cliente.")
    if col_nombre is None:
        col_nombre = col_local

    columnas_producto = [c for c in df.columns if c not in [col_local, col_nombre]]

    registros = []
    for _, row in df.iterrows():
        local = limpiar_codigo(row[col_local])
        nombre_local = "" if pd.isna(row[col_nombre]) else str(row[col_nombre]).strip()
        if not local:
            continue
        for producto in columnas_producto:
            cantidad = row.get(producto, 0)
            try:
                cantidad_num = float(cantidad)
            except Exception:
                cantidad_num = 0
            if cantidad_num > 0:
                registros.append({
                    "Local": local,
                    "CodigoNumerico": extraer_codigo_numerico(local),
                    "NombreLocal": nombre_local,
                    "Producto": str(producto).strip(),
                    "Cantidad": int(cantidad_num) if float(cantidad_num).is_integer() else cantidad_num,
                })

    normalizado = pd.DataFrame(registros)
    return hoja, df, normalizado


@st.cache_data(show_spinner=False)
def cargar_direcciones_internas():
    if not DIRECCIONES_PATH.exists():
        raise FileNotFoundError(
            "No se encontró data/direcciones_base.csv. Debes incluir la base interna dentro del proyecto."
        )

    df_dir = pd.read_csv(DIRECCIONES_PATH, dtype=str, encoding="utf-8-sig").fillna("")
    df_dir.columns = [str(c).strip() for c in df_dir.columns]

    for col in ["Codigo", "NumLoc", "CodCliente", "CodBusq"]:
        if col in df_dir.columns:
            df_dir[col + "_key"] = df_dir[col].apply(limpiar_codigo)
            df_dir[col + "_num"] = df_dir[col].apply(extraer_codigo_numerico)

    return df_dir


def cruzar_direcciones(normalizado, direcciones):
    if normalizado.empty:
        return normalizado, normalizado

    base = normalizado.copy()
    base["Local_key"] = base["Local"].apply(limpiar_codigo)
    base["Local_num"] = base["Local"].apply(extraer_codigo_numerico)

    cols_salida = [
        "Codigo", "Direccion", "Ciudad", "Comuna", "Zona", "Nombre", "Region",
        "RutaDespacho", "NombreFantasia", "Logo", "IATA", "Nombre_Empresa", "Courier"
    ]
    cols_salida = [c for c in cols_salida if c in direcciones.columns]

    merged = base.copy()
    if "Codigo_key" in direcciones:
        dir_compacta = direcciones.drop_duplicates(subset=["Codigo_key"], keep="first")
        merged = base.merge(
            dir_compacta[["Codigo_key"] + cols_salida],
            how="left",
            left_on="Local_key",
            right_on="Codigo_key",
        )

    def falta_direccion(df):
        return df["Direccion"].isna() | (df["Direccion"].astype(str).str.strip() == "") if "Direccion" in df else pd.Series(True, index=df.index)

    faltan = falta_direccion(merged)

    if faltan.any() and "NumLoc_key" in direcciones:
        dir_numloc = direcciones.drop_duplicates(subset=["NumLoc_key"], keep="first")
        aux = base.loc[faltan].merge(
            dir_numloc[["NumLoc_key"] + cols_salida],
            how="left",
            left_on="Local_key",
            right_on="NumLoc_key",
        )
        for c in cols_salida:
            merged.loc[faltan, c] = aux[c].values

    faltan = falta_direccion(merged)

    if faltan.any() and "Codigo_num" in direcciones:
        dir_num = direcciones[direcciones["Codigo_num"].astype(str).str.strip() != ""].drop_duplicates(subset=["Codigo_num"], keep="first")
        aux = base.loc[faltan].merge(
            dir_num[["Codigo_num"] + cols_salida],
            how="left",
            left_on="Local_num",
            right_on="Codigo_num",
        )
        for c in cols_salida:
            merged.loc[faltan, c] = aux[c].values

    merged["EstadoCruce"] = merged["Direccion"].apply(lambda x: "OK" if pd.notna(x) and str(x).strip() else "SIN CRUCE") if "Direccion" in merged else "SIN CRUCE"
    sin_cruce = merged[merged["EstadoCruce"] == "SIN CRUCE"].copy()
    return merged, sin_cruce


def armar_formato_etiquetas(df, cliente="SISA", campana="", unidades_por_bulto=1):
    if df.empty:
        return df

    salida = df.copy()
    salida["Proceso"] = 1
    salida["Cliente"] = cliente
    salida["Campaña"] = campana
    salida["Fila"] = range(1, len(salida) + 1)
    salida["Columna"] = salida.groupby(["Local", "Producto"]).cumcount() + 1
    salida["UnidadesPorBulto"] = unidades_por_bulto
    salida["Bulto"] = ((salida.groupby("Local").cumcount()) // max(int(unidades_por_bulto), 1)) + 1
    salida["DirEtiq"] = salida["Nombre"] if "Nombre" in salida else salida["NombreLocal"]
    salida["DirDesp"] = salida["Direccion"] if "Direccion" in salida else ""

    columnas_finales = [
        "Proceso", "Cliente", "Campaña", "Local", "CodigoNumerico", "NombreLocal",
        "Producto", "Cantidad", "Fila", "Columna", "Bulto", "UnidadesPorBulto",
        "DirEtiq", "DirDesp", "Comuna", "Ciudad", "Region", "Zona", "RutaDespacho",
        "Courier", "EstadoCruce"
    ]
    columnas_finales = [c for c in columnas_finales if c in salida.columns]
    return salida[columnas_finales]


def generar_excel(formato, normalizado, sin_cruce, resumen):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        formato.to_excel(writer, index=False, sheet_name="Formato_Etiquetas")
        normalizado.to_excel(writer, index=False, sheet_name="Normalizado_Cliente")
        resumen.to_excel(writer, index=False, sheet_name="Resumen")
        sin_cruce.to_excel(writer, index=False, sheet_name="Sin_Cruce")

        wb = writer.book
        for ws in wb.worksheets:
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.style = "Headline 4"
            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col[:200]:
                    max_len = max(max_len, len(str(cell.value)) if cell.value is not None else 0)
                ws.column_dimensions[col_letter].width = min(max(max_len + 2, 12), 45)
    buffer.seek(0)
    return buffer

# -----------------------------
# Interfaz
# -----------------------------

with st.sidebar:
    st.header("Parámetros")
    cliente = st.text_input("Cliente", "SISA")
    campana = st.text_input("Campaña / trabajo", "")
    unidades_por_bulto = st.number_input("Unidades por bulto", min_value=1, value=1, step=1)
    st.divider()
    st.success("Base maestra interna cargada desde la app.")
    st.caption("El usuario solo debe subir la planilla del cliente.")

archivo_cliente = st.file_uploader("Sube planilla del cliente", type=["xlsx", "xls"])

if archivo_cliente:
    try:
        hoja, df_original, normalizado = preparar_cliente(archivo_cliente)
        direcciones = cargar_direcciones_internas()
        cruzado, sin_cruce = cruzar_direcciones(normalizado, direcciones)
        formato = armar_formato_etiquetas(cruzado, cliente, campana, unidades_por_bulto)

        resumen = formato.groupby(["EstadoCruce", "Region", "Zona"], dropna=False).agg(
            Locales=("Local", "nunique"),
            Registros=("Local", "count"),
            CantidadTotal=("Cantidad", "sum")
        ).reset_index() if not formato.empty and all(c in formato for c in ["EstadoCruce", "Region", "Zona"]) else pd.DataFrame()

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Registros generados", len(formato))
        col2.metric("Locales", formato["Local"].nunique() if not formato.empty else 0)
        col3.metric("Cantidad total", int(formato["Cantidad"].sum()) if not formato.empty else 0)
        col4.metric("Sin cruce", len(sin_cruce))

        tabs = st.tabs(["Formato etiquetas", "Normalizado", "Resumen", "Sin cruce"])
        with tabs[0]:
            st.dataframe(formato, use_container_width=True)
        with tabs[1]:
            st.dataframe(normalizado, use_container_width=True)
        with tabs[2]:
            st.dataframe(resumen, use_container_width=True)
        with tabs[3]:
            st.dataframe(sin_cruce, use_container_width=True)

        salida = generar_excel(formato, normalizado, sin_cruce, resumen)
        nombre = f"base_etiquetas_generada_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        st.download_button(
            "Descargar Excel generado",
            data=salida,
            file_name=nombre,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    except Exception as e:
        st.error(f"Error procesando archivo: {e}")
else:
    st.warning("Sube la planilla del cliente para iniciar la conversión.")
