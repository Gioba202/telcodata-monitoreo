"""Monitoreo de interfaces y enlaces para TelcoData Global.

Captura el estado de las interfaces del nodo de monitoreo y la respuesta
de los equipos del inventario. Cada medición lleva su marca de tiempo
ISO 8601 y queda en JSON, en CSV y en el registro de auditoría.
"""

import csv
import json
import logging
import socket
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ZONA_HORARIA = ZoneInfo("America/Santiago")    # hora oficial de Chile
RUTA_INTERFACES = Path("/sys/class/net")       # estado de interfaces (Linux)
ARCHIVO_LOG = Path("auditoria_monitoreo.log")  # registro de auditoría
ARCHIVO_JSON = Path("estado_red.json")         # último reporte completo
ARCHIVO_CSV = Path("historial_red.csv")        # historial para planillas
ESPERA_MAXIMA_S = 2.0                          # tope por conexión, en segundos
INVENTARIO = {                                 # equipo: (destino, puerto)
    "colector-cloud": ("monitoring.googleapis.com", 443),
    "enlace-borde-lab": ("192.0.2.10", 22),    # RFC 5737, no responde
    "resolutor-dns": ("dns.google", 443),
}


class FormatoChile(logging.Formatter):
    """Formato de auditoría con la hora de Chile en ISO 8601."""

    def formatTime(self, record, datefmt=None):
        return datetime.fromtimestamp(record.created, ZONA_HORARIA).isoformat(
            timespec="milliseconds")


def marca_tiempo():
    """Entrega la fecha y hora de Chile en ISO 8601 con milisegundos."""
    return datetime.now(ZONA_HORARIA).isoformat(timespec="milliseconds")


def configurar_auditoria():
    """Prepara el registro de auditoría en archivo.

    Returns:
        logging.Logger: registrador con formato fecha | nivel | mensaje.
    """
    registro = logging.getLogger("telcodata.monitoreo")
    registro.setLevel(logging.INFO)
    registro.propagate = False                 # evita duplicar líneas en pantalla
    registro.handlers.clear()
    manejador = logging.FileHandler(ARCHIVO_LOG, encoding="utf-8")
    formato = "%(asctime)s | %(levelname)-7s | %(message)s"
    manejador.setFormatter(FormatoChile(formato))
    registro.addHandler(manejador)
    return registro


def leer_atributo(interfaz, atributo):
    """Lee un atributo que el sistema publica para una interfaz.

    Args:
        interfaz (str): nombre de la interfaz, por ejemplo "eth0".
        atributo (str): archivo de /sys/class/net, como "operstate".

    Returns:
        str | None: valor leído, o None si la interfaz no lo informa.
    """
    try:
        return (RUTA_INTERFACES / interfaz / atributo).read_text().strip()
    except OSError:                            # atributo que la interfaz no publica
        return None


def a_entero(valor):
    """Convierte un contador leído a entero; sin dato devuelve None."""
    return int(valor) if valor and valor.isdigit() else None


def capturar_interfaz(interfaz, registro):
    """Captura estado, enlace, MTU y contadores de una interfaz.

    Args:
        interfaz (str): nombre de la interfaz.
        registro (logging.Logger): registrador de auditoría.

    Returns:
        dict: medición con marca de tiempo, lista para JSON o CSV.
    """
    medicion = {
        "timestamp": marca_tiempo(),
        "interfaz": interfaz,
        "estado": leer_atributo(interfaz, "operstate"),  # up, down o unknown
        "enlace": a_entero(leer_atributo(interfaz, "carrier")),
        "mtu": a_entero(leer_atributo(interfaz, "mtu")),
        "rx_bytes": a_entero(leer_atributo(interfaz, "statistics/rx_bytes")),
        "tx_bytes": a_entero(leer_atributo(interfaz, "statistics/tx_bytes")),
        "errores": sum(a_entero(leer_atributo(interfaz, f"statistics/{c}")) or 0
                       for c in ("rx_errors", "tx_errors")),
    }
    nivel = logging.WARNING if medicion["estado"] == "down" else logging.INFO
    registro.log(nivel, "interfaz %s estado=%s errores=%s", interfaz,
                 medicion["estado"], medicion["errores"])
    return medicion


