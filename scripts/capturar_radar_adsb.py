"""
Captura telemetría real ADS-B en un radio de 250 millas náuticas alrededor
del Aeropuerto Internacional de Tampico (MMTM: 22.2926, -97.8671).

Realiza 3 capturas separadas por 12 segundos, fusiona con capturas previas,
deduplica por identificador ICAO24 (`hex`) y guarda `vuelos_adsb_250nm.csv`.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
RADAR_DIR = BASE_DIR / "datos" / "raw" / "radar_adsb"
OUT_CSV = RADAR_DIR / "vuelos_adsb_250nm.csv"
OUT_JSON = RADAR_DIR / "radar_tampico_250nm.json"
PREV_CSV = RADAR_DIR / "vuelos_adsb_tampico.csv"

TAM_LAT = 22.292622
TAM_LON = -97.867058
RADIO_NM = 250

ENDPOINTS = [
    f"https://opendata.adsb.fi/api/v3/lat/{TAM_LAT}/lon/{TAM_LON}/dist/{RADIO_NM}",
    f"https://api.adsb.lol/v2/lat/{TAM_LAT}/lon/{TAM_LON}/dist/{RADIO_NM}",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def consultar_endpoint() -> dict[str, Any]:
    errores = []
    for url in ENDPOINTS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            r.raise_for_status()
            data = r.json()
            if isinstance(data, dict) and "ac" in data:
                return data
        except Exception as exc:
            errores.append(f"{url}: {exc}")
    raise RuntimeError(" | ".join(errores))


def main() -> None:
    RADAR_DIR.mkdir(parents=True, exist_ok=True)
    registros_por_hex: dict[str, dict[str, Any]] = {}

    # 1. Fusionar registros previos si existen
    if PREV_CSV.exists():
        df_prev = pd.read_csv(PREV_CSV)
        for rec in df_prev.to_dict("records"):
            hx = str(rec.get("hex", "")).strip().lower()
            if hx:
                registros_por_hex[hx] = rec

    if OUT_CSV.exists():
        df_old = pd.read_csv(OUT_CSV)
        for rec in df_old.to_dict("records"):
            hx = str(rec.get("hex", "")).strip().lower()
            if hx:
                registros_por_hex[hx] = rec

    # 2. Tres capturas consecutivas separadas por 12 segundos
    ultimo_json: dict[str, Any] = {}
    for intento in range(1, 4):
        print(f"Captura {intento}/3 ({RADIO_NM} nm alrededor de MMTM)...")
        data = consultar_endpoint()
        ultimo_json = data
        ac_list = data.get("ac") or []
        print(f"  -> Aeronaves en este barrido: {len(ac_list)}")
        for ac in ac_list:
            hx = str(ac.get("hex", "")).strip().lower()
            if not hx:
                continue
            prev = registros_por_hex.get(hx, {})
            # Conservar campos no vacíos más recientes
            combinado = {**prev, **{k: v for k, v in ac.items() if v is not None and v != ""}}
            registros_por_hex[hx] = combinado
        if intento < 3:
            time.sleep(12)

    if ultimo_json:
        OUT_JSON.write_text(json.dumps(ultimo_json, ensure_ascii=False, indent=2), encoding="utf-8")

    df = pd.DataFrame(list(registros_por_hex.values()))
    df = df.dropna(subset=["lat", "lon"]).reset_index(drop=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    print(f"\nTotal aeronaves únicas con coordenadas válidas: {len(df)}")
    if "category" in df.columns:
        print("Categorías ADS-B:", df["category"].fillna("N/D").value_counts().to_dict())
    if "flight" in df.columns:
        prefijos = df["flight"].dropna().astype(str).str.strip().str[:3].value_counts().to_dict()
        print("Prefijos de callsign (top):", dict(list(prefijos.items())[:15]))
    if "alt_baro" in df.columns:
        alt_num = pd.to_numeric(df["alt_baro"].replace("ground", 0), errors="coerce")
        print(f"Rango altitud (ft): min={alt_num.min()}, max={alt_num.max()}")
    if "gs" in df.columns:
        gs_num = pd.to_numeric(df["gs"], errors="coerce")
        print(f"Rango velocidad GS (kt): min={gs_num.min()}, max={gs_num.max()}")


if __name__ == "__main__":
    main()
