# Conversor automático a Base Etiquetas

App web en Python/Streamlit para transformar una planilla de cliente al formato logístico de etiquetas.

## Cambio principal de esta versión

El usuario **solo debe subir la planilla del cliente**.  
La base maestra de direcciones ya viene incorporada dentro del proyecto en:

```text
data/direcciones_base.csv
```

Por seguridad operativa, la app no pide subir `BASE ETIQUETAS.xlsm` en pantalla.

## Estructura

```text
app_base_etiquetas_v2/
├── app.py
├── requirements.txt
├── README.md
└── data/
    └── direcciones_base.csv
```

## Instalación local

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicación en GitHub / Streamlit Cloud

1. Crear un repositorio en GitHub.
2. Subir todos los archivos del proyecto, incluyendo la carpeta `data`.
3. En Streamlit Cloud, seleccionar el repositorio.
4. Usar `app.py` como archivo principal.

## Uso

1. Ingresar cliente, campaña y unidades por bulto.
2. Subir la planilla del cliente.
3. Revisar resultados:
   - Formato etiquetas
   - Normalizado cliente
   - Resumen
   - Sin cruce
4. Descargar el Excel generado.

## Formato esperado de la planilla del cliente

La app intenta detectar columnas como:

- `LOCAL`
- `CODIGO`
- `CÓDIGO`
- `NOMBRE LOCAL`
- `TIENDA`
- `SUCURSAL`

Las demás columnas se interpretan como productos/materiales y sus valores como cantidades.

Ejemplo:

| LOCAL | NOMBRE LOCAL | Producto A | Producto B |
|---|---|---:|---:|
| N704 | Local Las Condes | 1 | 2 |
| N832 | Local Mostazal | 0 | 1 |

La app convierte esto a registros logísticos individuales y cruza cada local contra la base interna de direcciones.

## Mantenimiento de la base interna

Cuando necesites actualizar direcciones, reemplaza:

```text
data/direcciones_base.csv
```

por una nueva versión exportada desde la hoja `Direcciones` de `BASE ETIQUETAS.xlsm`.
