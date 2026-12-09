"""
Generador del Manual Técnico del proyecto AeroTAM 360 en formato PDF (13 páginas).
Combina datos reales de AFAC, SASE 2026 y telemetría operativa, genera gráficas
con matplotlib/seaborn y compila HTML+CSS+SVG a PDF con navegador headless.
"""

from __future__ import annotations

import base64
import html
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT_DIR / "datos" / "processed"
RAW_DIR = ROOT_DIR / "datos" / "raw"
ASSETS_DIR = Path(__file__).resolve().parent / "assets_manual"
OUT_PDF = ROOT_DIR / "Manual_Tecnico_AeroTAM_360.pdf"

sys.path.insert(0, str(ROOT_DIR))
import asistente_ia as ai


def _b64_archivo(ruta: Path, mime: str) -> str:
    raw = ruta.read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _b64_figura(fig: plt.Figure, facecolor: str = "#ffffff") -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=210, bbox_inches="tight", facecolor=facecolor)
    plt.close(fig)
    buf.seek(0)
    return f"data:image/png;base64,{base64.b64encode(buf.read()).decode('ascii')}"


def _grafica_top_destinos_2026(df_r26: pd.DataFrame) -> str:
    top = (
        df_r26.groupby("Ciudad_Conectada", as_index=False)["Pasajeros"]
        .sum()
        .sort_values("Pasajeros", ascending=False)
        .head(8)
        .iloc[::-1]
    )
    fig, ax = plt.subplots(figsize=(5.2, 3.3))
    colores = ["#0f766e" if i >= len(top) - 2 else "#14b8a6" for i in range(len(top))]
    bars = ax.barh(top["Ciudad_Conectada"].str.title(), top["Pasajeros"], color=colores, height=0.66)
    ax.set_title("Top 8 Destinos de Tampico (Ene-Oct 2026)", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    ax.set_xlabel("Pasajeros acumulados", fontsize=8.5, color="#475569")
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K" if x >= 1000 else f"{int(x)}"))
    ax.tick_params(axis="both", labelsize=8, colors="#334155")
    ax.set_xlim(0, top["Pasajeros"].max() * 1.24)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines[["top", "right"]].set_visible(False)
    for b in bars:
        w = b.get_width()
        ax.text(w + top["Pasajeros"].max() * 0.02, b.get_y() + b.get_height() / 2, f"{int(w):,}", va="center", fontsize=7.8, fontweight="bold", color="#0f172a")
    fig.tight_layout()
    return _b64_figura(fig)


def _grafica_evolucion_anual_tam(df_mensual: pd.DataFrame) -> str:
    anual = (
        df_mensual.groupby("anio", as_index=False)["pasajeros"]
        .sum()
        .sort_values("anio")
    )
    fig, ax = plt.subplots(figsize=(5.2, 3.3))
    colores = []
    for a in anual["anio"]:
        if a == 2020:
            colores.append("#ef4444")
        elif a == 2026:
            colores.append("#0284c7")
        else:
            colores.append("#0f766e")
    bars = ax.bar(anual["anio"].astype(str), anual["pasajeros"] / 1000.0, color=colores, width=0.62)
    ax.set_title("Evolución Anual de Pasajeros en TAM (Miles)", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    ax.set_ylabel("Miles de pasajeros", fontsize=8.5, color="#475569")
    ax.tick_params(axis="both", labelsize=8, colors="#334155")
    ax.set_ylim(0, (anual["pasajeros"].max() / 1000.0) * 1.18)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines[["top", "right"]].set_visible(False)
    for idx, b in enumerate(bars):
        h = b.get_height()
        etiq = f"{h:.0f}K*" if int(anual.iloc[idx]["anio"]) == 2026 else f"{h:.0f}K"
        ax.text(b.get_x() + b.get_width() / 2, h + 14, etiq, ha="center", fontsize=7.5, fontweight="bold", color="#0f172a")
    ax.text(0.99, 0.94, "*2026 parcial (Ene-Oct)", transform=ax.transAxes, ha="right", fontsize=7.5, color="#0284c7", fontweight="bold")
    fig.tight_layout()
    return _b64_figura(fig)


def _grafica_telemetria(df_tel: pd.DataFrame) -> str:
    plt.style.use("dark_background")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.2), facecolor="#0b1528")
    for ax in (ax1, ax2):
        ax.set_facecolor("#111f38")
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines["left"].set_color("#334155")
        ax.spines["bottom"].set_color("#334155")
        ax.tick_params(colors="#cbd5e1", labelsize=8)
        ax.grid(axis="y", linestyle="--", alpha=0.22, color="#94a3b8")

    conteo = df_tel["modulo"].value_counts()
    mods_cortos = [m.replace(" (Streaming)", "").replace(" METAR / TAF", "") for m in conteo.index]
    b1 = ax1.bar(mods_cortos, conteo.values, color=["#0ea5e9", "#10b981", "#38bdf8", "#8b5cf6"][: len(conteo)], width=0.55)
    ax1.set_title("Eventos Registrados por Módulo", fontsize=10, fontweight="bold", color="#f8fafc", pad=10)
    ax1.set_ylim(0, max(conteo.values) * 1.25)
    ax1.tick_params(axis="x", rotation=12)
    for b in b1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.15, f"{int(b.get_height())}", ha="center", fontsize=8, fontweight="bold", color="#f8fafc")

    lat_mod = df_tel.groupby("modulo")["latencia_seg"].mean().reindex(conteo.index)
    b2 = ax2.bar(mods_cortos, lat_mod.values, color=["#8b5cf6", "#0ea5e9", "#10b981", "#f59e0b"][: len(lat_mod)], width=0.55)
    ax2.set_title("Latencia Promedio por Módulo (seg)", fontsize=10, fontweight="bold", color="#f8fafc", pad=10)
    ax2.set_ylim(0, max(lat_mod.values) * 1.28)
    ax2.tick_params(axis="x", rotation=12)
    for b in b2:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.12, f"{b.get_height():.2f}s", ha="center", fontsize=8, fontweight="bold", color="#f8fafc")

    fig.tight_layout(pad=1.3)
    out = _b64_figura(fig, facecolor="#0b1528")
    plt.style.use("default")
    return out


def _svg_arquitectura() -> str:
    return """
    <svg viewBox="0 0 760 365" width="100%" style="display:block; margin:8px 0 10px 0;" xmlns="http://www.w3.org/2000/svg">
      <rect x="2" y="2" width="756" height="361" rx="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>
      <defs>
        <marker id="arrTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569"/>
        </marker>
      </defs>

      <!-- Capa 1 -->
      <text x="18" y="25" font-size="11.5" font-weight="700" fill="#0f766e">1.-</text>
      <rect x="130" y="12" width="500" height="54" rx="8" fill="#ffffff" stroke="#64748b" stroke-width="1.4"/>
      <text x="380" y="28" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">Entradas del Usuario, APIs Externas y Fuentes AFAC</text>
      <text x="380" y="43" text-anchor="middle" font-size="8.6" fill="#334155">Filtros anuales y 2026 · Consultas chat · APIs FlightRadar24 / adsb.fi / OpenSky y NOAA (METAR/TAF)</text>
      <text x="380" y="57" text-anchor="middle" font-size="8.6" fill="#475569">Configuración (.env): GEMINI_API_KEY · Datos CSV/Excel AFAC (2006-2026) y SASE Octubre 2026</text>

      <line x1="380" y1="66" x2="380" y2="82" stroke="#475569" stroke-width="1.5" marker-end="url(#arrTeal)"/>

      <!-- Capa 2 -->
      <text x="18" y="100" font-size="11.5" font-weight="700" fill="#0f766e">2.-</text>
      <rect x="65" y="84" width="630" height="54" rx="8" fill="#ecfeff" stroke="#0891b2" stroke-width="1.5"/>
      <text x="380" y="100" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">Capa Web Reactiva en Shiny for Python (app.py + ESTILOS_CSS + RADAR_LIVE_JS)</text>
      <text x="380" y="115" text-anchor="middle" font-size="8.6" fill="#1e293b">Navegación ui.page_navbar en 6 pestañas · @reactive.calc compartidos · @chat_asistente.on_user_submit</text>
      <text x="380" y="129" text-anchor="middle" font-size="8.6" fill="#334155">Streaming WebSocket (radar_update) · Controles Leaflet en cliente (encuadrarVuelos / limpiarEstelas)</text>

      <!-- Flechas hacia módulos -->
      <line x1="160" y1="138" x2="160" y2="162" stroke="#475569" stroke-width="1.4" marker-end="url(#arrTeal)"/>
      <line x1="380" y1="138" x2="380" y2="162" stroke="#475569" stroke-width="1.4" marker-end="url(#arrTeal)"/>
      <line x1="600" y1="138" x2="600" y2="162" stroke="#475569" stroke-width="1.4" marker-end="url(#arrTeal)"/>
      <text x="18" y="156" font-size="11.5" font-weight="700" fill="#0f766e">3.- Módulos</text>

      <!-- Ruta A -->
      <rect x="30" y="166" width="222" height="114" rx="8" fill="#ffffff" stroke="#0284c7" stroke-width="1.6"/>
      <rect x="30" y="166" width="222" height="24" rx="8" fill="#0284c7"/>
      <rect x="30" y="180" width="222" height="10" fill="#0284c7"/>
      <text x="141" y="182" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">RUTA A: Analítica AFAC y Mapas</text>
      <text x="42" y="205" font-size="8.8" font-weight="700" fill="#0f172a">app.py (pandas + seaborn + folium)</text>
      <text x="42" y="220" font-size="8.2" fill="#334155">• Serie AFAC 2018-2026 y serie 2006-2026</text>
      <text x="42" y="234" font-size="8.2" fill="#334155">• Estacionalidad (con/sin 2020) y heatmap</text>
      <text x="42" y="248" font-size="8.2" fill="#334155">• Operación 2026 por servicio y sentido</text>
      <text x="42" y="262" font-size="8.2" fill="#334155">• Mapa dinámico 2026 e histórico HTML</text>

      <!-- Ruta B -->
      <rect x="269" y="166" width="222" height="114" rx="8" fill="#ffffff" stroke="#059669" stroke-width="1.6"/>
      <rect x="269" y="166" width="222" height="24" rx="8" fill="#059669"/>
      <rect x="269" y="180" width="222" height="10" fill="#059669"/>
      <text x="380" y="182" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">RUTA B: Radar Streaming y Clima</text>
      <text x="281" y="205" font-size="8.8" font-weight="700" fill="#0f172a">asyncio.to_thread / asyncio.gather</text>
      <text x="281" y="220" font-size="8.2" fill="#334155">• Cascada: FR24 -> adsb.fi -> OpenSky -> CSV</text>
      <text x="281" y="234" font-size="8.2" fill="#334155">• Cruce IATA con catálogo OurAirports (110)</text>
      <text x="281" y="248" font-size="8.2" fill="#334155">• Itinerario programado de llegadas/salidas</text>
      <text x="281" y="262" font-size="8.2" fill="#334155">• METAR 24h y TAF NOAA + alerta VFR/IFR</text>

      <!-- Ruta C -->
      <rect x="508" y="166" width="222" height="114" rx="8" fill="#ffffff" stroke="#7c3aed" stroke-width="1.6"/>
      <rect x="508" y="166" width="222" height="24" rx="8" fill="#7c3aed"/>
      <rect x="508" y="180" width="222" height="10" fill="#7c3aed"/>
      <text x="619" y="182" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">RUTA C: Asistente IA y Telemetría</text>
      <text x="520" y="205" font-size="8.8" font-weight="700" fill="#0f172a">asistente_ia.py + telemetria_tampico.csv</text>
      <text x="520" y="220" font-size="8.2" fill="#334155">• Gemini Interactions API (3.5 Flash-Lite / 4)</text>
      <text x="520" y="234" font-size="8.2" fill="#334155">• 8 herramientas reales (Function Calling)</text>
      <text x="520" y="248" font-size="8.2" fill="#334155">• Respaldo determinístico local en Pandas</text>
      <text x="520" y="262" font-size="8.2" fill="#334155">• Bitácora CSV con módulo y latencia (s)</text>

      <!-- Convergencia -->
      <line x1="141" y1="280" x2="141" y2="294" stroke="#475569" stroke-width="1.3"/>
      <line x1="380" y1="280" x2="380" y2="294" stroke="#475569" stroke-width="1.3"/>
      <line x1="619" y1="280" x2="619" y2="294" stroke="#475569" stroke-width="1.3"/>
      <line x1="141" y1="294" x2="619" y2="294" stroke="#475569" stroke-width="1.3"/>
      <line x1="380" y1="294" x2="380" y2="306" stroke="#475569" stroke-width="1.4" marker-end="url(#arrTeal)"/>

      <!-- Capa 4 -->
      <text x="18" y="330" font-size="11.5" font-weight="700" fill="#0f766e">4.-</text>
      <rect x="65" y="308" width="630" height="44" rx="8" fill="#0f172a"/>
      <text x="380" y="326" text-anchor="middle" font-size="10.8" font-weight="700" fill="#ffffff">Interfaz Unificada AeroTAM 360 (http://127.0.0.1:8000)</text>
      <text x="380" y="342" text-anchor="middle" font-size="8.6" fill="#cbd5e1">9 gráficas estadísticas · 3 mapas interactivos · Radar streaming en vivo · METAR/TAF · Asistente IA Gemini · Bitácora CSV</text>
    </svg>
    """


