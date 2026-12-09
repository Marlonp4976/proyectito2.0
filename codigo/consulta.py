"""Cliente TCP de consulta: pide al servidor las últimas alertas guardadas."""
import json
import socket
import sys

import config

host = sys.argv[1] if len(sys.argv) > 1 else config.SERVIDOR_IP
try:
    with socket.create_connection((host, config.PUERTO_TCP), timeout=3) as s:
        s.sendall((json.dumps({"tipo": "consulta"}) + "\n").encode("utf-8"))
        r = json.loads(s.makefile().readline())
    print(f"Últimas alertas ({len(r['alertas'])}):")
    for a in r["alertas"]:
        print(f"  {a['hora']}  {a['sensor']}  {a['temp']} °C  desde {a['ip']}")
except (OSError, ValueError) as e:
    print("No se pudo consultar al servidor:", e)