def probar_equipo(nombre, destino, puerto, registro):
    """Comprueba si un equipo responde en su puerto de gestión.

    Una falla no detiene el ciclo: queda como anomalía, con su causa y su
    marca de tiempo, y como línea ERROR en el registro de auditoría.

    Args:
        nombre (str): nombre del equipo en el inventario.
        destino (str): dirección IP o nombre DNS.
        puerto (int): puerto TCP de gestión (22 SSH, 443 HTTPS).
        registro (logging.Logger): registrador de auditoría.

    Returns:
        dict: resultado con estado, detalle y latencia en milisegundos.
    """
    resultado = {"timestamp": marca_tiempo(), "equipo": nombre,
                 "destino": destino, "puerto": puerto}
    inicio = time.perf_counter()
    try:
        with socket.create_connection((destino, puerto), ESPERA_MAXIMA_S):
            resultado.update(estado="OK", detalle="responde")
    except TimeoutError:                       # enlace caído o tráfico filtrado
        resultado.update(estado="SIN_RESPUESTA",
                         detalle=f"sin respuesta en {ESPERA_MAXIMA_S:.0f} s")
    except OSError as error:                   # DNS, ruta o puerto cerrado
        resultado.update(estado="ERROR", detalle=type(error).__name__)
    resultado["latencia_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
    if resultado["estado"] == "OK":
        registro.info("%s %s:%s responde en %.1f ms", nombre, destino, puerto,
                      resultado["latencia_ms"])
    else:
        registro.error("%s %s:%s %s", nombre, destino, puerto,
                       resultado["detalle"])
    return resultado


def guardar_evidencia(reporte):
    """Guarda el reporte en JSON y agrega sus mediciones al historial CSV."""
    ARCHIVO_JSON.write_text(json.dumps(reporte, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    filas = [{"timestamp": m["timestamp"], "tipo": "interfaz",
              "objeto": m["interfaz"], "estado": m["estado"]}
             for m in reporte["interfaces"]]
    filas += [{"timestamp": e["timestamp"], "tipo": "equipo",
               "objeto": e["equipo"], "estado": e["estado"]}
              for e in reporte["equipos"]]
    nuevo = not ARCHIVO_CSV.exists()
    with ARCHIVO_CSV.open("a", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0]))
        if nuevo:
            escritor.writeheader()
        escritor.writerows(filas)


def ejecutar_monitoreo():
    """Ejecuta un ciclo completo: interfaces, equipos, evidencia y auditoría.

    Returns:
        dict: reporte con interfaces, equipos y resumen del ciclo.
    """
    registro = configurar_auditoria()
    ejecucion, inicio = marca_tiempo(), time.perf_counter()
    registro.info("inicio del ciclo de monitoreo")
    try:
        nombres = sorted(ruta.name for ruta in RUTA_INTERFACES.iterdir())
    except FileNotFoundError:                  # sistema sin /sys/class/net
        registro.error("no se encontró %s", RUTA_INTERFACES)
        nombres = []
    interfaces = [capturar_interfaz(nombre, registro) for nombre in nombres]
    equipos = [probar_equipo(nombre, destino, puerto, registro)
               for nombre, (destino, puerto) in INVENTARIO.items()]
    anomalias = (sum(m["estado"] == "down" for m in interfaces)
                 + sum(e["estado"] != "OK" for e in equipos))
    reporte = {
        "ejecucion": ejecucion,
        "interfaces": interfaces,
        "equipos": equipos,
        "resumen": {"interfaces": len(interfaces), "equipos": len(equipos),
                    "anomalias": anomalias,
                    "duracion_s": round(time.perf_counter() - inicio, 3)},
    }
    guardar_evidencia(reporte)
    registro.info("fin del ciclo: %d anomalía(s) en %.3f s", anomalias,
                  reporte["resumen"]["duracion_s"])
    return reporte


def mostrar_reporte(reporte):
    """Muestra el reporte como tablas, con la hora de cada medición."""
    columnas = {"interfaces": ["timestamp", "interfaz", "estado", "enlace", "mtu",
                               "rx_bytes", "tx_bytes", "errores"],
                "equipos": ["timestamp", "equipo", "puerto", "estado", "latencia_ms"]}
    print(f"Ejecución: {reporte['ejecucion']}")
    for clave, titulo in (("interfaces", "Estado de interfaces"),
                          ("equipos", "Respuesta de equipos")):
        if not reporte[clave]:
            print(f"\n{titulo}\nsin mediciones")
            continue
        tabla = pd.DataFrame(reporte[clave])[columnas[clave]]
        tabla["timestamp"] = tabla["timestamp"].str[11:23]
        tabla = tabla.rename(columns={"timestamp": "hora"})
        print(f"\n{titulo}\n{tabla.to_string(index=False)}")
    print("\nResumen:", json.dumps(reporte["resumen"], ensure_ascii=False))

if __name__ == "__main__":
    mostrar_reporte(ejecutar_monitoreo())
