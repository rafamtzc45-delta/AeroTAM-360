import asyncio
from datetime import datetime, timedelta, timezone
import json
import math
import re
import time
import urllib.request
from pathlib import Path

import folium
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pandas as pd
import seaborn as sns
from shiny import App, reactive, render, run_app, ui

from asistente_ia import (
    ETIQUETAS_EJEMPLO_CHAT,
    MENSAJE_BIENVENIDA_CHAT,
    MODELOS_GEMINI,
    PREGUNTAS_EJEMPLO_CHAT,
    cargar_datos_asistente,
    leer_api_key_entorno,
    responder_asistente,
)

sns.set_theme(style="whitegrid", palette="deep")

# Rutas y catálogos base
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "datos" / "raw"
PROC_DIR = BASE_DIR / "datos" / "processed"
MAPAS_DIR = BASE_DIR / "mapas"

TELEMETRY_CSV = PROC_DIR / "telemetria_tampico.csv"
METAR_CACHE_JSON = RAW_DIR / "clima_metar" / "metar_mmtm_24h.json"
TAF_CACHE_JSON = RAW_DIR / "clima_metar" / "taf_mmtm.json"
ADSB_CACHE_CSV = RAW_DIR / "radar_adsb" / "vuelos_adsb_250nm.csv"
AEROPUERTOS_CSV = RAW_DIR / "geoespacial" / "aeropuertos_mx_y_conexiones.csv"

TZ_TAMPICO = timezone(timedelta(hours=-6))
TAM_LAT = 22.292622
TAM_LON = -97.867058

df_mensual = pd.read_csv(PROC_DIR / "tampico_mensual_historico.csv")
df_mensual["fecha_mes"] = pd.to_datetime(df_mensual["fecha_mes"])

df_rutas = pd.read_csv(PROC_DIR / "tampico_rutas_historico.csv")
df_rutas_2026 = pd.read_csv(PROC_DIR / "tam_rutas_2026.csv", encoding="utf-8-sig")
df_hist_2006 = pd.read_csv(PROC_DIR / "tam_historico_2006_2026.csv", encoding="utf-8-sig")
CIUDADES_ACTIVAS_2026 = set(df_rutas_2026["Ciudad_Conectada"].dropna().astype(str).str.strip().str.upper())

DATOS_ASISTENTE = cargar_datos_asistente(PROC_DIR, RAW_DIR)
API_KEY_GEMINI_ENV = leer_api_key_entorno(BASE_DIR)

MESES_NOMBRES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

TILE_STREETS = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
TILE_GRAY = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
TILE_SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ATTR_ESRI = "Tiles &copy; Esri"

AEROLINEAS_OACI = {
    "AMX": "Aeroméxico",
    "SLI": "Aeroméxico Connect",
    "VIV": "Viva Aerobus",
    "VOI": "Volaris",
    "MXA": "Mexicana de Aviación",
    "RFD": "Aerus",
    "TAR": "TAR Aerolíneas",
    "LCT": "TAR Aerolíneas",
    "UAL": "United Airlines",
    "AAL": "American Airlines",
    "DAL": "Delta Air Lines",
    "SWA": "Southwest Airlines",
    "NKS": "Spirit Airlines",
    "FFT": "Frontier Airlines",
    "SKW": "SkyWest (United Express)",
    "ASH": "Mesa (United Express)",
    "ENY": "Envoy (American Eagle)",
    "RPA": "Republic Airways",
    "JBU": "JetBlue Airways",
    "CMP": "Copa Airlines",
    "AVA": "Avianca",
    "ACA": "Air Canada",
    "WJA": "WestJet",
    "VTM": "Aeronaves TSM (Carga)",
    "UPS": "UPS Airlines (Carga)",
    "FDX": "FedEx Express (Carga)",
    "MXY": "Breeze Airways",
    "GEC": "Lufthansa Cargo",
    "TXH": "Taxi Aéreo / Helicóptero",
    "EJA": "NetJets",
    "LXJ": "Flexjet",
    "VXP": "Avelo Airlines",
    "MTR": "Metro Aviation",
    "TNO": "Aerotransporte de Carga Unión",
}

AEROLINEAS_IATA = {
    "AM": "Aeroméxico",
    "VB": "Viva Aerobus",
    "Y4": "Volaris",
    "XN": "Mexicana de Aviación",
    "ZV": "Aerus",
    "YQ": "TAR Aerolíneas",
    "UA": "United Airlines",
    "AA": "American Airlines",
    "DL": "Delta Air Lines",
    "WN": "Southwest Airlines",
    "NK": "Spirit Airlines",
    "F9": "Frontier Airlines",
    "CM": "Copa Airlines",
    "AV": "Avianca",
    "AC": "Air Canada",
    "WS": "WestJet",
}

CIUDADES_ES_IATA = {
    "TAM": "Tampico",
    "MEX": "Ciudad de México (AICM)",
    "NLU": "Ciudad de México (AIFA)",
    "MTY": "Monterrey",
    "GDL": "Guadalajara",
    "CUN": "Cancún",
    "VSA": "Villahermosa",
    "VER": "Veracruz",
    "HMO": "Hermosillo",
    "MID": "Mérida",
    "QRO": "Querétaro",
    "TIJ": "Tijuana",
    "BJX": "León / Bajío",
    "CME": "Cd. del Carmen",
    "SLW": "Saltillo",
    "REX": "Reynosa",
    "MAM": "Matamoros",
    "CVM": "Ciudad Victoria",
    "SLP": "San Luis Potosí",
    "PBC": "Puebla",
    "TLC": "Toluca",
    "IAH": "Houston (IAH)",
    "HOU": "Houston (Hobby)",
    "DFW": "Dallas-Fort Worth",
    "DAL": "Dallas Love",
    "SAT": "San Antonio",
    "AUS": "Austin",
    "MIA": "Miami",
    "ATL": "Atlanta",
    "ORD": "Chicago",
    "LAX": "Los Ángeles",
    "JFK": "Nueva York",
}

HTTP_HEADERS_WEB = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}


def cargar_catalogo_aeropuertos() -> dict:
    """Carga coordenadas y ciudades por código IATA priorizando aeropuertos comerciales grandes."""
    catalogo = {}
    if not AEROPUERTOS_CSV.exists():
        return catalogo
    prioridad = {"large_airport": 3, "medium_airport": 2, "small_airport": 1}
    try:
        df_ap = pd.read_csv(AEROPUERTOS_CSV)
        df_ap = df_ap.dropna(subset=["iata_code", "latitude_deg", "longitude_deg"]).copy()
        df_ap["iata_up"] = df_ap["iata_code"].astype(str).str.strip().str.upper()
        df_ap = df_ap[df_ap["iata_up"].str.len() == 3].copy()
        df_ap["prio"] = df_ap["type"].map(prioridad).fillna(0)
        df_ap = df_ap.sort_values("prio", ascending=False).drop_duplicates("iata_up", keep="first")
        for _, row in df_ap.iterrows():
            code = row["iata_up"]
            muni = str(row.get("municipality") or "").strip()
            nombre = str(row.get("name") or "").strip()
            ciudad = CIUDADES_ES_IATA.get(code) or (muni if muni and muni != "nan" else nombre)
            catalogo[code] = {
                "iata": code,
                "ciudad": ciudad or code,
                "nombre": nombre or ciudad or code,
                "lat": round(float(row["latitude_deg"]), 5),
                "lon": round(float(row["longitude_deg"]), 5),
            }
    except Exception:
        pass
    return catalogo


CATALOGO_AEROPUERTOS = cargar_catalogo_aeropuertos()


def describir_aeropuerto(iata: str) -> dict:
    """Devuelve código IATA, ciudad y coordenadas conocidas de un aeropuerto."""
    code = str(iata or "").strip().upper()
    if not code or code in ("NAN", "NONE", "NULL"):
        return {"iata": "", "ciudad": "", "etiqueta": "No reportado", "lat": None, "lon": None}
    if code in CATALOGO_AEROPUERTOS:
        info = CATALOGO_AEROPUERTOS[code]
        return {
            "iata": code,
            "ciudad": info["ciudad"],
            "etiqueta": f"{code} - {info['ciudad']}",
            "lat": info["lat"],
            "lon": info["lon"],
        }
    ciudad = CIUDADES_ES_IATA.get(code, "")
    etq = f"{code} - {ciudad}" if ciudad else code
    return {"iata": code, "ciudad": ciudad or code, "etiqueta": etq, "lat": None, "lon": None}

# Funciones auxiliares de telemetría, radar y clima
def limpiar_eventos_csv() -> None:
    """Reinicia el archivo CSV de telemetría conservando únicamente los encabezados."""
    TELEMETRY_CSV.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=["timestamp", "modulo", "detalle", "latencia_seg"]).to_csv(
        TELEMETRY_CSV, index=False, encoding="utf-8-sig"
    )


def guardar_evento_csv(modulo: str, detalle: str, latencia_seg: float) -> None:
    """Agrega un registro de auditoría al archivo CSV persistente de telemetría."""
    TELEMETRY_CSV.parent.mkdir(parents=True, exist_ok=True)
    fila = pd.DataFrame([{
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "modulo": modulo,
        "detalle": detalle,
        "latencia_seg": round(float(latencia_seg), 3),
    }])
    existe = TELEMETRY_CSV.exists() and TELEMETRY_CSV.stat().st_size > 0
    fila.to_csv(TELEMETRY_CSV, mode="a", header=not existe, index=False, encoding="utf-8-sig")


