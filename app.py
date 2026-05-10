#!/usr/bin/env python3
"""
Ground Control Station - AgroMqueen
Flask + SocketIO backend para control y telemetría del robot autónomo.
"""

import re
import threading
import time
import serial
import serial.tools.list_ports
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'agromqueen-gcs'
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

# ─── Estado global ──────────────────────────────────────────────────────────
state = {
    'connected': False,
    'port': None,
    'baudrate': 115200,
    'ser': None,
    'serial_lock': threading.Lock(),
    'read_thread': None,
    'running': False,
    'mission_state': 'idle',   # idle | loading | ready | navigating
    'waypoints': [],
    'telemetry': {
        'lat': None,
        'lon': None,
        'satellites': 0,
        'gps_fixed': False,
        'current_waypoint': 0,
        'distance_to_waypoint': 0.0,
        'heading_to_waypoint': 0.0,
        'rssi': 0,
        'snr': 0.0,
        'battery': 0,
        'sensor_type': 0,
        'sensor_value': -1.0,
        'sensor_name': '',
        'last_update': None,
    },
    'log': [],   # líneas de log recibidas del serial
}

MAX_LOG_LINES = 300

# ─── Parseo de telemetría ────────────────────────────────────────────────────

TELEMETRY_PATTERNS = {
    'position':    re.compile(r'Posicion:\s*(-?\d+\.\d+),\s*(-?\d+\.\d+)'),
    'satellites':  re.compile(r'Satelites:\s*(\d+)\s*\|\s*GPS Fix:\s*(SI|NO)'),
    'waypoint':    re.compile(r'Waypoint actual:\s*(\d+)\s*\|\s*Distancia:\s*(\d+\.?\d*)\s*m'),
    'heading':     re.compile(r'Rumbo:\s*(-?\d+\.?\d*)'),
    'rssi':        re.compile(r'RSSI:\s*(-?\d+)\s*dBm\s*\|\s*SNR:\s*(-?\d+\.?\d*)\s*dB'),
    'battery':     re.compile(r'Bateria:\s*(\d+)%'),
    # Sensor auxiliar — coincide con: "Sensor [0x01] Humedad suelo: 67.0%"
    'sensor':      re.compile(r'Sensor\s*\[0x([0-9A-Fa-f]{2})\]\s*([^:]+):\s*(-?\d+\.?\d*)'),
}

def parse_telemetry_line(line: str):
    """Parsea cada línea del serial y actualiza state['telemetry'].
    Devuelve True si actualizó algún campo."""
    t = state['telemetry']
    changed = False

    m = TELEMETRY_PATTERNS['position'].search(line)
    if m:
        t['lat'] = float(m.group(1))
        t['lon'] = float(m.group(2))
        t['last_update'] = time.time()
        changed = True

    m = TELEMETRY_PATTERNS['satellites'].search(line)
    if m:
        t['satellites'] = int(m.group(1))
        t['gps_fixed'] = m.group(2) == 'SI'
        changed = True

    m = TELEMETRY_PATTERNS['waypoint'].search(line)
    if m:
        t['current_waypoint'] = int(m.group(1))
        t['distance_to_waypoint'] = float(m.group(2))
        changed = True

    m = TELEMETRY_PATTERNS['heading'].search(line)
    if m:
        t['heading_to_waypoint'] = float(m.group(1))
        changed = True

    m = TELEMETRY_PATTERNS['rssi'].search(line)
    if m:
        t['rssi'] = int(m.group(1))
        t['snr'] = float(m.group(2))
        changed = True

    m = TELEMETRY_PATTERNS['battery'].search(line)
    if m:
        t['battery'] = int(m.group(1))
        changed = True

    m = TELEMETRY_PATTERNS['sensor'].search(line)
    if m:
        t['sensor_type']  = int(m.group(1), 16)
        t['sensor_name']  = m.group(2).strip()
        t['sensor_value'] = float(m.group(3))
        changed = True

    if '======================================' in line and t['lat'] is not None:
        # Paquete de telemetría completo recibido, emitir al cliente
        socketio.emit('telemetry', dict(t))
        if state['mission_state'] != 'navigating':
            state['mission_state'] = 'navigating'
            socketio.emit('mission_state', {'state': 'navigating'})

    return changed


# ─── Hilo de lectura serial ──────────────────────────────────────────────────

def serial_reader():
    """Lee continuamente el puerto serial y distribuye eventos por SocketIO."""
    while state['running']:
        ser = state.get('ser')
        if not ser or not ser.is_open:
            time.sleep(0.1)
            continue
        try:
            if ser.in_waiting > 0:
                raw = ser.readline()
                line = raw.decode('utf-8', errors='ignore').strip()
                if not line:
                    continue

                # Guardar en log
                state['log'].append(line)
                if len(state['log']) > MAX_LOG_LINES:
                    state['log'] = state['log'][-MAX_LOG_LINES:]

                # Emitir línea cruda al cliente
                socketio.emit('serial_log', {'line': line})

                # Parsear telemetría
                parse_telemetry_line(line)

                # Detectar cambios de estado de misión
                if 'Waypoint añadido' in line:
                    socketio.emit('mission_state', {'state': 'loading'})
                    state['mission_state'] = 'loading'
                elif 'Iniciando con' in line:
                    socketio.emit('mission_state', {'state': 'ready'})
                    state['mission_state'] = 'ready'
                elif 'Esperando solicitud del vehículo' in line or 'Esperando solicitud del vehiculo' in line:
                    socketio.emit('mission_state', {'state': 'ready'})
                    state['mission_state'] = 'ready'
                elif 'Waypoints enviados' in line or 'Transmision' in line and 'completa' in line:
                    socketio.emit('mission_state', {'state': 'navigating'})
                    state['mission_state'] = 'navigating'
        except serial.SerialException:
            _disconnect_serial()
            socketio.emit('serial_disconnected', {})
            break
        except Exception:
            time.sleep(0.05)

    state['running'] = False


