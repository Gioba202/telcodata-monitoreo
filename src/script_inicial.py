import socket

equipos = {"colector-cloud": ("monitoring.googleapis.com", 443),
           "enlace-borde-lab": ("192.0.2.10", 22),
           "resolutor-dns": ("dns.google", 443)}

for nombre, (destino, puerto) in equipos.items():
    conexion = socket.create_connection((destino, puerto), timeout=2)
    print(nombre, "OK")
    conexion.close()