def a_float_seguro(val) -> float | None:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(val))
    return float(m.group()) if m else None


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula distancia ortodrómica en millas náuticas."""
    r_nm = 3440.065
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r_nm * math.asin(min(1.0, math.sqrt(a))), 1)


def decodificar_aerolinea(callsign: str, num_vuelo: str = "", oaci_aerolinea: str = "") -> tuple[str, bool]:
    """Devuelve (nombre_aerolinea, es_comercial) usando OACI o código IATA del vuelo."""
    oa = str(oaci_aerolinea or "").strip().upper()
    if len(oa) >= 3 and oa[:3] in AEROLINEAS_OACI:
        return AEROLINEAS_OACI[oa[:3]], oa[:3] != "TXH"
    cs = str(callsign or "").strip().upper()
    if len(cs) >= 3 and cs[:3] in AEROLINEAS_OACI:
        return AEROLINEAS_OACI[cs[:3]], cs[:3] != "TXH"
    nv = str(num_vuelo or "").strip().upper()
    if len(nv) >= 2 and nv[:2] in AEROLINEAS_IATA:
        return AEROLINEAS_IATA[nv[:2]], True
    return "Aviación general / Privado", False


def _normalizar_aeronave(
    hex_id: str,
    vuelo_raw: str,
    matricula: str,
    modelo: str,
    lat: float,
    lon: float,
    alt_raw,
    vel_kt_raw,
    rumbo_raw,
    tasa_vert_raw,
    squawk_raw,
    dist_raw=None,
    num_vuelo: str = "",
    origen_iata: str = "",
    destino_iata: str = "",
    oaci_aerolinea: str = "",
) -> dict:
    callsign = str(vuelo_raw or "").strip().upper()
    if callsign == "NAN":
        callsign = ""
    num_vuelo_clean = str(num_vuelo or "").strip().upper()
    if num_vuelo_clean == "NAN":
        num_vuelo_clean = ""

    mat_str = str(matricula or "N/D").strip()
    if mat_str == "nan" or not mat_str:
        mat_str = "N/D"

    vuelo = num_vuelo_clean or callsign or (mat_str if mat_str != "N/D" else "") or str(hex_id).upper()
    if not callsign:
        callsign = vuelo

    aerolinea, es_comercial = decodificar_aerolinea(callsign, num_vuelo_clean, oaci_aerolinea)
    en_tierra = str(alt_raw).strip().lower() == "ground"
    alt_f = a_float_seguro(alt_raw)
    alt_ft = 0 if (en_tierra or alt_f is None) else max(0, int(round(alt_f)))

    vel_f = a_float_seguro(vel_kt_raw)
    vel_kt = int(round(vel_f)) if vel_f is not None else 0

    rumbo_f = a_float_seguro(rumbo_raw)
    rumbo = round(rumbo_f % 360, 1) if rumbo_f is not None else 0.0

    tv_f = a_float_seguro(tasa_vert_raw)
    tasa_vert = int(round(tv_f)) if tv_f is not None else 0

    dist_f = a_float_seguro(dist_raw)
    dist_nm = round(dist_f, 1) if dist_f is not None else haversine_nm(TAM_LAT, TAM_LON, lat, lon)

    if en_tierra or (alt_ft < 300 and vel_kt < 45):
        estado = "En tierra"
    elif tasa_vert >= 250:
        estado = "Ascenso"
    elif tasa_vert <= -250:
        estado = "Descenso"
    else:
        estado = "Crucero"

    cerca_tam = bool(dist_nm <= 60 or alt_ft < 15000)
    squawk_str = str(squawk_raw).strip() if squawk_raw not in (None, "", "nan") else "N/D"
    if squawk_str.endswith(".0"):
        squawk_str = squawk_str[:-2]

    modelo_str = str(modelo or "Aeronave").strip()
    if modelo_str == "nan" or not modelo_str:
        modelo_str = "Aeronave"

    orig = describir_aeropuerto(origen_iata)
    dest = describir_aeropuerto(destino_iata)

    if orig["iata"] == "TAM" and dest["iata"] == "TAM":
        rol_tam = "local"
        sentido_tam = "Vuelo local (TAM)"
    elif dest["iata"] == "TAM":
        rol_tam = "llegada"
        sentido_tam = "Llegando a Tampico (Hacia TAM)"
    elif orig["iata"] == "TAM":
        rol_tam = "salida"
        sentido_tam = "Saliendo de Tampico (Desde TAM)"
    else:
        rol_tam = "regional"
        sentido_tam = "Tránsito regional"

    if orig["iata"] and dest["iata"]:
        ruta_corta = f"{orig['iata']} -> {dest['iata']}"
    elif orig["iata"]:
        ruta_corta = f"{orig['iata']} -> ?"
    elif dest["iata"]:
        ruta_corta = f"? -> {dest['iata']}"
    else:
        ruta_corta = "Sin ruta"

    return {
        "hex": str(hex_id).strip().lower(),
        "vuelo": vuelo,
        "callsign": callsign,
        "aerolinea": aerolinea,
        "es_comercial": es_comercial,
        "matricula": mat_str,
        "modelo": modelo_str,
        "lat": round(float(lat), 5),
        "lon": round(float(lon), 5),
        "alt_ft": alt_ft,
        "vel_kt": vel_kt,
        "rumbo": rumbo,
        "tasa_vert": tasa_vert,
        "squawk": squawk_str,
        "dist_nm": dist_nm,
        "estado": estado,
        "cerca_tam": cerca_tam,
        "origen_iata": orig["iata"],
        "origen_texto": orig["etiqueta"],
        "origen_lat": orig["lat"],
        "origen_lon": orig["lon"],
        "destino_iata": dest["iata"],
        "destino_texto": dest["etiqueta"],
        "destino_lat": dest["lat"],
        "destino_lon": dest["lon"],
        "ruta_corta": ruta_corta,
        "rol_tam": rol_tam,
        "sentido_tam": sentido_tam,
    }


def _consultar_fr24_feed(url: str) -> list:
    req = urllib.request.Request(url, headers=HTTP_HEADERS_WEB)
    with urllib.request.urlopen(req, timeout=9) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    vuelos = []
    for key, v in data.items():
        if not isinstance(v, list) or len(v) < 17:
            continue
        lat = a_float_seguro(v[1])
        lon = a_float_seguro(v[2])
        if lat is None or lon is None:
            continue
        en_tierra = bool(v[14])
        item = _normalizar_aeronave(
            hex_id=v[0] or key,
            vuelo_raw=v[16],
            matricula=v[9],
            modelo=v[8],
            lat=lat,
            lon=lon,
            alt_raw="ground" if en_tierra else v[4],
            vel_kt_raw=v[5],
            rumbo_raw=v[3],
            tasa_vert_raw=v[15],
            squawk_raw=v[6],
            num_vuelo=v[13],
            origen_iata=v[11],
            destino_iata=v[12],
            oaci_aerolinea=v[18] if len(v) > 18 else "",
        )
        vuelos.append(item)
    return vuelos


def obtener_vuelos_adsb_tampico(modo: str = "TAM_TODOS", radio_nm: int = 150) -> dict:
    """
    Consulta vuelos reales en tiempo real con Origen y Destino:
      - Modos TAM_* (llegadas/salidas de Tampico): FlightRadar24 feed (?airport=TAM)
      - Modo REGIONAL_RADIO: FlightRadar24 feed (?bounds=...) dentro del radio
      - Respaldos automáticos: adsb.fi v3 -> OpenSky Network -> caché local CSV
    """
    radio_nm = max(50, min(250, int(radio_nm)))
    t0 = time.perf_counter()
    vuelos = []
    fuente = None
    tiene_rutas = False

    # 1. Fuente primaria: FlightRadar24 con origen y destino
    try:
        if modo in ("TAM_TODOS", "TAM_LLEGADAS", "TAM_SALIDAS"):
            url_fr24 = (
                "https://data-cloud.flightradar24.com/zones/fcgi/feed.js?"
                "airport=TAM&faa=1&satellite=1&mlat=1&flarm=1&adsb=1&gnd=1&air=1"
                "&vehicles=0&estimated=1&maxage=14400&gliders=0&stats=0"
            )
            brutos = _consultar_fr24_feed(url_fr24)
            if modo == "TAM_LLEGADAS":
                vuelos = [v for v in brutos if v["rol_tam"] in ("llegada", "local")]
            elif modo == "TAM_SALIDAS":
                vuelos = [v for v in brutos if v["rol_tam"] in ("salida", "local")]
            else:
                vuelos = [v for v in brutos if v["rol_tam"] in ("llegada", "salida", "local")]
            fuente = "En vivo (FlightRadar24 · TAM)"
            tiene_rutas = True
        else:
            dlat = radio_nm / 60.0
            dlon = radio_nm / (60.0 * max(math.cos(math.radians(TAM_LAT)), 0.2))
            url_fr24 = (
                "https://data-cloud.flightradar24.com/zones/fcgi/feed.js?"
                f"bounds={TAM_LAT + dlat:.3f},{TAM_LAT - dlat:.3f},{TAM_LON - dlon:.3f},{TAM_LON + dlon:.3f}"
                "&faa=1&satellite=1&mlat=1&flarm=1&adsb=1&gnd=1&air=1"
                "&vehicles=0&estimated=1&maxage=14400&gliders=0&stats=0"
            )
            brutos = _consultar_fr24_feed(url_fr24)
            vuelos = [v for v in brutos if v["dist_nm"] <= radio_nm + 2]
            fuente = "En vivo (FlightRadar24 · Regional)"
            tiene_rutas = True
    except Exception:
        fuente = None
        vuelos = []

    # 2. Respaldo ADS-B sin ruta: adsb.fi v3
    if fuente is None:
        url_adsbfi = f"https://opendata.adsb.fi/api/v3/lat/{TAM_LAT:.4f}/lon/{TAM_LON:.4f}/dist/{radio_nm}"
        try:
            req = urllib.request.Request(url_adsbfi, headers={"User-Agent": "TampicoRadar/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            lista_ac = data.get("ac") or data.get("aircraft") or []
            for ac in lista_ac:
                lat = a_float_seguro(ac.get("lat"))
                lon = a_float_seguro(ac.get("lon"))
                if lat is None or lon is None:
                    continue
                item = _normalizar_aeronave(
                    hex_id=ac.get("hex", "000000"),
                    vuelo_raw=ac.get("flight"),
                    matricula=ac.get("r"),
                    modelo=ac.get("desc") or ac.get("t"),
                    lat=lat,
                    lon=lon,
                    alt_raw=ac.get("alt_baro", ac.get("alt_geom")),
                    vel_kt_raw=ac.get("gs"),
                    rumbo_raw=ac.get("track", ac.get("true_heading")),
                    tasa_vert_raw=ac.get("baro_rate", ac.get("geom_rate")),
                    squawk_raw=ac.get("squawk"),
                    dist_raw=ac.get("dst"),
                )
                if item["dist_nm"] <= radio_nm + 2:
                    vuelos.append(item)
            fuente = "Respaldo en vivo (adsb.fi v3, sin ruta)"
        except Exception:
            fuente = None

    # 3. Respaldo secundario: OpenSky Network
    if fuente is None:
        dlat = radio_nm / 60.0
        dlon = radio_nm / (60.0 * max(math.cos(math.radians(TAM_LAT)), 0.2))
        url_osky = (
            "https://opensky-network.org/api/states/all?"
            f"lamin={TAM_LAT - dlat:.4f}&lomin={TAM_LON - dlon:.4f}"
            f"&lamax={TAM_LAT + dlat:.4f}&lomax={TAM_LON + dlon:.4f}"
        )
        try:
            req = urllib.request.Request(url_osky, headers={"User-Agent": "TampicoRadar/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for st in data.get("states") or []:
                lon = a_float_seguro(st[5]) if len(st) > 5 else None
                lat = a_float_seguro(st[6]) if len(st) > 6 else None
                if lat is None or lon is None:
                    continue
                dist_calc = haversine_nm(TAM_LAT, TAM_LON, lat, lon)
                if dist_calc > radio_nm:
                    continue
                on_ground = bool(st[8]) if len(st) > 8 else False
                alt_m = a_float_seguro(st[7]) if len(st) > 7 else None
                vel_ms = a_float_seguro(st[9]) if len(st) > 9 else None
                vr_ms = a_float_seguro(st[11]) if len(st) > 11 else None
                item = _normalizar_aeronave(
                    hex_id=st[0],
                    vuelo_raw=st[1],
                    matricula="",
                    modelo=st[2] if len(st) > 2 else "Aeronave",
                    lat=lat,
                    lon=lon,
                    alt_raw="ground" if on_ground else (alt_m * 3.28084 if alt_m is not None else 0),
                    vel_kt_raw=(vel_ms * 1.94384 if vel_ms is not None else 0),
                    rumbo_raw=st[10] if len(st) > 10 else 0,
                    tasa_vert_raw=(vr_ms * 196.85 if vr_ms is not None else 0),
                    squawk_raw=st[14] if len(st) > 14 else "N/D",
                    dist_raw=dist_calc,
                )
                vuelos.append(item)
            fuente = "Respaldo en vivo (OpenSky, sin ruta)"
        except Exception:
            fuente = None

    # 4. Respaldo local sin conexión
    if fuente is None and ADSB_CACHE_CSV.exists():
        try:
            df_c = pd.read_csv(ADSB_CACHE_CSV)
            for _, row in df_c.iterrows():
                lat = a_float_seguro(row.get("lat"))
                lon = a_float_seguro(row.get("lon"))
                if lat is None or lon is None:
                    continue
                item = _normalizar_aeronave(
                    hex_id=row.get("hex", "000000"),
                    vuelo_raw=row.get("flight"),
                    matricula=row.get("r"),
                    modelo=row.get("desc") or row.get("t"),
                    lat=lat,
                    lon=lon,
                    alt_raw=row.get("alt_baro", row.get("alt_geom")),
                    vel_kt_raw=row.get("gs"),
                    rumbo_raw=row.get("track"),
                    tasa_vert_raw=row.get("baro_rate"),
                    squawk_raw=row.get("squawk"),
                    dist_raw=row.get("dst"),
                )
                if item["dist_nm"] <= radio_nm:
                    vuelos.append(item)
            fuente = "Caché local ADS-B (sin conexión)"
        except Exception:
            fuente = None

    prioridad_rol = {"llegada": 0, "salida": 1, "local": 2, "regional": 3}
    vuelos.sort(key=lambda x: (prioridad_rol.get(x["rol_tam"], 9), x["dist_nm"]))
    latencia = round(time.perf_counter() - t0, 3)

    return {
        "ok": fuente is not None,
        "fuente": fuente or "Sin conexión",
        "tiene_rutas": tiene_rutas,
        "modo": modo,
        "hora": datetime.now().strftime("%H:%M:%S"),
        "latencia": latencia,
        "radio_nm": radio_nm,
        "vuelos": vuelos,
    }


def traducir_estado_fr24(texto: str) -> str:
    s = str(texto or "").strip()
    reemplazos = [
        ("Scheduled", "Programado"),
        ("Estimated dep ", "Sal. estimada "),
        ("Estimated arr ", "Lleg. estimada "),
        ("Estimated ", "Estimado "),
        ("Landed ", "Aterrizó "),
        ("Departed ", "Despegó "),
        ("Delayed", "Demorado"),
        ("Cancelled", "Cancelado"),
        ("Canceled", "Cancelado"),
        ("Diverted", "Desviado"),
        ("Unknown", "Sin confirmar"),
    ]
    for src, dst in reemplazos:
        if s.startswith(src):
            return dst + s[len(src):]
    return s or "Programado"


def obtener_itinerario_tam(limite: int = 15) -> dict:
    """Consulta el tablero en vivo de llegadas y salidas programadas en Tampico (TAM)."""
    t0 = time.perf_counter()
    res = {"ok": False, "llegadas": [], "salidas": [], "hora": datetime.now().strftime("%H:%M:%S"), "latencia": 0.0}
    try:
        for mode_api, clave, campo_ts, campo_ap in [
            ("arrivals", "llegadas", "arrival", "origin"),
            ("departures", "salidas", "departure", "destination"),
        ]:
            url = (
                f"https://api.flightradar24.com/common/v1/airport.json?"
                f"code=tam&plugin[]=schedule&plugin-setting[schedule][mode]={mode_api}&limit={int(limite)}"
            )
            req = urllib.request.Request(url, headers=HTTP_HEADERS_WEB)
            with urllib.request.urlopen(req, timeout=9) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            sched = (
                data.get("result", {})
                .get("response", {})
                .get("airport", {})
                .get("pluginData", {})
                .get("schedule", {})
            )
            items = (sched.get(mode_api) or {}).get("data") or []
            filas = []
            for it in items:
                fl = it.get("flight") or {}
                ident = fl.get("identification") or {}
                num_vuelo = ((ident.get("number") or {}).get("default") or ident.get("callsign") or "N/D")
                al_nom = ((fl.get("airline") or {}).get("name") or "Aviación general")
                ap_info = (fl.get("airport") or {}).get(campo_ap) or {}
                ap_iata = ((ap_info.get("code") or {}).get("iata") or "") if isinstance(ap_info, dict) else ""
                ap_desc = describir_aeropuerto(ap_iata)
                if not ap_iata and isinstance(ap_info, dict):
                    ap_desc_txt = ap_info.get("name") or "No reportado"
                else:
                    ap_desc_txt = ap_desc["etiqueta"]
                ac = fl.get("aircraft") or {}
                modelo = ((ac.get("model") or {}).get("code") or (ac.get("model") or {}).get("text") or "N/D")
                matricula = ac.get("registration") or "N/D"
                st = fl.get("status") or {}
                estado = traducir_estado_fr24(st.get("text") or "")
                if st.get("live"):
                    estado = f"En vuelo - {estado}"
                ts_sched = ((fl.get("time") or {}).get("scheduled") or {}).get(campo_ts)
                if ts_sched:
                    hora_txt = datetime.fromtimestamp(int(ts_sched), tz=TZ_TAMPICO).strftime("%d/%m %H:%M")
                else:
                    hora_txt = "N/D"
                filas.append({
                    "hora": hora_txt,
                    "vuelo": str(num_vuelo),
                    "aerolinea": str(al_nom),
                    "aeropuerto": str(ap_desc_txt),
                    "modelo": str(modelo),
                    "matricula": str(matricula),
                    "estado": estado,
                })
            res[clave] = filas
        res["ok"] = True
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"
    res["latencia"] = round(time.perf_counter() - t0, 3)
    return res


def traducir_metar_espanol(m: dict) -> str:
    """Convierte los datos técnicos del METAR en una lectura clara en español."""
    temp = m.get("temp", "N/D")
    dewp = m.get("dewp", "N/D")
    wdir = m.get("wdir", "N/D")
    wspd = m.get("wspd", "N/D")
    visib = m.get("visib", "N/D")
    altim = m.get("altim", "N/D")
    raw = str(m.get("rawOb", ""))

    fenomenos = []
    if "BR" in raw:
        fenomenos.append("neblina ligera (BR)")
    if "FG" in raw:
        fenomenos.append("niebla densa (FG)")
    if "HZ" in raw or "HZY" in raw:
        fenomenos.append("bruma ambiental (HZ)")
    if "RA" in raw:
        fenomenos.append("lluvia (RA)")
    if "TS" in raw:
        fenomenos.append("tormenta eléctrica (TS)")
    texto_fenomeno = ", ".join(fenomenos) if fenomenos else "cielo despejado sin fenómenos adversos"

    return (
        f"Estación Tampico (MMTM): Temperatura de {temp}°C con punto de rocío de {dewp}°C; "
        f"viento proveniente de {wdir}° a una velocidad de {wspd} nudos; "
        f"visibilidad horizontal de {visib} millas terrestres con presencia de {texto_fenomeno}; "
        f"presión barométrica ajustada a {altim} hPa."
    )


def obtener_metar_24h_mmtm() -> dict:
    """Consulta el reporte METAR actual y el historial de 24 h de Tampico (MMTM) con respaldo local."""
    t0 = time.perf_counter()
    url = "https://aviationweather.gov/api/data/metar?ids=MMTM&format=json&hours=24"
    datos = None
    modo = "En vivo (NOAA)"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "TampicoAirportShiny/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
    except Exception:
        datos = None

    if not datos and METAR_CACHE_JSON.exists():
        try:
            datos = json.loads(METAR_CACHE_JSON.read_text(encoding="utf-8"))
            modo = "Caché local (sin conexión)"
        except Exception:
            datos = None

    latencia = round(time.perf_counter() - t0, 3)
    if not datos:
        return {
            "ok": False,
            "modo": "Sin datos",
            "error": "No fue posible consultar NOAA ni leer el respaldo local.",
            "hora": datetime.now().strftime("%H:%M:%S"),
            "latencia": latencia,
            "historial": [],
        }

    ordenados = sorted(datos, key=lambda x: x.get("obsTime") or 0)
    m = ordenados[-1]
    historial = []
    for obs in ordenados:
        ts = obs.get("obsTime")
        if not ts:
            continue
        dt_loc = datetime.fromtimestamp(int(ts), tz=TZ_TAMPICO)
        vis_raw = str(obs.get("visib", "")).replace("+", "")
        vis_val = a_float_seguro(vis_raw)
        historial.append({
            "hora_dt": dt_loc,
            "hora_str": dt_loc.strftime("%d/%m %H:%M"),
            "temp": a_float_seguro(obs.get("temp")),
            "dewp": a_float_seguro(obs.get("dewp")),
            "wspd": a_float_seguro(obs.get("wspd")) or 0.0,
            "visib": vis_val,
            "fltCat": str(obs.get("fltCat") or "VFR"),
        })

    return {
        "ok": True,
        "modo": modo,
        "raw": m.get("rawOb", "Sin reporte crudo"),
        "traduccion": traducir_metar_espanol(m),
        "temp": m.get("temp", "N/D"),
        "dewp": m.get("dewp", "N/D"),
        "wdir": m.get("wdir", "N/D"),
        "wspd": m.get("wspd", "N/D"),
        "visib": m.get("visib", "N/D"),
        "altim": m.get("altim", "N/D"),
        "hora": datetime.now().strftime("%H:%M:%S"),
        "latencia": latencia,
        "historial": historial,
    }


def traducir_fenomenos_clima(wx: str, clouds: list) -> str:
    """Traduce códigos meteorológicos y capas de nubes de un bloque TAF al español."""
    dic_wx = [
        ("VCTS", "tormenta en cercanías"),
        ("VCSH", "chubascos en cercanías"),
        ("TS", "tormenta eléctrica"),
        ("SH", "chubascos"),
        ("RA", "lluvia"),
        ("DZ", "llovizna"),
        ("FG", "niebla densa"),
        ("BR", "neblina"),
        ("HZ", "bruma"),
    ]
    dic_nubes = {
        "SKC": "Cielo despejado",
        "CLR": "Cielo despejado",
        "CAVOK": "Despejado y buena visibilidad",
        "FEW": "Pocas nubes",
        "SCT": "Nubes dispersas",
        "BKN": "Nublado",
        "OVC": "Cielo cubierto",
        "VV": "Visibilidad vertical",
    }
    partes = []
    wx_up = str(wx or "").upper()
    for code, desc in dic_wx:
        if code in wx_up:
            partes.append(desc.capitalize())
            wx_up = wx_up.replace(code, "")
    nubes_txt = []
    for cl in clouds or []:
        cov = str((cl or {}).get("cover") or "").upper()
        base = (cl or {}).get("base")
        etq = dic_nubes.get(cov, cov)
        if base is not None and cov not in ("SKC", "CLR", "CAVOK"):
            nubes_txt.append(f"{etq} a {int(base):,} ft")
        elif etq:
            nubes_txt.append(etq)
    if nubes_txt:
        partes.append(", ".join(nubes_txt))
    return " | ".join(partes) if partes else "Sin fenómenos significativos"


def obtener_taf_mmtm() -> dict:
    """Consulta el pronóstico terminal oficial TAF de Tampico (MMTM) con respaldo local."""
    t0 = time.perf_counter()
    url = "https://aviationweather.gov/api/data/taf?ids=MMTM&format=json"
    datos = None
    modo = "En vivo (NOAA)"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "TampicoAirportShiny/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
    except Exception:
        datos = None

    if not datos and TAF_CACHE_JSON.exists():
        try:
            datos = json.loads(TAF_CACHE_JSON.read_text(encoding="utf-8"))
            modo = "Caché local (sin conexión)"
        except Exception:
            datos = None

    latencia = round(time.perf_counter() - t0, 3)
    if not datos:
        return {
            "ok": False,
            "modo": "Sin datos",
            "raw": "Sin pronóstico TAF disponible.",
            "bloques": [],
            "hora": datetime.now().strftime("%H:%M:%S"),
            "latencia": latencia,
        }

    t = datos[0]
    dic_tipo = {
        "": "Base",
        "NONE": "Base",
        "FM": "Cambio desde",
        "TEMPO": "Temporal",
        "BECMG": "Cambio gradual",
        "PROB30": "Probabilidad 30%",
        "PROB40": "Probabilidad 40%",
    }
    bloques = []
    for fc in t.get("fcsts") or []:
        tf = fc.get("timeFrom")
        tt = fc.get("timeTo")
        if tf and tt:
            p_ini = datetime.fromtimestamp(int(tf), tz=TZ_TAMPICO).strftime("%d/%m %H:%M")
            p_fin = datetime.fromtimestamp(int(tt), tz=TZ_TAMPICO).strftime("%d/%m %H:%M")
            periodo = f"{p_ini} - {p_fin}"
        elif tf:
            periodo = datetime.fromtimestamp(int(tf), tz=TZ_TAMPICO).strftime("%d/%m %H:%M")
        else:
            periodo = "N/D"

        tipo_raw = str(fc.get("fcstChange") or "").strip().upper()
        tipo = dic_tipo.get(tipo_raw, tipo_raw or "Base")
        wdir = fc.get("wdir")
        wspd = fc.get("wspd")
        wgst = fc.get("wgst")
        if wspd is not None:
            viento = f"{wdir if wdir is not None else 'VRB'}° a {wspd} kt" + (f" (rachas {wgst})" if wgst else "")
        else:
            viento = "N/D"

        vis_raw = fc.get("visib")
        vis_val = a_float_seguro(str(vis_raw).replace("+", "")) if vis_raw is not None else None
        vis_txt = "> 6 mi" if str(vis_raw).strip() in ("6+", "P6SM", "10+") else (f"{vis_raw} mi" if vis_raw is not None else "N/D")

        wx_str = str(fc.get("wxString") or "")
        fenomenos = traducir_fenomenos_clima(wx_str, fc.get("clouds") or [])
        es_ifr = (vis_val is not None and vis_val < 3) or (wspd is not None and float(wspd) >= 20) or any(c in wx_str.upper() for c in ("TS", "FG"))
        condicion = "IFR / Precaución" if es_ifr else "VFR (Visual)"

        bloques.append({
            "Periodo (TAM)": periodo,
            "Tipo": tipo,
            "Viento": viento,
            "Visibilidad": vis_txt,
            "Fenómenos y nubes": fenomenos,
            "Condición": condicion,
        })

    return {
        "ok": True,
        "modo": modo,
        "raw": t.get("rawTAF", "Sin trama TAF"),
        "bloques": bloques,
        "hora": datetime.now().strftime("%H:%M:%S"),
        "latencia": latencia,
    }


def tooltip_ayuda(titulo: str, cuerpo_html: str, alineado_izq: bool = False):
    clase_extra = " align-left" if alineado_izq else ""
    return ui.HTML(
        f'<span class="help-tip{clase_extra}">?'
        f'<span class="help-box"><b>{titulo}</b><br>{cuerpo_html}</span></span>'
    )


# Estilos, mapa en vivo e interfaz

ESTILOS_CSS = """
html, body {
    overflow-x: hidden !important;
    background-color: #f4f7fb !important;
    color: #1e293b;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
}
.navbar { background-color: #0f223d !important; box-shadow: 0 2px 8px rgba(15,34,61,0.18); }
.navbar .navbar-brand { color: #ffffff !important; font-weight: 700; letter-spacing: 0.2px; }
.navbar .nav-link { color: #cbd5e1 !important; font-weight: 500; }
.navbar .nav-link:hover { color: #ffffff !important; }
.navbar .nav-link.active { color: #ffffff !important; font-weight: 700; border-bottom: 3px solid #38bdf8; }

.exec-banner {
    background: linear-gradient(90deg, #0f223d 0%, #1a365d 65%, #1e4273 100%);
    color: #f8fafc; border-radius: 10px; padding: 12px 18px; margin-bottom: 14px;
    display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
    box-shadow: 0 3px 10px rgba(15, 34, 61, 0.14);
}
.exec-title { font-size: 1.05rem; font-weight: 700; margin: 0; color: #ffffff; }
.exec-sub { font-size: 0.82rem; color: #bae6fd; margin-top: 2px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.header-tag {
    background: rgba(255, 255, 255, 0.12); border: 1px solid rgba(186, 230, 253, 0.35);
    color: #e2e8f0; font-size: 0.78rem; font-weight: 600; padding: 5px 12px;
    border-radius: 6px; white-space: nowrap;
}

.card { background: #ffffff; border-radius: 10px; box-shadow: 0 2px 8px rgba(15,23,42,0.05); border: 1px solid #e2e8f0; margin-bottom: 12px; }
.card-header { background-color: #eef2f7; font-weight: 600; color: #0f223d; display: flex; align-items: center; justify-content: space-between; }

.kpi-box {
    background: #ffffff; border: 1px solid #e2e8f0; border-left: 4px solid #2b6cb0;
    border-radius: 8px; padding: 12px 15px; box-shadow: 0 1px 4px rgba(15,23,42,0.04); margin-bottom: 10px;
    transition: box-shadow 0.18s ease, transform 0.18s ease;
}
.kpi-box:hover { box-shadow: 0 4px 12px rgba(15,23,42,0.07); }
.bslib-sidebar-layout > .sidebar {
    background: #ffffff; border-right: 1px solid #e2e8f0; padding: 14px 16px;
}
.kpi-title { font-size: 0.78rem; color: #475569; text-transform: uppercase; letter-spacing: 0.4px; font-weight: 600; }
.kpi-val { font-size: 1.42rem; font-weight: 700; color: #0f223d; margin-top: 2px; }
.kpi-sub { font-size: 0.78rem; color: #64748b; }

.alert-vfr {
    background: #ecfdf5; border: 1px solid #6ee7b7; border-left: 4px solid #10b981;
    color: #065f46; padding: 11px 15px; border-radius: 8px; font-weight: 600; font-size: 0.9rem;
}
.alert-ifr {
    background: #fffbeb; border: 1px solid #fcd34d; border-left: 4px solid #f59e0b;
    color: #92400e; padding: 11px 15px; border-radius: 8px; font-weight: 600; font-size: 0.9rem;
}
.alert-info-tam {
    background: #eff6ff; border: 1px solid #93c5fd; border-left: 4px solid #0284c7;
    color: #1e3a8a; padding: 10px 14px; border-radius: 8px; font-size: 0.88rem; margin-bottom: 10px;
}
.metar-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 12px 0; }
@media (max-width: 900px) { .metar-grid { grid-template-columns: repeat(2, 1fr); } }
.metar-cell { background: #f8fafc; border: 1px solid #cbd5e0; border-radius: 8px; padding: 10px 13px; }
.metar-cell span { display: block; font-size: 0.74rem; color: #64748b; text-transform: uppercase; font-weight: 600; }
.metar-cell strong { font-size: 1.15rem; color: #0f223d; }
.metar-decoded {
    background: #eff6ff; border-left: 4px solid #2563eb; color: #1e293b;
    font-size: 0.88rem; line-height: 1.5; padding: 10px 14px; border-radius: 6px; margin-top: 8px;
}
.metar-raw {
    background: #0f172a; color: #e2e8f0; font-family: monospace; font-size: 0.8rem;
    padding: 9px 13px; border-radius: 6px; margin-top: 8px;
}

.radar-map-box {
    width: 100%; height: 540px; border-radius: 8px; border: 1px solid #cbd5e0; background: #e2e8f0;
}
.radar-legend {
    display: flex; gap: 16px; flex-wrap: wrap; align-items: center; font-size: 0.82rem; color: #334155;
    margin-top: 8px; padding: 8px 12px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;
}
.dot-leg { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 5px; vertical-align: middle; }
.line-leg-solid { display: inline-block; width: 18px; border-top: 2.5px solid #334155; margin-right: 5px; vertical-align: middle; }
.line-leg-dashed { display: inline-block; width: 18px; border-top: 2.5px dashed #334155; margin-right: 5px; vertical-align: middle; }
.plane-icon-wrap { background: transparent !important; border: none !important; }

.help-tip {
    position: relative; display: inline-flex; align-items: center; justify-content: center;
    width: 18px; height: 18px; border-radius: 50%; background: rgba(56,189,248,0.2);
    border: 1px solid rgba(56,189,248,0.65); color: #0284c7; font-size: 0.72rem; font-weight: 700; cursor: help;
}
.exec-banner .help-tip { color: #7dd3fc; }
.help-tip .help-box {
    display: none; width: min(290px, 75vw); background: #0f172a; color: #f1f5f9;
    text-align: left; font-weight: 400; font-size: 0.76rem; line-height: 1.45;
    border: 1px solid #38bdf8; border-radius: 8px; padding: 9px 11px;
    position: absolute; z-index: 9999; top: calc(100% + 6px); right: 0; left: auto;
    box-shadow: 0 10px 24px rgba(0,0,0,0.28); pointer-events: none;
}
.help-tip.align-left .help-box { left: 0; right: auto; }
.help-tip:hover .help-box { display: block; }

.chat-badge-gemini {
    display: flex; align-items: center; gap: 8px;
    background: #ecfdf5; border: 1px solid #a7f3d0; border-left: 4px solid #10b981;
    color: #065f46; padding: 8px 10px; border-radius: 8px; font-size: 0.79rem;
    line-height: 1.35; margin-bottom: 12px;
}
.chat-badge-local {
    display: flex; align-items: center; gap: 8px;
    background: #eff6ff; border: 1px solid #bfdbfe; border-left: 4px solid #2563eb;
    color: #1e3a8a; padding: 8px 10px; border-radius: 8px; font-size: 0.79rem;
    line-height: 1.35; margin-bottom: 12px;
}
.status-dot-green {
    flex-shrink: 0; width: 8px; height: 8px; border-radius: 50%; background: #10b981;
    box-shadow: 0 0 0 3px rgba(16,185,129,0.2);
}
.status-dot-blue {
    flex-shrink: 0; width: 8px; height: 8px; border-radius: 50%; background: #2563eb;
    box-shadow: 0 0 0 3px rgba(37,99,235,0.2);
}
.chat-main-card { overflow: hidden; display: flex; flex-direction: column; }
.chat-main-card > .card-body { padding: 0 !important; display: flex; flex-direction: column; }
.chat-header-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.chat-meta-pill {
    background: #ffffff; border: 1px solid #cbd5e1; color: #334155;
    border-radius: 999px; font-size: 0.74rem; font-weight: 600;
    padding: 3px 10px; white-space: nowrap;
}
.chat-chips-bar {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px;
    padding: 10px 14px; background: #f8fafc; border-bottom: 1px solid #e2e8f0;
}
@media (max-width: 992px) {
    .chat-chips-bar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.chat-chip-btn {
    background: #ffffff !important; border: 1px solid #cbd5e1 !important; color: #1e293b !important;
    border-radius: 999px !important; font-size: 0.77rem !important; font-weight: 600 !important;
    padding: 5px 10px !important; text-align: center; white-space: nowrap;
    overflow: hidden; text-overflow: ellipsis; transition: all 0.15s ease;
}
.chat-chip-btn:hover {
    background: #eff6ff !important; border-color: #2563eb !important; color: #1d4ed8 !important;
}
.chat-stage {
    padding: 12px 16px 14px 16px; background: #ffffff; flex: 1;
}
#chat_asistente {
    --_chat-width: 100% !important;
    max-width: 100% !important;
    height: 520px;
}
#chat_asistente shiny-chat-messages {
    padding-right: 6px;
    font-size: 0.91rem;
    line-height: 1.55;
}
#chat_asistente shiny-chat-message[data-role="user"] {
    background: #0f223d;
    color: #f8fafc;
    border-radius: 14px 14px 4px 14px;
    padding: 9px 14px;
}
#chat_asistente shiny-chat-message[data-role="assistant"] {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 14px 14px 14px 4px;
    padding: 12px 16px;
}
#chat_asistente shiny-chat-message table {
    width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 0.83rem;
}
#chat_asistente shiny-chat-message th,
#chat_asistente shiny-chat-message td {
    border: 1px solid #cbd5e1; padding: 5px 8px; text-align: left;
}
#chat_asistente shiny-chat-message th {
    background: #eef2f7; color: #0f223d; font-weight: 600;
}
#chat_asistente shiny-chat-input {
    border-radius: 12px; border: 1px solid #cbd5e1; background: #ffffff;
    box-shadow: 0 2px 6px rgba(15,23,42,0.04);
}
#chat_asistente shiny-chat-input:focus-within {
    border-color: #2563eb; box-shadow: 0 0 0 3px rgba(37,99,235,0.12);
}
.chat-key-details {
    border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px;
    background: #f8fafc; margin-bottom: 10px; font-size: 0.80rem;
}
.chat-key-details summary {
    cursor: pointer; font-weight: 600; color: #0f223d; list-style: none;
    display: flex; justify-content: space-between; align-items: center;
}
.chat-key-details summary::after { content: "+"; color: #64748b; font-weight: 700; }
.chat-key-details[open] summary::after { content: "-"; }
.chat-key-details[open] summary { margin-bottom: 8px; }
.chat-sources-box {
    font-size: 0.77rem; color: #475569; line-height: 1.45;
    background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 11px;
}
.chat-sources-box b { color: #0f223d; display: block; margin-bottom: 4px; }
.chat-sources-box ul { margin: 0; padding-left: 16px; }
.chat-sources-box li { margin-bottom: 3px; }
"""

RADAR_LIVE_JS = f"""
(function() {{
    const TAM_LAT = {TAM_LAT};
    const TAM_LON = {TAM_LON};
    let map = null;
    let activeRing = null;
    let routeLayerGroup = null;
    let planeMarkers = {{}};
    let planeTrails = {{}};
    let trailCoords = {{}};
    let lastPayload = null;
    let lastMode = null;
    let ocultarTrayectorias = false;
    let toastTimer = null;
    let handlersRegistrados = false;

    function colorPorRol(v) {{
        if (v.rol_tam === "llegada") return "#10b981";
        if (v.rol_tam === "salida") return "#0284c7";
        if (v.rol_tam === "local") return "#f59e0b";
        return "#6366f1";
    }}

    function crearIconoAvion(rumbo, color) {{
        const rot = Number(rumbo) || 0;
        const svg = `
            <div style="transform: rotate(${{rot}}deg); width:26px; height:26px; display:flex; align-items:center; justify-content:center;">
                <svg viewBox="0 0 24 24" width="22" height="22" style="filter: drop-shadow(0 1px 2px rgba(0,0,0,0.55));">
                    <path fill="${{color}}" stroke="#ffffff" stroke-width="1.2"
                          d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/>
                </svg>
            </div>`;
        return L.divIcon({{
            html: svg,
            className: "plane-icon-wrap",
            iconSize: [26, 26],
            iconAnchor: [13, 13],
        }});
    }}

    function textoPopup(v) {{
        const color = colorPorRol(v);
        const callsignTxt = v.callsign && v.callsign !== v.vuelo ? ` <span style="font-size:11px;color:#64748b;">(${{v.callsign}})</span>` : "";
        return `
            <div style="font-family: sans-serif; font-size: 12.5px; line-height: 1.45; min-width: 230px;">
                <div style="font-size:14px; font-weight:700; color:#0f223d;">Vuelo ${{v.vuelo}}${{callsignTxt}}</div>
                <div style="color:#0284c7; font-weight:600; margin-bottom:6px;">${{v.aerolinea}}</div>
                <div style="background:#f8fafc; border:1px solid #cbd5e1; border-left:4px solid ${{color}}; border-radius:6px; padding:6px 8px; margin-bottom:6px;">
                    <div style="font-size:11px; font-weight:700; color:${{color}}; margin-bottom:2px;">${{v.sentido_tam}}</div>
                    <div><b>Origen:</b> ${{v.origen_texto}}</div>
                    <div><b>Destino:</b> ${{v.destino_texto}}</div>
                </div>
                <b>Modelo:</b> ${{v.modelo}} | <b>Matrícula:</b> ${{v.matricula}}<br>
                <b>Altitud:</b> ${{v.alt_ft.toLocaleString()}} ft (${{v.estado}})<br>
                <b>Velocidad:</b> ${{v.vel_kt}} kt | <b>Rumbo:</b> ${{v.rumbo}}°<br>
                <b>Distancia a TAM:</b> ${{v.dist_nm}} nm
            </div>`;
    }}

    function mostrarAvisoMapa(texto) {{
        const el = document.getElementById("radar_live_map");
        if (!el) return;
        let toast = document.getElementById("radar_map_toast");
        if (!toast) {{
            toast = document.createElement("div");
            toast.id = "radar_map_toast";
            toast.style.cssText = (
                "position:absolute;bottom:14px;left:14px;z-index:1000;" +
                "background:rgba(15,34,61,0.92);color:#ffffff;padding:6px 12px;" +
                "border-radius:8px;font-size:12px;font-weight:600;" +
                "box-shadow:0 4px 12px rgba(0,0,0,0.22);pointer-events:none;" +
                "opacity:0;transition:opacity 0.2s ease;"
            );
            el.appendChild(toast);
        }}
        toast.textContent = texto;
        toast.style.opacity = "1";
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => {{
            if (toast) toast.style.opacity = "0";
        }}, 2800);
    }}

    function encuadrarVuelos(payload, mostrarAviso = false) {{
        if (!ensureMap()) return;
        map.invalidateSize();
        const pts = [[TAM_LAT, TAM_LON]];
        (payload && payload.vuelos ? payload.vuelos : []).forEach((v) => {{
            const lat = Number(v.lat);
            const lon = Number(v.lon);
            if (Number.isFinite(lat) && Number.isFinite(lon)) {{
                pts.push([lat, lon]);
            }}
        }});
        if (pts.length === 1) {{
            Object.values(planeMarkers).forEach((mk) => {{
                const ll = mk.getLatLng();
                if (ll && Number.isFinite(ll.lat) && Number.isFinite(ll.lng)) {{
                    pts.push([ll.lat, ll.lng]);
                }}
            }});
        }}
        if (pts.length > 1) {{
            map.fitBounds(L.latLngBounds(pts), {{ padding: [50, 50], maxZoom: 9, animate: true }});
            if (mostrarAviso) {{
                mostrarAvisoMapa(`Mapa encuadrado (${{pts.length - 1}} vuelos activos)`);
            }}
        }} else if (payload && payload.modo === "REGIONAL_RADIO" && activeRing) {{
            map.fitBounds(activeRing.getBounds(), {{ padding: [25, 25], animate: true }});
            if (mostrarAviso) {{
                mostrarAvisoMapa(`Encuadrado al radio regional (${{payload.radio_nm || 150}} nm)`);
            }}
        }} else {{
            map.setView([TAM_LAT, TAM_LON], 8, {{ animate: true }});
            if (mostrarAviso) {{
                mostrarAvisoMapa("Sin vuelos activos: centrado en Tampico (TAM)");
            }}
        }}
    }}

    function limpiarEstelas(mostrarAviso = false) {{
        Object.keys(planeTrails).forEach((id) => {{
            if (map) map.removeLayer(planeTrails[id]);
        }});
        planeTrails = {{}};
        trailCoords = {{}};
        if (routeLayerGroup) {{
            routeLayerGroup.clearLayers();
        }}
        ocultarTrayectorias = true;
        if (mostrarAviso) {{
            mostrarAvisoMapa("Estelas y trayectorias limpiadas (pulsa Actualizar radar para mostrar rutas)");
        }}
    }}

    function ensureMap() {{
        const el = document.getElementById("radar_live_map");
        if (!el || typeof L === "undefined") return false;
        if (map && map.getContainer() !== el) {{
            map.remove();
            map = null;
            planeMarkers = {{}};
            planeTrails = {{}};
            activeRing = null;
            routeLayerGroup = null;
            lastMode = null;
        }}
        if (map) return true;

        const baseCalles = L.tileLayer("{TILE_STREETS}", {{ attribution: "{ATTR_ESRI}" }});
        const baseGris = L.tileLayer("{TILE_GRAY}", {{ attribution: "{ATTR_ESRI}" }});
        const baseSat = L.tileLayer("{TILE_SAT}", {{ attribution: "{ATTR_ESRI}" }});

        map = L.map(el, {{
            center: [TAM_LAT, TAM_LON],
            zoom: 6,
            layers: [baseCalles]
        }});

        L.control.layers({{
            "Mapa Calles Esri": baseCalles,
            "Gris Claro Esri": baseGris,
            "Satélite Esri": baseSat
        }}, null, {{ collapsed: true }}).addTo(map);

        routeLayerGroup = L.layerGroup().addTo(map);

        const torreIcon = L.divIcon({{
            html: '<div style="width:16px;height:16px;border-radius:50%;background:#dc2626;border:3px solid #ffffff;box-shadow:0 0 8px rgba(220,38,38,0.8);"></div>',
            className: "plane-icon-wrap",
            iconSize: [16, 16],
            iconAnchor: [8, 8]
        }});
        L.marker([TAM_LAT, TAM_LON], {{ icon: torreIcon }})
            .bindTooltip("Aeropuerto Internacional de Tampico (TAM / MMTM)", {{ direction: "top" }})
            .bindPopup("<b>Aeropuerto Internacional de Tampico (TAM / MMTM)</b><br>22.2926° N, 97.8671° W")
            .addTo(map);

        [50, 100, 150, 250].forEach((nm) => {{
            L.circle([TAM_LAT, TAM_LON], {{
                radius: nm * 1852,
                color: "#64748b",
                weight: 1,
                dashArray: "5, 6",
                fill: false,
                opacity: 0.35
            }}).addTo(map);
        }});

        activeRing = L.circle([TAM_LAT, TAM_LON], {{
            radius: 150 * 1852,
            color: "#0284c7",
            weight: 2,
            dashArray: "7, 5",
            fillColor: "#38bdf8",
            fillOpacity: 0.04,
            opacity: 0
        }}).addTo(map);

        if (typeof ResizeObserver !== "undefined") {{
            const ro = new ResizeObserver(() => {{
                if (map) map.invalidateSize();
            }});
            ro.observe(el);
        }}
        return true;
    }}

    function aplicarUpdate(payload) {{
        lastPayload = payload;
        const cambioModo = lastMode !== payload.modo;
        if (cambioModo) {{
            ocultarTrayectorias = false;
        }}
        if (!ensureMap()) return;
        map.invalidateSize();

        const esRegional = payload.modo === "REGIONAL_RADIO";
        if (activeRing) {{
            if (esRegional && payload.radio_nm) {{
                activeRing.setRadius(Number(payload.radio_nm) * 1852);
                activeRing.setStyle({{ opacity: 0.85, fillOpacity: 0.04 }});
            }} else {{
                activeRing.setStyle({{ opacity: 0, fillOpacity: 0 }});
            }}
        }}

        if (routeLayerGroup) {{
            routeLayerGroup.clearLayers();
        }}

        const listaVuelos = payload.vuelos || [];
        const dibujarRutasRegional = listaVuelos.length <= 25;
        const aeropuertosMarcados = new Set(["TAM"]);
        const activos = new Set();

        listaVuelos.forEach((v) => {{
            const id = v.hex;
            activos.add(id);
            const pos = [v.lat, v.lon];
            const color = colorPorRol(v);

            if (routeLayerGroup && !ocultarTrayectorias && (v.rol_tam !== "regional" || dibujarRutasRegional)) {{
                if (v.origen_lat !== null && v.origen_lon !== null) {{
                    L.polyline([[v.origen_lat, v.origen_lon], pos], {{
                        color: color,
                        weight: 1.9,
                        opacity: 0.58
                    }}).addTo(routeLayerGroup);
                    if (v.origen_iata && !aeropuertosMarcados.has(v.origen_iata)) {{
                        aeropuertosMarcados.add(v.origen_iata);
                        L.circleMarker([v.origen_lat, v.origen_lon], {{
                            radius: 5,
                            color: "#0f223d",
                            weight: 1.5,
                            fillColor: "#f8fafc",
                            fillOpacity: 0.95
                        }}).bindTooltip(v.origen_texto, {{ direction: "top" }}).addTo(routeLayerGroup);
                    }}
                }}
                if (v.destino_lat !== null && v.destino_lon !== null) {{
                    L.polyline([pos, [v.destino_lat, v.destino_lon]], {{
                        color: color,
                        weight: 1.9,
                        opacity: 0.65,
                        dashArray: "6, 6"
                    }}).addTo(routeLayerGroup);
                    if (v.destino_iata && !aeropuertosMarcados.has(v.destino_iata)) {{
                        aeropuertosMarcados.add(v.destino_iata);
                        L.circleMarker([v.destino_lat, v.destino_lon], {{
                            radius: 5,
                            color: "#0f223d",
                            weight: 1.5,
                            fillColor: "#f8fafc",
                            fillOpacity: 0.95
                        }}).bindTooltip(v.destino_texto, {{ direction: "top" }}).addTo(routeLayerGroup);
                    }}
                }}
            }}

            if (!trailCoords[id]) trailCoords[id] = [];
            const arr = trailCoords[id];
            const ult = arr.length ? arr[arr.length - 1] : null;
            if (!ult || ult[0] !== pos[0] || ult[1] !== pos[1]) {{
                arr.push(pos);
                if (arr.length > 20) arr.shift();
            }}

            if (arr.length >= 2) {{
                if (planeTrails[id]) {{
                    planeTrails[id].setLatLngs(arr);
                    planeTrails[id].setStyle({{ color: color }});
                }} else {{
                    planeTrails[id] = L.polyline(arr, {{
                        color: color,
                        weight: 2.2,
                        opacity: 0.72,
                        dashArray: "4, 4"
                    }}).addTo(map);
                }}
            }}

            const icono = crearIconoAvion(v.rumbo, color);
            const tip = `${{v.vuelo}} (${{v.ruta_corta}}) | ${{v.alt_ft.toLocaleString()}} ft | ${{v.vel_kt}} kt`;
            const pop = textoPopup(v);

            if (planeMarkers[id]) {{
                planeMarkers[id].setLatLng(pos);
                planeMarkers[id].setIcon(icono);
                planeMarkers[id].setTooltipContent(tip);
                planeMarkers[id].setPopupContent(pop);
            }} else {{
                planeMarkers[id] = L.marker(pos, {{ icon: icono }})
                    .bindTooltip(tip, {{ direction: "top", offset: [0, -8] }})
                    .bindPopup(pop)
                    .addTo(map);
            }}
        }});

        Object.keys(planeMarkers).forEach((id) => {{
            if (!activos.has(id)) {{
                map.removeLayer(planeMarkers[id]);
                delete planeMarkers[id];
                if (planeTrails[id]) {{
                    map.removeLayer(planeTrails[id]);
                    delete planeTrails[id];
                }}
            }}
        }});

        if (cambioModo) {{
            lastMode = payload.modo;
            encuadrarVuelos(payload, false);
        }}
    }}

    function registrarHandlersShiny() {{
        if (handlersRegistrados || !window.Shiny || typeof Shiny.addCustomMessageHandler !== "function") return;
        handlersRegistrados = true;
        Shiny.addCustomMessageHandler("radar_update", function(payload) {{
            aplicarUpdate(payload);
        }});
        Shiny.addCustomMessageHandler("radar_fit_bounds", function() {{
            encuadrarVuelos(lastPayload, true);
        }});
        Shiny.addCustomMessageHandler("radar_clear_trails", function() {{
            limpiarEstelas(true);
        }});
    }}

    document.addEventListener("click", (ev) => {{
        const target = ev.target;
        if (!target || typeof target.closest !== "function") return;
        if (target.closest("#btn_encuadrar_radar")) {{
            encuadrarVuelos(lastPayload, true);
        }} else if (target.closest("#btn_limpiar_estelas")) {{
            limpiarEstelas(true);
        }} else if (target.closest("#btn_radar_ahora")) {{
            ocultarTrayectorias = false;
        }}
    }});

    document.addEventListener("shown.bs.tab", () => {{
        setTimeout(() => {{
            if (ensureMap()) {{
                map.invalidateSize();
                if (lastPayload) aplicarUpdate(lastPayload);
            }}
        }}, 120);
    }});

    document.addEventListener("DOMContentLoaded", () => {{
        registrarHandlersShiny();
        setTimeout(() => {{
            ensureMap();
            if (lastPayload) aplicarUpdate(lastPayload);
        }}, 250);
    }});

    document.addEventListener("shiny:connected", registrarHandlersShiny);
    if (window.jQuery) {{
        window.jQuery(document).on("shiny:connected", registrarHandlersShiny);
    }}
    registrarHandlersShiny();
}})();
"""


def kpi_card(titulo: str, id_valor: str, subtitulo: str, color_borde: str = "#2b6cb0"):
    return ui.div(
        ui.div(titulo, class_="kpi-title"),
        ui.div(ui.output_text(id_valor), class_="kpi-val"),
        ui.div(subtitulo, class_="kpi-sub"),
        class_="kpi-box",
        style=f"border-left-color: {color_borde};",
    )


ENCABEZADO_EJECUTIVO = ui.div(
    ui.div(
        ui.h2("Aeropuerto Internacional de Tampico (TAM)", class_="exec-title"),
        ui.div(
            ui.span("Código IATA: TAM  |  Código OACI: MMTM  |  Operado por OMA"),
            tooltip_ayuda(
                "Identificadores del aeropuerto:",
                "<b>TAM (IATA):</b> Código comercial para vuelos y boletos.<br>"
                "<b>MMTM (OACI):</b> Código aeronáutico de torre y clima.<br>"
                "<b>OMA:</b> Grupo Aeroportuario del Centro Norte.",
                alineado_izq=True,
            ),
            class_="exec-sub",
        ),
    ),
    ui.div("Tampico, Tamaulipas", class_="header-tag"),
    class_="exec-banner",
)


app_ui = ui.page_navbar(
    # Pestaña 1: Tráfico Histórico
    ui.nav_panel(
        "Tráfico Histórico",
        ui.layout_sidebar(
            ui.sidebar(
                ui.h5("Filtros de periodo"),
                ui.input_slider("rango_anios", "Años a visualizar (2018-2026):", min=2018, max=2026, value=(2018, 2026), sep=""),
                ui.input_radio_buttons(
                    "metrica_trafico",
                    "Métrica principal:",
                    {
                        "pasajeros": "Pasajeros",
                        "vuelos": "Vuelos",
                        "carga_kg": "Carga aérea (kg)",
                    },
                    selected="pasajeros",
                ),
                ui.hr(),
                ui.HTML(
                    "<div style='font-size:0.82rem;color:#475569;line-height:1.45;'>"
                    "<b>Notas:</b><br>"
                    "<b>TAM (IATA):</b> Código comercial.<br>"
                    "<b>MMTM (OACI):</b> Estación meteorológica y torre.<br>"
                    "<b>OMA:</b> Operador del aeropuerto.<br><br>"
                    "<b>Fuentes:</b> Estadísticas AFAC (2018-oct 2026) y serie de octubre 2006-2026."
                    "</div>"
                ),
                width=270,
            ),
            ui.layout_columns(
                kpi_card("Pasajeros en el periodo", "kpi_pax_total", "Salidas y llegadas (AFAC)", "#2b6cb0"),
                kpi_card("Promedio mensual", "kpi_pax_mes", "Pasajeros por mes", "#2f855a"),
                kpi_card("Carga aérea total (kg)", "kpi_carga_total", "En el periodo seleccionado", "#805ad5"),
                kpi_card("Recuperación vs. 2019", "kpi_recuperacion_2019", "Comparativa Ene-Oct 2026 vs. 2019", "#dd6b20"),
                col_widths=(3, 3, 3, 3),
            ),
            ui.layout_columns(
                ui.card(
                    ui.card_header("Promedio mensual por año (2018-2026)"),
                    ui.output_plot("plot_anual", height="310px"),
                ),
                ui.card(
                    ui.card_header("Evolución mensual y promedio móvil (6 meses)"),
                    ui.output_plot("plot_mensual", height="310px"),
                ),
                col_widths=(6, 6),
            ),
            ui.layout_columns(
                ui.card(
                    ui.card_header("Pasajeros anuales: Nacional vs. Internacional (2018-2026)"),
                    ui.output_plot("plot_nac_int", height="290px"),
                ),
                ui.card(
                    ui.card_header("Serie de 21 años: Operaciones de octubre (2006-2026)"),
                    ui.output_plot("plot_hist_21", height="290px"),
                ),
                col_widths=(6, 6),
            ),
        ),
    ),
    # Pestaña 2: Temporadas y Operación 2026
    ui.nav_panel(
        "Temporadas y Operación 2026",
        ui.navset_card_tab(
            ui.nav_panel(
                "Estacionalidad y Ranking (2018-2026)",
                ui.layout_sidebar(
                    ui.sidebar(
                        ui.h5("Ajustes de temporada"),
                        ui.input_switch("excluir_2020", "Excluir 2020 (pandemia)", value=True),
                        ui.input_slider("top_n_destinos", "Destinos en el ranking:", min=5, max=15, value=10),
                        ui.hr(),
                        ui.p(
                            "Medir pasajeros por día y excluir 2020 evita sesgos por meses de 28 vs. 31 días y por el cierre sanitario.",
                            style="font-size:0.83rem;color:#475569;",
                        ),
                        width=260,
                    ),
                    ui.layout_columns(
                        ui.card(
                            ui.card_header("Promedio diario de pasajeros por mes"),
                            ui.output_plot("plot_estacionalidad", height="300px"),
                        ),
                        ui.card(
                            ui.card_header("Mapa de calor: miles de pasajeros por año y mes"),
                            ui.output_plot("plot_heatmap", height="300px"),
                        ),
                        col_widths=(6, 6),
                    ),
                    ui.output_ui("resumen_rutas_evolucion"),
                    ui.layout_columns(
                        ui.card(
                            ui.card_header("Principales destinos acumulados (2018-2026)"),
                            ui.output_plot("plot_top_destinos", height="320px"),
                        ),
                        ui.card(
                            ui.card_header("Las 29 ciudades conectadas (Estado 2026)"),
                            ui.output_data_frame("tabla_destinos"),
                        ),
                        col_widths=(6, 6),
                    ),
                ),
            ),
            ui.nav_panel(
                "Operación Detallada 2026 (Servicio y Sentido)",
                ui.layout_sidebar(
                    ui.sidebar(
                        ui.h5("Filtros operativos 2026"),
                        ui.input_select(
                            "op_servicio_2026",
                            "Modalidad de servicio:",
                            choices={
                                "TODOS": "Todos los servicios",
                                "REG NAC": "Regulares Nacionales",
                                "REG INT": "Regulares Internacionales",
                                "FLET NAC": "Fletamento / Carga Aérea",
                            },
                            selected="TODOS",
                        ),
                        ui.input_select(
                            "op_sentido_2026",
                            "Dirección del flujo:",
                            choices={
                                "TODOS": "Bidireccional (Salidas + Llegadas)",
                                "Salida": "Salidas desde Tampico",
                                "Llegada": "Llegadas hacia Tampico",
                            },
                            selected="TODOS",
                        ),
                        ui.hr(),
                        ui.HTML(
                            "<div style='font-size:0.82rem;color:#475569;line-height:1.45;'>"
                            "<b>Regular:</b> Vuelos comerciales con itinerario fijo.<br>"
                            "<b>Fletamento:</b> Vuelos chárter o carga industrial contratada.<br>"
                            "<b>Corte:</b> Enero-octubre 2026 (AFAC)."
                            "</div>"
                        ),
                        width=260,
                    ),
                    ui.layout_columns(
                        kpi_card("Pasajeros Ene-Oct 2026", "kpi_2026_pax", "Según filtros activos", "#2b6cb0"),
                        kpi_card("Operaciones Aéreas", "kpi_2026_vuelos", "Vuelos totales", "#2f855a"),
                        kpi_card("Carga Aérea (kg)", "kpi_2026_carga", "Regular y fletamento", "#dd6b20"),
                        kpi_card("Conexión Principal", "kpi_2026_top", "Ciudad con mayor flujo", "#805ad5"),
                        col_widths=(3, 3, 3, 3),
                    ),
                    ui.layout_columns(
                        ui.card(
                            ui.card_header("Pasajeros por ciudad conectada (Ene-Oct 2026)"),
                            ui.output_plot("plot_rutas_2026", height="340px"),
                        ),
                        ui.card(
                            ui.card_header("Detalle por ruta, servicio y sentido (2026)"),
                            ui.output_data_frame("tabla_rutas_2026"),
                        ),
                        col_widths=(6, 6),
                    ),
                ),
            ),
        ),
    ),
    # Pestaña 3: Radar y Mapas en Vivo
    ui.nav_panel(
        "Radar y Mapas en Vivo",
        ui.navset_card_tab(
            ui.nav_panel(
                "Radar en Vivo (Streaming)",
                ui.layout_sidebar(
                    ui.sidebar(
                        ui.h5("Control de Radar Tampico"),
                        ui.input_select(
                            "radar_modo_tam",
                            "Mostrar vuelos:",
                            choices={
                                "TAM_TODOS": "Todos hacia / desde Tampico (TAM)",
                                "TAM_LLEGADAS": "Solo llegando a Tampico (Hacia TAM)",
                                "TAM_SALIDAS": "Solo saliendo de Tampico (Desde TAM)",
                                "REGIONAL_RADIO": "Tráfico regional con rutas (por radio)",
                            },
                            selected="TAM_TODOS",
                        ),
                        ui.input_slider(
                            "radar_radio_nm",
                            "Radio regional alrededor de TAM (nm):",
                            min=50,
                            max=250,
                            step=25,
                            value=150,
                        ),
                        ui.input_select(
                            "radar_intervalo",
                            "Frecuencia de actualización:",
                            choices={
                                "5": "Cada 5 segundos",
                                "10": "Cada 10 segundos",
                                "15": "Cada 15 segundos",
                                "30": "Cada 30 segundos",
                                "0": "Pausado (manual)",
                            },
                            selected="10",
                        ),
                        ui.input_action_button("btn_radar_ahora", "Actualizar radar ahora", class_="btn-primary w-100 mb-2"),
                        ui.input_action_button("btn_encuadrar_radar", "Encuadrar vuelos en mapa", class_="btn-outline-primary w-100 mb-2"),
                        ui.input_action_button("btn_limpiar_estelas", "Limpiar estelas", class_="btn-outline-secondary w-100"),
                        ui.hr(),
                        ui.HTML(
                            "<div style='font-size:0.81rem;color:#475569;line-height:1.45;'>"
                            "<b>Datos en tiempo real:</b> Consulta <i>FlightRadar24</i> para seguir vuelos "
                            "hacia o desde Tampico con su origen y destino.<br><br>"
                            "El radio en millas náuticas aplica al modo <i>Tráfico regional</i>. "
                            "Si no responde la fuente principal, cambia a <i>adsb.fi v3</i> u <i>OpenSky</i>."
                            "</div>"
                        ),
                        width=280,
                    ),
                    ui.layout_columns(
                        kpi_card("Vuelos en radar", "kpi_radar_n", "Activos con el filtro elegido", "#2b6cb0"),
                        kpi_card("Llegando a Tampico", "kpi_radar_llegadas", "En ruta hacia MMTM", "#10b981"),
                        kpi_card("Saliendo de Tampico", "kpi_radar_salidas", "Despegados desde MMTM", "#0284c7"),
                        kpi_card("Fuente / Última lectura", "kpi_radar_fuente", "Hora de última lectura", "#dd6b20"),
                        col_widths=(3, 3, 3, 3),
                    ),
                    ui.output_ui("aviso_radar_vivo"),
                    ui.card(
                        ui.card_header(
                            ui.span("Radar Aéreo en Tiempo Real - Tampico (TAM / MMTM)"),
                            tooltip_ayuda(
                                "Cómo leer el radar:",
                                "<b>Verde:</b> Vuelos con destino Tampico.<br>"
                                "<b>Azul:</b> Vuelos que salieron de Tampico.<br>"
                                "<b>Línea sólida:</b> Tramo recorrido desde el origen; <b>punteada:</b> trayecto al destino.<br>"
                                "Haz clic en un avión para ver su ruta, aerolínea, matrícula y altitud.",
                            ),
                        ),
                        ui.div(id="radar_live_map", class_="radar-map-box"),
                        ui.HTML("""
                        <div class="radar-legend">
                            <span><span class="dot-leg" style="background:#dc2626;"></span>Aeropuerto de Tampico (TAM)</span>
                            <span><span class="dot-leg" style="background:#10b981;"></span>Llegando a Tampico</span>
                            <span><span class="dot-leg" style="background:#0284c7;"></span>Saliendo de Tampico</span>
                            <span><span class="dot-leg" style="background:#6366f1;"></span>Tránsito regional</span>
                            <span><span class="line-leg-solid"></span>Recorrido</span>
                            <span><span class="line-leg-dashed"></span>Restante</span>
                        </div>
                        """),
                    ),
                    ui.card(
                        ui.card_header("Vuelos activos detectados en vivo"),
                        ui.output_data_frame("tabla_radar_vivo"),
                    ),
                    ui.layout_columns(
                        ui.card(
                            ui.card_header("Llegadas programadas a Tampico (TAM)"),
                            ui.output_data_frame("tabla_llegadas_tam"),
                        ),
                        ui.card(
                            ui.card_header("Salidas programadas desde Tampico (TAM)"),
                            ui.output_data_frame("tabla_salidas_tam"),
                        ),
                        col_widths=(6, 6),
                    ),
                ),
            ),
            ui.nav_panel(
                "Mapas de Rutas (2026 e Histórico)",
                ui.card(
                    ui.card_header(
                        ui.span("Mapa de rutas 2026 (Ene-Oct)"),
                        tooltip_ayuda(
                            "Lectura del mapa 2026:",
                            "<b>Líneas azules:</b> Rutas nacionales en México.<br>"
                            "<b>Líneas ámbar:</b> Rutas internacionales (Houston y Dallas).<br>"
                            "El grosor representa el volumen de pasajeros.",
                        ),
                    ),
                    ui.layout_columns(
                        ui.input_select(
                            "mapa_servicio_2026",
                            "Modalidad de servicio:",
                            choices={
                                "TODOS": "Todos los servicios",
                                "REG NAC": "Regulares Nacionales",
                                "REG INT": "Regulares Internacionales",
                                "FLET NAC": "Fletamento / Carga Aérea",
                            },
                            selected="TODOS",
                        ),
                        ui.input_select(
                            "mapa_sentido_2026",
                            "Dirección del flujo:",
                            choices={
                                "TODOS": "Bidireccional (Salidas + Llegadas)",
                                "Salida": "Salidas desde Tampico",
                                "Llegada": "Llegadas hacia Tampico",
                            },
                            selected="TODOS",
                        ),
                        col_widths=(6, 6),
                    ),
                    ui.output_ui("mapa_rutas_2026_ui"),
                ),
                ui.card(
                    ui.card_header("Rutas Históricas por Época (Acumulado 2018-2026, 2026, 2019 y 2020)"),
                    ui.tags.iframe(
                        src="mapas/mapa_rutas_tampico.html",
                        style="width: 100%; height: 540px; border: 1px solid #cbd5e0; border-radius: 8px;",
                    ),
                ),
            ),
            id="tabs_radar_sub",
        ),
    ),
    # Pestaña 4: Clima en Vivo (METAR y TAF)
    ui.nav_panel(
        "Clima en Vivo (METAR y TAF)",
        ui.card(
            ui.card_header(
                ui.div(
                    ui.span("Clima actual en Tampico (Estación MMTM)"),
                    tooltip_ayuda(
                        "Reglas operativas de pista:",
                        "<b>Condición VFR (Visual):</b> Visibilidad >= 3 millas y viento moderado (&lt; 20 kt).<br>"
                        "<b>Alerta IFR (Instrumental):</b> Visibilidad &lt; 3 millas o viento >= 20 kt.",
                    ),
                    style="display:flex;align-items:center;gap:8px;",
                ),
                ui.input_action_button("btn_refrescar_metar", "Actualizar clima", class_="btn-sm btn-primary"),
            ),
            ui.p(
                "Consulta al servicio meteorológico NOAA (con respaldo local si no hay conexión) para mostrar condiciones actuales, evolución de 24 h y pronóstico TAF.",
                style="color:#475569;font-size:0.86rem;margin-bottom:8px;",
            ),
            ui.output_ui("panel_metar"),
        ),
        ui.layout_columns(
            ui.card(
                ui.card_header("Historial de las últimas 24 horas (MMTM)"),
                ui.output_plot("plot_clima_24h", height="340px"),
            ),
            ui.card(
                ui.card_header("Pronóstico TAF para las próximas 24 horas"),
                ui.output_data_frame("tabla_taf_mmtm"),
                ui.output_ui("panel_taf_raw"),
            ),
            col_widths=(6, 6),
        ),
    ),
    # Pestaña 5: Asistente IA (Gemini + datos AFAC y APIs en vivo)
    ui.nav_panel(
        "Asistente IA",
        ui.layout_sidebar(
            ui.sidebar(
                ui.h5("Configuración del asistente"),
                ui.output_ui("estado_motor_chat"),
                ui.input_select(
                    "chat_modelo",
                    "Modelo de lenguaje:",
                    choices=MODELOS_GEMINI,
                    selected="gemini-3.5-flash-lite",
                ),
                ui.tags.details(
                    ui.tags.summary("Clave API de Gemini (desde .env)" if API_KEY_GEMINI_ENV else "Configurar clave API de Gemini"),
                    ui.input_password(
                        "chat_api_key",
                        "API Key:",
                        value=API_KEY_GEMINI_ENV,
                        placeholder="Pega tu clave de Google AI Studio...",
                    ),
                    class_="chat-key-details",
                    open=None if API_KEY_GEMINI_ENV else "",
                ),
                ui.input_action_button("btn_chat_limpiar", "Nueva conversación", class_="btn-outline-secondary btn-sm w-100 mb-3"),
                ui.HTML(
                    "<div class='chat-sources-box'>"
                    "<b>Fuentes conectadas:</b>"
                    "<ul>"
                    f"<li>Aerolíneas MX: {DATOS_ASISTENTE.periodos['aerolineas']}</li>"
                    f"<li>Tampico mensual: {DATOS_ASISTENTE.periodos['tam_mensual']}</li>"
                    f"<li>Rutas TAM 2026: {DATOS_ASISTENTE.periodos['tam_rutas']}</li>"
                    "<li>En vivo: FlightRadar24 y NOAA (MMTM)</li>"
                    "</ul>"
                    "</div>"
                ),
                width=285,
            ),
            ui.card(
                ui.card_header(
                    ui.span("Asistente de Consultas"),
                    ui.div(
                        ui.output_ui("chat_estado_ultima"),
                        tooltip_ayuda(
                            "Cómo funciona el asistente:",
                            "<b>Gemini</b> selecciona automáticamente qué función Python consultar sobre los datos oficiales de la AFAC, "
                            "el radar en vivo y el clima METAR/TAF sin inventar cifras. Sin clave o sin red usa el motor local.",
                        ),
                        class_="chat-header-right",
                    ),
                ),
                ui.div(
                    *[
                        ui.input_action_button(
                            btn_id,
                            ETIQUETAS_EJEMPLO_CHAT.get(btn_id, preg_txt),
                            class_="btn-sm chat-chip-btn",
                            title=preg_txt,
                        )
                        for btn_id, preg_txt in PREGUNTAS_EJEMPLO_CHAT
                    ],
                    class_="chat-chips-bar",
                ),
                ui.div(
                    ui.chat_ui(
                        "chat_asistente",
                        greeting=MENSAJE_BIENVENIDA_CHAT,
                        placeholder="Escribe tu consulta sobre Tampico, aerolíneas, rutas, clima o vuelos en vivo...",
                        drawer=False,
                        width="100%",
                        height="520px",
                    ),
                    class_="chat-stage",
                ),
                class_="chat-main-card",
            ),
        ),
    ),
    # Pestaña 6: Telemetría
    ui.nav_panel(
        "Telemetría",
        ui.layout_columns(
            kpi_card("Eventos acumulados", "kpi_tel_total", "Registros guardados en CSV", "#2b6cb0"),
            kpi_card("Latencia promedio (s)", "kpi_tel_lat", "Tiempo medio de respuesta", "#2f855a"),
            kpi_card("Último módulo activo", "kpi_tel_mod", "Actividad más reciente", "#805ad5"),
            col_widths=(4, 4, 4),
        ),
        ui.card(
            ui.card_header(
                ui.div(
                    ui.span("Registro de eventos (telemetria_tampico.csv)"),
                    tooltip_ayuda(
                        "Información:",
                        "Guarda consultas manuales, cambios de filtro en el radar, cargas de clima y renderizado de mapas.",
                    ),
                    style="display:flex;align-items:center;gap:8px;",
                ),
                ui.input_action_button("btn_limpiar_tel", "Limpiar bitácora", class_="btn-sm btn-outline-danger"),
            ),
            ui.output_data_frame("tabla_telemetria"),
        ),
    ),
    id="nav_principal",
    title="Aeropuerto Internacional de Tampico (TAM)",
    header=ui.TagList(
        ui.tags.link(rel="stylesheet", href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"),
        ui.tags.script(src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"),
        ui.tags.style(ESTILOS_CSS),
        ui.tags.script(RADAR_LIVE_JS),
        ENCABEZADO_EJECUTIVO,
    ),
    fillable=False,
)


# Servidor reactivo de la aplicación
def server(input, output, session):
    telemetry_tick = reactive.Value(0)
    estado_radar = reactive.Value(None)
    estado_itinerario = reactive.Value(None)
    estado_metar = reactive.Value(None)
    estado_taf = reactive.Value(None)
    ultimo_log_radar = reactive.Value(None)
    ultimo_log_clima = reactive.Value(None)
    chat_asistente = ui.Chat(id="chat_asistente")
    chat_interaction_id = reactive.Value(None)
    chat_ultima_meta = reactive.Value(None)

    def log_evento(modulo: str, detalle: str, latencia_seg: float) -> None:
        guardar_evento_csv(modulo, detalle, latencia_seg)
        with reactive.isolate():
            telemetry_tick.set(telemetry_tick.get() + 1)

    # Pestaña 1: Tráfico Histórico
    @reactive.calc
    def mensual_filtrado():
        a1, a2 = input.rango_anios()
        return df_mensual[df_mensual["anio"].between(a1, a2)].copy()

    @render.text
    def kpi_pax_total():
        return f"{int(mensual_filtrado()['pasajeros'].sum()):,}"

    @render.text
    def kpi_pax_mes():
        df = mensual_filtrado()
        return f"{df['pasajeros'].mean():,.0f}" if len(df) else "0"

    @render.text
    def kpi_carga_total():
        return f"{int(round(mensual_filtrado()['carga_kg'].sum())):,} kg"

    @render.text
    def kpi_recuperacion_2019():
        col = input.metrica_trafico()
        v_2019 = df_mensual[(df_mensual["anio"] == 2019) & (df_mensual["mes"] <= 10)][col].sum()
        v_2026 = df_mensual[(df_mensual["anio"] == 2026) & (df_mensual["mes"] <= 10)][col].sum()
        if not v_2019:
            return "N/D"
        pct = (v_2026 / v_2019) * 100.0
        return f"{pct:.1f}%"

    @render.plot
    def plot_anual():
        df = mensual_filtrado()
        col = input.metrica_trafico()
        etq_map = {
            "pasajeros": "Pasajeros / mes",
            "vuelos": "Vuelos / mes",
            "carga_kg": "Carga aérea (kg / mes)",
        }
        etq = etq_map.get(col, col)
        anual = df.groupby("anio", as_index=False)[col].mean()

        fig, ax = plt.subplots(figsize=(6.4, 3.6))
        colores = ["#e53e3e" if a == 2020 else ("#2f855a" if a in (2019, 2026) else "#2b6cb0") for a in anual["anio"]]
        ax.bar(anual["anio"].astype(str), anual[col], color=colores)
        ax.set_xlabel("Año (*2026 = Ene–Oct)")
        ax.set_ylabel(etq)
        max_v = max(anual[col].max(), 1)
        for i, v in enumerate(anual[col]):
            lbl = f"{v/1000:,.1f}t" if col == "carga_kg" else f"{v:,.0f}"
            ax.text(i, v + max_v * 0.02, lbl, ha="center", va="bottom", fontsize=8)
        ax.set_ylim(0, max_v * 1.15)
        plt.tight_layout()
        return fig

    @render.plot
    def plot_mensual():
        df = mensual_filtrado()
        col = input.metrica_trafico()
        etq_map = {"pasajeros": "Pasajeros", "vuelos": "Vuelos", "carga_kg": "Carga aérea (kg)"}
        fig, ax = plt.subplots(figsize=(6.4, 3.6))
        ax.plot(df["fecha_mes"], df[col], color="#90cdf4", lw=1.5, label="Mensual real")
        ax.plot(df["fecha_mes"], df[col].rolling(6, min_periods=1).mean(), color="#1a365d", lw=2.3, label="Promedio móvil (6 meses)")
        if df["anio"].min() <= 2020 <= df["anio"].max():
            ax.axvspan(pd.Timestamp("2020-03-01"), pd.Timestamp("2020-12-31"), color="#fed7d7", alpha=0.45, label="Pandemia 2020")
        ax.set_ylabel(etq_map.get(col, col))
        ax.legend(fontsize=8.5)
        plt.tight_layout()
        return fig

    @render.plot
    def plot_nac_int():
        df = mensual_filtrado()
        df_m = (
            df.assign(pax_nacional=df["pasajeros"] - df["pax_internacional"])
            .groupby("anio", as_index=False)[["pax_nacional", "pax_internacional"]]
            .sum()
        )
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        ax.bar(df_m["anio"].astype(str), df_m["pax_nacional"] / 1000, color="#2b6cb0", label="Nacional")
        ax.bar(df_m["anio"].astype(str), df_m["pax_internacional"] / 1000, bottom=df_m["pax_nacional"] / 1000, color="#38a169", label="Internacional")
        ax.set_ylabel("Miles de pasajeros")
        ax.set_xlabel("Año (*2026 = Ene–Oct)")
        ax.legend(fontsize=8.5)
        plt.tight_layout()
        return fig

    @render.plot
    def plot_hist_21():
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        ax.plot(df_hist_2006["Anio"], df_hist_2006["Operaciones_Octubre"], marker="o", color="#2f855a", lw=2.2, markersize=5)
        ax.fill_between(df_hist_2006["Anio"], df_hist_2006["Operaciones_Octubre"], color="#2f855a", alpha=0.12)
        ax.axvline(2020, color="#e53e3e", linestyle="--", lw=1.4, label="Quiebre histórico (2020)")
        ax.set_xlabel("Año (corte octubre)")
        ax.set_ylabel("Operaciones (vuelos)")
        ax.legend(fontsize=8.5)
        plt.tight_layout()
        return fig

    # Pestaña 2: Temporadas y Operación 2026
    @render.plot
    def plot_estacionalidad():
        anios_ok = [2018, 2019, 2021, 2022, 2023, 2024, 2025] if input.excluir_2020() else [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
        df_sub = df_mensual[df_mensual["anio"].isin(anios_ok)]
        res = df_sub.groupby(["mes", "mes_nombre"], as_index=False)["pasajeros_dia_prom"].mean().sort_values("mes")
        prom = res["pasajeros_dia_prom"].mean()

        fig, ax = plt.subplots(figsize=(6.4, 3.5))
        cols = ["#2f855a" if v >= prom else "#4a6fa5" for v in res["pasajeros_dia_prom"]]
        ax.bar(res["mes_nombre"], res["pasajeros_dia_prom"], color=cols, width=0.65)
        ax.axhline(prom, color="#2d3748", linestyle="--", lw=1.2, label=f"Promedio ({prom:,.0f}/día)")
        ax.set_ylabel("Pasajeros por día")
        ax.legend()
        plt.tight_layout()
        return fig

    @render.plot
    def plot_heatmap():
        piv = df_mensual.pivot(index="anio", columns="mes_nombre", values="pasajeros")[MESES_NOMBRES] / 1000.0
        fig, ax = plt.subplots(figsize=(6.6, 3.5))
        sns.heatmap(piv, annot=True, fmt=".1f", cmap="YlGnBu", linewidths=0.7, linecolor="white", annot_kws={"size": 7.5}, ax=ax)
        ax.set_facecolor("#edf2f7")
        ax.set_xlabel("Mes")
        ax.set_ylabel("Año")
        plt.tight_layout()
        return fig

    @reactive.calc
    def df_top_dest():
        return (
            df_rutas.groupby("ciudad_conectada", as_index=False)
            .agg(vuelos=("vuelos", "sum"), pasajeros=("pasajeros", "sum"), carga_kg=("carga_kg", "sum"))
            .sort_values("pasajeros", ascending=False)
            .reset_index(drop=True)
        )

    @render.plot
    def plot_top_destinos():
        n = int(input.top_n_destinos())
        top = df_top_dest().head(n).sort_values("pasajeros", ascending=True)
        fig, ax = plt.subplots(figsize=(6.4, 3.7))
        ax.barh(top["ciudad_conectada"], top["pasajeros"] / 1000, color="#2f855a")
        ax.set_xlabel("Miles de pasajeros acumulados (2018–2026)")
        plt.tight_layout()
        return fig

    @render.ui
    def resumen_rutas_evolucion():
        n_hist = int(df_rutas["ciudad_conectada"].nunique())
        n_2026 = len(CIUDADES_ACTIVAS_2026)
        hist_2018_19 = set(df_rutas[df_rutas["anio"].isin([2018, 2019])]["ciudad_conectada"].str.strip().str.upper())
        nuevas_2026 = sorted(CIUDADES_ACTIVAS_2026 - hist_2018_19)
        nuevas_txt = ", ".join(nuevas_2026[:4]) if nuevas_2026 else "Ninguna"
        return ui.div(
            ui.HTML(
                f"<b>Evolución de conectividad (2018-2026):</b> De <b>{n_hist} ciudades</b> históricas conectadas con Tampico, "
                f"<b>{n_2026} mantienen operación en 2026</b> (incorporación reciente de <i>{nuevas_txt}</i> frente a 2018-2019; "
                "rutas previas como La Habana, Laredo o Reynosa quedaron como históricas)."
            ),
            class_="alert-info-tam",
        )

    @render.data_frame
    def tabla_destinos():
        t = df_top_dest().copy()
        t["Estado 2026"] = t["ciudad_conectada"].astype(str).str.strip().str.upper().apply(
            lambda c: "Activa 2026" if c in CIUDADES_ACTIVAS_2026 else "Solo histórica"
        )
        t.columns = ["Ciudad conectada", "Vuelos", "Pasajeros", "Carga (kg)", "Estado 2026"]
        t["Carga (kg)"] = t["Carga (kg)"].round(1)
        return render.DataGrid(t, height="310px", filters=True)

    @reactive.calc
    def rutas_2026_op():
        df = df_rutas_2026.copy()
        if input.op_servicio_2026() != "TODOS":
            df = df[df["Servicio"] == input.op_servicio_2026()]
        if input.op_sentido_2026() != "TODOS":
            df = df[df["Sentido"] == input.op_sentido_2026()]
        return df

    @render.text
    def kpi_2026_pax():
        df = rutas_2026_op()
        return f"{int(df['Pasajeros'].sum()):,}" if not df.empty else "0"

    @render.text
    def kpi_2026_vuelos():
        df = rutas_2026_op()
        return f"{int(df['Vuelos'].sum()):,}" if not df.empty else "0"

    @render.text
    def kpi_2026_carga():
        df = rutas_2026_op()
        return f"{df['Carga_kg'].sum():,.0f}" if not df.empty else "0"

    @render.text
    def kpi_2026_top():
        df = rutas_2026_op()
        if df.empty:
            return "N/D"
        agg = df.groupby("Ciudad_Conectada")["Pasajeros"].sum()
        return str(agg.idxmax()) if agg.max() > 0 else str(df.groupby("Ciudad_Conectada")["Vuelos"].sum().idxmax())

    @render.plot
    def plot_rutas_2026():
        df = rutas_2026_op()
        fig, ax = plt.subplots(figsize=(6.4, 3.8))
        if df.empty:
            ax.text(0.5, 0.5, "Sin operaciones para los filtros seleccionados", ha="center", va="center")
            plt.tight_layout()
            return fig

        agg = df.groupby("Ciudad_Conectada", as_index=False)["Pasajeros"].sum().sort_values("Pasajeros", ascending=True).tail(10)
        bars = ax.barh(agg["Ciudad_Conectada"], agg["Pasajeros"], color="#2b6cb0", height=0.62)
        ax.set_xlabel("Total de pasajeros (Ene–Oct 2026)")
        ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{int(x/1000)}k" if x >= 1000 else f"{int(x)}"))
        max_w = max(agg["Pasajeros"].max(), 1)
        for bar in bars:
            w = bar.get_width()
            if w > 0:
                ax.text(w + max_w * 0.015, bar.get_y() + bar.get_height() / 2, f"{int(w):,}", va="center", fontsize=8)
        ax.set_xlim(0, max_w * 1.16)
        plt.tight_layout()
        return fig

    @render.data_frame
    def tabla_rutas_2026():
        df = rutas_2026_op()
        if df.empty:
            return render.DataGrid(pd.DataFrame(columns=["Ciudad", "País", "Servicio", "Sentido", "Vuelos", "Pasajeros", "Carga (kg)"]), height="320px")
        t = (
            df.groupby(["Ciudad_Conectada", "Pais_Conectado", "Servicio", "Sentido"], as_index=False)
            .agg({"Vuelos": "sum", "Pasajeros": "sum", "Carga_kg": "sum"})
            .sort_values(["Pasajeros", "Vuelos"], ascending=False)
        )
        t.columns = ["Ciudad", "País", "Servicio", "Sentido", "Vuelos", "Pasajeros", "Carga (kg)"]
        t["Carga (kg)"] = t["Carga (kg)"].round(1)
        return render.DataGrid(t, height="320px", filters=True)

    # Pestaña 3: Radar en Vivo y Mapas
    @reactive.effect
    async def _stream_radar():
        nav_act = input.nav_principal()
        sub_act = input.tabs_radar_sub()
        modo_tam = input.radar_modo_tam()
        radio_nm = int(input.radar_radio_nm())
        intervalo_s = int(input.radar_intervalo())
        btn_n = input.btn_radar_ahora()

        if nav_act != "Radar y Mapas en Vivo" or sub_act != "Radar en Vivo (Streaming)":
            return

        if intervalo_s > 0:
            reactive.invalidate_later(max(intervalo_s, 5))

        res = await asyncio.to_thread(obtener_vuelos_adsb_tampico, modo=modo_tam, radio_nm=radio_nm)
        vuelos = res["vuelos"]

        payload = {
            "ok": res["ok"],
            "fuente": res["fuente"],
            "tiene_rutas": res["tiene_rutas"],
            "modo": modo_tam,
            "hora": res["hora"],
            "latencia": res["latencia"],
            "radio_nm": radio_nm,
            "vuelos": vuelos,
        }
        estado_radar.set(payload)

        sig_log = (modo_tam, res["fuente"], btn_n)
        if ultimo_log_radar.get() != sig_log:
            ultimo_log_radar.set(sig_log)
            log_evento(
                "Radar en Vivo (Streaming)",
                f"{len(vuelos)} vuelos [{modo_tam}] ({res['fuente']})",
                res["latencia"],
            )

        await session.send_custom_message("radar_update", payload)

    @reactive.effect
    async def _actualizar_itinerario_tam():
        nav_act = input.nav_principal()
        sub_act = input.tabs_radar_sub()
        _ = input.btn_radar_ahora()
        if nav_act != "Radar y Mapas en Vivo" or sub_act != "Radar en Vivo (Streaming)":
            return
        reactive.invalidate_later(60)
        it = await asyncio.to_thread(obtener_itinerario_tam, limite=15)
        estado_itinerario.set(it)

    @render.text
    def kpi_radar_n():
        d = estado_radar.get()
        return str(len(d["vuelos"])) if d else "0"

    @render.text
    def kpi_radar_llegadas():
        d = estado_radar.get()
        return str(sum(1 for v in d["vuelos"] if v["rol_tam"] in ("llegada", "local"))) if d else "0"

    @render.text
    def kpi_radar_salidas():
        d = estado_radar.get()
        return str(sum(1 for v in d["vuelos"] if v["rol_tam"] in ("salida", "local"))) if d else "0"

    @render.text
    def kpi_radar_fuente():
        d = estado_radar.get()
        if not d:
            return "Esperando trama..."
        return f"{d['fuente']} ({d['hora']})"

    @render.ui
    def aviso_radar_vivo():
        d = estado_radar.get()
        if not d:
            return ui.TagList()
        if not d.get("tiene_rutas"):
            return ui.div(
                ui.HTML(
                    "<b>Aviso de respaldo:</b> La fuente primaria con rutas no respondió en este ciclo; "
                    "se muestran posiciones en vivo de respaldo sin aeropuerto de origen/destino."
                ),
                class_="alert-ifr",
                style="margin-bottom:10px;",
            )
        if not d["vuelos"] and d.get("modo", "").startswith("TAM_"):
            return ui.div(
                ui.HTML(
                    "<b>Sin aeronaves hacia/desde Tampico en el aire en este momento:</b> "
                    "Puedes consultar abajo el <i>Itinerario en Vivo de Llegadas y Salidas de TAM</i> "
                    "o cambiar el filtro lateral a <i>Tráfico regional con rutas</i>."
                ),
                class_="alert-info-tam",
            )
        return ui.TagList()

    @render.data_frame
    def tabla_radar_vivo():
        d = estado_radar.get()
        cols = [
            "Vuelo", "Callsign", "Aerolínea", "Origen", "Destino", "Sentido TAM",
            "Modelo", "Matrícula", "Dist. TAM (nm)", "Altitud (ft)", "Vel. (kt)", "Estado",
        ]
        if not d or not d["vuelos"]:
            return render.DataGrid(pd.DataFrame(columns=cols), height="300px")
        df_t = pd.DataFrame([
            {
                "Vuelo": v["vuelo"],
                "Callsign": v["callsign"],
                "Aerolínea": v["aerolinea"],
                "Origen": v["origen_texto"],
                "Destino": v["destino_texto"],
                "Sentido TAM": v["sentido_tam"],
                "Modelo": v["modelo"],
                "Matrícula": v["matricula"],
                "Dist. TAM (nm)": v["dist_nm"],
                "Altitud (ft)": v["alt_ft"],
                "Vel. (kt)": v["vel_kt"],
                "Estado": v["estado"],
            }
            for v in d["vuelos"]
        ])
        return render.DataGrid(df_t, height="300px", filters=True)

    @render.data_frame
    def tabla_llegadas_tam():
        it = estado_itinerario.get()
        cols = ["Hora (TAM)", "Vuelo", "Aerolínea", "Origen", "Modelo", "Matrícula", "Estado"]
        if not it or not it.get("llegadas"):
            return render.DataGrid(pd.DataFrame(columns=cols), height="300px")
        df_l = pd.DataFrame([
            {
                "Hora (TAM)": r["hora"],
                "Vuelo": r["vuelo"],
                "Aerolínea": r["aerolinea"],
                "Origen": r["aeropuerto"],
                "Modelo": r["modelo"],
                "Matrícula": r["matricula"],
                "Estado": r["estado"],
            }
            for r in it["llegadas"]
        ])
        return render.DataGrid(df_l, height="300px", filters=True)

    @render.data_frame
    def tabla_salidas_tam():
        it = estado_itinerario.get()
        cols = ["Hora (TAM)", "Vuelo", "Aerolínea", "Destino", "Modelo", "Matrícula", "Estado"]
        if not it or not it.get("salidas"):
            return render.DataGrid(pd.DataFrame(columns=cols), height="300px")
        df_s = pd.DataFrame([
            {
                "Hora (TAM)": r["hora"],
                "Vuelo": r["vuelo"],
                "Aerolínea": r["aerolinea"],
                "Destino": r["aeropuerto"],
                "Modelo": r["modelo"],
                "Matrícula": r["matricula"],
                "Estado": r["estado"],
            }
            for r in it["salidas"]
        ])
        return render.DataGrid(df_s, height="300px", filters=True)

    @render.ui
    def mapa_rutas_2026_ui():
        t0 = time.perf_counter()
        df = df_rutas_2026.copy()
        if input.mapa_servicio_2026() != "TODOS":
            df = df[df["Servicio"] == input.mapa_servicio_2026()]
        if input.mapa_sentido_2026() != "TODOS":
            df = df[df["Sentido"] == input.mapa_sentido_2026()]

        tam_coords = [TAM_LAT, TAM_LON]
        m = folium.Map(location=[24.8, -96.5], zoom_start=5, tiles=None, control_scale=True)
        folium.TileLayer(tiles=TILE_STREETS, attr=ATTR_ESRI, name="Mapa Calles Esri").add_to(m)
        folium.TileLayer(tiles=TILE_GRAY, attr=ATTR_ESRI, name="Gris Claro Esri").add_to(m)
        folium.TileLayer(tiles=TILE_SAT, attr=ATTR_ESRI, name="Satélite Esri").add_to(m)

        folium.Marker(
            location=tam_coords,
            popup="<b>Aeropuerto Internacional de Tampico (TAM)</b><br>Punto central de origen y destino.",
            tooltip="Aeropuerto de Tampico (TAM)",
            icon=folium.Icon(color="red", icon="plane", prefix="fa"),
        ).add_to(m)

        resumen = (
            df.dropna(subset=["Lat_Conectada", "Lon_Conectada"])
            .groupby(["Ciudad_Conectada", "Pais_Conectado", "Lat_Conectada", "Lon_Conectada"], as_index=False)
            .agg({"Vuelos": "sum", "Pasajeros": "sum", "Carga_kg": "sum"})
        )

        max_pax = max(resumen["Pasajeros"].max(), 1) if not resumen.empty else 1
        for _, row in resumen.iterrows():
            dest = [float(row["Lat_Conectada"]), float(row["Lon_Conectada"])]
            grosor = max(2.5, min(10.0, (float(row["Pasajeros"]) / max_pax) * 10.0))
            es_nacional = str(row["Pais_Conectado"]) == "Mexico"
            color_linea = "#0284c7" if es_nacional else "#d97706"

            folium.PolyLine(
                locations=[tam_coords, dest],
                weight=grosor,
                color=color_linea,
                opacity=0.85,
                tooltip=f"Tampico - {row['Ciudad_Conectada']}: {int(row['Pasajeros']):,} pasajeros | {int(row['Vuelos']):,} vuelos",
            ).add_to(m)

            folium.CircleMarker(
                location=dest,
                radius=6,
                color=color_linea,
                fill=True,
                fill_color=color_linea,
                fill_opacity=0.95,
                popup=folium.Popup(
                    f"<b>{row['Ciudad_Conectada']}</b> ({row['Pais_Conectado']})<br>"
                    f"Pasajeros: <b>{int(row['Pasajeros']):,}</b><br>"
                    f"Operaciones: <b>{int(row['Vuelos']):,}</b><br>"
                    f"Carga: <b>{row['Carga_kg']:,.0f} kg</b>",
                    max_width=260,
                ),
            ).add_to(m)

        folium.LayerControl(collapsed=True).add_to(m)
        log_evento("Mapa Geoespacial", f"Renderizado 2026 de {len(resumen)} rutas activas", time.perf_counter() - t0)
        return ui.HTML(f'<div style="height:560px;overflow:hidden;border-radius:8px;border:1px solid #cbd5e0;">{m._repr_html_()}</div>')

    # Pestaña 4: Clima en Vivo (METAR y TAF)
    @reactive.effect
    async def _actualizar_clima():
        nav_act = input.nav_principal()
        btn_n = input.btn_refrescar_metar()
        if nav_act != "Clima en Vivo (METAR y TAF)":
            return
        reactive.invalidate_later(60)
        metar, taf = await asyncio.gather(
            asyncio.to_thread(obtener_metar_24h_mmtm),
            asyncio.to_thread(obtener_taf_mmtm),
        )
        estado_metar.set(metar)
        estado_taf.set(taf)

        if metar["ok"] and ultimo_log_clima.get() != btn_n:
            ultimo_log_clima.set(btn_n)
            log_evento(
                "Clima METAR / TAF",
                f"MMTM ({metar['modo']}) Temp: {metar['temp']}°C | Visib: {metar['visib']} mi",
                metar["latencia"],
            )

    @render.ui
    def panel_metar():
        metar = estado_metar.get()
        if not metar:
            return ui.div("Consultando estación meteorológica MMTM...", class_="alert-info-tam")

        if not metar["ok"]:
            return ui.div(
                f"Sin datos meteorológicos ({metar['hora']}): {metar.get('error')}",
                class_="alert-ifr",
            )

        viento_kt = a_float_seguro(metar["wspd"])
        visib_mi = a_float_seguro(metar["visib"])

        if visib_mi is not None and visib_mi < 3:
            clase_alerta = "alert-ifr"
            texto_alerta = f"ALERTA OPERATIVA (IFR): Visibilidad reducida a {metar['visib']} millas (< 3 mi mínimas visuales)"
        elif viento_kt is not None and viento_kt >= 20:
            clase_alerta = "alert-ifr"
            texto_alerta = f"PRECAUCIÓN POR VIENTO: Rachas sostenidas de {metar['wspd']} nudos en pista"
        else:
            clase_alerta = "alert-vfr"
            texto_alerta = "OPERACIÓN NORMAL (VFR): Visibilidad y viento óptimos en pista"

        return ui.HTML(f"""
        <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
                <span style="color:#475569;font-size:0.86rem;">Fuente: <b>{metar['modo']}</b></span>
                <span style="font-family:monospace;color:#1d4ed8;font-size:0.84rem;font-weight:600;">Actualizado: {metar['hora']} ({metar['latencia']} s)</span>
            </div>
            <div class="{clase_alerta}">{texto_alerta}</div>
            <div class="metar-grid">
                <div class="metar-cell">
                    <span>Temperatura / Punto de Rocío</span>
                    <strong>{metar['temp']}°C / {metar['dewp']}°C</strong>
                </div>
                <div class="metar-cell">
                    <span>Dirección y Viento</span>
                    <strong>{metar['wdir']}° a {metar['wspd']} kt</strong>
                </div>
                <div class="metar-cell">
                    <span>Visibilidad Horizontal</span>
                    <strong>{metar['visib']} millas</strong>
                </div>
                <div class="metar-cell">
                    <span>Presión Barométrica</span>
                    <strong>{metar['altim']} hPa</strong>
                </div>
            </div>
            <div class="metar-decoded"><b>Resumen:</b> {metar['traduccion']}</div>
            <div class="metar-raw">Reporte METAR crudo: {metar['raw']}</div>
        </div>
        """)

    @render.plot
    def plot_clima_24h():
        metar = estado_metar.get()
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.4, 3.8), sharex=True)
        hist = (metar or {}).get("historial") or []
        if not hist:
            ax1.text(0.5, 0.5, "Sin historial de 24 h disponible", ha="center", va="center")
            ax2.set_axis_off()
            plt.tight_layout()
            return fig

        fechas = [h["hora_dt"] for h in hist]
        temps = [h["temp"] for h in hist]
        dewps = [h["dewp"] for h in hist]
        vientos = [h["wspd"] for h in hist]
        visibs = [h["visib"] for h in hist]

        ax1.plot(fechas, temps, marker="o", ms=3.5, color="#dc2626", lw=2.0, label="Temperatura (°C)")
        ax1.plot(fechas, dewps, marker="s", ms=3.0, color="#2563eb", lw=1.6, linestyle="--", label="Punto de rocío (°C)")
        ax1.set_ylabel("°C")
        ax1.legend(loc="upper left", fontsize=8)
        ax1.grid(alpha=0.35)

        l1 = ax2.plot(fechas, vientos, marker="o", ms=3.5, color="#0f766e", lw=2.0, label="Viento (kt)")
        ax2.set_ylabel("Viento (kt)", color="#0f766e")
        ax2.grid(alpha=0.35)
        ax2b = ax2.twinx()
        l2 = ax2b.plot(fechas, visibs, marker="^", ms=3.5, color="#d97706", lw=1.6, linestyle="-.", label="Visibilidad (mi)")
        ax2b.set_ylabel("Visibilidad (mi)", color="#d97706")
        ax2b.set_ylim(0, max([v for v in visibs if v is not None] or [10]) + 2)
        ax2.legend(l1 + l2, [ln.get_label() for ln in l1 + l2], loc="upper left", fontsize=8)

        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=TZ_TAMPICO))
        ax2.set_xlabel("Hora local Tampico (UTC-6)")
        plt.tight_layout()
        return fig

    @render.data_frame
    def tabla_taf_mmtm():
        taf = estado_taf.get()
        cols = ["Periodo (TAM)", "Tipo", "Viento", "Visibilidad", "Fenómenos y nubes", "Condición"]
        if not taf or not taf.get("bloques"):
            return render.DataGrid(pd.DataFrame(columns=cols), height="240px")
        return render.DataGrid(pd.DataFrame(taf["bloques"]), height="240px")

    @render.ui
    def panel_taf_raw():
        taf = estado_taf.get()
        if not taf:
            return ui.TagList()
        return ui.HTML(f'<div class="metar-raw">Pronóstico TAF crudo ({taf["modo"]}): {taf["raw"]}</div>')

    # Pestaña 5: Asistente IA
    @render.ui
    def estado_motor_chat():
        clave = (input.chat_api_key() or "").strip()
        if clave:
            modelo_lbl = MODELOS_GEMINI.get(input.chat_modelo(), input.chat_modelo())
            return ui.div(
                ui.span(class_="status-dot-green"),
                ui.HTML(f"<span><b>Motor activo:</b> {modelo_lbl}</span>"),
                class_="chat-badge-gemini",
            )
        return ui.div(
            ui.span(class_="status-dot-blue"),
            ui.HTML("<span><b>Respaldo local:</b> Activo (Pandas sin clave API)</span>"),
            class_="chat-badge-local",
        )

    @render.ui
    def chat_estado_ultima():
        meta = chat_ultima_meta.get()
        if not meta:
            return ui.span("Listo para consultar", class_="chat-meta-pill")
        n_tools = meta.get("n_tools", 0)
        if n_tools:
            tools_txt = "1 herramienta" if n_tools == 1 else f"{n_tools} herramientas"
            txt = f"{meta['modo']} | {tools_txt} | {meta['latencia']:.1f} s"
        else:
            txt = f"{meta['modo']} | {meta['latencia']:.1f} s"
        return ui.span(txt, class_="chat-meta-pill")

    @chat_asistente.on_user_submit
    async def _on_chat_submit(texto_usuario: str):
        with reactive.isolate():
            api_key = (input.chat_api_key() or "").strip()
            modelo = input.chat_modelo()
            prev_id = chat_interaction_id.get()

        async with chat_asistente.message_stream_context() as stream:
            await stream.append("_Consultando datos y preparando respuesta..._")
            try:
                res = await asyncio.to_thread(
                    responder_asistente,
                    pregunta=texto_usuario,
                    datos=DATOS_ASISTENTE,
                    api_key=api_key,
                    modelo=modelo,
                    previous_interaction_id=prev_id,
                    fn_radar=obtener_vuelos_adsb_tampico,
                    fn_itinerario=obtener_itinerario_tam,
                    fn_metar=obtener_metar_24h_mmtm,
                    fn_taf=obtener_taf_mmtm,
                )
                chat_interaction_id.set(res.get("interaction_id"))
                n_tools = len(res.get("herramientas") or [])
                lat = float(res.get("latencia") or 0.0)
                tools_txt = "1 herramienta" if n_tools == 1 else f"{n_tools} herramientas"
                detalle_log = f"{res['modo']} ({tools_txt})" if n_tools else res["modo"]
                chat_ultima_meta.set({"modo": res["modo"], "n_tools": n_tools, "latencia": lat})
                log_evento("Asistente IA", detalle_log, lat)
                await stream.replace(res["texto"])
            except Exception as exc:
                await stream.replace(f"Ocurrió un error al procesar la consulta ({type(exc).__name__}). Intenta de nuevo.")

    @reactive.effect
    @reactive.event(input.btn_chat_limpiar)
    async def _limpiar_chat():
        await chat_asistente.clear_messages()
        chat_interaction_id.set(None)
        chat_ultima_meta.set(None)
        await chat_asistente.append_message(MENSAJE_BIENVENIDA_CHAT)

    def _conectar_ejemplo_chat(btn_id: str, preg_txt: str):
        @reactive.effect
        @reactive.event(input[btn_id])
        def _enviar():
            chat_asistente.update_user_input(value=preg_txt, submit=True)

        return _enviar

    _efectos_chat = [_conectar_ejemplo_chat(bid, ptxt) for bid, ptxt in PREGUNTAS_EJEMPLO_CHAT]

    # Pestaña 6: Telemetría
    @reactive.effect
    @reactive.event(input.btn_limpiar_tel)
    def _limpiar_tel():
        limpiar_eventos_csv()
        telemetry_tick.set(telemetry_tick.get() + 1)

    @reactive.calc
    def df_telemetria():
        _ = telemetry_tick.get()
        if not TELEMETRY_CSV.exists():
            return pd.DataFrame(columns=["timestamp", "modulo", "detalle", "latencia_seg"])
        return pd.read_csv(TELEMETRY_CSV, encoding="utf-8-sig")

    @render.text
    def kpi_tel_total():
        return str(len(df_telemetria()))

    @render.text
    def kpi_tel_lat():
        df = df_telemetria()
        return f"{df['latencia_seg'].mean():.3f} s" if len(df) else "0.000 s"

    @render.text
    def kpi_tel_mod():
        df = df_telemetria()
        return str(df.iloc[-1]["modulo"]) if len(df) else "Sin registros"

    @render.data_frame
    def tabla_telemetria():
        df = df_telemetria().iloc[::-1].copy()
        df.columns = ["Fecha y Hora", "Módulo", "Detalle", "Latencia (s)"]
        return render.DataGrid(df, height="380px", filters=True)


app = App(app_ui, server, static_assets={"/mapas": MAPAS_DIR})

if __name__ == "__main__":
    run_app(app, host="127.0.0.1", port=8000, launch_browser=True)
