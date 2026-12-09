"""Servidor del Monitor de Temperatura.
Corre 3 servicios al mismo tiempo (cada uno en su hilo):
  - UDP  : recibe lecturas de los sensores (puede perder o desordenar paquetes)
  - TCP  : recibe alertas y responde consultas del historial (fiable)
  - HTTP : muestra una página web con el estado actual
"""
import html
import json
import socket
import socketserver
import threading
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config

candado = threading.Lock()
ultimas = {}                      # sensor_id -> última lectura
recientes = deque(maxlen=20)      # últimas lecturas de todos los sensores
alertas = []                      # historial de alertas
stats = {"recibidos": 0, "perdidos": 0, "desordenados": 0, "invalidos": 0}
ultimo_seq = {}                   # sensor_id -> último número de secuencia visto


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def registrar(texto):
    """Guarda eventos en un archivo de registro ."""
    linea = f"[{ahora()}] {texto}"
    print(linea, flush=True)
    try:
        with open("registro.log", "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except OSError as e:
        print("No se pudo escribir el registro:", e)


# ---------------------------------------------------------------- UDP
def servidor_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((config.ESCUCHA_IP, config.PUERTO_UDP))
    registrar(f"UDP escuchando en el puerto {config.PUERTO_UDP}")
    while True:
        try:
            datos, origen = s.recvfrom(2048)
            msg = json.loads(datos.decode("utf-8"))
            sid, seq, temp = str(msg["sensor"]), int(msg["seq"]), float(msg["temp"])
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            with candado:
                stats["invalidos"] += 1
            continue
        except OSError as e:
            registrar(f"Error UDP: {e}")
            continue

        with candado:
            stats["recibidos"] += 1
            previo = ultimo_seq.get(sid)
            if previo is not None:
                if seq < previo:
                    stats["desordenados"] += 1      # llegó tarde / fuera de orden
                elif seq > previo + 1:
                    stats["perdidos"] += seq - previo - 1   # saltos = paquetes perdidos
            if previo is None or seq > previo:
                ultimo_seq[sid] = seq
            lectura = {"sensor": sid, "seq": seq, "temp": temp,
                       "hora": ahora(), "ip": origen[0]}
            ultimas[sid] = lectura
            recientes.appendleft(lectura)


# ---------------------------------------------------------------- TCP
class ManejadorTCP(socketserver.StreamRequestHandler):
    """Un mensaje JSON por línea. Tipos: 'alerta' y 'consulta'."""

    def handle(self):
        self.request.settimeout(10)
        try:
            for linea in self.rfile:
                try:
                    msg = json.loads(linea.decode("utf-8"))
                    tipo = msg["tipo"]
                except (ValueError, KeyError, TypeError):
                    self.responder({"estado": "error", "detalle": "mensaje inválido"})
                    continue

                if tipo == "alerta":
                    alerta = {"sensor": str(msg.get("sensor", "?")),
                              "temp": float(msg.get("temp", 0)),
                              "hora": ahora(), "ip": self.client_address[0]}
                    with candado:
                        alertas.append(alerta)
                    registrar(f"ALERTA de {alerta['sensor']} ({alerta['ip']}): {alerta['temp']} °C")
                    self.responder({"estado": "ok", "detalle": "alerta guardada"})
                elif tipo == "consulta":
                    with candado:
                        self.responder({"estado": "ok", "alertas": alertas[-10:]})
                else:
                    self.responder({"estado": "error", "detalle": "tipo desconocido"})
        except (socket.timeout, ConnectionError, OSError) as e:
            registrar(f"Conexión TCP terminada: {e}")

    def responder(self, obj):
        self.wfile.write((json.dumps(obj) + "\n").encode("utf-8"))


def servidor_tcp():
    class Srv(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
    with Srv((config.ESCUCHA_IP, config.PUERTO_TCP), ManejadorTCP) as srv:
        registrar(f"TCP escuchando en el puerto {config.PUERTO_TCP}")
        srv.serve_forever()


# ---------------------------------------------------------------- HTTP
def estado_actual():
    with candado:
        return {"sensores": list(ultimas.values()), "recientes": list(recientes),
                "alertas": alertas[-10:][::-1], "stats": dict(stats), "hora": ahora()}


PAGINA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3"><title>Monitor de Temperatura</title>
<style>body{{font-family:Arial,sans-serif;margin:24px;background:#f4f6f8}}
h1{{color:#1f4e79}}table{{border-collapse:collapse;background:#fff;margin-bottom:20px}}
td,th{{border:1px solid #ccc;padding:6px 12px}}th{{background:#1f4e79;color:#fff}}
.alta{{background:#ffd6d6;font-weight:bold}}.box{{display:inline-block;background:#fff;
border:1px solid #ccc;padding:8px 16px;margin-right:8px}}</style></head><body>
<h1>Monitor de Temperatura</h1><p>Actualizado: {hora} (se refresca cada 3 s)</p>
<div><span class="box">Recibidos (UDP): {recibidos}</span>
<span class="box">Perdidos: {perdidos}</span>
<span class="box">Desordenados: {desordenados}</span>
<span class="box">Inválidos: {invalidos}</span></div>
<h2>Estado actual por sensor</h2><table><tr><th>Sensor</th><th>Temp (°C)</th><th>IP</th><th>Hora</th></tr>{filas_sensores}</table>
<h2>Últimas alertas (TCP)</h2><table><tr><th>Sensor</th><th>Temp (°C)</th><th>IP</th><th>Hora</th></tr>{filas_alertas}</table>
</body></html>"""


def fila(x):
    clase = ' class="alta"' if x["temp"] >= config.UMBRAL_ALERTA else ""
    return (f"<tr{clase}><td>{html.escape(x['sensor'])}</td><td>{x['temp']:.1f}</td>"
            f"<td>{html.escape(x['ip'])}</td><td>{x['hora']}</td></tr>")


class ManejadorHTTP(BaseHTTPRequestHandler):
    def do_GET(self):
        e = estado_actual()
        if self.path == "/api/estado":
            cuerpo, tipo = json.dumps(e, ensure_ascii=False).encode(), "application/json"
        elif self.path in ("/", "/index.html"):
            cuerpo = PAGINA.format(
                hora=e["hora"], **e["stats"],
                filas_sensores="".join(fila(x) for x in e["sensores"]) or "<tr><td colspan=4>Sin datos</td></tr>",
                filas_alertas="".join(fila(x) for x in e["alertas"]) or "<tr><td colspan=4>Sin alertas</td></tr>",
            ).encode("utf-8")
            tipo = "text/html; charset=utf-8"
        else:
            self.send_error(404, "No encontrado")
            return
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, formato, *args):
        registrar(f"HTTP {self.client_address[0]} {formato % args}")


def servidor_http():
    srv = ThreadingHTTPServer((config.ESCUCHA_IP, config.PUERTO_HTTP), ManejadorHTTP)
    registrar(f"HTTP escuchando en el puerto {config.PUERTO_HTTP}")
    srv.serve_forever()


if __name__ == "__main__":
    for destino in (servidor_udp, servidor_tcp, servidor_http):
        threading.Thread(target=destino, daemon=True).start()
    print("Servidor en marcha. Abre http://localhost:%d  (Ctrl+C para salir)" % config.PUERTO_HTTP)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
