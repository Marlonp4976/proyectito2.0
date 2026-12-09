# proyectito
# Monitor de Temperatura (Proyecto Final Integrador - Redes)

Sensores simulados mandan lecturas por **UDP**; las alertas y consultas van por **TCP**
(JSON, un mensaje por línea); una página **HTTP** muestra el estado.

## Cómo ejecutar (necesitas solo Python 3)
1. Terminal 1: `cd codigo` y `python servidor.py`
2. Terminal 2: `python sensor.py --id S1`
3. Terminal 3: `python sensor.py --id S2 --perdida 0.3`
4. Abre http://localhost:8080
5. Historial por TCP: `python consulta.py`

Para usarlo en la red: cambia `SERVIDOR_IP` en `codigo/config.py`.