def _svg_modelo_datos() -> str:
    return """
    <svg viewBox="0 0 760 198" width="100%" style="display:block; margin:10px 0 12px 0;" xmlns="http://www.w3.org/2000/svg">
      <rect x="2" y="2" width="756" height="194" rx="10" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="1.2"/>
      <defs>
        <marker id="arrER" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
        </marker>
      </defs>

      <!-- Entidad 1 -->
      <rect x="14" y="14" width="224" height="170" rx="8" fill="#ffffff" stroke="#0f766e" stroke-width="1.5"/>
      <rect x="14" y="14" width="224" height="25" rx="8" fill="#0f766e"/>
      <rect x="14" y="29" width="224" height="10" fill="#0f766e"/>
      <text x="126" y="30" text-anchor="middle" font-size="9.3" font-weight="700" fill="#ffffff">Datasets AFAC y SASE (DatosAsistente)</text>
      <text x="24" y="54" font-size="8.2" font-weight="700" fill="#0f172a">tam_mensual <tspan font-weight="400" fill="#475569">(106 filas, 2018-2026)</tspan></text>
      <text x="24" y="68" font-size="8.2" font-weight="700" fill="#0f172a">tam_rutas_hist <tspan font-weight="400" fill="#475569">(120 filas, 29 ciudades)</tspan></text>
      <text x="24" y="82" font-size="8.2" font-weight="700" fill="#0f172a">tam_rutas_2026 <tspan font-weight="400" fill="#475569">(280 filas, 15 activas)</tspan></text>
      <text x="24" y="96" font-size="8.2" font-weight="700" fill="#0f172a">tam_historico <tspan font-weight="400" fill="#475569">(21 años, oct 2006-2026)</tspan></text>
      <text x="24" y="110" font-size="8.2" font-weight="700" fill="#0f172a">aerolineas <tspan font-weight="400" fill="#475569">(19,791 filas, 2016-2026)</tspan></text>
      <text x="24" y="124" font-size="8.2" font-weight="700" fill="#0f172a">sase_rutas / top_ten <tspan font-weight="400" fill="#475569">(24,200 / 40 filas)</tspan></text>
      <line x1="22" y1="138" x2="230" y2="138" stroke="#e2e8f0" stroke-width="1"/>
      <text x="24" y="153" font-size="7.8" fill="#475569">Carga única al arranque del servidor</text>
      <text x="24" y="167" font-size="7.8" fill="#475569">Comparte diccionarios de cobertura</text>

      <line x1="238" y1="98" x2="266" y2="98" stroke="#334155" stroke-width="1.5" marker-end="url(#arrER)"/>
      <text x="252" y="91" text-anchor="middle" font-size="8" font-weight="700" fill="#0f172a">1:N</text>

      <!-- Entidad 2 -->
      <rect x="268" y="14" width="224" height="170" rx="8" fill="#ffffff" stroke="#0284c7" stroke-width="1.5"/>
      <rect x="268" y="14" width="224" height="25" rx="8" fill="#0284c7"/>
      <rect x="268" y="29" width="224" height="10" fill="#0284c7"/>
      <text x="380" y="30" text-anchor="middle" font-size="9.3" font-weight="700" fill="#ffffff">Estado en Vivo y Telemetría (CSV)</text>
      <text x="278" y="54" font-size="8.2" font-weight="700" fill="#0f172a">estado_radar <tspan font-weight="400" fill="#475569">(vuelos[], modo, fuente)</tspan></text>
      <text x="278" y="68" font-size="8.2" font-weight="700" fill="#0f172a">estado_itinerario <tspan font-weight="400" fill="#475569">(llegadas[], salidas[])</tspan></text>
      <text x="278" y="82" font-size="8.2" font-weight="700" fill="#0f172a">estado_metar <tspan font-weight="400" fill="#475569">(temp, wspd, visib, 24h)</tspan></text>
      <text x="278" y="96" font-size="8.2" font-weight="700" fill="#0f172a">estado_taf <tspan font-weight="400" fill="#475569">(bloques[], rawTAF)</tspan></text>
      <text x="278" y="110" font-size="8.2" font-weight="700" fill="#0f172a">timestamp <tspan font-weight="400" fill="#475569">(YYYY-MM-DD HH:MM:SS)</tspan></text>
      <text x="278" y="124" font-size="8.2" font-weight="700" fill="#0f172a">modulo / latencia_seg <tspan font-weight="400" fill="#475569">(auditoría)</tspan></text>
      <line x1="276" y1="138" x2="484" y2="138" stroke="#e2e8f0" stroke-width="1"/>
      <text x="278" y="153" font-size="7.8" fill="#475569">Archivo: datos/processed/telemetria_tampico.csv</text>
      <text x="278" y="167" font-size="7.8" fill="#475569">Respaldo JSON/CSV en datos/raw/</text>

      <line x1="492" y1="98" x2="520" y2="98" stroke="#334155" stroke-width="1.5" marker-end="url(#arrER)"/>
      <text x="506" y="91" text-anchor="middle" font-size="8" font-weight="700" fill="#0f172a">1:1</text>

      <!-- Entidad 3 -->
      <rect x="522" y="14" width="224" height="170" rx="8" fill="#ffffff" stroke="#7c3aed" stroke-width="1.5"/>
      <rect x="522" y="14" width="224" height="25" rx="8" fill="#7c3aed"/>
      <rect x="522" y="29" width="224" height="10" fill="#7c3aed"/>
      <text x="634" y="30" text-anchor="middle" font-size="9.3" font-weight="700" fill="#ffffff">Sesión Conversacional IA (Shiny)</text>
      <text x="532" y="54" font-size="8.2" font-weight="700" fill="#0f172a">chat_asistente <tspan font-weight="400" fill="#475569">(ui.Chat de sesión)</tspan></text>
      <text x="532" y="68" font-size="8.2" font-weight="700" fill="#0f172a">chat_interaction_id <tspan font-weight="400" fill="#475569">(ID multi-turno)</tspan></text>
      <text x="532" y="82" font-size="8.2" font-weight="700" fill="#0f172a">chat_ultima_meta <tspan font-weight="400" fill="#475569">(modo, n_tools, lat)</tspan></text>
      <text x="532" y="96" font-size="8.2" font-weight="700" fill="#0f172a">modelo <tspan font-weight="400" fill="#475569">(gemini-3.5-flash-lite / 4)</tspan></text>
      <text x="532" y="110" font-size="8.2" font-weight="700" fill="#0f172a">tools[] <tspan font-weight="400" fill="#475569">(8 funciones declaradas)</tspan></text>
      <text x="532" y="124" font-size="8.2" font-weight="700" fill="#0f172a">respaldo <tspan font-weight="400" fill="#475569">(responder_local Pandas)</tspan></text>
      <line x1="530" y1="138" x2="738" y2="138" stroke="#e2e8f0" stroke-width="1"/>
      <text x="532" y="153" font-size="7.8" fill="#475569">Clave API cargada desde .env sin exponerla</text>
      <text x="532" y="167" font-size="7.8" fill="#475569">Progreso en vivo vía message_stream_context</text>
    </svg>
    """


def _svg_diagrama_funciones() -> str:
    return """
    <svg viewBox="0 0 760 228" width="100%" style="display:block; margin:10px 0 12px 0;" xmlns="http://www.w3.org/2000/svg">
      <rect x="2" y="2" width="756" height="224" rx="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>
      <rect x="235" y="12" width="290" height="30" rx="15" fill="#0f766e"/>
      <text x="380" y="31" text-anchor="middle" font-size="10.2" font-weight="700" fill="#ffffff">Arranque: app.py (Shiny Core App + UI)</text>

      <line x1="380" y1="42" x2="380" y2="54" stroke="#475569" stroke-width="1.3"/>
      <line x1="104" y1="54" x2="656" y2="54" stroke="#475569" stroke-width="1.3"/>
      <line x1="104" y1="54" x2="104" y2="66" stroke="#475569" stroke-width="1.3"/>
      <line x1="288" y1="54" x2="288" y2="66" stroke="#475569" stroke-width="1.3"/>
      <line x1="472" y1="54" x2="472" y2="66" stroke="#475569" stroke-width="1.3"/>
      <line x1="656" y1="54" x2="656" y2="66" stroke="#475569" stroke-width="1.3"/>

      <!-- Col 1 -->
      <rect x="16" y="66" width="176" height="148" rx="8" fill="#ffffff" stroke="#0284c7" stroke-width="1.4"/>
      <rect x="24" y="73" width="160" height="32" rx="6" fill="#eff6ff" stroke="#bae6fd"/>
      <text x="104" y="87" text-anchor="middle" font-size="8.6" font-weight="700" fill="#0369a1">1. Analítica AFAC y Mapas</text>
      <text x="104" y="99" text-anchor="middle" font-size="7.8" fill="#0284c7">app.py (reactivo + Folium)</text>
      <text x="26" y="122" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• mensual_filtrado()</text>
      <text x="26" y="136" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• plot_anual() / plot_mensual()</text>
      <text x="26" y="150" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• plot_estacionalidad()</text>
      <text x="26" y="164" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• plot_heatmap() / plot_hist_21()</text>
      <text x="26" y="178" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• rutas_2026_op() / plot_rutas()</text>
      <text x="26" y="192" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• mapa_rutas_2026_ui()</text>

      <!-- Col 2 -->
      <rect x="200" y="66" width="176" height="148" rx="8" fill="#ffffff" stroke="#7c3aed" stroke-width="1.4"/>
      <rect x="208" y="73" width="160" height="32" rx="6" fill="#f5f3ff" stroke="#ddd6fe"/>
      <text x="288" y="87" text-anchor="middle" font-size="8.6" font-weight="700" fill="#6d28d9">2. Radar y Clima en Vivo</text>
      <text x="288" y="99" text-anchor="middle" font-size="7.8" fill="#7c3aed">app.py (asyncio + APIs)</text>
      <text x="210" y="122" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• obtener_vuelos_adsb_tampico()</text>
      <text x="210" y="136" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• _normalizar_aeronave()</text>
      <text x="210" y="150" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• obtener_itinerario_tam()</text>
      <text x="210" y="164" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• _stream_radar()</text>
      <text x="210" y="178" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• obtener_metar_24h_mmtm()</text>
      <text x="210" y="192" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• obtener_taf_mmtm() / _clima()</text>

      <!-- Col 3 -->
      <rect x="384" y="66" width="176" height="148" rx="8" fill="#ffffff" stroke="#059669" stroke-width="1.4"/>
      <rect x="392" y="73" width="160" height="32" rx="6" fill="#ecfdf5" stroke="#a7f3d0"/>
      <text x="472" y="87" text-anchor="middle" font-size="8.6" font-weight="700" fill="#047857">3. Asistente IA (Gemini)</text>
      <text x="472" y="99" text-anchor="middle" font-size="7.8" fill="#059669">asistente_ia.py</text>
      <text x="394" y="122" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• cargar_datos_asistente()</text>
      <text x="394" y="136" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• consultar_trafico_tampico()</text>
      <text x="394" y="150" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• consultar_rutas_tampico()</text>
      <text x="394" y="164" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• consultar_aerolineas_mexico()</text>
      <text x="394" y="178" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• consultar_top_rutas_mx_2026()</text>
      <text x="394" y="192" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• consultar_gemini() / local()</text>

      <!-- Col 4 -->
      <rect x="568" y="66" width="176" height="148" rx="8" fill="#ffffff" stroke="#d97706" stroke-width="1.4"/>
      <rect x="576" y="73" width="160" height="32" rx="6" fill="#fffbeb" stroke="#fde68a"/>
      <text x="656" y="87" text-anchor="middle" font-size="8.6" font-weight="700" fill="#b45309">4. Cliente JS y Telemetría</text>
      <text x="656" y="99" text-anchor="middle" font-size="7.8" fill="#d97706">RADAR_LIVE_JS + CSV</text>
      <text x="578" y="122" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• ensureMap() / aplicarUpdate()</text>
      <text x="578" y="136" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• encuadrarVuelos()</text>
      <text x="578" y="150" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• limpiarEstelas()</text>
      <text x="578" y="164" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• mostrarAvisoMapa()</text>
      <text x="578" y="178" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• _on_chat_submit()</text>
      <text x="578" y="192" font-size="8" font-family="Consolas, monospace" fill="#1e293b">• log_evento() / guardar_csv()</text>
    </svg>
    """


