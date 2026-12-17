import os
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor, ExtraTreesRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import joblib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, 'fingerprint_3d_6nodes_selected_sc.csv')
ALL_SUBCARRIERS = [-26, -19, -11, -3, 3, 11, 19, 26]


def engineer_csi_features(df, active_scs):
    """Sanitize phases, normalize AGC amplitude drift, and add inter-node RSSI differences."""
    df = df.copy()
    sc_arr = np.array(active_scs, dtype=float)
    k_mean = np.mean(sc_arr)
    k_centered = sc_arr - k_mean
    denom = np.sum(k_centered ** 2)

    new_cols = {}

    for node_idx in range(1, 7):
        # 1. Unwrap and linearly detrend CSI phases per node
        phase_cols = [f"ESP32_NODE_{node_idx}_Phase_{sc}" for sc in active_scs]
        if all(col in df.columns for col in phase_cols):
            raw_phases = df[phase_cols].to_numpy(dtype=float)
            unwrapped = np.unwrap(raw_phases, axis=1)
            slopes = np.sum((unwrapped - np.mean(unwrapped, axis=1, keepdims=True)) * k_centered, axis=1) / denom
            intercepts = np.mean(unwrapped, axis=1) - slopes * k_mean
            df[phase_cols] = unwrapped - (slopes[:, None] * sc_arr[None, :] + intercepts[:, None])

        # 2. L2-normalize CSI amplitudes per node to suppress ESP32 AGC gain jumps
        amp_cols = [f"ESP32_NODE_{node_idx}_Amp_{sc}" for sc in active_scs]
        if all(col in df.columns for col in amp_cols):
            amps = df[amp_cols].to_numpy(dtype=float)
            l2_norm = np.linalg.norm(amps, axis=1, keepdims=True) + 1e-6
            norm_amps = amps / l2_norm
            for idx, sc in enumerate(active_scs):
                new_cols[f"ESP32_NODE_{node_idx}_NormAmp_{sc}"] = norm_amps[:, idx]

    # 3. Pairwise RSSI differences across all 6 anchor nodes (15 pairs)
    for i in range(1, 7):
        for j in range(i + 1, 7):
            new_cols[f"RSSI_Diff_{i}_{j}"] = df[f"ESP32_NODE_{i}_RSSI"] - df[f"ESP32_NODE_{j}_RSSI"]

    return pd.concat([df, pd.DataFrame(new_cols, index=df.index)], axis=1)


