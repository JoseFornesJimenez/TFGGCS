# AgroMqueen — Ground Control Station

Estación de control terrestre (GCS) en web para el robot agrícola autónomo **AgroMqueen**. Permite planificar misiones sobre un mapa, enviar waypoints al robot a través de una estación base LoRa y visualizar su telemetría en tiempo real.

Forma parte del Trabajo de Fin de Grado **AgroMqueen** junto con:

- **[AgroMqueen (vehículo)](https://github.com/JoseFornesJimenez/TFGAgrooMqueen)** — firmware del robot (Heltec WiFi LoRa 32 V3).
- **[Estación Base](https://github.com/JoseFornesJimenez/TFGEstacionBase)** — firmware de la pasarela LoRa (Heltec WiFi LoRa 32 V2).
- **GCS web (este repo)** — backend Flask + interfaz Leaflet.

## Arquitectura

```
Navegador  ◄── WebSocket ──►  Flask (app.py)  ◄── USB-Serial ──►  Estación base  ◄── LoRa ──►  Vehículo
```

El backend traduce entre la interfaz web y el puerto serial de la estación, parsea la telemetría del robot y la reenvía en tiempo real al navegador.

## Funcionalidad

- Selección de waypoints sobre mapa (Leaflet) o importación desde archivo TXT.
- Envío de la misión a la estación y arranque por LoRa.
- Visualización en directo de posición GPS, waypoint actual, distancia y rumbo, RSSI/SNR del enlace, batería y sensor embarcado.
- Log serial completo y reset hardware de la estación por DTR.

## Uso rápido

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python app.py     # GCS web en http://localhost:5000
```

Alternativamente, `gps_serial.py` ofrece un cliente CLI para pruebas sin navegador.

## Estructura

| Archivo | Descripción |
|--------|-------------|
| `app.py` | Backend Flask + SocketIO. |
| `templates/index.html` | Interfaz web (mapa, telemetría, log). |
| `gps_serial.py` | Cliente CLI alternativo. |
| `map_tracker.html` / `server.py` | Visor de trayectos exportados. |
| `waypoints.txt` | Waypoints de ejemplo. |

## Autor

Trabajo de Fin de Grado — José Fornés Jiménez