def _svg_algoritmo_principal() -> str:
    return """
    <svg viewBox="0 0 760 326" width="100%" style="display:block; margin:10px 0 12px 0;" xmlns="http://www.w3.org/2000/svg">
      <rect x="2" y="2" width="756" height="322" rx="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>
      <defs>
        <marker id="arrAlgo" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
        </marker>
      </defs>

      <!-- INICIO -->
      <rect x="330" y="12" width="100" height="24" rx="12" fill="#ccfbf1" stroke="#0f766e" stroke-width="1.5"/>
      <text x="380" y="28" text-anchor="middle" font-size="9.5" font-weight="700" fill="#0f766e">INICIO</text>
      <line x1="380" y1="36" x2="380" y2="48" stroke="#334155" stroke-width="1.3" marker-end="url(#arrAlgo)"/>

      <!-- PASO 1 -->
      <rect x="85" y="50" width="590" height="36" rx="7" fill="#ffffff" stroke="#0f766e" stroke-width="1.3"/>
      <text x="380" y="65" text-anchor="middle" font-size="9.5" font-weight="700" fill="#0f172a">1. INICIALIZAR datasets AFAC/SASE, catálogo de 110 aeropuertos y clave GEMINI_API_KEY (.env)</text>
      <text x="380" y="78" text-anchor="middle" font-size="8.1" fill="#475569">cargar_datos_asistente() · cargar_catalogo_aeropuertos() · leer_api_key_entorno() · telemetria_tampico.csv</text>
      <line x1="380" y1="86" x2="380" y2="98" stroke="#334155" stroke-width="1.3" marker-end="url(#arrAlgo)"/>

      <!-- PASO 2 -->
      <rect x="115" y="100" width="530" height="34" rx="7" fill="#ffffff" stroke="#0284c7" stroke-width="1.3"/>
      <text x="380" y="114" text-anchor="middle" font-size="9.5" font-weight="700" fill="#0f172a">2. LEVANTAR servidor Shiny Core (app.py) en http://127.0.0.1:8000 (6 pestañas)</text>
      <text x="380" y="127" text-anchor="middle" font-size="8.1" fill="#475569">Inyectar ESTILOS_CSS, Leaflet.js, RADAR_LIVE_JS y estado reactivo de sesión</text>
      <line x1="380" y1="134" x2="380" y2="146" stroke="#334155" stroke-width="1.3" marker-end="url(#arrAlgo)"/>

      <!-- PASO 3 -->
      <rect x="150" y="148" width="460" height="24" rx="6" fill="#ecfeff" stroke="#0891b2" stroke-width="1.3"/>
      <text x="380" y="164" text-anchor="middle" font-size="9.2" font-weight="700" fill="#0f172a">3. MIENTRAS la sesión esté activa en el navegador, escuchar evento del usuario:</text>

      <!-- Ramas -->
      <line x1="380" y1="172" x2="380" y2="181" stroke="#334155" stroke-width="1.2"/>
      <line x1="104" y1="181" x2="656" y2="181" stroke="#334155" stroke-width="1.2"/>
      <line x1="104" y1="181" x2="104" y2="190" stroke="#334155" stroke-width="1.2" marker-end="url(#arrAlgo)"/>
      <line x1="288" y1="181" x2="288" y2="190" stroke="#334155" stroke-width="1.2" marker-end="url(#arrAlgo)"/>
      <line x1="472" y1="181" x2="472" y2="190" stroke="#334155" stroke-width="1.2" marker-end="url(#arrAlgo)"/>
      <line x1="656" y1="181" x2="656" y2="190" stroke="#334155" stroke-width="1.2" marker-end="url(#arrAlgo)"/>

      <!-- Rama 1 -->
      <rect x="18" y="192" width="172" height="84" rx="6" fill="#ffffff" stroke="#0284c7" stroke-width="1.3"/>
      <text x="104" y="206" text-anchor="middle" font-size="8.4" font-weight="700" fill="#0284c7">SI filtra Histórico / 2026</text>
      <text x="26" y="220" font-size="7.7" fill="#334155">→ mensual_filtrado()</text>
      <text x="26" y="232" font-size="7.7" fill="#334155">→ rutas_2026_op()</text>
      <text x="26" y="244" font-size="7.7" fill="#334155">→ Renderizar 8 gráficas</text>
      <text x="26" y="256" font-size="7.7" fill="#334155">→ Dibujar mapa Folium</text>
      <text x="26" y="268" font-size="7.7" fill="#334155">→ Actualizar KPIs exactos</text>

      <!-- Rama 2 -->
      <rect x="202" y="192" width="172" height="84" rx="6" fill="#ffffff" stroke="#059669" stroke-width="1.3"/>
      <text x="288" y="206" text-anchor="middle" font-size="8.4" font-weight="700" fill="#059669">SI usa Radar Streaming</text>
      <text x="210" y="220" font-size="7.7" fill="#334155">→ reactive.invalidate_later()</text>
      <text x="210" y="232" font-size="7.7" fill="#334155">→ FR24 -> adsb.fi -> OpenSky</text>
      <text x="210" y="244" font-size="7.7" fill="#334155">→ send_custom_message()</text>
      <text x="210" y="256" font-size="7.7" fill="#334155">→ encuadrar / limpiar JS</text>
      <text x="210" y="268" font-size="7.7" fill="#334155">→ log_evento() en CSV</text>

      <!-- Rama 3 -->
      <rect x="386" y="192" width="172" height="84" rx="6" fill="#ffffff" stroke="#7c3aed" stroke-width="1.3"/>
      <text x="472" y="206" text-anchor="middle" font-size="8.4" font-weight="700" fill="#7c3aed">SI consulta Clima MMTM</text>
      <text x="394" y="220" font-size="7.7" fill="#334155">→ asyncio.gather(METAR, TAF)</text>
      <text x="394" y="232" font-size="7.7" fill="#334155">→ Fallback JSON si sin red</text>
      <text x="394" y="244" font-size="7.7" fill="#334155">→ Evaluar umbral VFR / IFR</text>
      <text x="394" y="256" font-size="7.7" fill="#334155">→ plot_clima_24h() TZ -06</text>
      <text x="394" y="268" font-size="7.7" fill="#334155">→ log_evento() en CSV</text>

      <!-- Rama 4 -->
      <rect x="570" y="192" width="172" height="84" rx="6" fill="#ffffff" stroke="#d97706" stroke-width="1.3"/>
      <text x="656" y="206" text-anchor="middle" font-size="8.4" font-weight="700" fill="#b45309">SI usa Asistente IA</text>
      <text x="578" y="220" font-size="7.7" fill="#334155">→ message_stream_context()</text>
      <text x="578" y="232" font-size="7.7" fill="#334155">→ Gemini Function Calling</text>
      <text x="578" y="244" font-size="7.7" fill="#334155">→ Si sin clave: Pandas local</text>
      <text x="578" y="256" font-size="7.7" fill="#334155">→ Guardar interaction_id</text>
      <text x="578" y="268" font-size="7.7" fill="#334155">→ Actualizar píldora y CSV</text>

      <!-- Cierre -->
      <line x1="104" y1="276" x2="104" y2="286" stroke="#334155" stroke-width="1.2"/>
      <line x1="288" y1="276" x2="288" y2="286" stroke="#334155" stroke-width="1.2"/>
      <line x1="472" y1="276" x2="472" y2="286" stroke="#334155" stroke-width="1.2"/>
      <line x1="656" y1="276" x2="656" y2="286" stroke="#334155" stroke-width="1.2"/>
      <line x1="104" y1="286" x2="656" y2="286" stroke="#334155" stroke-width="1.2"/>
      <line x1="380" y1="286" x2="380" y2="294" stroke="#334155" stroke-width="1.2"/>

      <rect x="330" y="294" width="100" height="22" rx="11" fill="#ccfbf1" stroke="#0f766e" stroke-width="1.4"/>
      <text x="380" y="309" text-anchor="middle" font-size="9.2" font-weight="700" fill="#0f766e">FIN</text>
    </svg>
    """