# ─── Helpers serial ──────────────────────────────────────────────────────────

def _disconnect_serial():
    with state['serial_lock']:
        state['running'] = False
        state['connected'] = False
        ser = state.get('ser')
        if ser and ser.is_open:
            try:
                ser.close()
            except Exception:
                pass
        state['ser'] = None
        state['mission_state'] = 'idle'


def _send_serial(text: str):
    """Envía texto al serial de forma thread-safe."""
    with state['serial_lock']:
        ser = state.get('ser')
        if ser and ser.is_open:
            ser.write((text + '\n').encode('utf-8'))
            return True
    return False


# ─── Rutas Flask ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/ports')
def list_ports():
    ports = [p.device for p in serial.tools.list_ports.comports()]
    return jsonify({'ports': ports})


@app.route('/api/connect', methods=['POST'])
def connect():
    data = request.json
    port = data.get('port', 'COM3')
    baudrate = int(data.get('baudrate', 115200))

    if state['connected']:
        return jsonify({'ok': False, 'error': 'Ya conectado'})

    try:
        ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            timeout=1,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
        )
        time.sleep(2)
        state['ser'] = ser
        state['connected'] = True
        state['port'] = port
        state['baudrate'] = baudrate
        state['running'] = True
        state['mission_state'] = 'idle'
        state['log'] = []

        t = threading.Thread(target=serial_reader, daemon=True)
        state['read_thread'] = t
        t.start()

        return jsonify({'ok': True, 'port': port, 'baudrate': baudrate})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})


@app.route('/api/disconnect', methods=['POST'])
def disconnect():
    _disconnect_serial()
    return jsonify({'ok': True})


@app.route('/api/send_waypoints', methods=['POST'])
def send_waypoints():
    """Recibe lista de waypoints [{lat, lon}] y los envía por serial."""
    if not state['connected']:
        return jsonify({'ok': False, 'error': 'No conectado'})

    data = request.json
    waypoints = data.get('waypoints', [])
    if not waypoints:
        return jsonify({'ok': False, 'error': 'Sin waypoints'})

    state['waypoints'] = waypoints

    def _send():
        for wp in waypoints:
            line = f"{wp['lat']},{wp['lon']}"
            _send_serial(line)
            time.sleep(0.3)   # pequeño delay entre waypoints

    threading.Thread(target=_send, daemon=True).start()
    return jsonify({'ok': True, 'count': len(waypoints)})


@app.route('/api/start', methods=['POST'])
def start_mission():
    """Envía 'start' para que la estación empiece a esperar solicitud del robot."""
    if not state['connected']:
        return jsonify({'ok': False, 'error': 'No conectado'})
    ok = _send_serial('start')
    return jsonify({'ok': ok})


@app.route('/api/reset_station', methods=['POST'])
def reset_station():
    """Resetea la Estación via pulso DTR en el puerto serial."""
    if not state['connected']:
        return jsonify({'ok': False, 'error': 'No conectado'})
    try:
        ser = state['ser']
        ser.dtr = False
        time.sleep(0.1)
        ser.dtr = True
        state['mission_state'] = 'idle'
        state['waypoints'] = []
        socketio.emit('mission_state', {'state': 'idle'})
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})


@app.route('/api/parse_txt', methods=['POST'])
def parse_txt():
    """Recibe un archivo TXT exportado y devuelve los waypoints parseados."""
    if 'file' not in request.files:
        return jsonify({'ok': False, 'error': 'Sin archivo'})

    f = request.files['file']
    content = f.read().decode('utf-8', errors='ignore')

    pattern = re.compile(r'Coordenadas:\s*(-?\d+\.\d+),\s*(-?\d+\.\d+)')
    matches = pattern.findall(content)
    waypoints = [{'lat': float(lat), 'lon': float(lon)} for lat, lon in matches]

    return jsonify({'ok': True, 'waypoints': waypoints})


@app.route('/api/status')
def status():
    return jsonify({
        'connected': state['connected'],
        'port': state['port'],
        'baudrate': state['baudrate'],
        'mission_state': state['mission_state'],
        'telemetry': state['telemetry'],
        'waypoint_count': len(state['waypoints']),
    })


@app.route('/api/log')
def get_log():
    return jsonify({'log': state['log']})


# ─── SocketIO eventos ────────────────────────────────────────────────────────

@socketio.on('connect')
def on_connect():
    emit('status', {
        'connected': state['connected'],
        'port': state['port'],
        'mission_state': state['mission_state'],
        'telemetry': state['telemetry'],
    })
    # Enviar log actual al conectarse
    for line in state['log'][-50:]:
        emit('serial_log', {'line': line})


if __name__ == '__main__':
    print("=" * 60)
    print("  AgroMqueen Ground Control Station")
    print("  http://localhost:5000")
    print("=" * 60)
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)
