# WiFi Sense Lite — 3D Indoor Localization

A low-cost 3D indoor localization system using **6 ESP32 nodes** (1 Master + 5 Slaves) via **ESP-NOW**, capturing Wi-Fi **RSSI** and **Channel State Information (CSI)** across 8 OFDM subcarriers, powered by a **102-feature `ExtraTreesRegressor`** and a real-time **Three.js 3D web dashboard**.

---

## System Architecture

* **Hardware:** 6 ESP32 nodes (1 Master receiver connected via USB serial to PC, 5 Slave nodes transmitting via ESP-NOW).
* **Subcarriers Logged (8):** `[-26, -19, -11, -3, 3, 11, 19, 26]` (20 MHz Wi-Fi channel).
* **Signal Features (102 total):** 6 nodes × 17 features per node (1 RSSI + 8 subcarrier Amplitudes + 8 subcarrier Phases). Raw CSV contains 106 columns (`Timestamp`, `X_Coord`, `Y_Coord`, `Z_Coord`, plus the 102 signal columns).
* **ML Model:** `ExtraTreesRegressor` trained on `fingerprint_3d_6nodes_selected_sc.csv`.
* **Live Visualization:** Single-file Three.js dashboard (`ESP32_Live_3D_CSI.html`) with live 3D target tracking inside the room geometry.

---

## Room Dimensions & Node Coordinates

Tracked 3D indoor space: **8.4 m × 6.0 m × 4.5 m**

| Node | Label | X (m) | Y (m) | Z (m) |
| :--- | :---: | :---: | :---: | :---: |
| **Node 1** | A | 0.0 | 0.0 | 0.72 |
| **Node 2** | B | 0.0 | 6.0 | 0.72 |
| **Node 3** | C | 8.4 | 6.0 | 0.72 |
| **Node 4** | D | 8.4 | 0.0 | 0.72 |
| **Node 5** | E | 8.4 | 0.0 | 4.47 |
| **Node 6** | F | 0.0 | 6.4 | 4.47 |

---

## Repository Structure

```text
WiFi-Sense-Lite-3D-Indoor-Localization/
├── Master_Project/            # Master ESP32 ESP-IDF firmware, Python logger, ML training script & dataset
├── Slave_Project/             # Slave ESP32 ESP-IDF firmware
├── ESP32_Live_3D_CSI.html     # Real-time Three.js 3D localization & CSI visualization dashboard
├── .gitignore                 # Excludes ESP-IDF build artifacts, .venv/, and temporary live CSVs
└── README.md