def construir_html() -> str:
    datos = ai.cargar_datos_asistente(PROC_DIR, RAW_DIR)
    df_mensual = datos.tam_mensual.copy()
    df_r26 = datos.tam_rutas_2026.copy()
    df_tel = pd.read_csv(PROC_DIR / "telemetria_tampico.csv", encoding="utf-8-sig")

    img_tecnm = _b64_archivo(ASSETS_DIR / "banner_tecnm.jpg", "image/jpeg")
    img_isc = _b64_archivo(ASSETS_DIR / "banner_isc.jpg", "image/jpeg")
    img_ui = _b64_archivo(ASSETS_DIR / "captura_aerotam_ui.png", "image/png")
    img_top_dest = _grafica_top_destinos_2026(df_r26)
    img_anual_tam = _grafica_evolucion_anual_tam(df_mensual)
    img_tel = _grafica_telemetria(df_tel)

    # Cálculos reales para tablas y KPIs de la sección 9
    total_eventos = len(df_tel)
    mod_top = df_tel["modulo"].value_counts().index[0] if not df_tel.empty else "N/D"
    lat_prom = df_tel["latencia_seg"].mean() if not df_tel.empty else 0.0
    n_ia = int((df_tel["modulo"] == "Asistente IA").sum()) if not df_tel.empty else 0

    top_r26 = (
        df_r26.groupby(["Ciudad_Conectada", "Pais_Conectado"], as_index=False)[["Vuelos", "Pasajeros", "Carga_kg"]]
        .sum()
        .sort_values("Pasajeros", ascending=False)
    )
    tot_vuelos_26 = int(top_r26["Vuelos"].sum())
    tot_pax_26 = int(top_r26["Pasajeros"].sum())
    tot_carga_26 = float(top_r26["Carga_kg"].sum())

    filas_rutas_html = []
    for _, row in top_r26.head(8).iterrows():
        pct = (row["Pasajeros"] / tot_pax_26) * 100.0 if tot_pax_26 else 0.0
        filas_rutas_html.append(
            f"<tr><td>{html.escape(str(row['Ciudad_Conectada']).title())}</td>"
            f"<td>{html.escape(str(row['Pais_Conectado']))}</td>"
            f"<td class='num'>{int(row['Vuelos']):,}</td>"
            f"<td class='num'>{int(row['Pasajeros']):,}</td>"
            f"<td class='num'>{pct:.1f}%</td>"
            f"<td class='num'>{row['Carga_kg']:,.1f}</td></tr>"
        )
    filas_rutas_html.append(
        f"<tr class='total-row'><td>Total (15 ciudades activas)</td><td>Red completa</td>"
        f"<td class='num'>{tot_vuelos_26:,}</td><td class='num'>{tot_pax_26:,}</td>"
        f"<td class='num'>100.0%</td><td class='num'>{tot_carga_26:,.1f}</td></tr>"
    )

    df_mensual["pax_nacional"] = (df_mensual["pasajeros"] - df_mensual["pax_internacional"]).clip(lower=0)
    anual = (
        df_mensual.groupby("anio", as_index=False)[["pasajeros", "vuelos", "carga_kg", "pax_nacional", "pax_internacional"]]
        .sum()
        .sort_values("anio")
    )
    tot_hist_pax = int(anual["pasajeros"].sum())
    tot_hist_vuelos = int(anual["vuelos"].sum())
    tot_hist_nac = int(anual["pax_nacional"].sum())
    tot_hist_int = int(anual["pax_internacional"].sum())
    tot_hist_carga = float(anual["carga_kg"].sum())

    filas_anual_html = []
    for _, r in anual.iterrows():
        anio_txt = f"{int(r['anio'])} (Ene-Oct)" if int(r["anio"]) == 2026 else str(int(r["anio"]))
        filas_anual_html.append(
            f"<tr><td>{anio_txt}</td>"
            f"<td class='num'>{int(r['pasajeros']):,}</td>"
            f"<td class='num'>{int(r['pax_nacional']):,}</td>"
            f"<td class='num'>{int(r['pax_internacional']):,}</td>"
            f"<td class='num'>{int(r['vuelos']):,}</td>"
            f"<td class='num'>{r['carga_kg']:,.0f}</td></tr>"
        )
    filas_anual_html.append(
        f"<tr class='total-row'><td>Acumulado 2018-2026</td>"
        f"<td class='num'>{tot_hist_pax:,}</td>"
        f"<td class='num'>{tot_hist_nac:,}</td>"
        f"<td class='num'>{tot_hist_int:,}</td>"
        f"<td class='num'>{tot_hist_vuelos:,}</td>"
        f"<td class='num'>{tot_hist_carga:,.0f}</td></tr>"
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<title>Manual Técnico AeroTAM 360</title>
<style>
  @page {{
    size: letter;
    margin: 17mm 15mm 17mm 15mm;
    @top-left {{
      content: "AeroTAM 360 - Manual Técnico";
      font-size: 7.5pt;
      color: #64748b;
      font-family: "Segoe UI", system-ui, sans-serif;
    }}
    @top-right {{
      content: "ITCM | Ingeniería en Sistemas Computacionales";
      font-size: 7.5pt;
      color: #64748b;
      font-family: "Segoe UI", system-ui, sans-serif;
    }}
    @bottom-left {{
      content: "Programación en Ciencias de Datos (Agosto - Diciembre 2026)";
      font-size: 7.5pt;
      color: #64748b;
      font-family: "Segoe UI", system-ui, sans-serif;
    }}
    @bottom-right {{
      content: "Página " counter(page) " de " counter(pages);
      font-size: 7.5pt;
      font-weight: 600;
      color: #475569;
      font-family: "Segoe UI", system-ui, sans-serif;
    }}
  }}
  @page :first {{
    margin: 13mm 15mm 14mm 15mm;
    @top-left {{ content: none; }}
    @top-right {{ content: none; }}
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    color: #1e293b;
    font-size: 9.5pt;
    line-height: 1.44;
    margin: 0;
    padding: 0;
  }}
  .page-break {{ page-break-before: always; break-before: page; }}

  /* Portada Institucional */
  .cover-page {{
    text-align: center;
    padding-top: 8px;
    min-height: 244mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .cover-logos img.tecnm {{ width: 92%; max-width: 640px; height: auto; display: block; margin: 0 auto 10px auto; }}
  .cover-logos img.isc {{ width: 76%; max-width: 510px; height: auto; display: block; margin: 0 auto 22px auto; }}
  .cover-inst {{ font-size: 16pt; font-weight: 800; color: #0f172a; letter-spacing: 0.4px; margin: 0; line-height: 1.32; text-align: center !important; }}
  .cover-meta {{ margin-top: 26px; font-size: 11.4pt; line-height: 1.65; color: #1e293b; text-align: center; }}
  .cover-meta p, .cover-page p {{ margin: 10px 0; text-align: center !important; }}
  .cover-title-box {{
    border-top: 2.2px solid #0f766e;
    border-bottom: 2.2px solid #0f766e;
    padding: 14px 18px;
    margin: 26px 8px 10px 8px;
    font-size: 13pt;
    font-weight: 700;
    color: #0f766e;
    line-height: 1.4;
  }}

  /* Encabezados y secciones */
  .doc-top-title {{
    font-size: 15.5pt;
    font-weight: 800;
    color: #0f172a;
    border-bottom: 2.2px solid #0f766e;
    padding-bottom: 8px;
    margin: 0 0 12px 0;
    line-height: 1.25;
  }}
  h2.sec-title {{
    font-size: 12.2pt;
    font-weight: 800;
    color: #0f766e;
    margin: 14px 0 6px 0;
  }}
  h3.sub-title {{
    font-size: 10.4pt;
    font-weight: 700;
    color: #0f172a;
    margin: 10px 0 5px 0;
  }}
  p {{ margin: 0 0 8px 0; text-align: justify; }}
  code {{
    font-family: "Consolas", "Courier New", monospace;
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    padding: 0.5px 4px;
    border-radius: 3px;
    font-size: 8.6pt;
    color: #0f172a;
  }}

  /* Indice */
  .indice-box {{
    background: #f8fafc;
    border: 1.2px solid #cbd5e1;
    border-radius: 10px;
    padding: 11px 16px;
    margin-bottom: 12px;
  }}
  .indice-box .idx-hdr {{
    font-size: 10pt;
    font-weight: 800;
    color: #0f766e;
    letter-spacing: 0.5px;
    margin-bottom: 6px;
  }}
  .indice-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 5px 24px;
    font-size: 8.9pt;
    color: #1e293b;
  }}
  .idx-row {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
    line-height: 1.38;
  }}
  .idx-row .idx-dots {{
    flex: 1;
    border-bottom: 1px dotted #cbd5e1;
    margin: 0 3px;
  }}
  .idx-row .idx-pg {{
    font-weight: 700;
    color: #0f766e;
    font-variant-numeric: tabular-nums;
  }}

  .layer-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 10px 0 8px 0;
  }}
  .layer-card {{
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-left: 4px solid #0f766e;
    border-radius: 8px;
    padding: 8px 11px;
    font-size: 8.4pt;
    line-height: 1.38;
  }}
  .layer-card.c-blue {{ border-left-color: #0284c7; }}
  .layer-card.c-purple {{ border-left-color: #7c3aed; }}
  .layer-card.c-green {{ border-left-color: #059669; }}
  .layer-card.c-amber {{ border-left-color: #d97706; }}
  .layer-card .lc-title {{ font-weight: 800; color: #0f172a; margin-bottom: 3px; font-size: 8.8pt; }}
  .layer-card .lc-meta {{ font-size: 7.7pt; color: #64748b; font-weight: 600; margin-top: 4px; }}

  .pseudo-box {{
    background: #0f172a;
    color: #e2e8f0;
    border-radius: 8px;
    padding: 10px 14px;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 7.7pt;
    line-height: 1.42;
    white-space: pre;
    overflow: hidden;
    border-left: 4px solid #14b8a6;
    margin-top: 6px;
  }}
  .pseudo-box .kw {{ color: #5eead4; font-weight: 700; }}
  .pseudo-box .cm {{ color: #94a3b8; }}

  .bib-item {{
    padding-left: 24px;
    text-indent: -24px;
    margin-bottom: 6.5px;
    font-size: 8.55pt;
    line-height: 1.4;
    text-align: justify;
    color: #1e293b;
  }}
  .bib-item .bib-url {{
    color: #0f766e;
    overflow-wrap: anywhere;
    word-break: normal;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 7.9pt;
  }}

  ul.tech-list, ol.tech-list {{
    margin: 4px 0 6px 0;
    padding-left: 18px;
  }}
  ul.tech-list li, ol.tech-list li {{
    margin-bottom: 3.8px;
    text-align: justify;
  }}
  ul.compact-list li {{
    margin-bottom: 3.2px;
    line-height: 1.37;
    font-size: 9.15pt;
  }}

  /* Tablas */
  table.std-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 8px 0;
    font-size: 8.1pt;
  }}
  table.std-table th {{
    background: #0f766e;
    color: #ffffff;
    font-weight: 700;
    text-align: left;
    padding: 5px 7px;
    border: 1px solid #0d9488;
  }}
  table.std-table td {{
    padding: 4.4px 7px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
    line-height: 1.3;
  }}
  table.std-table tr:nth-child(even) td {{ background: #f8fafc; }}

  table.cat-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 4px 0 4px 0;
    font-size: 7.5pt;
  }}
  table.cat-table th {{
    background: #0f172a;
    color: #ffffff;
    font-weight: 700;
    text-align: left;
    padding: 4.5px 6px;
    border: 1px solid #1e293b;
  }}
  table.cat-table td {{
    padding: 3.0px 6px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
    line-height: 1.22;
  }}
  table.cat-table tr:nth-child(even) td {{ background: #f8fafc; }}
  table.cat-table td.fn-col {{
    background: #0f172a !important;
    color: #f8fafc;
    font-family: "Consolas", "Courier New", monospace;
    font-weight: 600;
    font-size: 7.2pt;
    border-color: #334155;
    width: 24%;
  }}
  table.cat-table td.fn-col code {{
    background: transparent; border: none; color: #5eead4; padding: 0; font-size: 7.2pt;
  }}
  table.cat-table td code {{ font-size: 7.3pt; }}

  /* Evidencias */
  .fig-caption {{
    font-size: 8.8pt;
    color: #334155;
    margin: 4px 0 7px 0;
    text-align: justify;
  }}
  .browser-frame {{
    border: 1.2px solid #cbd5e1;
    border-radius: 10px;
    background: #ffffff;
    padding: 6px;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
    margin-bottom: 9px;
  }}
  .browser-frame img {{ width: 100%; max-height: 102mm; object-fit: contain; height: auto; display: block; border-radius: 5px; border: 1px solid #e2e8f0; }}
  .two-charts {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 6px;
  }}
  .chart-card {{
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #ffffff;
    padding: 6px;
  }}
  .chart-card img {{ width: 100%; height: auto; display: block; }}

  .tel-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 9px;
    margin: 8px 0;
  }}
  .tel-kpi-card {{
    background: #0f172a;
    color: #ffffff;
    border-radius: 8px;
    padding: 8px 10px;
    border-left: 3.5px solid #14b8a6;
  }}
  .tel-kpi-card .lbl {{ font-size: 7pt; text-transform: uppercase; color: #94a3b8; font-weight: 700; letter-spacing: 0.3px; }}
  .tel-kpi-card .val {{ font-size: 11.5pt; font-weight: 800; color: #f8fafc; margin-top: 2px; }}
  .tel-dark-wrap {{
    background: #0b1528;
    border-radius: 9px;
    padding: 7px;
    margin-bottom: 12px;
  }}
  .tel-dark-wrap img {{ width: 100%; height: auto; display: block; border-radius: 5px; }}

  .data-card {{
    border: 1px solid #cbd5e1;
    border-radius: 9px;
    background: #ffffff;
    padding: 9px 11px;
    margin: 7px 0 12px 0;
  }}
  .data-card .dc-title {{ font-size: 10pt; font-weight: 800; color: #0f766e; margin-bottom: 1px; }}
  .data-card .dc-sub {{ font-size: 8pt; color: #64748b; margin-bottom: 7px; }}
  table.data-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 8.2pt;
  }}
  table.data-table th {{
    background: #f1f5f9;
    color: #0f172a;
    font-weight: 700;
    padding: 5px 6px;
    border-bottom: 1.5px solid #94a3b8;
    text-align: left;
  }}
  table.data-table th.num, table.data-table td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  table.data-table td {{ padding: 4.5px 6px; border-bottom: 1px solid #e2e8f0; }}
  table.data-table tr.total-row td {{
    background: #f0fdf4;
    font-weight: 800;
    color: #0f172a;
    border-top: 1.5px solid #0f766e;
    border-bottom: none;
  }}
</style>
</head>
<body>

<!-- PÁGINA 1: PORTADA INSTITUCIONAL -->
<div class="cover-page">
  <div>
    <div class="cover-logos">
      <img class="tecnm" src="{img_tecnm}" alt="Gobierno de México / TecNM / ITCM"/>
      <img class="isc" src="{img_isc}" alt="Ingeniería en Sistemas Computacionales"/>
    </div>
    <p class="cover-inst">TECNOLOGICO NACIONAL DE MEXICO</p>
    <p class="cover-inst">INSTITUTO TECNOLOGICO DE CIUDAD MADERO</p>
    <div class="cover-meta">
      <p><b>Carrera:</b> Ingeniería en Sistemas Computacionales.</p>
      <p><b>Materia:</b> Programación en Ciencias de datos.</p>
      <p>
        <b>Alumnos:</b><br/>
        Martínez Constantino Rafael #23070460<br/>
        Rico Gonzalez Henry Rafael #23070554<br/>
        Castillo Moreno Rolando Nahomy #23070409.
      </p>
      <p><b>Hora:</b> 08:00 - 09:00</p>
      <p><b>Semestre:</b> Agosto - Diciembre 2026.</p>
      <p><b>Examen en equipo</b></p>
    </div>
  </div>
  <div class="cover-title-box">
    Documentación Técnica del Proyecto AeroTAM 360: Plataforma de Ciencia de Datos Aeronáuticos e IA
  </div>
</div>

<!-- PÁGINA 2: ÍNDICE, OBJETIVO Y METODOLOGÍA -->
<div class="page-break"></div>
<h1 class="doc-top-title">Documentación Técnica del Proyecto AeroTAM 360: Plataforma de Ciencia de Datos Aeronáuticos e IA</h1>

<div class="indice-box">
  <div class="idx-hdr">INDICE</div>
  <div class="indice-grid">
    <div class="idx-row"><span>1. Objetivo del sistema</span><span class="idx-dots"></span><span class="idx-pg">2</span></div>
    <div class="idx-row"><span>6. Diagrama y Catálogo de Funciones</span><span class="idx-dots"></span><span class="idx-pg">7</span></div>
    <div class="idx-row"><span>2. Metodología de Desarrollo Utilizada</span><span class="idx-dots"></span><span class="idx-pg">2</span></div>
    <div class="idx-row"><span>7. Algoritmo Principal del Sistema</span><span class="idx-dots"></span><span class="idx-pg">9</span></div>
    <div class="idx-row"><span>3. Marco de Conceptos Técnicos y Stack</span><span class="idx-dots"></span><span class="idx-pg">3</span></div>
    <div class="idx-row"><span>8. Cambios Realizados y Errores Corregidos</span><span class="idx-dots"></span><span class="idx-pg">10</span></div>
    <div class="idx-row"><span>4. Arquitectura de Conexión y Flujo</span><span class="idx-dots"></span><span class="idx-pg">4</span></div>
    <div class="idx-row"><span>9. Evidencias del Sistema en Ejecución</span><span class="idx-dots"></span><span class="idx-pg">11</span></div>
    <div class="idx-row"><span>5. Estructura del Programa y Modelo de Datos</span><span class="idx-dots"></span><span class="idx-pg">5</span></div>
    <div class="idx-row"><span>10. Conclusiones</span><span class="idx-dots"></span><span class="idx-pg">13</span></div>
    <div class="idx-row"><span></span><span></span><span></span></div>
    <div class="idx-row"><span>11. Bibliografía y Fuentes Consultadas</span><span class="idx-dots"></span><span class="idx-pg">14</span></div>
  </div>
</div>

<h2 class="sec-title">1. Objetivo del sistema</h2>
<p>
  Diseñar, desarrollar e integrar <b>AeroTAM 360</b>, una plataforma analítica interactiva construida en <b>Shiny for Python</b> para monitorear e interpretar la operación histórica y en tiempo real del <b>Aeropuerto Internacional de Tampico "General Francisco Javier Mina" (TAM / MMTM)</b> y su contexto dentro de la aviación mexicana. La aplicación unifica estadística oficial de la AFAC (2006-2026), mapas interactivos geoespaciales, radar aéreo en streaming, meteorología aeronáutica (METAR/TAF) y un Asistente IA conversacional impulsado por Gemini.
</p>
<p>
  El propósito central dentro de Programación en Ciencias de Datos es ofrecer una herramienta verificable y resistente a fallos: cada visualización, indicador KPI y respuesta generada por inteligencia artificial se fundamenta directamente en los DataFrames oficiales de la AFAC (<code>106</code> meses históricos, <code>280</code> registros de rutas 2026, <code>19,791</code> registros de aerolíneas y <code>24,200</code> pares origen-destino SASE) y en telemetría viva trazable mediante archivo CSV.
</p>

<h2 class="sec-title">2. Metodología de Desarrollo Utilizada</h2>
<p>
  Para construir, depurar e integrar <b>AeroTAM 360</b> se aplicó una metodología híbrida basada en <b>CRISP-DM simplificada</b> (orientada al ciclo analítico de fuentes AFAC, geolocalización de rutas y clima) combinada con <b>Prototipado Rápido Iterativo</b> (enfocado en interfaz web de seis pestañas, streaming de mapa y experiencia conversacional). Se estructuró en cuatro etapas sucesivas:
</p>
<ol class="tech-list">
  <li><b>Comprensión y preparación de datos aeronáuticos:</b> Extracción y limpieza de series mensuales (2018-2026), corte anual de octubre (2006-2026), operación detallada por servicio/sentido en 2026, catálogo geoespacial OurAirports (110 aeropuertos IATA) y tabla nacional de aerolíneas (2016-2026).</li>
  <li><b>Construcción del tablero reactivo y visualización estadística:</b> Implementación de filtros compartidos con <code>@reactive.calc</code>, nueve gráficas en <code>matplotlib</code>/<code>seaborn</code>, cálculo de estacionalidad diaria (excluyendo el atípico 2020) y mapas interactivos en <code>folium</code>.</li>
  <li><b>Streaming aéreo, clima en vivo y Asistente IA con Function Calling:</b> Desarrollo del radar Leaflet actualizado por WebSocket con rutas origen-destino hacia o desde TAM, descarga paralela METAR/TAF de NOAA e integración de <code>asistente_ia.py</code> mediante la Interactions API de <code>google-genai</code> con ocho herramientas Python y respaldo local en Pandas.</li>
  <li><b>Pruebas continuas, depuración y ajuste visual:</b> Validación en vivo de consultas Gemini multi-turno, corrección de expresiones regulares entre servicios nacionales e internacionales, botones instantáneos en cliente JS para el radar y depuración de bitácoras y diseño del chat.</li>
</ol>

<!-- PÁGINA 3: MARCO DE CONCEPTOS TÉCNICOS CLAVE -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">3. Marco de Conceptos Técnicos Clave</h2>
<p style="margin-bottom:5px;">
  La arquitectura operativa de <b>AeroTAM 360</b> integra principios de ingeniería de datos, concurrencia asíncrona y analítica visual en tiempo real:
</p>
<ul class="tech-list compact-list">
  <li><b>Programación Reactiva Web (Shiny for Python Core):</b> Modelo basado en eventos donde cálculos intermedios (<code>mensual_filtrado()</code>, <code>rutas_2026_op()</code>, <code>df_top_dest()</code>) se evalúan una sola vez por cambio de filtro y propagan resultados únicamente hacia las gráficas, KPIs y tablas dependientes.</li>
  <li><b>Actualizaciones en Streaming sobre Leaflet (WebSocket):</b> Temporizador reactivo (<code>reactive.invalidate_later()</code>) en el servidor que transmite arreglos JSON ligeros mediante <code>session.send_custom_message("radar_update", payload)</code>. En el navegador, <code>RADAR_LIVE_JS</code> reposiciona marcadores existentes (<code>setLatLng()</code>), rota íconos SVG según rumbo y extiende estelas sin recargar la página ni reiniciar el nivel de zoom.</li>
  <li><b>Concurrencia Asíncrona (<code>asyncio.to_thread</code> y <code>asyncio.gather</code>):</b> Las peticiones HTTP síncronas a FlightRadar24, NOAA y Gemini se ejecutan en hilos secundarios para mantener libre el bucle principal de Shiny, mientras <code>asyncio.gather</code> descarga METAR 24 h y TAF en paralelo reduciendo la latencia total.</li>
  <li><b>Geodesia Haversine y Enriquecimiento OACI/IATA:</b> Cálculo de distancia ortodrómica en millas náuticas respecto a la pista de Tampico (<code>22.2926° N, -97.8671° W</code>) mediante radio terrestre <code>3440.065</code> nm y cruce contra un catálogo priorizado de 110 aeropuertos internacionales y nacionales.</li>
  <li><b>Resiliencia Automática en Cascada:</b> Para garantizar continuidad operativa ante cortes de red o límites de cuota, el radar sigue la ruta <code>FlightRadar24 -&gt; adsb.fi v3 -&gt; OpenSky Network -&gt; caché CSV local</code>, y el clima recurre a respaldos JSON en <code>datos/raw/clima_metar/</code>.</li>
  <li><b>Decodificación Meteorológica y Umbrales VFR/IFR:</b> Conversión horaria de observaciones UTC a hora local de Tampico (<code>TZ_TAMPICO UTC-6</code>), traducción de fenómenos TAF (tormentas, lluvia, niebla, capas nubosas) y activación de alerta operativa <b>IFR / Precaución</b> cuando la visibilidad cae debajo de <code>3</code> millas o el viento alcanza <code>20</code> nudos.</li>
  <li><b>Grounding IA vía Gemini Interactions API y Function Calling:</b> En lugar de responder de memoria, el modelo (<code>gemini-3.5-flash-lite</code> por defecto o <code>gemini-4-hydrogen</code> opcional) invoca <code>8</code> herramientas Python verificadas sobre los datos reales (con estado conversacional <code>previous_interaction_id</code>) y cuenta con un motor determinístico de respaldo en Pandas (<code>responder_local()</code>).</li>
  <li><b>Telemetría Persistente en CSV con Deduplicación:</b> Registro histórico en <code>telemetria_tampico.csv</code> de módulo, detalle operativo y latencia en segundos, evitando entradas redundantes en ciclos automáticos mediante firmas reactivas <code>ultimo_log_radar</code> y <code>ultimo_log_clima</code>.</li>
</ul>

<h3 class="sub-title" style="margin:6px 0 4px 0;">3.1 Stack Tecnológico y Componentes Verificados</h3>
<table class="std-table" style="font-size:7.8pt;margin:4px 0;">
  <thead>
    <tr>
      <th style="width:24%;">Tecnología / Servicio</th>
      <th style="width:16%;">Versión</th>
      <th style="width:60%;">Función dentro de AeroTAM 360</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>Python</code> + <code>Shiny for Python</code></td>
      <td>3.14.5 / 1.9.0</td>
      <td>Servidor web reactivo Core (<code>ui.page_navbar</code>, <code>ui.Chat</code>, <code>@reactive.calc</code> y WebSocket).</td>
    </tr>
    <tr>
      <td><code>google-genai</code> (Gemini API)</td>
      <td>3.7.0</td>
      <td>Cliente oficial con Interactions API y Function Calling (<code>gemini-3.5-flash-lite</code> / <code>gemini-4-hydrogen</code>).</td>
    </tr>
    <tr>
      <td><code>pandas</code> + <code>openpyxl</code></td>
      <td>3.0.6 / 3.1.5</td>
      <td>Ingesta, normalización y agregación tabular de CSV AFAC y libro Excel SASE (24,200 registros).</td>
    </tr>
    <tr>
      <td><code>matplotlib</code> + <code>seaborn</code></td>
      <td>3.11.2 / 0.13.2</td>
      <td>Generación de las 9 gráficas analíticas de tráfico histórico, mapas de calor y clima 24 h.</td>
    </tr>
    <tr>
      <td><code>folium</code> + <code>Leaflet.js</code></td>
      <td>0.20.0 / 1.9.4</td>
      <td>Mapas geoespaciales de rutas (dinámico 2026 e histórico HTML) y radar vivo en streaming.</td>
    </tr>
    <tr>
      <td><code>FlightRadar24</code> / <code>adsb.fi</code> / <code>OpenSky</code></td>
      <td>APIs en vivo</td>
      <td>Detección en cascada de vuelos hacia o desde Tampico (<code>TAM</code>), itinerario y posiciones ADS-B.</td>
    </tr>
    <tr>
      <td><code>AviationWeather (NOAA)</code></td>
      <td>API JSON</td>
      <td>Descarga paralela de reportes horarios METAR (24 h) y pronóstico terminal TAF para <code>MMTM</code>.</td>
    </tr>
  </tbody>
</table>

<!-- PÁGINA 4: ARQUITECTURA DE CONEXIÓN Y FLUJO DEL SISTEMA -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">4. Arquitectura de Conexión y Flujo del Sistema</h2>
<h3 class="sub-title">4.1 Diagrama de Arquitectura en 4 Capas</h3>
<p>
  La arquitectura de <b>AeroTAM 360</b> desacopla la interfaz reactiva en tres rutas especializadas de procesamiento (analítica histórica, monitoreo aeronáutico/climático en tiempo real y asistente IA conversacional) que convergen en una única aplicación web local:
</p>
{_svg_arquitectura()}
<h3 class="sub-title">4.2 Descripción del Flujo del Sistema</h3>
<ol class="tech-list">
  <li><b>Entrada de insumos y configuración:</b> El usuario navega entre las <code>6</code> pestañas ajustando rangos anuales, métricas, filtros de servicio <code>2026</code>, modalidad del radar o enviando consultas al chat. Al arrancar, <code>app.py</code> y <code>asistente_ia.py</code> cargan los CSV oficiales, el libro SASE de la AFAC y la variable <code>GEMINI_API_KEY</code> desde <code>.env</code> sin exponer credenciales en el navegador.</li>
  <li><b>Capa web reactiva (<code>app.py</code> + <code>ESTILOS_CSS</code> + <code>RADAR_LIVE_JS</code>):</b> Shiny for Python administra las seis vistas de <code>ui.page_navbar</code>, los controles de barra lateral, las tarjetas con tooltips explicativos y la conexión bidireccional WebSocket tanto para el streaming del mapa Leaflet como para <code>ui.chat_ui("chat_asistente")</code>.</li>
  <li><b>Procesamiento en rutas especializadas:</b>
    <ul class="tech-list" style="margin-top:4px;">
      <li><b>Ruta A (Analítica AFAC y Mapas):</b> Ejecuta agregaciones sobre el 100 % de las filas históricas, calcula el porcentaje de recuperación ene-oct 2026 frente a 2019 (<code>84.6%</code>) y genera gráficas estadísticas y mapas Folium interactivos.</li>
      <li><b>Ruta B (Radar Streaming y Clima NOAA):</b> Consulta vuelos activos hacia o desde <code>TAM</code> en FlightRadar24 (con respaldo ADS-B/CSV), actualiza marcadores y trayectorias origen-destino en Leaflet y grafica la evolución meteorológica <code>MMTM</code> de 24 horas.</li>
      <li><b>Ruta C (Asistente IA y Telemetría):</b> Ejecuta el ciclo de Function Calling en Gemini (o el respaldo determinístico en Pandas), muestra progreso en tiempo real en el chat y registra latencia y herramientas usadas en <code>telemetria_tampico.csv</code>.</li>
    </ul>
  </li>
  <li><b>Salida unificada al usuario:</b> Todas las gráficas, tablas filtrables, mapas, semáforos meteorológicos, respuestas citadas del Asistente IA y métricas de auditoría operan integradas en <code>http://127.0.0.1:8000</code>.</li>
</ol>

<!-- PÁGINA 5: ESTRUCTURA DEL PROGRAMA -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">5. Estructura del Programa y Modelo de Datos</h2>
<h3 class="sub-title">5.1 Estructura de Archivos y Módulos</h3>
<p>
  El proyecto <b>AeroTAM 360</b> organiza su código, datos procesados, activos geoespaciales y scripts auxiliares bajo una estructura modular portable basada en rutas relativas (<code>Path(__file__).resolve().parent</code>):
</p>
<table class="std-table">
  <thead>
    <tr>
      <th style="width:27%;">Archivo / Carpeta</th>
      <th style="width:23%;">Rol Arquitectónico</th>
      <th style="width:50%;">Descripción Técnica de Responsabilidades</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>app.py</code></td>
      <td>Aplicación principal Shiny Core</td>
      <td>Define la interfaz completa de 6 pestañas (<code>ui.page_navbar</code>), hojas de estilo (<code>ESTILOS_CSS</code>), cliente Leaflet (<code>RADAR_LIVE_JS</code>), funciones de radar/clima, 9 gráficas, 2 mapas en vivo y la lógica reactiva del servidor (<code>puerto 8000</code>).</td>
    </tr>
    <tr>
      <td><code>asistente_ia.py</code></td>
      <td>Motor de Asistente IA y Datos</td>
      <td>Carga tablas de Tampico, aerolíneas nacionales y SASE; define el catálogo de <code>8</code> herramientas para Gemini Interactions API (<code>gemini-3.5-flash-lite</code> / <code>gemini-4-hydrogen</code>), el loop de Function Calling y el motor determinístico local en Pandas.</td>
    </tr>
    <tr>
      <td><code>datos/processed/tampico_*.csv</code> y <code>tam_*.csv</code></td>
      <td>Series históricas y 2026 de TAM</td>
      <td>Tablas limpias oficiales AFAC: <code>tampico_mensual_historico.csv</code> (106 meses), <code>tampico_rutas_historico.csv</code> (120 registros), <code>tam_rutas_2026.csv</code> (280 registros) y <code>tam_historico_2006_2026.csv</code> (21 cortes de octubre).</td>
    </tr>
    <tr>
      <td><code>datos/processed/afac_aerolineas_2016_2026.csv</code></td>
      <td>Histórico nacional de aerolíneas</td>
      <td>Base de <code>19,791</code> filas con pasajeros mensuales por aerolínea en México (enero 2016 a septiembre 2026, <code>196</code> aerolíneas registradas), consumida por el Asistente IA.</td>
    </tr>
    <tr>
      <td><code>datos/processed/telemetria_tampico.csv</code></td>
      <td>Persistencia de telemetría</td>
      <td>Bitácora CSV con marca temporal, módulo activo, detalle operativo y latencia en segundos para auditoría en vivo y reinicio controlado desde la pestaña 6.</td>
    </tr>
    <tr>
      <td><code>datos/raw/</code></td>
      <td>Fuentes originales y respaldos</td>
      <td>Almacena el libro Excel SASE octubre 2026 (<code>sase-octubre-2026-27112026.xlsx</code>), respaldos JSON de METAR/TAF, caché ADS-B local y catálogo geoespacial OurAirports (<code>aeropuertos_mx_y_conexiones.csv</code>).</td>
    </tr>
    <tr>
      <td><code>mapas/mapa_rutas_tampico.html</code></td>
      <td>Recurso estático geoespacial</td>
      <td>Mapa Folium histórico comparativo (Acumulado 2018-2026, 2026, 2019 y 2020) servido mediante <code>static_assets={{"/mapas": MAPAS_DIR}}</code>.</td>
    </tr>
    <tr>
      <td><code>scripts/</code></td>
      <td>Automatización y documentación</td>
      <td>Contiene los scripts de descarga y limpieza (<code>descargar_datos.py</code>, <code>descargar_historico_tampico.py</code>, <code>construir_notebook.py</code>), guía de exposición (<code>generar_guia_pdf.py</code>) y generador de este manual (<code>generar_manual_tecnico.py</code>).</td>
    </tr>
    <tr>
      <td><code>.env</code>, <code>.gitignore</code>, <code>README.md</code> y PDFs</td>
      <td>Configuración y entregables</td>
      <td>Almacenamiento privado de <code>GEMINI_API_KEY</code> excluido de control de versiones, documentación de uso, notebook <code>Aeropuerto.ipynb</code>, guía de exposición y <code>Manual_Tecnico_AeroTAM_360.pdf</code>.</td>
    </tr>
  </tbody>
</table>

<!-- PÁGINA 6: MODELO DE DATOS -->
<div class="page-break"></div>
<h3 class="sub-title" style="margin-top:0;font-size:11.6pt;color:#0f766e;">5.2 Modelo de Datos y Entidades</h3>
<p>
  Aunque <b>AeroTAM 360</b> opera sin servidor externo de base de datos relacional, mantiene tres estructuras de datos interrelacionadas entre memoria y disco que garantizan trazabilidad exacta en análisis históricos, monitoreo en tiempo real y consultas conversacionales:
</p>
{_svg_modelo_datos()}
<h3 class="sub-title">Descripción de las entidades del sistema:</h3>
<ul class="tech-list">
  <li><b>Entidad Datasets Históricos AFAC y SASE (<code>DatosAsistente</code>):</b> Cargada al inicio en memoria mediante <code>cargar_datos_asistente()</code>, agrupa siete DataFrames tipados junto con el diccionario <code>periodos</code> que delimita los cortes parciales de 2026 (enero-septiembre o enero-octubre) para prevenir comparaciones sesgadas frente a años completos.</li>
  <li><b>Entidad Estado Operativo en Vivo y Telemetría (<code>app.py</code> + CSV):</b> Consolida valores reactivos de sesión (<code>estado_radar</code>, <code>estado_itinerario</code>, <code>estado_metar</code>, <code>estado_taf</code>) actualizados de forma asíncrona. Cada evento relevante se persiste en <code>datos/processed/telemetria_tampico.csv</code> (relación <code>1:N</code>) con su latencia en segundos.</li>
  <li><b>Entidad Sesión Conversacional IA (<code>chat_asistente</code> + Gemini):</b> Mantiene el hilo visual en <code>ui.Chat(id="chat_asistente")</code>, el token de continuidad <code>chat_interaction_id</code> para seguimiento multi-turno en <code>google-genai</code> y el metadato reactivo <code>chat_ultima_meta</code> (modo, herramientas invocadas y latencia).</li>
</ul>

<h3 class="sub-title">5.3 Volumetría y Cobertura Verificada de Conjuntos de Datos</h3>
<table class="std-table" style="font-size:8.1pt;">
  <thead>
    <tr>
      <th style="width:32%;">Conjunto de Datos en Memoria</th>
      <th style="width:16%;">Registros</th>
      <th style="width:24%;">Cobertura Temporal</th>
      <th style="width:28%;">Uso Principal</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>tam_mensual</code> (AFAC Tampico)</td>
      <td>{len(datos.tam_mensual):,} filas</td>
      <td>Ene 2018 - Oct 2026</td>
      <td>KPIs, serie mensual, estacionalidad y heatmap</td>
    </tr>
    <tr>
      <td><code>tam_rutas_hist</code> / <code>tam_rutas_2026</code></td>
      <td>{len(datos.tam_rutas_hist):,} / {len(datos.tam_rutas_2026):,} filas</td>
      <td>2018-2026 / Ene-Oct 2026</td>
      <td>Top destinos (29 hist. / 15 en 2026) y mapa Folium</td>
    </tr>
    <tr>
      <td><code>tam_historico</code> (Serie larga TAM)</td>
      <td>{len(datos.tam_historico):,} cortes</td>
      <td>Octubre 2006 - 2026</td>
      <td>Tendencia estructural de 21 años en operaciones</td>
    </tr>
    <tr>
      <td><code>aerolineas</code> (AFAC Nacional MX)</td>
      <td>{len(datos.aerolineas):,} filas</td>
      <td>Ene 2016 - Sep 2026</td>
      <td>Rankings y evolución de 196 aerolíneas en Chat IA</td>
    </tr>
    <tr>
      <td><code>sase_rutas</code> / <code>sase_top_ten</code> (SASE)</td>
      <td>{len(datos.sase_rutas):,} / {len(datos.sase_top_ten):,} filas</td>
      <td>Ene - Oct 2026</td>
      <td>Pares origen-destino y Top 10 nacional/internacional</td>
    </tr>
  </tbody>
</table>

<!-- PÁGINA 7: DIAGRAMA DE FUNCIONES -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">6. Diagrama de Funciones y Catálogo de Funciones</h2>
<h3 class="sub-title">6.1 Diagrama Funcional por Capas de Responsabilidad</h3>
<p>
  La lógica interna de <b>AeroTAM 360</b> separa la capa reactiva de la interfaz web respecto a las funciones de ingesta, consulta externa, renderizado JS en cliente y procesamiento analítico en <code>asistente_ia.py</code>:
</p>
{_svg_diagrama_funciones()}
<p>
  Esta descomposición evita bloquear el bucle principal de eventos de Shiny for Python durante peticiones HTTP o lecturas del libro Excel SASE. Todas las funciones del asistente operan de solo lectura sobre copias filtradas en memoria y se exponen tanto como herramientas de <b>Function Calling</b> para Gemini cuanto como rutas directas del respaldo local:
</p>
<div class="layer-grid">
  <div class="layer-card c-blue">
    <div class="lc-title">1. Capa de Analítica AFAC y Mapas</div>
    Calcula KPIs, recuperación frente a 2019, estacionalidad excluyendo 2020 y mapas Folium mediante <code>@reactive.calc</code> compartidos para evitar recálculos redundantes.
    <div class="lc-meta">Patrón: Evaluación perezosa en memoria + caché reactiva</div>
  </div>
  <div class="layer-card c-purple">
    <div class="lc-title">2. Capa de Radar Streaming y Clima NOAA</div>
    Despacha consultas HTTP síncronas en hilos secundarios con <code>asyncio.to_thread</code> y descargas paralelas METAR/TAF con <code>asyncio.gather</code> sin congelar la interfaz.
    <div class="lc-meta">Patrón: Cascada automática FR24 -&gt; ADS-B -&gt; CSV/JSON</div>
  </div>
  <div class="layer-card c-green">
    <div class="lc-title">3. Capa de Asistente IA (asistente_ia.py)</div>
    Orquesta llamadas multi-turno en <code>client.interactions.create</code> hasta 4 ciclos <code>function_call</code> y conmuta a <code>responder_local()</code> ante falta de clave o error.
    <div class="lc-meta">Patrón: Grounding estricto sobre 8 herramientas verificadas</div>
  </div>
  <div class="layer-card c-amber">
    <div class="lc-title">4. Capa JS Cliente y Auditoría CSV</div>
    Manipula marcadores, rumbos y encuadres en Leaflet directamente desde el navegador sin ida y vuelta al servidor, registrando eventos únicos en <code>telemetria_tampico.csv</code>.
    <div class="lc-meta">Patrón: Delegación de eventos DOM + deduplicación CSV</div>
  </div>
</div>

<!-- PÁGINA 8: CATÁLOGO DE FUNCIONES PRINCIPALES -->
<div class="page-break"></div>
<h3 class="sub-title" style="margin-top:0;font-size:11.6pt;color:#0f766e;">6.2 Catálogo de Funciones Principales</h3>
<table class="cat-table">
  <thead>
    <tr>
      <th style="width:24%;">Función / Bloque</th>
      <th style="width:21%;">¿Quién la llama?</th>
      <th style="width:33%;">¿Para qué sirve?</th>
      <th style="width:22%;">¿Qué devuelve?</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="fn-col">obtener_vuelos_adsb_tampico()</td>
      <td><code>_stream_radar()</code> en <code>app.py</code> y herramienta radar IA</td>
      <td>Consulta en vivo FlightRadar24 (<code>?airport=TAM</code> o regional), normaliza aerolíneas/aeronaves con <code>_normalizar_aeronave()</code>, cruza aeropuertos IATA y aplica respaldo <code>adsb.fi -&gt; OpenSky -&gt; CSV</code>.</td>
      <td>Diccionario con <code>vuelos[]</code>, <code>fuente</code>, <code>hora</code>, <code>latencia</code> y conteos hacia/desde TAM.</td>
    </tr>
    <tr>
      <td class="fn-col">obtener_itinerario_tam()</td>
      <td><code>_actualizar_itinerario_tam()</code> y herramienta radar IA</td>
      <td>Descarga las próximas llegadas y salidas programadas del aeropuerto <code>TAM</code> desde el servicio público de FlightRadar24 en hora local.</td>
      <td>Diccionario con listas <code>llegadas</code>, <code>salidas</code> y bandera <code>ok</code>.</td>
    </tr>
    <tr>
      <td class="fn-col">obtener_metar_24h_mmtm() / obtener_taf_mmtm()</td>
      <td><code>_actualizar_clima()</code> mediante <code>asyncio.gather</code> y tool clima IA</td>
      <td>Obtiene observaciones METAR de 24 h y pronóstico TAF desde NOAA para <code>MMTM</code> (con respaldo JSON local), traduce fenómenos al español y evalúa alerta VFR/IFR.</td>
      <td>Diccionarios con lectura actual, historial horario <code>TZ_TAMPICO</code> y bloques TAF.</td>
    </tr>
    <tr>
      <td class="fn-col">_stream_radar() y _actualizar_clima()</td>
      <td>Bucle reactivo Shiny al activar pestañas 3 o 4</td>
      <td>Programan refrescos no bloqueantes con <code>reactive.invalidate_later()</code>, envían actualizaciones <code>radar_update</code> al mapa Leaflet y registran eventos sin duplicados.</td>
      <td>Actualización en streaming del DOM cliente y valores reactivos.</td>
    </tr>
    <tr>
      <td class="fn-col">encuadrarVuelos() y limpiarEstelas()</td>
      <td>Listeners JS directos en <code>RADAR_LIVE_JS</code> al hacer clic</td>
      <td>Ejecutan al instante en navegador el ajuste de límites <code>fitBounds()</code> sobre aeronaves/radio activo o limpian estelas y trayectorias mostrando aviso visual.</td>
      <td>Actualización inmediata del lienzo Leaflet y píldora <code>#radar_map_toast</code>.</td>
    </tr>
    <tr>
      <td class="fn-col">mapa_rutas_2026_ui()</td>
      <td><code>app.py</code> en subpestaña Mapas de Rutas</td>
      <td>Construye dinámicamente un mapa <code>folium.Map</code> centrado en Tampico con líneas azules nacionales y ámbar internacionales proporcionales al flujo 2026.</td>
      <td>Documento HTML interactivo renderizado en <code>ui.output_ui</code>.</td>
    </tr>
    <tr>
      <td class="fn-col">cargar_datos_asistente()</td>
      <td>Arranque global de <code>app.py</code></td>
      <td>Lee los 5 CSV procesados y el libro Excel SASE oficial (calculando el último mes observado), encapsulando los DataFrames y metadatos de cobertura.</td>
      <td>Instancia tipada <code>DatosAsistente</code> compartida en memoria.</td>
    </tr>
    <tr>
      <td class="fn-col">consultar_trafico_tampico() y consultar_estacionalidad_tampico()</td>
      <td><code>ejecutar_herramienta()</code> o <code>responder_local()</code></td>
      <td>Calculan totales anuales 2018-2026 de pasajeros, vuelos o carga, recuperación ene-oct 2026 vs. 2019 y promedio diario por mes excluyendo o no el año 2020.</td>
      <td>Texto estructurado con cifras exactas, fuente y periodo.</td>
    </tr>
    <tr>
      <td class="fn-col">consultar_rutas_tampico() y consultar_operaciones_octubre_tampico()</td>
      <td><code>ejecutar_herramienta()</code> o <code>responder_local()</code></td>
      <td>Filtran rutas activas 2026 de Tampico por ciudad, sentido o país (EE. UU.) y recuperan la serie histórica de operaciones de octubre (2006-2026).</td>
      <td>Resumen textual con totales de vuelos, pasajeros, carga y extremos históricos.</td>
    </tr>
    <tr>
      <td class="fn-col">consultar_aerolineas_mexico() y consultar_top_rutas_mexico_2026()</td>
      <td><code>ejecutar_herramienta()</code> o <code>responder_local()</code></td>
      <td>Consultan rankings y evolución 2016-2026 por aerolínea en México (19,791 registros) y Top 10 nacional o internacional 2026 (usando regex de palabra exacta <code>\\bnacional(?:es)?\\b</code>).</td>
      <td>Ranking numerado con unidades, fuente AFAC/SASE y aviso de corte parcial.</td>
    </tr>
    <tr>
      <td class="fn-col">consultar_gemini() y responder_asistente()</td>
      <td><code>_on_chat_submit()</code> mediante <code>asyncio.to_thread</code></td>
      <td>Orquestan llamadas multi-turno en <code>client.interactions.create</code> resolviendo llamadas <code>function_call</code> hasta 4 pasos, con caída automática a <code>responder_local()</code> ante error o falta de clave.</td>
      <td>Diccionario con respuesta final, <code>interaction_id</code>, <code>modo</code>, herramientas y latencia.</td>
    </tr>
    <tr>
      <td class="fn-col">log_evento() y guardar_evento_csv()</td>
      <td>Radar, Mapas, Clima y Asistente IA en <code>app.py</code></td>
      <td>Escriben cada evento operativo en <code>telemetria_tampico.csv</code> sin registrar secretos ni duplicar lecturas periódicas sin cambios, actualizando <code>telemetry_tick</code>.</td>
      <td>Fila persistida en CSV y refresco de KPIs y tabla en pestaña 6.</td>
    </tr>
  </tbody>
</table>

<!-- PÁGINA 9: ALGORITMO PRINCIPAL -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">7. Algoritmo Principal del Sistema (Flujo Lógico)</h2>
<p>
  La secuencia completa de ejecución desde la carga de catálogos hasta el despacho de interacciones históricas, en tiempo real y conversacionales sigue el algoritmo ilustrado a continuación:
</p>
{_svg_algoritmo_principal()}
<p>
  En cada ciclo operativo, la arquitectura de <b>AeroTAM 360</b> garantiza tres propiedades fundamentales: <b>(1)</b> ninguna respuesta numérica del Asistente IA se genera sin respaldo en herramientas Python ejecutadas sobre los conjuntos de datos o APIs reales; <b>(2)</b> cualquier caída externa en radar, clima o clave API activa automáticamente una ruta de respaldo local sin detener el tablero; y <b>(3)</b> las acciones visuales sobre el mapa y las consultas relevantes dejan trazabilidad medible en latencia y módulo dentro de la bitácora CSV.
</p>
<h3 class="sub-title">7.1 Pseudocódigo de Orquestación Asíncrona y Respaldo</h3>
<div class="pseudo-box"><span class="kw">ALGORITMO</span> Orquestacion_AeroTAM_360
  <span class="cm">// Fase de inicialización al arranque de app.py</span>
  DATOS &lt;- cargar_datos_asistente(PROC_DIR, RAW_DIR)
  API_KEY &lt;- leer_api_key_entorno(BASE_DIR)   <span class="cm">// Lectura segura desde .env</span>

  <span class="cm">// Ciclos reactivos independientes por pestaña activa</span>
  <span class="kw">SI</span> pestaña == "Radar en Vivo" <span class="kw">ENTONCES</span>
    vuelos &lt;- <span class="kw">AWAIT</span> to_thread(obtener_vuelos_adsb_tampico) <span class="cm">// FR24 -&gt; adsb.fi -&gt; OpenSky -&gt; CSV</span>
    enviar_websocket("radar_update", vuelos)
  <span class="kw">SI</span> pestaña == "Clima en Vivo" <span class="kw">ENTONCES</span>
    (metar, taf) &lt;- <span class="kw">AWAIT</span> gather(to_thread(obtener_metar_24h_mmtm), to_thread(obtener_taf_mmtm))
    evaluar_alerta_VFR_IFR(metar)
  <span class="kw">CUANDO</span> usuario_envia_pregunta(texto, api_key, prev_id) <span class="kw">HACER</span>
    <span class="kw">SI</span> api_key válida <span class="kw">ENTONCES</span> res &lt;- consultar_gemini(texto, tools=8, previous_interaction_id=prev_id)
    <span class="kw">SI NO o FALLO</span>    <span class="kw">ENTONCES</span> res &lt;- responder_local(texto, DATOS)  <span class="cm">// Respaldo Pandas sin latencia de red</span>
    log_evento("Asistente IA", res.modo, res.latencia)
<span class="kw">FIN ALGORITMO</span></div>

<!-- PÁGINA 10: CAMBIOS REALIZADOS Y ERRORES CORREGIDOS -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">8. Cambios Realizados, Mejoras Implementadas y Errores Corregidos</h2>
<h3 class="sub-title">8.1 Funcionalidades y mejoras arquitectónicas implementadas</h3>
<ul class="tech-list">
  <li><b>Consolidación modular en un solo tablero Shiny:</b> Unificación de análisis AFAC, estacionalidad, mapas geoespaciales, clima NOAA, telemetría CSV y Asistente IA bajo una navegación unificada en <code>app.py</code> (eliminando módulos ruidosos o redundantes de ML/sentimientos y extracción PDF externa).</li>
  <li><b>Radar en vivo con origen, destino y filtrado para Tampico:</b> Migración desde captura pasiva local hacia streaming reactivo con <code>FlightRadar24</code> (filtrado a vuelos que llegan o salen de <code>TAM</code>), cruce de códigos contra 110 aeropuertos e itinerario programado inferior.</li>
  <li><b>Integración del Asistente IA con Gemini Interactions API:</b> Incorporación de <code>asistente_ia.py</code> conectado a las bases locales de Tampico y México (<code>afac_aerolineas_2016_2026.csv</code> y SASE 2026), carga privada de API key mediante <code>.env</code> y diseño renovado con barra compacta de chips de consulta rápida y estado de herramientas en vivo.</li>
  <li><b>Controles JS instantáneos y optimización de latencia:</b> Desacoplamiento de los botones del radar respecto al servidor para respuesta inmediata sobre Leaflet y selección de <code>gemini-3.5-flash-lite</code> como modelo predeterminado (<code>~3.4-6.4</code> s frente a latencias prolongadas en pensamiento profundo).</li>
</ul>

<h3 class="sub-title">8.2 Bitácora técnica de errores diagnosticados y corregidos</h3>
<table class="std-table">
  <thead>
    <tr>
      <th style="width:27%;">Incidencia / Error Detectado</th>
      <th style="width:33%;">Causa Raíz Identificada</th>
      <th style="width:40%;">Solución Técnica Aplicada</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>Lecturas ADS-B sin aeropuerto de origen ni destino</td>
      <td>Los transpondedores ADS-B puros solo transmiten posición, rumbo, altitud e identificador, omitiendo rutas comerciales.</td>
      <td>Se integró consulta filtrada a <code>FlightRadar24 (?airport=TAM)</code> con respaldo <code>adsb.fi / OpenSky</code> y cruce IATA contra catálogo OurAirports.</td>
    </tr>
    <tr>
      <td>Colisión de filtro nacional vs. internacional en SASE 2026</td>
      <td>La subcadena <code>"nacional"</code> estaba contenida en <code>"internacional"</code> y <code>\\bnacionales?\\b</code> fallaba ante la forma singular, devolviendo <code>REG NAC</code>.</td>
      <td>Sustitución por límites de palabra exactos <code>r"\\bnacional(?:es)?\\b"</code> y <code>r"\\binternacional(?:es)?\\b"</code> en <code>consultar_top_rutas_mexico_2026()</code> y <code>responder_local()</code>.</td>
    </tr>
    <tr>
      <td>Falso positivo con <code>"México"</code> al buscar aerolíneas en motor local</td>
      <td>La tokenización de nombres de aerolínea incluía la palabra <code>"mexico"</code>, capturando preguntas generales de evolución nacional bajo <i>MCS Aerocarga de México</i>.</td>
      <td>Se añadió un conjunto de tokens excluidos (<code>mexico</code>, <code>transportes</code>, <code>aerea</code>, <code>carga</code>, etc.) en <code>_alias_aerolinea()</code> y filtrado por aerolínea en modo evolución.</td>
    </tr>
    <tr>
      <td>Botones <i>Encuadrar mapa</i> y <i>Limpiar estelas</i> sin respuesta visible</td>
      <td>Dependían de ida y vuelta al servidor en cola tras el streaming, solo borraban <code>planeTrails</code> ignorando <code>routeLayerGroup</code> y fallaban al no centrarse con zoom adecuado.</td>
      <td>Se agregaron listeners JS delegados en cliente (<code>encuadrarVuelos()</code> y <code>limpiarEstelas()</code>), bandera <code>ocultarTrayectorias</code> y toast visual <code>#radar_map_toast</code>.</td>
    </tr>
    <tr>
      <td>Tiempo de respuesta superior a 30 s en consultas con Gemini</td>
      <td>El modelo inicial <code>gemini-4-hydrogen</code> ejecutaba razonamiento profundo por defecto incluso en consultas simples de datos.</td>
      <td>Se fijó <code>gemini-3.5-flash-lite</code> como predeterminado (latencias medidas de <code>3.4-6.4</code> s) y se configuró <code>thinking_level="low"</code> cuando se selecciona Hydrogen.</td>
    </tr>
    <tr>
      <td>Interfaz de chat estrecha y carga manual repetitiva de API key</td>
      <td>La columna de ejemplos ocupaba la barra lateral reduciendo el área conversacional y obligaba a reingresar la clave en cada reinicio.</td>
      <td>Se diseñó una cuadrícula superior de <code>8</code> chips rápidos (<code>ETIQUETAS_EJEMPLO_CHAT</code>), panel lateral desplegable con carga desde <code>.env</code> e indicador en vivo de herramientas.</td>
    </tr>
  </tbody>
</table>

<!-- PÁGINA 11: EVIDENCIAS EN EJECUCIÓN (FIGURA 1 Y FIGURA 2) -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">9. Evidencias del Sistema en Ejecución</h2>
<h3 class="sub-title">9.1 Interfaz Web y Visualizaciones Estadísticas</h3>
<p class="fig-caption">
  <b>Figura 1:</b> Vista real de la interfaz web de <b>AeroTAM 360</b> en ejecución local (<code>http://127.0.0.1:8000</code>), mostrando el encabezado ejecutivo del aeropuerto (<code>TAM / MMTM</code>), la barra superior de seis pestañas, los filtros reactivos laterales, tarjetas KPI y las series anuales y mensuales oficiales de la AFAC.
</p>
<div class="browser-frame">
  <img src="{img_ui}" alt="Captura real de AeroTAM 360 en ejecución"/>
</div>

<p class="fig-caption">
  <b>Figura 2:</b> Gráficas analíticas generadas directamente desde los conjuntos oficiales procesados (<code>tam_rutas_2026.csv</code> y <code>tampico_mensual_historico.csv</code>): a la izquierda, <i>Top 8 Destinos Activos de Tampico en 2026</i> liderado por Ciudad de México y Monterrey; a la derecha, <i>Evolución Anual de Pasajeros (2018-2026)</i> destacando el impacto pandémico de 2020 (<code>264,180</code> pax) y el corte enero-octubre de 2026 (<code>513,064</code> pax).
</p>
<div class="two-charts">
  <div class="chart-card"><img src="{img_top_dest}" alt="Top 8 destinos 2026"/></div>
  <div class="chart-card"><img src="{img_anual_tam}" alt="Evolución anual TAM"/></div>
</div>

<!-- PÁGINA 12: EVIDENCIAS (FIGURA 3 TELEMETRÍA Y TABLA 2026) -->
<div class="page-break"></div>
<h3 class="sub-title" style="margin-top:0;">9.2 Panel de Telemetría y Red de Rutas 2026</h3>
<p class="fig-caption">
  <b>Figura 3:</b> Indicadores y visualización de auditoría operativa calculados directamente sobre <code>datos/processed/telemetria_tampico.csv</code> tras las sesiones reales de radar streaming, clima NOAA, mapas geoespaciales y consultas al Asistente IA con Gemini:
</p>
<div class="tel-kpi-grid">
  <div class="tel-kpi-card"><div class="lbl">Eventos Auditados</div><div class="val">{total_eventos}</div></div>
  <div class="tel-kpi-card"><div class="lbl">Módulo Principal</div><div class="val" style="font-size:9.8pt;">{html.escape(mod_top)}</div></div>
  <div class="tel-kpi-card"><div class="lbl">Latencia Promedio</div><div class="val">{lat_prom:.2f} s</div></div>
  <div class="tel-kpi-card"><div class="lbl">Consultas IA Gemini</div><div class="val">{n_ia}</div></div>
</div>
<div class="tel-dark-wrap">
  <img src="{img_tel}" alt="Gráfica de telemetría operativa AeroTAM 360"/>
</div>

<p class="fig-caption">
  <b>Figura 4 (Parte 1):</b> Tabla exacta de las principales rutas activas de Tampico durante el corte <b>enero-octubre de 2026</b> (<code>tam_rutas_2026.csv</code>), agregando vuelos, pasajeros, participación porcentual sobre las 15 ciudades activas y carga transportada en kilogramos:
</p>
<div class="data-card">
  <div class="dc-title">Top 8 Destinos Conectados con Tampico (Enero-Octubre 2026)</div>
  <div class="dc-sub">Cálculo exacto sobre los {len(df_r26)} registros operativos de 2026 (incluye enlaces nacionales e internacionales a Houston y Dallas)</div>
  <table class="data-table">
    <thead>
      <tr>
        <th>Ciudad Conectada</th>
        <th>País</th>
        <th class="num">Vuelos</th>
        <th class="num">Pasajeros</th>
        <th class="num">Part. %</th>
        <th class="num">Carga (kg)</th>
      </tr>
    </thead>
    <tbody>
      {''.join(filas_rutas_html)}
    </tbody>
  </table>
</div>

<!-- PÁGINA 13: TABLA ANUAL HISTÓRICA Y CONCLUSIONES -->
<div class="page-break"></div>
<h3 class="sub-title" style="margin-top:0;">9.3 Serie Histórica Consolidada (2018-2026)</h3>
<p class="fig-caption">
  <b>Figura 4 (Parte 2):</b> Resumen histórico anual del Aeropuerto Internacional de Tampico calculado sobre el 100 % de los <code>106</code> meses disponibles en <code>tampico_mensual_historico.csv</code> (desglosando tráfico nacional, internacional, vuelos y carga aérea):
</p>
<div class="data-card">
  <div class="dc-title">Evolución Anual del Tráfico en Tampico (2018-2026)</div>
  <div class="dc-sub">Cifras oficiales AFAC · Comparativa ene-oct 2026 vs. ene-oct 2019: 84.6% de recuperación (513,064 vs. 606,681 pasajeros)</div>
  <table class="data-table">
    <thead>
      <tr>
        <th>Año</th>
        <th class="num">Pasajeros Totales</th>
        <th class="num">Pax Nacionales</th>
        <th class="num">Pax Internacionales</th>
        <th class="num">Vuelos</th>
        <th class="num">Carga (kg)</th>
      </tr>
    </thead>
    <tbody>
      {''.join(filas_anual_html)}
    </tbody>
  </table>
</div>

<h2 class="sec-title">10. Conclusiones</h2>
<p>
  El desarrollo e integración de <b>AeroTAM 360</b> consolidó una plataforma integral de Ciencia de Datos aeronáuticos dentro del ecosistema <b>Shiny for Python</b>, capaz de articular más de dos décadas de estadística oficial mexicana con monitoreo operativo en tiempo real y asistencia conversacional inteligente. La separación entre cálculo tabular exacto, streaming cliente-servidor en Leaflet y funciones asíncronas permitió ofrecer tiempos de respuesta ágiles sin sacrificar estabilidad visual.
</p>
<p>
  Desde la perspectiva analítica, dotar al Asistente IA de herramientas verificadas mediante <b>Function Calling</b> en Gemini y un respaldo determinístico en Pandas eliminó el riesgo de cifras inventadas y garantizó consistencia metodológica (como distinguir cortes parciales de diez meses en 2026 frente a años completos o aislar la contracción pandémica de 2020 en la estacionalidad).
</p>
<p>
  Finalmente, la incorporación de respaldos automáticos en cascada para radar y clima, controles instantáneos en navegador y una bitácora persistente de telemetría demuestra que combinar ingeniería de software asíncrona, geodesia aplicada e inteligencia artificial fundamentada en datos reales produce herramientas robustas, reproducibles y listas para evaluación técnica o toma de decisiones.
</p>

<!-- PÁGINA 14: BIBLIOGRAFÍA -->
<div class="page-break"></div>
<h2 class="sec-title" style="margin-top:0;">11. Bibliografía y Fuentes Consultadas</h2>
<p>
  Las fuentes documentales, estadísticas, interfaces de programación y bases de datos empleadas en el diseño, ingesta y validación de <b>AeroTAM 360</b> se enlistan a continuación en formato APA (7.a edición):
</p>

<h3 class="sub-title">11.1 Fuentes Oficiales de Datos y APIs Aeronáuticas</h3>
<div class="bib-item">
  Agencia Federal de Aviación Civil [AFAC]. (2026). <i>Estadística operacional por origen-destino (SASE) y estadística operativa de aeropuertos 2006-octubre 2026</i> [Conjuntos de datos XLSX/XLS]. Secretaría de Infraestructura, Comunicaciones y Transportes (gob.mx). <span class="bib-url">https://www.gob.mx/afac/acciones-y-programas/estadisticas-280404</span>
</div>
<div class="bib-item">
  Agencia Federal de Aviación Civil [AFAC]. (2026). <i>Resumen operacional por aerolínea en México (enero 2016-septiembre 2026)</i> [Conjunto de datos]. Secretaría de Infraestructura, Comunicaciones y Transportes. <span class="bib-url">https://www.gob.mx/afac</span>
</div>
<div class="bib-item">
  adsb.fi. (2026). <i>Open Data ADS-B Aircraft Position API v3</i> [Interfaz de programación REST]. <span class="bib-url">https://opendata.adsb.fi/api/v3/</span>
</div>
<div class="bib-item">
  FlightRadar24 AB. (2026). <i>Live Air Traffic Feed &amp; Airport Scheduled Arrivals/Departures Service (TAM)</i> [Servicio de datos aeronáuticos]. <span class="bib-url">https://www.flightradar24.com/</span>
</div>
<div class="bib-item">
  Grupo Aeroportuario del Centro Norte [OMA]. (2026). <i>Aeropuerto Internacional General Francisco Javier Mina de Tampico (TAM / MMTM): Información operativa y tráfico de pasajeros</i>. <span class="bib-url">https://www.oma.aero/es/aeropuertos/tampico/</span>
</div>
<div class="bib-item">
  National Oceanic and Atmospheric Administration [NOAA] - Aviation Weather Center. (2026). <i>METAR &amp; TAF Data API for Station MMTM</i> [Servicio meteorológico aeronáutico]. National Weather Service. <span class="bib-url">https://aviationweather.gov/data/api/</span>
</div>
<div class="bib-item">
  OpenSky Network. (2026). <i>OpenSky REST API: Live State Vectors of Aircraft</i> [Documentación técnica]. ETH Zürich &amp; armasuisse. <span class="bib-url">https://opensky-network.org/apidoc/</span>
</div>
<div class="bib-item">
  OurAirports. (2026). <i>Open Airport &amp; IATA/ICAO Geolocation Catalog</i> [Base de datos CSV abierta]. <span class="bib-url">https://ourairports.com/data/</span>
</div>

<h3 class="sub-title">11.2 Bibliografía Técnica, Frameworks y Metodología</h3>
<div class="bib-item">
  Agafonkin, V. (2024). <i>Leaflet (versión 1.9.4): An open-source JavaScript library for interactive maps</i> [Software y documentación]. <span class="bib-url">https://leafletjs.com/reference.html</span>
</div>
<div class="bib-item">
  Chapman, P., Clinton, J., Kerber, R., Khabaza, T., Reinartz, T., Shearer, C., &amp; Wirth, R. (2000). <i>CRISP-DM 1.0: Step-by-step data mining guide</i>. SPSS Inc. / CRISP-DM Consortium.
</div>
<div class="bib-item">
  Google LLC. (2026). <i>Gemini API &amp; Google Gen AI Python SDK (google-genai v3.7.0): Interactions API and Function Calling</i> [Documentación oficial]. Google AI for Developers. <span class="bib-url">https://ai.google.dev/gemini-api/docs</span>
</div>
<div class="bib-item">
  Hunter, J. D. (2007). Matplotlib: A 2D graphics environment. <i>Computing in Science &amp; Engineering</i>, 9(3), 90-95. <span class="bib-url">https://doi.org/10.1109/MCSE.2007.55</span>
</div>
<div class="bib-item">
  McKinney, W. (2010). Data structures for statistical computing in Python. En S. van der Walt &amp; J. Millman (Eds.), <i>Proceedings of the 9th Python in Science Conference (SciPy 2010)</i> (pp. 56-61). <span class="bib-url">https://pandas.pydata.org/docs/</span>
</div>
<div class="bib-item">
  Posit Software, PBC. (2026). <i>Shiny for Python (versión 1.9.0): Reactive web applications, streaming and Chat UI</i> [Documentación oficial]. <span class="bib-url">https://shiny.posit.co/py/</span>
</div>
<div class="bib-item">
  Waskom, M. (2021). seaborn: statistical data visualization. <i>Journal of Open Source Software</i>, 6(60), 3021. <span class="bib-url">https://doi.org/10.21105/joss.03021</span>
</div>

</body>
</html>
"""


def _encontrar_navegador() -> str:
    candidatos = [
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for ruta in candidatos:
        if ruta and Path(ruta).is_file():
            return str(ruta)
    raise FileNotFoundError("No se encontró Chrome ni Edge para renderizar el PDF.")


def generar_pdf() -> Path:
    html_str = construir_html()
    navegador = _encontrar_navegador()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_p = Path(tmp_dir)
        html_path = tmp_p / "manual_aerotam.html"
        tmp_pdf = tmp_p / "manual_aerotam.pdf"
        prof_dir = tmp_p / "browser_prof"
        prof_dir.mkdir(exist_ok=True)
        html_path.write_text(html_str, encoding="utf-8")

        cmd = [
            navegador,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            f"--user-data-dir={prof_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={tmp_pdf}",
            html_path.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not tmp_pdf.is_file():
            raise RuntimeError(f"Error al imprimir PDF ({res.returncode}): {res.stderr or res.stdout}")
        shutil.copy2(tmp_pdf, OUT_PDF)

    print(f"Manual técnico generado exitosamente en: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")
    return OUT_PDF


if __name__ == "__main__":
    generar_pdf()
