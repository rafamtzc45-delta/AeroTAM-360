"""
Generador del cuaderno `Aeropuerto.ipynb` con títulos claros, celdas separadas
(una celda exclusiva para cada mapa interactivo) y un flujo directo y conciso:
1. Tráfico histórico del Aeropuerto de Tampico (2018-2026) y mapas interactivos
2. Análisis de sentimientos en noticias del aeropuerto (VADER en español)
3. Clasificación automática de noticias con Machine Learning (RoBERTuito + SVM)
4. Conclusiones
"""

from pathlib import Path
import nbformat as nbf

BASE_DIR = Path(__file__).resolve().parent.parent
NB_PATH = BASE_DIR / "Aeropuerto.ipynb"


def md(texto: str):
    return nbf.v4.new_markdown_cell(texto.strip())


def code(codigo: str):
    return nbf.v4.new_code_cell(codigo.strip())


def construir_notebook():
    nb = nbf.v4.new_notebook()
    celdas = []

    # =========================================================================
    # PORTADA E ÍNDICE SIMPLE
    # =========================================================================
    celdas.append(md("""
# INSTITUTO TECNOLÓGICO DE CIUDAD MADERO
### Programación para Ciencia de Datos — Dra. Claudia Guadalupe Gómez Santillán
**Alumno:** Rolando Nahomy Castillo Moreno  
**Proyecto:** Análisis de Vuelos, Mapas Interactivos, Sentimientos en Noticias y Clasificación con Machine Learning del **Aeropuerto Internacional de Tampico (TAM / MMTM)**

---

## Contenido del Cuaderno

### Parte 1: Tráfico Histórico del Aeropuerto (2018–2026) y Mapas
- **1.1** Carga de librerías y configuración de carpetas
- **1.2** Lectura y organización de los datos de vuelos y pasajeros (2018–2026)
- **1.3** Vuelos y pasajeros por año
- **1.4** Meses con mayor movimiento de pasajeros
- **1.5** Destinos principales desde Tampico
- **1.6** Mapa interactivo de rutas aéreas
- **1.7** Mapa de calor de pasajeros y radar de vuelos

### Parte 2: Análisis de Sentimientos en Noticias del Aeropuerto
- **2.1** Limpieza de noticias y palabras más frecuentes
- **2.2** Clasificación del sentimiento de las noticias (Positivo, Neutro, Negativo)

### Parte 3: Clasificación Automática de Noticias con Machine Learning
- **3.1** Conversión de los titulares a vectores numéricos (RoBERTuito)
- **3.2** Entrenamiento y evaluación del modelo clasificador (SVM)

### Parte 4: Conclusiones
- **4.1** Resumen de resultados
"""))

    # =========================================================================
    # 1.1 CARGA DE LIBRERÍAS Y RUTAS
    # =========================================================================
    celdas.append(md("""
## 1.1 Carga de librerías y configuración de carpetas

Importamos las librerías necesarias y definimos las carpetas donde se encuentran los archivos de datos, los mapas y el modelo entrenado.
"""))

    celdas.append(code("""
import calendar
import os
import pickle
import re
import unicodedata
import warnings
from collections import Counter
from pathlib import Path
from IPython.display import display

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import folium
from folium.plugins import HeatMap, MarkerCluster, MiniMap
import matplotlib.pyplot as plt
import nltk
import numpy as np
import openpyxl
import pandas as pd
import seaborn as sns
import torch
from sklearn.metrics import (
    accuracy_score,
    auc,
    classification_report,
    confusion_matrix,
    f1_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, label_binarize
from sklearn.svm import SVC
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from transformers.utils import logging as hf_logging
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from wordcloud import WordCloud

warnings.filterwarnings("ignore")
hf_logging.set_verbosity_error()
sns.set_theme(style="whitegrid", palette="deep")
plt.rcParams["figure.figsize"] = (11, 4.6)
plt.rcParams["axes.titlesize"] = 12.5

cwd = Path.cwd().resolve()
BASE_DIR = cwd if (cwd / "datos" / "raw").exists() else cwd / "Proyecto aeropuerto"
RAW_DIR = BASE_DIR / "datos" / "raw"
PROC_DIR = BASE_DIR / "datos" / "processed"
MAPAS_DIR = BASE_DIR / "mapas"
MODELOS_DIR = BASE_DIR / "modelos"

for carpeta in (PROC_DIR, MAPAS_DIR, MODELOS_DIR):
    carpeta.mkdir(parents=True, exist_ok=True)

print("Carpeta del proyecto:", BASE_DIR)
"""))

    # =========================================================================
    # 1.2 LECTURA DE DATOS HISTÓRICOS AFAC
    # =========================================================================
    celdas.append(md("""
---
# Parte 1: Tráfico Histórico del Aeropuerto (2018–2026) y Mapas

## 1.2 Lectura y organización de los datos de vuelos y pasajeros (2018–2026)

Leemos los archivos oficiales de la AFAC desde **2018 hasta octubre de 2026**, filtramos únicamente los vuelos con origen o destino en **Tampico** y guardamos el resumen mensual y por ruta.
"""))

    celdas.append(code("""
ARCHIVOS_AFAC = {
    2018: RAW_DIR / "afac" / "sase_2018.xlsx",
    2019: RAW_DIR / "afac" / "sase_2019.xlsx",
    2020: RAW_DIR / "afac" / "Estadistica_mensual_por_origen_-_destino_2020__sase-diciembre-2020-24042025.xlsx",
    2021: RAW_DIR / "afac" / "sase_2021.xlsx",
    2022: RAW_DIR / "afac" / "sase_2022.xlsx",
    2023: RAW_DIR / "afac" / "sase_2023.xlsx",
    2024: RAW_DIR / "afac" / "sase_2024.xlsx",
    2025: RAW_DIR / "afac" / "sase_2025.xlsx",
    2026: RAW_DIR / "afac" / "Estadistica_operacional_por_origen-destino_Tr__sase-octubre-2026-27112026.xlsx",
}

HOJAS_SERVICIO = {
    "REG NAC": "Regular Nacional",
    "REG INT": "Regular Internacional",
    "FLET NAC": "Fletamento Nacional",
    "FLET INT": "Fletamento Internacional",
}

MESES_NOMBRES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def a_numero(val) -> float:
    try:
        return float(val) if val not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def leer_anio_tampico(anio: int, ruta_xlsx: Path):
    wb = openpyxl.load_workbook(ruta_xlsx, read_only=True, data_only=True)
    reg_mensual, reg_rutas = [], []

    for hoja, tipo_serv in HOJAS_SERVICIO.items():
        if hoja not in wb.sheetnames:
            continue
        filas = list(wb[hoja].iter_rows(values_only=True))
        hdr_idx = next((i for i, r in enumerate(filas[:15]) if str(r[0] or "").strip().upper().startswith("ORIGEN")), None)
        if hdr_idx is None:
            continue

        tiene_pais = str(filas[hdr_idx][2] or "").strip().upper().startswith("DESTINO")
        col_dest = 2 if tiene_pais else 1
        off_v = 4 if tiene_pais else 2
        off_p, off_c = off_v + 13, off_v + 26
        max_mes = 10 if anio == 2026 else 12

        for row in filas[hdr_idx + 1 :]:
            orig, dest = row[0], (row[col_dest] if col_dest < len(row) else None)
            if not orig or not dest:
                continue
            ou, du = str(orig).strip().upper(), str(dest).strip().upper()
            if "TAMPICO" not in (ou, du):
                continue

            ciudad_con = du if ou == "TAMPICO" else ou
            reg_rutas.append({
                "anio": anio,
                "tipo_servicio": tipo_serv,
                "ciudad_conectada": ciudad_con,
                "vuelos": int(round(a_numero(row[off_v + 12]))),
                "pasajeros": int(round(a_numero(row[off_p + 12]))),
                "carga_kg": round(a_numero(row[off_c + 12]), 2),
            })

            for m_idx in range(max_mes):
                reg_mensual.append({
                    "anio": anio,
                    "mes": m_idx + 1,
                    "mes_nombre": MESES_NOMBRES[m_idx],
                    "tipo_servicio": tipo_serv,
                    "ciudad_conectada": ciudad_con,
                    "vuelos": int(round(a_numero(row[off_v + m_idx]))),
                    "pasajeros": int(round(a_numero(row[off_p + m_idx]))),
                    "carga_kg": round(a_numero(row[off_c + m_idx]), 2),
                })

    wb.close()
    return reg_mensual, reg_rutas


todos_m, todos_r = [], []
for anio, ruta_x in ARCHIVOS_AFAC.items():
    rm, rr = leer_anio_tampico(anio, ruta_x)
    todos_m.extend(rm)
    todos_r.extend(rr)

df_m_raw = pd.DataFrame(todos_m)
df_rutas_hist = (
    pd.DataFrame(todos_r)
    .groupby(["anio", "ciudad_conectada", "tipo_servicio"], as_index=False)
    .agg(vuelos=("vuelos", "sum"), pasajeros=("pasajeros", "sum"), carga_kg=("carga_kg", "sum"))
)

df_mensual = (
    df_m_raw.groupby(["anio", "mes", "mes_nombre"], as_index=False)
    .agg(vuelos=("vuelos", "sum"), pasajeros=("pasajeros", "sum"), carga_kg=("carga_kg", "sum"))
    .sort_values(["anio", "mes"])
    .reset_index(drop=True)
)

df_int = (
    df_m_raw[df_m_raw["tipo_servicio"].str.contains("Internacional")]
    .groupby(["anio", "mes"], as_index=False)["pasajeros"]
    .sum()
    .rename(columns={"pasajeros": "pax_internacional"})
)
df_mensual = df_mensual.merge(df_int, on=["anio", "mes"], how="left")
df_mensual["pax_internacional"] = df_mensual["pax_internacional"].fillna(0).astype(int)
df_mensual["dias_mes"] = [calendar.monthrange(int(r["anio"]), int(r["mes"]))[1] for _, r in df_mensual.iterrows()]
df_mensual["vuelos_dia_prom"] = (df_mensual["vuelos"] / df_mensual["dias_mes"]).round(2)
df_mensual["pasajeros_dia_prom"] = (df_mensual["pasajeros"] / df_mensual["dias_mes"]).round(1)
df_mensual["fecha_mes"] = pd.to_datetime(dict(year=df_mensual["anio"], month=df_mensual["mes"], day=1))

df_mensual.to_csv(PROC_DIR / "tampico_mensual_historico.csv", index=False, encoding="utf-8-sig")
df_rutas_hist.to_csv(PROC_DIR / "tampico_rutas_historico.csv", index=False, encoding="utf-8-sig")

print(f"Meses registrados: {len(df_mensual)} | Ciudades conectadas: {df_rutas_hist['ciudad_conectada'].nunique()}")
display(df_mensual.head())
"""))

    # =========================================================================
    # 1.3 VUELOS Y PASAJEROS POR AÑO (2 CELDAS LIMPIAS)
    # =========================================================================
    celdas.append(md("""
## 1.3 Vuelos y pasajeros por año

Agrupamos los registros por año y usamos el **promedio mensual** de vuelos y pasajeros para comparar de forma justa el año **2026** (con datos hasta octubre) frente a los años completos.
"""))

    celdas.append(code("""
df_anual = (
    df_mensual.groupby("anio", as_index=False)
    .agg(
        meses_reportados=("mes", "count"),
        vuelos_totales=("vuelos", "sum"),
        pasajeros_totales=("pasajeros", "sum"),
        vuelos_prom_mes=("vuelos", "mean"),
        pax_prom_mes=("pasajeros", "mean"),
    )
    .round(1)
)
display(df_anual)

fig, axes = plt.subplots(1, 2, figsize=(14.5, 4.5))
colores_an = ["#e53e3e" if a == 2020 else ("#2f855a" if a in (2019, 2026) else "#2b6cb0") for a in df_anual["anio"]]

axes[0].bar(df_anual["anio"].astype(str), df_anual["pax_prom_mes"], color=colores_an)
axes[0].set_title("Promedio mensual de pasajeros por año")
axes[0].set_xlabel("Año (*2026 incluye Ene–Oct)")
axes[0].set_ylabel("Pasajeros / mes")

axes[1].bar(df_anual["anio"].astype(str), df_anual["vuelos_prom_mes"], color=colores_an)
axes[1].set_title("Promedio mensual de vuelos por año")
axes[1].set_xlabel("Año (*2026 incluye Ene–Oct)")
axes[1].set_ylabel("Vuelos / mes")

plt.tight_layout()
plt.show()
"""))

    celdas.append(code("""
# Evolución mensual continua y desglose entre vuelos nacionales e internacionales
fig, axes = plt.subplots(1, 2, figsize=(14.5, 4.2))

axes[0].plot(df_mensual["fecha_mes"], df_mensual["pasajeros"], color="#90cdf4", lw=1.4, label="Pasajeros mensuales")
axes[0].plot(df_mensual["fecha_mes"], df_mensual["pasajeros"].rolling(6, min_periods=1).mean(), color="#1a365d", lw=2.2, label="Promedio móvil (6 meses)")
axes[0].axvspan(pd.Timestamp("2020-03-01"), pd.Timestamp("2020-12-31"), color="#fed7d7", alpha=0.45, label="Pandemia 2020")
axes[0].set_title("Evolución mensual de pasajeros (2018–2026)")
axes[0].set_ylabel("Pasajeros")
axes[0].legend(fontsize=8.5)

df_merc = (
    df_mensual.assign(pax_nacional=df_mensual["pasajeros"] - df_mensual["pax_internacional"])
    .groupby("anio", as_index=False)[["pax_nacional", "pax_internacional"]]
    .sum()
)
axes[1].bar(df_merc["anio"].astype(str), df_merc["pax_nacional"] / 1000, color="#2b6cb0", label="Nacional")
axes[1].bar(df_merc["anio"].astype(str), df_merc["pax_internacional"] / 1000, bottom=df_merc["pax_nacional"] / 1000, color="#38a169", label="Internacional")
axes[1].set_title("Pasajeros anuales: Nacional vs. Internacional")
axes[1].set_ylabel("Miles de pasajeros")
axes[1].legend(fontsize=8.5)

plt.tight_layout()
plt.show()
"""))

    # =========================================================================
    # 1.4 MESES CON MAYOR MOVIMIENTO DE PASAJEROS (2 CELDAS LIMPIAS)
    # =========================================================================
    celdas.append(md("""
## 1.4 Meses con mayor movimiento de pasajeros

Comparamos el promedio diario de pasajeros de cada mes en los años completos regulares (2018, 2019 y 2021–2025, dejando fuera el cierre atípico de 2020) para identificar en qué temporada se viaja más en Tampico.
"""))

    celdas.append(code("""
anios_regulares = [2018, 2019, 2021, 2022, 2023, 2024, 2025]
df_reg = df_mensual[df_mensual["anio"].isin(anios_regulares)].copy()
media_anual = df_reg.groupby("anio")["pasajeros_dia_prom"].transform("mean")
df_reg["indice_mes"] = (df_reg["pasajeros_dia_prom"] / media_anual) * 100.0

resumen_meses = (
    df_reg.groupby(["mes", "mes_nombre"], as_index=False)
    .agg(
        pasajeros_por_dia=("pasajeros_dia_prom", "mean"),
        vuelos_por_dia=("vuelos_dia_prom", "mean"),
        indice_temporada=("indice_mes", "mean"),
    )
    .sort_values("mes")
    .round(1)
)
display(resumen_meses)

fig, ax = plt.subplots(figsize=(10, 3.8))
col_m = ["#2f855a" if v >= 100 else "#4a6fa5" for v in resumen_meses["indice_temporada"]]
ax.bar(resumen_meses["mes_nombre"], resumen_meses["pasajeros_por_dia"], color=col_m, width=0.65)
ax.axhline(resumen_meses["pasajeros_por_dia"].mean(), color="#2d3748", linestyle="--", lw=1.2, label="Promedio diario anual")
ax.set_title("Promedio diario de pasajeros por mes en Tampico")
ax.set_xlabel("Mes")
ax.set_ylabel("Pasajeros por día")
ax.legend()
plt.tight_layout()
plt.show()
"""))

    celdas.append(code("""
# Mapa de calor de pasajeros mensuales (en miles) por año y mes
tabla_anio_mes = df_mensual.pivot(index="anio", columns="mes_nombre", values="pasajeros")[MESES_NOMBRES] / 1000.0

fig, ax = plt.subplots(figsize=(9.4, 3.7))
sns.heatmap(
    tabla_anio_mes, annot=True, fmt=".1f", cmap="YlGnBu",
    linewidths=0.8, linecolor="white", annot_kws={"size": 8},
    cbar_kws={"label": "Miles de pasajeros", "shrink": 0.85}, ax=ax,
)
ax.set_facecolor("#edf2f7")
ax.set_title("Miles de pasajeros por año y mes (2018–Oct 2026)", fontsize=11.5)
ax.set_xlabel("Mes")
ax.set_ylabel("Año")
plt.tight_layout()
plt.show()
"""))

    # =========================================================================
    # 1.5 DESTINOS PRINCIPALES DESDE TAMPICO
    # =========================================================================
    celdas.append(md("""
## 1.5 Destinos principales desde Tampico

Identificamos las ciudades con mayor número de pasajeros hacia y desde Tampico (2018–2026) y preparamos las coordenadas geográficas de cada aeropuerto para los mapas siguientes.
"""))

    celdas.append(code("""
top_destinos = (
    df_rutas_hist.groupby("ciudad_conectada", as_index=False)
    .agg(vuelos=("vuelos", "sum"), pasajeros=("pasajeros", "sum"), carga_kg=("carga_kg", "sum"))
    .sort_values("pasajeros", ascending=False)
    .reset_index(drop=True)
)
display(top_destinos.head(10))

top6_ciudades = top_destinos.head(6)["ciudad_conectada"].tolist()

fig, axes = plt.subplots(1, 2, figsize=(14.5, 4.6))
top10_plot = top_destinos.head(10).sort_values("pasajeros", ascending=True)
axes[0].barh(top10_plot["ciudad_conectada"], top10_plot["pasajeros"] / 1000, color="#2f855a")
axes[0].set_title("Top 10 destinos desde Tampico (2018–2026)")
axes[0].set_xlabel("Miles de pasajeros acumulados")

evol_6 = (
    df_rutas_hist[df_rutas_hist["ciudad_conectada"].isin(top6_ciudades)]
    .groupby(["anio", "ciudad_conectada"], as_index=False)["pasajeros"].sum()
)
sns.lineplot(data=evol_6, x="anio", y="pasajeros", hue="ciudad_conectada", marker="o", ax=axes[1])
axes[1].set_title("Evolución anual de los 6 destinos principales")
axes[1].set_xlabel("Año (*2026 = Ene–Oct)")
axes[1].set_ylabel("Pasajeros anuales")
axes[1].legend(title="Ciudad", fontsize=8)

plt.tight_layout()
plt.show()

# Diccionario de coordenadas de los aeropuertos conectados con Tampico
df_geo = pd.read_csv(RAW_DIR / "geoespacial" / "aeropuertos_mx_y_conexiones.csv").set_index("ident")
TAM_LAT = float(df_geo.loc["MMTM", "latitude_deg"])
TAM_LON = float(df_geo.loc["MMTM", "longitude_deg"])

CIUDAD_A_OACI = {
    "AGUASCALIENTES": "MMAS", "CANCUN": "MMUN", "CIUDAD DEL CARMEN": "MMCE",
    "CIUDAD VICTORIA": "MMCV", "DALLAS-FORT WORTH": "KDFW", "GUADALAJARA": "MMGL",
    "HERMOSILLO": "MMHO", "HOUSTON": "KIAH", "MATAMOROS": "MMMA",
    "MERIDA": "MMMD", "MEXICO": "MMMX", "MONTERREY": "MMMY",
    "NUEVO LAREDO": "MMNL", "POZA RICA": "MMPA", "QUERETARO": "MMQT",
    "REYNOSA": "MMRX", "SALTILLO": "MMIO", "SAN LUIS POTOSI": "MMSP",
    "SANTA LUCÍA": "MMSM", "TAPACHULA": "MMTP", "TOLUCA": "MMTO",
    "TORREON": "MMTC", "VERACRUZ": "MMVR", "VILLAHERMOSA": "MMVA",
}
COORDS_EXTRA = {
    "FREEPORT": ("MYGF", "FPO", "Grand Bahama Intl Airport", 26.5587, -78.6956),
    "LA HABANA": ("MUHA", "HAV", "José Martí Intl Airport", 22.9892, -82.4091),
    "LAREDO": ("KLRD", "LRD", "Laredo Intl Airport", 27.5438, -99.4616),
    "SAN PEDRO SULA": ("MHLM", "SAP", "Ramón Villeda Morales Intl", 15.4526, -87.9236),
    "VALLE DE ALLENDE": ("MX-VALL", "N/A", "Aeródromo Valle de Allende", 26.9350, -105.3970),
}

TILE_STREETS = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
ATTR_STREETS = "Tiles &copy; Esri"
TILE_GRAY = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
ATTR_GRAY = "Tiles &copy; Esri"
TILE_SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ATTR_SAT = "Tiles &copy; Esri"


def obtener_coords(ciudad: str):
    if ciudad in CIUDAD_A_OACI and CIUDAD_A_OACI[ciudad] in df_geo.index:
        oaci = CIUDAD_A_OACI[ciudad]
        r = df_geo.loc[oaci]
        iata = str(r["iata_code"]) if pd.notna(r["iata_code"]) else "N/A"
        return oaci, iata, str(r["name"]), float(r["latitude_deg"]), float(r["longitude_deg"])
    return COORDS_EXTRA[ciudad]
"""))

    # =========================================================================
    # 1.6 CELDA EXCLUSIVA — MAPA 1: RUTAS AÉREAS DESDE TAMPICO
    # =========================================================================
    celdas.append(md("""
## 1.6 Mapa interactivo de rutas aéreas

En esta celda construimos y mostramos el primer mapa interactivo con las rutas que salen y llegan a Tampico, permitiendo activar capas por periodo (Acumulado 2018–2026, 2026, 2019 y 2020).
"""))

    celdas.append(code("""
mapa_rutas = folium.Map(location=[TAM_LAT, TAM_LON], zoom_start=5, tiles=None, control_scale=True)
folium.TileLayer(tiles=TILE_SAT, attr=ATTR_SAT, name="Satélite Esri").add_to(mapa_rutas)
folium.TileLayer(tiles=TILE_GRAY, attr=ATTR_GRAY, name="Gris Claro Esri").add_to(mapa_rutas)
folium.TileLayer(tiles=TILE_STREETS, attr=ATTR_STREETS, name="Mapa Calles Esri").add_to(mapa_rutas)

capas_rutas = [
    ("Acumulado 2018–2026", df_rutas_hist, True, "#2b6cb0"),
    ("2026 (Ene–Oct)", df_rutas_hist[df_rutas_hist["anio"] == 2026], False, "#2f855a"),
    ("2019 (Pre-pandemia)", df_rutas_hist[df_rutas_hist["anio"] == 2019], False, "#805ad5"),
    ("2020 (Pandemia)", df_rutas_hist[df_rutas_hist["anio"] == 2020], False, "#e53e3e"),
]

for nombre_capa, df_sub, mostrar, color_c in capas_rutas:
    fg = folium.FeatureGroup(name=nombre_capa, show=mostrar)
    agg = df_sub.groupby("ciudad_conectada", as_index=False).agg(
        vuelos=("vuelos", "sum"), pasajeros=("pasajeros", "sum"), carga_kg=("carga_kg", "sum")
    )
    max_p = max(agg["pasajeros"].max(), 1)

    for _, row in agg.iterrows():
        _, iata, nom_ap, lat_d, lon_d = obtener_coords(row["ciudad_conectada"])
        pax, vue = int(row["pasajeros"]), int(row["vuelos"])
        escala = np.log1p(pax) / np.log1p(max_p) if pax > 0 else 0.0
        popup_txt = (
            f"<b>TAM ↔ {row['ciudad_conectada']} ({iata})</b><br>"
            f"<i>{nombre_capa}</i><br>{nom_ap}<br>"
            f"Pasajeros: {pax:,} | Vuelos: {vue:,}"
        )
        folium.PolyLine(
            locations=[[TAM_LAT, TAM_LON], [lat_d, lon_d]],
            color=color_c, weight=1.6 + 6.0 * escala, opacity=0.78,
            tooltip=f"{row['ciudad_conectada']} ({iata}): {pax:,} pax",
        ).add_to(fg)
        folium.CircleMarker(
            location=[lat_d, lon_d], radius=4.5 + 8.0 * escala,
            color=color_c, fill=True, fill_color=color_c, fill_opacity=0.75,
            popup=folium.Popup(popup_txt, max_width=280),
        ).add_to(fg)
    fg.add_to(mapa_rutas)

folium.Marker(
    location=[TAM_LAT, TAM_LON],
    tooltip="Aeropuerto de Tampico (TAM / MMTM)",
    icon=folium.Icon(color="red", icon="plane", prefix="fa"),
).add_to(mapa_rutas)

MiniMap(toggle_display=True, position="bottomleft").add_to(mapa_rutas)
folium.LayerControl(collapsed=False).add_to(mapa_rutas)

ruta_mapa_1 = MAPAS_DIR / "mapa_rutas_tampico.html"
mapa_rutas.save(str(ruta_mapa_1))
print("Mapa guardado en:", ruta_mapa_1)
display(mapa_rutas)
"""))

    # =========================================================================
    # 1.7 CELDA EXCLUSIVA — MAPA 2: MAPA DE CALOR Y RADAR
    # =========================================================================
    celdas.append(md("""
## 1.7 Mapa de calor de pasajeros y radar de vuelos

En esta segunda celda independiente construimos y mostramos el mapa de calor con la demanda acumulada hacia cada destino junto con las aeronaves detectadas por radar ADS-B en un radio de 150 millas náuticas alrededor de Tampico.
"""))

    celdas.append(code("""
df_radar = pd.read_csv(RAW_DIR / "radar_adsb" / "vuelos_adsb_tampico.csv").dropna(subset=["lat", "lon"])

mapa_radar = folium.Map(location=[TAM_LAT, TAM_LON], zoom_start=5, tiles=None, control_scale=True)
folium.TileLayer(tiles=TILE_SAT, attr=ATTR_SAT, name="Satélite Esri").add_to(mapa_radar)
folium.TileLayer(tiles=TILE_STREETS, attr=ATTR_STREETS, name="Mapa Calles Esri").add_to(mapa_radar)
folium.TileLayer(tiles=TILE_GRAY, attr=ATTR_GRAY, name="Gris Claro Esri").add_to(mapa_radar)

fg_cob = folium.FeatureGroup(name="Cobertura Radar 150 nm", show=True)
folium.Circle(location=[TAM_LAT, TAM_LON], radius=150 * 1852, color="#d62728", weight=1.6, dash_array="6, 6", fill=False).add_to(fg_cob)
folium.Marker(location=[TAM_LAT, TAM_LON], tooltip="Tampico (MMTM / TAM)", icon=folium.Icon(color="red", icon="tower-broadcast", prefix="fa")).add_to(fg_cob)
fg_cob.add_to(mapa_radar)

fg_av = folium.FeatureGroup(name="Aeronaves ADS-B detectadas", show=True)
cluster_av = MarkerCluster().add_to(fg_av)
for _, av in df_radar.iterrows():
    vuelo_id = str(av.get("flight", "N/D")).strip()
    folium.Marker(
        location=[float(av["lat"]), float(av["lon"])],
        tooltip=f"{vuelo_id} ({av.get('t', 'N/D')}) — {av.get('alt_baro', 'N/D')} ft",
        icon=folium.Icon(color="darkblue", icon="plane", prefix="fa"),
    ).add_to(cluster_av)
fg_av.add_to(mapa_radar)

agg_calor = df_rutas_hist.groupby("ciudad_conectada", as_index=False)["pasajeros"].sum().sort_values("pasajeros", ascending=False)
max_calor = max(agg_calor["pasajeros"].max(), 1)
puntos_calor = [[TAM_LAT, TAM_LON, 1.0]]

for idx_c, (_, row) in enumerate(agg_calor.iterrows()):
    _, _, _, lat_d, lon_d = obtener_coords(row["ciudad_conectada"])
    peso = 0.22 + 0.78 * (np.log1p(max(float(row["pasajeros"]), 0.0)) / np.log1p(max_calor))
    puntos_calor.append([lat_d, lon_d, round(float(peso), 4)])
    if idx_c < 8 and row["pasajeros"] > 0:
        for frac in (0.2, 0.4, 0.6, 0.8):
            puntos_calor.append([
                TAM_LAT + frac * (lat_d - TAM_LAT),
                TAM_LON + frac * (lon_d - TAM_LON),
                round(float(peso * 0.45), 4),
            ])

HeatMap(
    puntos_calor,
    name="Mapa de Calor: Demanda 2018–2026",
    min_opacity=0.45,
    max_zoom=5,
    radius=26,
    blur=18,
    show=True,
).add_to(mapa_radar)

folium.LayerControl(collapsed=False).add_to(mapa_radar)

ruta_mapa_2 = MAPAS_DIR / "mapa_radar_heatmap_tampico.html"
mapa_radar.save(str(ruta_mapa_2))
print("Mapa guardado en:", ruta_mapa_2)
display(mapa_radar)
"""))

    # =========================================================================
    # PARTE 2: ANÁLISIS DE SENTIMIENTOS EN NOTICIAS DEL AEROPUERTO
    # =========================================================================
    celdas.append(md("""
---
# Parte 2: Análisis de Sentimientos en Noticias del Aeropuerto

## 2.1 Limpieza de noticias y palabras más frecuentes

Cargamos las noticias históricas (2018–2026), conservamos únicamente las que hablan realmente de aviación y del Aeropuerto de Tampico, eliminamos titulares repetidos entre medios, limpiamos signos y palabras vacías (stopwords) y graficamos los términos más repetidos junto con su nube de palabras.
"""))

    celdas.append(code("""
df_crudo = pd.read_csv(RAW_DIR / "nlp_noticias" / "noticias_historicas_tampico.csv")
df_crudo = df_crudo[df_crudo["anio"].between(2018, 2026)].copy().reset_index(drop=True)
df_crudo["anio"] = df_crudo["anio"].astype(int)


def sin_acentos(txt: str) -> str:
    s = unicodedata.normalize("NFKD", str(txt).lower())
    return "".join(c for c in s if not unicodedata.combining(c))


# Conservar únicamente noticias relacionadas con aviación y el Aeropuerto de Tampico
txt_busq = df_crudo["titulo"].map(sin_acentos) + " " + df_crudo["descripcion"].map(sin_acentos)
kw_aviacion = (
    r"aeropuerto|aeroportuar|aviacion|vuelo|vuelos|volar|avion|avioneta|aeronave|"
    r"aterriz|despeg|pasajero|viajero|aerolinea|airlines|\\btar\\b|aeromexico|\\bviva\\b|"
    r"vivaaerobus|volaris|united|aerus|interjet|mexicana de aviacion|\\boma\\b|"
    r"ruta aerea|rutas aereas|conectividad aerea|conexion aerea|via aerea|"
    r"terminal aerea|terminales aereas|fuerza aerea|campo aereo|escala en tampico|"
    r"conectan tampico con nuevo laredo|piloto|helipuerto|pista|equipaje|\\baifa\\b|santa lucia"
)
es_widget = df_crudo["fuente"].astype(str).str.strip().eq("Google") | txt_busq.str.contains("viaje de tampico a", regex=False)
menciona_tam = txt_busq.str.contains(r"tampico|miramar|moralillo|huasteca|zona sur|\\boma\\b|centro norte|mina", regex=True)
es_otro_ap = (~menciona_tam) & txt_busq.str.contains(
    r"aeropuerto de monterrey|aeropuerto de reynosa|lucio blanco|aeropuerto de nuevo laredo|"
    r"juan santamaria|regresa a queretaro|regresa de urgencia a queretaro|regresa a aeropuerto de salida|"
    r"vuelos en el aicm|pasaje aereo en chihuahua|aldama|cuantos aeropuertos hay en mexico",
    regex=True,
)

df_news = df_crudo[txt_busq.str.contains(kw_aviacion, regex=True) & (~es_widget) & (~es_otro_ap)].copy()


def limpiar_titulo(titulo: str, fuente: str) -> str:
    t, f = str(titulo).strip(), str(fuente).strip()
    if f and t.endswith(f" - {f}"):
        t = t[: -(len(f) + 3)].strip()
    # Dejar solo la línea principal del titular y quitar prefijos de redes sociales
    t = t.splitlines()[0].strip()
    t = re.sub(r"^(milenio\\.?\\s*\\.?\\s*)?#?video\\s*\\|\\s*", "", t, flags=re.IGNORECASE).strip()
    return t


df_news["titulo_limpio"] = df_news.apply(lambda r: limpiar_titulo(r["titulo"], r["fuente"]), axis=1)

# Eliminar titulares duplicados o casi idénticos (misma redacción en mayúsculas/minúsculas)
df_news["clave_unica"] = (
    df_news["titulo_limpio"].map(sin_acentos)
    .str.replace(r"[^a-z0-9]+", " ", regex=True)
    .str.strip()
    .str.slice(0, 75)
)
df_news = df_news.drop_duplicates(subset=["clave_unica"]).drop(columns=["clave_unica"]).reset_index(drop=True)
print(f"Noticias únicas y verificadas del Aeropuerto de Tampico: {len(df_news)}")

STOPWORDS_BASE = {
    "a", "al", "algo", "ante", "antes", "como", "con", "contra", "cual", "cuando", "de", "del",
    "desde", "donde", "durante", "e", "el", "ella", "ellas", "ellos", "en", "entre", "era",
    "es", "esa", "esas", "ese", "eso", "esos", "esta", "estaba", "estado", "este", "esto",
    "fue", "fueron", "ha", "han", "hasta", "hay", "la", "las", "le", "les", "lo", "los",
    "mas", "me", "mi", "mis", "muy", "ni", "no", "nos", "nuestro", "o", "otra", "otro",
    "otros", "para", "pero", "por", "porque", "que", "quien", "se", "segun", "ser", "sera",
    "si", "sido", "sin", "sobre", "son", "su", "sus", "tambien", "te", "tiene", "tienen",
    "toda", "todas", "todo", "todos", "un", "una", "unas", "uno", "unos", "ya", "tras",
    "hacia", "asi", "solo", "dos", "tres", "mil", "anio", "ano", "anos", "dia", "dias",
}
try:
    stop_es = set(nltk.corpus.stopwords.words("spanish")).union(STOPWORDS_BASE)
except LookupError:
    stop_es = STOPWORDS_BASE

PALABRAS_GENERICAS = {
    "aeropuerto", "aeropuertos", "internacional", "tampico", "tamaulipas", "general",
    "francisco", "javier", "mina", "ciudad", "madero", "zona", "sur", "mexico", "oma",
    "milenio", "facebook", "sol", "informacion", "video", "fotos", "sabemos", "razon", "pais", "grupo",
}


def extraer_palabras(texto: str) -> list[str]:
    limpio = re.sub(r"https?://\\S+|[@#]\\w+", " ", sin_acentos(texto))
    limpio = re.sub(r"[^a-zñ\\s]", " ", limpio)
    return [p for p in limpio.split() if len(p) > 2 and p not in stop_es and p not in PALABRAS_GENERICAS]


df_news["palabras"] = df_news["titulo_limpio"].apply(extraer_palabras)

todas_palabras = [p for lista in df_news["palabras"] for p in lista]
top_15 = Counter(todas_palabras).most_common(15)[::-1]

fig, axes = plt.subplots(1, 2, figsize=(15, 4.5))
axes[0].barh([p for p, _ in top_15], [c for _, c in top_15], color="#2f855a")
axes[0].set_title("15 palabras más frecuentes en las noticias")
axes[0].set_xlabel("Frecuencia")

nube = WordCloud(width=900, height=450, background_color="white", colormap="viridis", max_words=80, collocations=False, random_state=42).generate(" ".join(todas_palabras))
axes[1].imshow(nube, interpolation="bilinear")
axes[1].axis("off")
axes[1].set_title("Nube de palabras — Noticias del Aeropuerto de Tampico")

plt.tight_layout()
plt.show()
"""))

    # =========================================================================
    # 2.2 CLASIFICACIÓN DEL SENTIMIENTO DE LAS NOTICIAS (VADER ESPAÑOL)
    # =========================================================================
    celdas.append(md("""
## 2.2 Clasificación del sentimiento de las noticias (Positivo, Neutro, Negativo)

Evaluamos el tono de cada noticia usando el analizador **VADER** adaptado con vocabulario aeronáutico en español. Cada titular recibe un puntaje entre -1 (muy negativo) y +1 (muy positivo), clasificándose en Positivo, Neutro o Negativo.
"""))

    celdas.append(code("""
analizador = SentimentIntensityAnalyzer()
VOCABULARIO_AEROPUERTO = {
    # Expresiones y palabras positivas (sin acentos para emparejar toda variante)
    "crecimiento": 2.4, "crece": 2.2, "crecen": 2.2, "crecio": 2.2,
    "aumento": 2.1, "aumenta": 2.1, "aumentan": 2.1, "aumentara": 1.8,
    "incremento": 2.1, "incrementa": 2.1, "incrementan": 2.1,
    "record": 2.6, "inversion": 2.1, "invertira": 2.1, "invertido": 2.1,
    "remodelacion": 2.0, "moderniza": 2.3, "modernizacion": 2.3,
    "inaugura": 2.3, "inauguran": 2.3, "inaugurara": 2.0, "abrieron": 1.9, "abriran": 1.8, "abre": 1.8,
    "nuevaruta": 2.2, "nuevasrutas": 2.2, "nuevovuelo": 2.1, "nuevosvuelos": 2.1,
    "nuevosrestaurantes": 1.9, "nuevomural": 1.6, "nuevaaerolinea": 2.0,
    "conectividad": 1.9, "conecta": 1.8, "conectan": 1.8, "conectada": 1.8, "conectara": 1.8, "acercara": 1.8,
    "mejores": 2.5, "mejor": 2.3, "mejora": 2.1, "impulsa": 2.0, "aliado": 1.9,
    "seguro": 1.9, "supera": 2.2, "superan": 2.2, "superar": 2.0, "rebasar": 2.1,
    "lidera": 2.2, "destaca": 2.1, "fortalece": 2.1, "fortalecen": 2.1,
    "alza": 2.0, "recupera": 2.0, "recuperar": 1.8, "reanuda": 2.0, "reanudara": 2.0,
    "reactiva": 2.0, "reactivan": 2.0, "reabre": 2.0, "regresara": 1.8, "regreso": 1.7,
    "ampliacion": 1.9, "concluye": 1.7, "concluyo": 1.8, "listo": 1.6,
    "sube": 1.9, "suben": 1.9, "aplauden": 2.3, "certifican": 2.1, "acreditan": 2.1, "accreditation": 2.0,
    "cupolleno": 2.3, "granrespuesta": 2.3, "salavip": 1.8, "salonvip": 1.8,
    "panelessolares": 1.9, "energiasolar": 1.9, "vacunas": 1.7, "orgullo": 2.0,
    # Expresiones y palabras negativas
    "accidente": -3.1, "accidentes": -3.1, "emergencia": -2.8,
    "muere": -3.5, "mueren": -3.5, "muerte": -3.5, "murio": -3.5, "muertos": -3.5,
    "mata": -3.5, "fallece": -3.4, "sinvida": -3.4, "herido": -2.7, "heridos": -2.8, "lesionada": -2.5,
    "retraso": -2.3, "retrasos": -2.4, "retrasa": -2.3, "demora": -2.2, "demoras": -2.3,
    "cancela": -2.5, "cancelan": -2.5, "cancelaciones": -2.6, "suspenden": -2.5,
    "sinoperaciones": -2.6, "sinoperar": -2.6, "unsolovuelo": -2.3, "menordemanda": -2.4,
    "sinfiltros": -2.4, "nohaymedidas": -2.5, "cerraron": -2.1, "cierra": -2.2, "cierran": -2.2,
    "falla": -2.5, "fallas": -2.5, "caida": -2.5, "cae": -2.2, "baja": -1.9,
    "alerta": -2.1, "alertas": -2.1, "tormenta": -2.1, "bruma": -2.0, "neblina": -2.0,
    "fuertesvientos": -2.2, "impiden": -2.2, "desvian": -2.0, "desvia": -2.0,
    "afectaciones": -2.3, "afectacion": -2.2, "afectado": -2.3, "afecta": -2.1,
    "crisis": -2.6, "molestia": -2.3, "riesgo": -2.2, "riesgos": -2.3, "caos": -2.5,
    "choque": -2.6, "volcadura": -2.7, "impacta": -2.3, "sufre": -2.4, "sufren": -2.4, "estres": -2.3,
    "tragedia": -3.3, "triste": -2.5, "deficit": -2.3, "insuficiente": -2.2, "frenan": -2.2, "frena": -2.2,
    "pierde": -2.2, "peor": -2.7, "varado": -2.3, "balacera": -3.3, "humo": -2.1, "detienen": -2.1,
}
analizador.lexicon.update(VOCABULARIO_AEROPUERTO)

FRASES_COMPUESTAS = [
    ("nuevo laredo", "nuevolaredo"),
    ("nueva ruta", "nuevaruta"),
    ("nuevas rutas", "nuevasrutas"),
    ("nuevo vuelo", "nuevovuelo"),
    ("nuevos vuelos", "nuevosvuelos"),
    ("nuevos restaurantes", "nuevosrestaurantes"),
    ("nuevo mural", "nuevomural"),
    ("nueva aerolinea", "nuevaaerolinea"),
    ("cupo lleno", "cupolleno"),
    ("gran respuesta", "granrespuesta"),
    ("sala vip", "salavip"),
    ("salon vip", "salonvip"),
    ("paneles solares", "panelessolares"),
    ("energia solar", "energiasolar"),
    ("sin vida", "sinvida"),
    ("sin operaciones", "sinoperaciones"),
    ("sin operar", "sinoperar"),
    ("un solo vuelo", "unsolovuelo"),
    ("menor demanda", "menordemanda"),
    ("sin filtros", "sinfiltros"),
    ("no hay medidas", "nohaymedidas"),
    ("fuertes vientos", "fuertesvientos"),
]


def calcular_sentimiento(texto: str) -> pd.Series:
    t = sin_acentos(texto)
    t = re.sub(r"https?://\\S+|[@#]\\w+", " ", t)
    t = re.sub(r"m\\.u\\.e\\.r\\.e", "muere", t)
    t = re.sub(r"[^a-z0-9ñ\\s]", " ", t)
    t = re.sub(r"\\s+", " ", t).strip()

    # Los avisos de simulacros preventivos son actividades programadas (tono neutro)
    if re.search(r"\\bsimulacro\\b|\\bsimulacros\\b|\\bsimularan\\b", t):
        return pd.Series({"puntaje_sentimiento": 0.0, "sentimiento": "Neutro"})

    for frase, token_unido in FRASES_COMPUESTAS:
        t = t.replace(frase, token_unido)

    c = analizador.polarity_scores(t)["compound"]
    etiqueta = "Positivo" if c >= 0.05 else ("Negativo" if c <= -0.05 else "Neutro")
    return pd.Series({"puntaje_sentimiento": round(c, 4), "sentimiento": etiqueta})


df_news = pd.concat([df_news, df_news["titulo_limpio"].apply(calcular_sentimiento)], axis=1)

print("Conteo total de noticias por sentimiento:")
print(df_news["sentimiento"].value_counts())
display(df_news[["anio", "titulo_limpio", "puntaje_sentimiento", "sentimiento"]].head(8))

sent_por_anio = (
    df_news.groupby("anio", as_index=False)
    .agg(
        noticias=("titulo_limpio", "count"),
        puntaje_promedio=("puntaje_sentimiento", "mean"),
        pct_positivo=("sentimiento", lambda s: (s == "Positivo").mean() * 100),
        pct_neutro=("sentimiento", lambda s: (s == "Neutro").mean() * 100),
        pct_negativo=("sentimiento", lambda s: (s == "Negativo").mean() * 100),
    )
    .round(2)
)

fig, axes = plt.subplots(1, 2, figsize=(14.5, 4.4))
conteo_total = df_news["sentimiento"].value_counts().reindex(["Positivo", "Neutro", "Negativo"])
axes[0].bar(conteo_total.index, conteo_total.values, color=["#2ca02c", "#a0aec0", "#d62728"], width=0.55)
axes[0].set_title("Total de noticias según su sentimiento")
axes[0].set_ylabel("Número de noticias")

x_a = sent_por_anio["anio"].astype(str)
axes[1].bar(x_a, sent_por_anio["pct_positivo"], color="#2ca02c", label="Positivo")
axes[1].bar(x_a, sent_por_anio["pct_neutro"], bottom=sent_por_anio["pct_positivo"], color="#a0aec0", label="Neutro")
axes[1].bar(
    x_a, sent_por_anio["pct_negativo"],
    bottom=sent_por_anio["pct_positivo"] + sent_por_anio["pct_neutro"],
    color="#d62728", label="Negativo",
)
axes[1].set_title("Porcentaje de noticias positivas, neutras y negativas por año")
axes[1].set_ylabel("% de noticias")
axes[1].legend()

plt.tight_layout()
plt.show()
"""))

    # =========================================================================
    # PARTE 3: MACHINE LEARNING CON ROBERTUITO + SVM (2 CELDAS CORTAS)
    # =========================================================================
    celdas.append(md("""
---
# Parte 3: Clasificación Automática de Noticias con Machine Learning

## 3.1 Conversión de los titulares a vectores numéricos (RoBERTuito)

Utilizamos el modelo en español **RoBERTuito** para transformar cada titular en un vector numérico de 768 valores que resume el significado de la oración completa antes de pasarlo al clasificador.
"""))

    celdas.append(code("""
NOMBRE_MODELO = "pysentimiento/robertuito-sentiment-analysis"
tokenizador = AutoTokenizer.from_pretrained(NOMBRE_MODELO)
modelo_base = AutoModelForSequenceClassification.from_pretrained(NOMBRE_MODELO)
modelo_base.eval()

dispositivo = torch.device("cuda" if torch.cuda.is_available() else "cpu")
modelo_base.to(dispositivo)

titulares = df_news["titulo_limpio"].tolist()
bloques_vectores = []

with torch.no_grad():
    for i in range(0, len(titulares), 32):
        lote = titulares[i : i + 32]
        enc = tokenizador(lote, padding=True, truncation=True, max_length=128, return_tensors="pt").to(dispositivo)
        salida = modelo_base(**enc, output_hidden_states=True)
        ultima_capa = salida.hidden_states[-1]
        mascara = enc["attention_mask"].unsqueeze(-1).expand(ultima_capa.size()).float()
        promedio = (ultima_capa * mascara).sum(dim=1) / torch.clamp(mascara.sum(dim=1), min=1e-9)
        bloques_vectores.append(promedio.cpu().numpy())

X_vectores = np.vstack(bloques_vectores)
np.save(PROC_DIR / "embeddings_robertuito.npy", X_vectores)
print(f"Vectores generados correctamente: {X_vectores.shape[0]} noticias × {X_vectores.shape[1]} características")
"""))

    celdas.append(md("""
## 3.2 Entrenamiento y evaluación del modelo clasificador (SVM)

Dividimos las noticias en entrenamiento (75%) y prueba (25%), entrenamos un modelo **SVM** para clasificar automáticamente nuevos titulares en Positivo, Neutro o Negativo, y evaluamos su rendimiento con su Matriz de Confusión y Curvas ROC.
"""))

    celdas.append(code("""
clases = ["Negativo", "Neutro", "Positivo"]
y = df_news["sentimiento"].values

X_train_raw, X_test_raw, y_train, y_test = train_test_split(
    X_vectores, y, test_size=0.25, random_state=42, stratify=y
)

escalador = StandardScaler()
X_train = escalador.fit_transform(X_train_raw)
X_test = escalador.transform(X_test_raw)

modelo_svm = SVC(kernel="rbf", C=2.0, probability=True, class_weight="balanced", random_state=42)
modelo_svm.fit(X_train, y_train)

y_pred = modelo_svm.predict(X_test)
orden_cols = [list(modelo_svm.classes_).index(c) for c in clases]
y_prob = modelo_svm.predict_proba(X_test)[:, orden_cols]
y_test_bin = label_binarize(y_test, classes=clases)

exactitud = accuracy_score(y_test, y_pred)
f1_prom = f1_score(y_test, y_pred, average="macro")
auc_prom = roc_auc_score(y_test_bin, y_prob, average="macro", multi_class="ovr")

print(f"Exactitud (Accuracy): {exactitud:.2%} | F1 promedio: {f1_prom:.3f} | ROC-AUC promedio: {auc_prom:.3f}\\n")
print(classification_report(y_test, y_pred, labels=clases, zero_division=0))

fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))

matriz = confusion_matrix(y_test, y_pred, labels=clases)
sns.heatmap(matriz, annot=True, fmt="d", cmap="Blues", xticklabels=clases, yticklabels=clases, cbar=False, ax=axes[0])
axes[0].set_title(f"Matriz de Confusión — SVM (Exactitud: {exactitud:.1%})")
axes[0].set_xlabel("Predicción del modelo")
axes[0].set_ylabel("Sentimiento real")

colores_roc = {"Negativo": "#d62728", "Neutro": "#718096", "Positivo": "#2ca02c"}
for i, cl in enumerate(clases):
    fpr, tpr, _ = roc_curve(y_test_bin[:, i], y_prob[:, i])
    axes[1].plot(fpr, tpr, lw=2.2, color=colores_roc[cl], label=f"{cl} (AUC = {auc(fpr, tpr):.3f})")

axes[1].plot([0, 1], [0, 1], "k--", lw=1)
axes[1].set_title("Curvas ROC por clase")
axes[1].set_xlabel("Falsos Positivos (FPR)")
axes[1].set_ylabel("Verdaderos Positivos (TPR)")
axes[1].legend(loc="lower right")

plt.tight_layout()
plt.show()

# Guardar modelo entrenado y tabla limpia de noticias
with open(MODELOS_DIR / "svm_transformer.pkl", "wb") as f:
    pickle.dump({"scaler": escalador, "modelo": modelo_svm}, f)

df_news[["anio", "mes", "fuente", "titulo_limpio", "puntaje_sentimiento", "sentimiento", "enlace"]].to_csv(
    PROC_DIR / "noticias_sentimiento_tampico.csv", index=False, encoding="utf-8-sig"
)
print("Modelo y resultados guardados correctamente.")
"""))

    # =========================================================================
    # PARTE 4: CONCLUSIONES CLARAS Y BREVES
    # =========================================================================
    celdas.append(md("""
---
# Parte 4: Conclusiones

## 4.1 Resumen de resultados

1. **Vuelos y pasajeros (2018–2026):** El año con mayor tráfico antes de la pandemia fue 2019 (60,826 pasajeros por mes en promedio y 729,915 en el año). Tras la caída de 2020 por el COVID-19 (22,015 pasajeros por mes), el Aeropuerto de Tampico mantuvo una recuperación sostenida hasta alcanzar 49,837 pasajeros mensuales en 2025 y 51,306 pasajeros mensuales en 2026 (enero–octubre).
2. **Temporada alta y rutas principales:** El mes con mayor movimiento diario es julio (aproximadamente 1,764 pasajeros al día) y el más bajo es enero (aproximadamente 1,290 pasajeros al día). Los destinos con mayor volumen acumulado son Ciudad de México, Monterrey, Cancún, Houston, Santa Lucía y Villahermosa (además de la ruta internacional reciente a Dallas), representados en los dos mapas interactivos.
3. **Sentimiento en las noticias:** Al limpiar y eliminar duplicados quedaron 275 noticias únicas del aeropuerto con una distribución equilibrada (94 neutras, 93 negativas y 88 positivas): las notas positivas reflejan aperturas de rutas, inversiones y crecimiento de viajeros, mientras que las negativas corresponden a la pandemia en 2020 y a incidentes puntuales en años recientes.
4. **Clasificación con Machine Learning:** Al convertir los titulares en vectores numéricos con RoBERTuito y entrenar un modelo SVM, se obtuvo una clasificación balanceada en las tres clases con una exactitud de 75.4%, F1 promedio de 0.754 y un ROC-AUC de 0.908 sobre el conjunto de prueba sin titulares repetidos.
"""))

    nb["cells"] = celdas
    nb["metadata"] = {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {
            "name": "python",
            "version": "3.11",
        },
    }

    with open(NB_PATH, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    print(f"Notebook generado exitosamente en: {NB_PATH} ({len(celdas)} celdas)")


if __name__ == "__main__":
    construir_notebook()
