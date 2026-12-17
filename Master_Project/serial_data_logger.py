import serial
import json
import csv
import time
import os

# CONFIGURATION 
SERIAL_PORT = 'COM8'
BAUD_RATE = 115200
SAMPLES_PER_LOCATION = 5
MAX_PACKET_AGE_SEC = 1.0

SUBCARRIER_INDICES = [-26, -19, -11, -3, 3, 11, 19, 26]

# ACTIVE NODES SWITCH 
ACTIVE_NODES = [
     "ESP32_NODE_1", "ESP32_NODE_2", "ESP32_NODE_3",
     "ESP32_NODE_4", "ESP32_NODE_5", "ESP32_NODE_6"
 ]

CSV_FILE = f"fingerprint_3d_{len(ACTIVE_NODES)}nodes_selected_sc.csv"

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

# DATA COLLECTION LOOP 
try:
    while True:
        print("\n" + "=" * 60)
        x_input = input("Enter current X coordinate in meters (or 'q' to quit): ")
        if x_input.lower() == 'q':
            break
        y_input = input("Enter current Y coordinate in meters: ")
        z_input = input("Enter current Z coordinate in meters: ")

        try:
            current_x, current_y, current_z = float(x_input), float(y_input), float(z_input)
        except ValueError:
            print("Invalid input! Enter numeric values only.")
            continue

        print(f"Position device at (X: {current_x}m, Y: {current_y}m, Z: {current_z}m).")
        input("Press ENTER when ready to record...")

        ser.reset_input_buffer()
        samples_collected = 0
        node_cache = {}
        last_status_time = time.time()

        while samples_collected < SAMPLES_PER_LOCATION:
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
                                'X_Coord': current_x,
                                'Y_Coord': current_y,
                                'Z_Coord': current_z
                            }
                            for entry in node_cache.values():
                                row.update(entry["fields"])

                            with open(CSV_FILE, mode='a', newline='') as file:
                                writer = csv.DictWriter(file, fieldnames=headers, extrasaction='ignore')
                                writer.writerow(row)

                            samples_collected += 1
                            print(
                                f"Recorded {samples_collected}/{SAMPLES_PER_LOCATION} "
                                f"at ({current_x}, {current_y}, {current_z})                  ",
                                end='\r'
                            )
                            node_cache.clear()
                            last_status_time = now

                except json.JSONDecodeError:
                    pass

            if (now - last_status_time) >= 1.0:
                missing = [n for n in ACTIVE_NODES if n not in node_cache]
                print(f"Active: {len(node_cache)}/{len(ACTIVE_NODES)} | Missing: {missing}          ", end='\r')
                last_status_time = now

        print(f"\nSaved {SAMPLES_PER_LOCATION} samples to {CSV_FILE} for ({current_x}, {current_y}, {current_z}).")

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    if ser.is_open:
        ser.close()