def export_dashboard_json(model, scaler, feature_columns, active_scs, output_path):
    """Serialize tree ensemble + StandardScaler for direct 3D HTML dashboard inference."""
    trees = []
    for estimator in model.estimators_:
        t = estimator.tree_
        nodes = []
        for idx in range(t.node_count):
            feat = int(t.feature[idx])
            if feat >= 0:
                nodes.append([
                    feat,
                    float(t.threshold[idx]),
                    int(t.children_left[idx]),
                    int(t.children_right[idx])
                ])
            else:
                vals = t.value[idx].reshape(-1)
                nodes.append([-1, float(vals[0]), float(vals[1]), float(vals[2])])
        trees.append(nodes)

    payload = {
        "active": [int(sc) for sc in active_scs],
        "cols": list(feature_columns),
        "mu": [float(v) for v in scaler.mean_],
        "sd": [float(v) for v in scaler.scale_],
        "trees": trees
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
    print(f"Saved browser-ready model JSON -> {output_path}")


def print_metrics(title, y_true, preds):
    mae_axis = mean_absolute_error(y_true, preds, multioutput='raw_values')
    mse_axis = mean_squared_error(y_true, preds, multioutput='raw_values')
    rmse_axis = np.sqrt(mse_axis)
    r2_axis = r2_score(y_true, preds, multioutput='raw_values')
    r2_overall = r2_score(y_true, preds)

    err_3d = np.linalg.norm(y_true - preds, axis=1)
    err_2d = np.linalg.norm(y_true[:, :2] - preds[:, :2], axis=1)

    print(f"\n[{title}]")
    print("=" * 62)
    print(f"{'Axis':<6} | {'MAE (m)':<9} | {'MSE (m²)':<10} | {'RMSE (m)':<10} | {'R² Score':<8}")
    print("-" * 62)
    for i, axis in enumerate(['X', 'Y', 'Z']):
        print(f"{axis:<6} | {mae_axis[i]:<9.3f} | {mse_axis[i]:<10.3f} | {rmse_axis[i]:<10.3f} | {r2_axis[i]:<8.4f}")
    print("-" * 62)
    print(f"Overall Variance-Weighted R² Score : {r2_overall:.4f}")
    print(f"Mean 2D Horizontal Error (X-Y)     : {np.mean(err_2d):.3f} m")
    print(f"Mean 3D Euclidean Error (X-Y-Z)    : {np.mean(err_3d):.3f} m")
    print(f"Median 3D Euclidean Error (50th %) : {np.median(err_3d):.3f} m")
    print(f"90th Percentile 3D Error (CDF@90%) : {np.percentile(err_3d, 90):.3f} m")
    print("=" * 62)
    return float(np.mean(err_3d))


def train_model():
    if not os.path.exists(CSV_FILE):
        print(f"Error: {CSV_FILE} not found.")
        return

    df = pd.read_csv(CSV_FILE).dropna().reset_index(drop=True)
    print(f"Loaded {len(df)} samples from {CSV_FILE}")

    active_scs = [
        sc for sc in ALL_SUBCARRIERS
        if (df[f"ESP32_NODE_1_Amp_{sc}"] != 0).any()
    ]
    inactive_scs = [sc for sc in ALL_SUBCARRIERS if sc not in active_scs]

    # Apply phase detrending + AGC amplitude normalization + pairwise RSSI diffs
    df = engineer_csi_features(df, active_scs)

    target_cols = ['X_Coord', 'Y_Coord', 'Z_Coord']
    zero_cols = [
        c for c in df.columns
        if any(c.endswith(f"_Amp_{sc}") or c.endswith(f"_Phase_{sc}") for sc in inactive_scs)
    ]

    y = df[target_cols]
    X = df.drop(columns=['Timestamp'] + target_cols + zero_cols)
    feature_columns = list(X.columns)

    # Stratified split across all 96 unique 3D grid locations
    strata = y['X_Coord'].astype(str) + "_" + y['Y_Coord'].astype(str) + "_" + y['Z_Coord'].astype(str)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=strata
    )

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    y_true = y_test.to_numpy()

    print(f"Training ensembles on {len(feature_columns)} engineered CSI/RSSI features...")

    candidates = {
        "RandomForestRegressor (300 trees)": RandomForestRegressor(
            n_estimators=300, max_features='sqrt', random_state=42, n_jobs=-1
        ),
        "ExtraTreesRegressor (300 trees)": ExtraTreesRegressor(
            n_estimators=300, max_features=0.7, random_state=42, n_jobs=-1
        ),
    }

    best_model = None
    best_name = ""
    best_err = float("inf")

    for name, reg in candidates.items():
        reg.fit(X_train_scaled, y_train)
        preds = reg.predict(X_test_scaled)
        err = print_metrics(name, y_true, preds)
        if err < best_err:
            best_err = err
            best_model = reg
            best_name = name

    print(f"\nSelected Best Model: {best_name} (Mean 3D Error: {best_err:.3f} m)")

    joblib.dump(best_model, os.path.join(BASE_DIR, 'random_forest_model.pkl'))
    joblib.dump(scaler, os.path.join(BASE_DIR, 'scaler.pkl'))
    joblib.dump({'feature_columns': feature_columns, 'active_scs': active_scs},
                os.path.join(BASE_DIR, 'model_meta.pkl'))

    export_dashboard_json(
        best_model,
        scaler,
        feature_columns,
        active_scs,
        os.path.join(BASE_DIR, 'rf_model_dashboard.json')
    )


train_model()