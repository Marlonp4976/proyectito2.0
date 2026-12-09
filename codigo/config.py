"""Configuración compartida del Monitor de Temperatura.
Cuando pasesemos a la red de Cisco / equipos reales, solo cambia SERVIDOR_IP."""

SERVIDOR_IP = "127.0.0.1"   # IP del servidor (ej. 192.168.20.10 en la subred de servidores)
ESCUCHA_IP = "0.0.0.0"      # el servidor escucha en todas sus interfaces

PUERTO_UDP = 5005           # lecturas de los sensores (rápido, tolera pérdidas)
PUERTO_TCP = 6000           # alertas e historial (fiable)
PUERTO_HTTP = 8080          # página web de monitoreo

UMBRAL_ALERTA = 35.0        # °C a partir de los cuales el sensor manda alerta por TCP
