import serial
import json
import csv
import time
import os

# CONFIGURATION
SERIAL_PORT = 'COM8'
BAUD_RATE = 115200
MAX_PACKET_AGE_SEC = 1.0

SUBCARRIER_INDICES = [-26, -19, -11, -3, 3, 11, 19, 26]

# ACTIVE NODES SWITCH
ACTIVE_NODES = [
    "ESP32_NODE_1", "ESP32_NODE_2", "ESP32_NODE_3",
    "ESP32_NODE_4", "ESP32_NODE_5", "ESP32_NODE_6"
]

CSV_FILE = f"fingerprint_3d_{len(ACTIVE_NODES)}live.csv"

# BUILD DYNAMIC CSV HEADERS 
headers = ['Timestamp', 'X_Coord', 'Y_Coord', 'Z_Coord']
for node in ACTIVE_NODES:
    headers.append(f"{node}_RSSI")
    for sc in SUBCARRIER_INDICES:
        headers.append(f"{node}_Amp_{sc}")
    for sc in SUBCARRIER_INDICES:
        headers.append(f"{node}_Phase_{sc}")

if not os.path.exists(CSV_FILE):
    with open(CSV_FILE, mode='w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        print(f"Created dataset file: {CSV_FILE} ({len(headers)} columns)")

# CONNECT WITHOUT AUTO-RESET 
try:
    ser = serial.Serial()
    ser.port = SERIAL_PORT
    ser.baudrate = BAUD_RATE
    ser.timeout = 0.2
    ser.dtr = False
    ser.rts = False
    ser.open()
    print(f"Connected to {SERIAL_PORT} | Active Nodes: {ACTIVE_NODES}")
except serial.SerialException as e:
    print(f"Serial Error: {e}. Close ESP-IDF monitor (Ctrl + ]) first.")
    exit()

# CONTINUOUS DATA COLLECTION LOOP 
print("Recording CSI data continuously (X, Y, Z left blank). Press Ctrl+C to stop...\n")
ser.reset_input_buffer()
samples_collected = 0
node_cache = {}
last_status_time = time.time()

try:
    while True:
        try:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
        except Exception:
            continue

        now = time.time()

        # Drop stale readings older than MAX_PACKET_AGE_SEC
        node_cache = {
            k: v for k, v in node_cache.items()
            if (now - v["time"]) <= MAX_PACKET_AGE_SEC
        }

        if line:
            try:
                data = json.loads(line)
                node_id = data.get("node_id")
                amps = data.get("amplitudes", [])
                phases = data.get("phases", [])

                if (
                    node_id in ACTIVE_NODES
                    and len(amps) == len(SUBCARRIER_INDICES)
                    and len(phases) == len(SUBCARRIER_INDICES)
                ):
                    fields = {f"{node_id}_RSSI": data.get("rssi")}
                    for sc, amp, phase in zip(SUBCARRIER_INDICES, amps, phases):
                        fields[f"{node_id}_Amp_{sc}"] = amp
                        fields[f"{node_id}_Phase_{sc}"] = phase

                    node_cache[node_id] = {"time": now, "fields": fields}

                    if len(node_cache) == len(ACTIVE_NODES):
                        row = {
                            'Timestamp': time.strftime("%Y-%m-%d %H:%M:%S"),
                            'X_Coord': None,
                            'Y_Coord': None,
                            'Z_Coord': None
                        }
                        for entry in node_cache.values():
                            row.update(entry["fields"])

                        with open(CSV_FILE, mode='a', newline='') as file:
                            writer = csv.DictWriter(file, fieldnames=headers, extrasaction='ignore')
                            writer.writerow(row)

                        samples_collected += 1
                        print(f"Total rows saved: {samples_collected}                    ", end='\r')
                        node_cache.clear()
                        last_status_time = now

            except json.JSONDecodeError:
                pass

        if (now - last_status_time) >= 1.0:
            missing = [n for n in ACTIVE_NODES if n not in node_cache]
            print(f"Saved: {samples_collected} | Waiting on: {missing}          ", end='\r')
            last_status_time = now

except KeyboardInterrupt:
    print(f"\nStopped by user. Total rows saved to {CSV_FILE}: {samples_collected}")
finally:
    if ser.is_open:
        ser.close()