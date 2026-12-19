# telcodata-monitoreo

Repositorio central del software de monitoreo de interfaces y enlaces de TelcoData Global.
Reemplaza el intercambio de scripts sueltos por correo: aquí vive la única versión vigente,
con su historial, sus incidencias y sus revisiones.

## Contenido

- `src/monitor_interfaces.py`: monitoreo con marcas de tiempo ISO 8601, manejo de excepciones
  y registro de auditoría.
- `src/script_inicial.py`: versión anterior de la verificación de enlaces (referencia de la incidencia #1).
- `notebooks/monitoreo_interfaces_telcodata.ipynb`: prueba controlada en Google Colab.

## Ejecución

- Google Colab: Archivo > Subir notebook y luego Entorno de ejecución > Ejecutar todas.
- Nodo Linux con Python 3.10 o superior: `pip install -r requirements.txt` y `python src/monitor_interfaces.py`.

Cada ciclo deja `estado_red.json` (último reporte), `historial_red.csv` (historial) y
`auditoria_monitoreo.log` (registro de auditoría con fecha, hora y nivel).

## Flujo de trabajo

Las reglas de ramas, incidencias y pull requests están en `CONTRIBUTING.md`.
