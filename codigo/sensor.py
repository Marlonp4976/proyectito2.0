"""Sensor simulado: manda lecturas por UDP y, si la temperatura pasa del umbral,
una alerta por TCP (esperando confirmación del servidor).

Ejemplos:
  python sensor.py --id S1
  python sensor.py --id S2 --perdida 0.3      # simula que se pierde el 30% de los paquetes UDP
"""
import argparse
import json
import random
import socket
import time

import config


def enviar_alerta(sensor_id, temp, host):
    """TCP: conexión fiable; reintenta hasta 3 veces si falla."""
    mensaje = {"tipo": "alerta", "sensor": sensor_id, "temp": round(temp, 1)}
    for intento in range(1, 4):
        try:
            with socket.create_connection((host, config.PUERTO_TCP), timeout=3) as s:
                s.sendall((json.dumps(mensaje) + "\n").encode("utf-8"))
                respuesta = json.loads(s.makefile().readline())
                print(f"   TCP -> alerta enviada, servidor dice: {respuesta['detalle']}")
                return True
        except (OSError, ValueError) as e:
            print(f"   TCP intento {intento} falló: {e}")
            time.sleep(1)
    print("   TCP -> no se pudo entregar la alerta")
    return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id", default="S1")
    p.add_argument("--host", default=config.SERVIDOR_IP)
    p.add_argument("--intervalo", type=float, default=1.0)
    p.add_argument("--perdida", type=float, default=0.0, help="probabilidad 0-1 de 'perder' un paquete UDP")
    p.add_argument("--cantidad", type=int, default=0, help="número de lecturas (0 = infinito)")
    a = p.parse_args()

    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    temp, seq = random.uniform(24, 30), 0
    print(f"Sensor {a.id} -> servidor {a.host}  (Ctrl+C para salir)")
    try:
        while a.cantidad == 0 or seq < a.cantidad:
            seq += 1
            temp = min(42, max(18, temp + random.uniform(-1.5, 1.5) + (30 - temp) * 0.05))
            if random.random() < a.perdida:
                print(f"#{seq} {temp:.1f} °C  (paquete UDP 'perdido' a propósito)")
            else:
                msg = {"sensor": a.id, "seq": seq, "temp": round(temp, 1)}
                try:
                    udp.sendto(json.dumps(msg).encode("utf-8"), (a.host, config.PUERTO_UDP))
                    print(f"#{seq} {temp:.1f} °C  UDP enviado")
                except OSError as e:
                    print("Error UDP:", e)
            if temp >= config.UMBRAL_ALERTA:
                enviar_alerta(a.id, temp, a.host)
            time.sleep(a.intervalo)
    except KeyboardInterrupt:
        print("\nSensor detenido.")


if __name__ == "__main__":
    main()
