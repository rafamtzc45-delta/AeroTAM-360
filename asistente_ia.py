"""
Asistente de consultas para el Aeropuerto Internacional de Tampico y aviación mexicana.
Combina Gemini (Interactions API con Function Calling) y un motor local en Pandas
como respaldo automático cuando no hay API key o falla la conexión.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time
import unicodedata

import pandas as pd

try:
    from google import genai
except ImportError:
    genai = None


MODELOS_GEMINI = {
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite (Recomendado - Rápido)",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen (Análisis profundo)",
}

PREGUNTAS_EJEMPLO_CHAT = [
    ("ej_chat_1", "¿Qué vuelos hacia o desde Tampico están activos en vivo ahora y qué llegadas siguen?"),
    ("ej_chat_2", "¿Cómo está el clima actual en Tampico (METAR) y qué pronostica el TAF?"),
    ("ej_chat_3", "¿Cómo evolucionaron los pasajeros en México de 2016 a 2026 y qué pasó en 2020?"),
    ("ej_chat_4", "¿Cuáles son las 5 aerolíneas con más pasajeros en 2025?"),
    ("ej_chat_5", "¿Qué porcentaje de recuperación tiene Tampico en 2026 frente a 2019 y cómo va la carga aérea?"),
    ("ej_chat_6", "¿Cuál es el mes con más movimiento en Tampico y por qué se excluye 2020?"),
    ("ej_chat_7", "¿Qué ciudades de Estados Unidos conecta Tampico y cuántos vuelos y carga tuvo con Houston?"),
    ("ej_chat_8", "¿Cuáles son las rutas internacionales Top Ten de México en 2026?"),
]

ETIQUETAS_EJEMPLO_CHAT = {
    "ej_chat_1": "Vuelos en vivo TAM",
    "ej_chat_2": "Clima METAR y TAF",
    "ej_chat_3": "Evolución MX 2016-2026",
    "ej_chat_4": "Top 5 aerolíneas 2025",
    "ej_chat_5": "Recuperación TAM 2026",
    "ej_chat_6": "Estacionalidad Tampico",
    "ej_chat_7": "Rutas TAM - EE.UU.",
    "ej_chat_8": "Top 10 rutas int. 2026",
}

MENSAJE_BIENVENIDA_CHAT = (
    "Hola. Puedo responder consultas sobre estadísticas de **Tampico (AFAC 2006-2026)**, "
    "**aerolíneas en México (2016-2026)**, **rutas Top Ten 2026**, **vuelos en vivo hacia o desde TAM** "
    "y **clima actual (METAR/TAF)**.\n\n"
    "Elige una consulta rápida arriba o escribe tu propia pregunta."
)

SYSTEM_INSTRUCTION = (
    "Eres el asistente de datos del tablero del Aeropuerto Internacional de Tampico (TAM / MMTM). "
    "Responde siempre en español claro, directo y sin adornos innecesarios. "
    "Regla obligatoria: nunca inventes ni estimes cifras. Antes de dar cualquier dato numérico, "
    "estado de vuelos en vivo, clima o ranking, llama a la herramienta correspondiente para consultar "
    "los DataFrames y APIs reales del proyecto. "
    "Cita siempre la fuente y el periodo de cobertura que devuelvan las herramientas, y advierte cuando un dato de 2026 "
    "sea parcial (enero-septiembre en aerolíneas o enero-octubre en rutas/Tampico) para evitar comparaciones injustas con años de 12 meses."
)

MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
MESES_LARGOS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
HOJAS_SASE_DATOS = ["REG NAC", "REG INT", "FLET NAC", "FLET INT"]
HOJA_SASE_TOP_TEN = "Top Ten O-D Reg"


@dataclass
class DatosAsistente:
    """Contenedor de los conjuntos de datos históricos y operativos para el asistente."""

    aerolineas: pd.DataFrame
    tam_mensual: pd.DataFrame
    tam_rutas_hist: pd.DataFrame
    tam_historico: pd.DataFrame
    tam_rutas_2026: pd.DataFrame
    sase_rutas: pd.DataFrame
    sase_top_ten: pd.DataFrame
    periodos: dict[str, str]


def _normalizar(texto: object) -> str:
    txt = "" if pd.isna(texto) else str(texto)
    txt = unicodedata.normalize("NFKD", txt)
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", txt.casefold()).strip()


def _texto_excel(valor: object) -> str:
    if pd.isna(valor):
        return ""
    if isinstance(valor, (int, float)) and float(valor).is_integer():
        return str(int(valor))
    return str(valor).strip()


def _numero(valor: float | int) -> str:
    return f"{float(valor):,.0f}"


def _decimal(valor: float | int) -> str:
    return f"{float(valor):,.1f}"


def leer_api_key_entorno(base_dir: Path) -> str:
    """Lee GEMINI_API_KEY de variables de entorno o del archivo .env local si existe."""
    env_val = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_val:
        return env_val
    env_file = Path(base_dir) / ".env"
    if env_file.is_file():
        try:
            for linea in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                ln = linea.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                if k.strip() == "GEMINI_API_KEY":
                    return v.strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def _inicio_bloques_sase(es_internacional: bool) -> tuple[int, int, int]:
    primera_col = 4 if es_internacional else 2
    return (primera_col, primera_col + 13, primera_col + 26)


def _ultimo_mes_observado(hojas: dict[str, pd.DataFrame]) -> int:
    ultimo = 0
    for nombre in HOJAS_SASE_DATOS:
        if nombre not in hojas:
            continue
        raw = hojas[nombre]
        inicios = _inicio_bloques_sase(nombre in {"REG INT", "FLET INT"})
        for mes in range(12):
            total_mes = 0.0
            for inicio in inicios:
                if inicio + mes < raw.shape[1]:
                    valores = pd.to_numeric(raw.iloc[6:, inicio + mes], errors="coerce")
                    total_mes += float(valores.fillna(0).sum())
            if total_mes > 0:
                ultimo = max(ultimo, mes + 1)
    return ultimo or 12


def _cargar_sase_rutas(hojas: dict[str, pd.DataFrame], ultimo_mes: int) -> pd.DataFrame:
    tablas: list[pd.DataFrame] = []
    for nombre in HOJAS_SASE_DATOS:
        if nombre not in hojas:
            continue
        raw = hojas[nombre]
        internacional = nombre in {"REG INT", "FLET INT"}
        inicios = _inicio_bloques_sase(internacional)
        base = raw.iloc[6:].reset_index(drop=True)
        col_dest = 2 if internacional else 1
        origen = base.iloc[:, 0].fillna("").astype(str).str.strip()
        destino = base.iloc[:, col_dest].fillna("").astype(str).str.strip()
        validas = origen.ne("") & destino.ne("")
        if not validas.any():
            continue

        identidades = pd.DataFrame({
            "Origen": origen.loc[validas].to_numpy(),
            "Pais_Origen": (
                base.iloc[:, 1].fillna("").astype(str).str.strip().loc[validas].to_numpy()
                if internacional else ""
            ),
            "Destino": destino.loc[validas].to_numpy(),
            "Pais_Destino": (
                base.iloc[:, 3].fillna("").astype(str).str.strip().loc[validas].to_numpy()
                if internacional else ""
            ),
        })

        for mes_idx in range(ultimo_mes):
            cols_mes = [inicio + mes_idx for inicio in inicios]
            valores = (
                base.loc[validas, cols_mes]
                .apply(pd.to_numeric, errors="coerce")
                .fillna(0)
                .to_numpy(dtype=float)
            )
            tabla_mes = identidades.copy()
            tabla_mes["Mes_Num"] = mes_idx + 1
            tabla_mes["Mes"] = MESES[mes_idx]
            tabla_mes["Vuelos"] = valores[:, 0]
            tabla_mes["Pasajeros"] = valores[:, 1]
            tabla_mes["Carga_kg"] = valores[:, 2]
            tabla_mes["Hoja"] = nombre
            tablas.append(tabla_mes)

    if not tablas:
        return pd.DataFrame(
            columns=["Origen", "Pais_Origen", "Destino", "Pais_Destino", "Mes_Num", "Mes", "Vuelos", "Pasajeros", "Carga_kg", "Hoja"]
        )
    return pd.concat(tablas, ignore_index=True)


def _cargar_sase_top_ten(raw: pd.DataFrame, ultimo_mes: int) -> pd.DataFrame:
    registros: list[dict[str, object]] = []
    titulos = {
        "pasajeros": ("principales rutas de transporte de pasajeros", 1),
        "carga": ("principales rutas de transporte de mercancia", 14),
    }
    periodo = f"Enero-{MESES[ultimo_mes - 1]} 2026"

    for tipo, (frase, col_titulo) in titulos.items():
        for fila in range(raw.shape[0]):
            titulo = _normalizar(raw.iat[fila, col_titulo]) if col_titulo < raw.shape[1] else ""
            if frase not in titulo:
                continue
            etq_serv = _normalizar(raw.iat[fila + 1, col_titulo]) if fila + 1 < raw.shape[0] else ""
            if "internacional" in etq_serv:
                servicio = "REG INT"
            elif "nacional" in etq_serv:
                servicio = "REG NAC"
            else:
                continue

            fila_hdr = fila + 3
            col_2026 = next(
                (c for c in range(col_titulo + 1, raw.shape[1]) if _texto_excel(raw.iat[fila_hdr, c]) == "2026"),
                None,
            )
            if col_2026 is None:
                continue

            for idx in range(fila_hdr + 1, raw.shape[0]):
                ruta = _texto_excel(raw.iat[idx, col_titulo])
                if not ruta or _normalizar(ruta) in {"otros", "total"}:
                    break
                valor = pd.to_numeric(pd.Series([raw.iat[idx, col_2026]]), errors="coerce").iloc[0]
                if pd.isna(valor):
                    continue
                if tipo == "pasajeros":
                    valor = round(float(valor) * 1000)
                    indicador, unidad = "Pasajeros", "pasajeros"
                else:
                    indicador, unidad = "Carga", "toneladas"
                registros.append({
                    "Servicio": servicio,
                    "Indicador": indicador,
                    "Ruta": ruta,
                    "Valor_2026": float(valor),
                    "Unidad": unidad,
                    "Periodo": periodo,
                })
    return pd.DataFrame.from_records(
        registros,
        columns=["Servicio", "Indicador", "Ruta", "Valor_2026", "Unidad", "Periodo"],
    )


def cargar_datos_asistente(proc_dir: Path, raw_dir: Path) -> DatosAsistente:
    """Carga los datasets procesados y el libro SASE de la AFAC para el asistente."""
    aerolineas = pd.read_csv(proc_dir / "afac_aerolineas_2016_2026.csv", encoding="utf-8-sig")
    aerolineas.columns = [str(c).strip().lstrip("\ufeff") for c in aerolineas.columns]
    aerolineas["Aerolinea"] = aerolineas["Aerolinea"].fillna("").astype(str).str.strip()
    aerolineas["Servicio"] = aerolineas["Servicio"].fillna("").astype(str).str.strip()
    aerolineas["Año"] = pd.to_numeric(aerolineas["Año"], errors="coerce").astype("Int64")
    aerolineas["Id_mes"] = pd.to_numeric(aerolineas["Id_mes"], errors="coerce").astype("Int64")
    aerolineas["Pasajeros"] = pd.to_numeric(aerolineas["Pasajeros"], errors="coerce").fillna(0)
    aerolineas = aerolineas.dropna(subset=["Año", "Id_mes"]).reset_index(drop=True)

    tam_mensual = pd.read_csv(proc_dir / "tampico_mensual_historico.csv", encoding="utf-8-sig")
    tam_rutas_hist = pd.read_csv(proc_dir / "tampico_rutas_historico.csv", encoding="utf-8-sig")
    tam_historico = pd.read_csv(proc_dir / "tam_historico_2006_2026.csv", encoding="utf-8-sig")
    tam_rutas_2026 = pd.read_csv(proc_dir / "tam_rutas_2026.csv", encoding="utf-8-sig")

    ruta_sase = raw_dir / "afac" / "Estadistica_operacional_por_origen-destino_Tr__sase-octubre-2026-27112026.xlsx"
    if ruta_sase.is_file():
        hojas = pd.read_excel(ruta_sase, sheet_name=None, header=None, engine="openpyxl")
        ultimo_mes_sase = _ultimo_mes_observado(hojas)
        sase_rutas = _cargar_sase_rutas(hojas, ultimo_mes_sase)
        sase_top_ten = _cargar_sase_top_ten(hojas[HOJA_SASE_TOP_TEN], ultimo_mes_sase) if HOJA_SASE_TOP_TEN in hojas else pd.DataFrame()
    else:
        ultimo_mes_sase = 10
        sase_rutas = pd.DataFrame()
        sase_top_ten = pd.DataFrame()

    primer_anio = int(aerolineas["Año"].min())
    ultimo_anio = int(aerolineas["Año"].max())
    mes_afac = int(aerolineas.loc[aerolineas["Año"] == ultimo_anio, "Id_mes"].max())
    mes_rutas = int(tam_rutas_2026["Mes_Num"].max())
    anio_hist_min = int(tam_historico["Anio"].min())
    anio_hist_max = int(tam_historico["Anio"].max())

    periodos = {
        "aerolineas": f"enero de {primer_anio} a {MESES_LARGOS[mes_afac - 1]} de {ultimo_anio}",
        "aerolineas_cobertura": f"{ultimo_anio}: enero-{MESES_LARGOS[mes_afac - 1]} (incompleto)",
        "tam_mensual": "enero de 2018 a octubre de 2026 (2026 incompleto)",
        "tam_historico": f"octubre de {anio_hist_min} a octubre de {anio_hist_max} (corte de octubre por año)",
        "tam_rutas": f"enero-{MESES_LARGOS[mes_rutas - 1]} de 2026",
        "sase": f"enero-{MESES_LARGOS[ultimo_mes_sase - 1]} de 2026",
    }

    return DatosAsistente(
        aerolineas=aerolineas,
        tam_mensual=tam_mensual,
        tam_rutas_hist=tam_rutas_hist,
        tam_historico=tam_historico,
        tam_rutas_2026=tam_rutas_2026,
        sase_rutas=sase_rutas,
        sase_top_ten=sase_top_ten,
        periodos=periodos,
    )


def _alias_aerolinea(nombre: str) -> set[str]:
    norm = _normalizar(nombre)
    alias = {norm} if norm else set()
    sin_par = re.sub(r"\([^)]*\)", " ", nombre)
    alias.add(_normalizar(sin_par))
    for grp in re.findall(r"\(([^)]*)\)", nombre):
        alias.add(_normalizar(grp))
    tokens = _normalizar(sin_par).split()
    stop_tokens = {
        "airline", "airlines", "airways", "aerolinea", "aerolineas", "mexico",
        "transportes", "transporte", "aereos", "aerea", "aereo", "lineas", "linea", "lines",
        "aviacion", "carga", "cargo", "express", "internacional", "nacional",
        "servicios", "servicio", "grupo", "compania", "del", "las", "los", "para",
    }
    alias.update(t for t in tokens if len(t) >= 4 and t not in stop_tokens)
    return {a for a in alias if a}


def _buscar_aerolineas(pregunta: str, df: pd.DataFrame) -> list[str]:
    consulta = _normalizar(pregunta)
    coincidencias: list[tuple[int, str]] = []
    for nombre in sorted(df["Aerolinea"].dropna().astype(str).unique()):
        for alias in _alias_aerolinea(nombre):
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", consulta):
                coincidencias.append((len(alias), nombre))
    if not coincidencias:
        return []
    max_len = max(l for l, _ in coincidencias)
    return sorted({nombre for l, nombre in coincidencias if l == max_len})


def _buscar_ciudad_tam(pregunta: str, rutas: pd.DataFrame) -> str | None:
    consulta = _normalizar(pregunta)
    if any(w in consulta for w in ("cdmx", "ciudad de mexico", "df")):
        consulta += " mexico"
    coincidencias: list[tuple[int, str]] = []
    for ciudad in sorted(rutas["Ciudad_Conectada"].dropna().astype(str).unique()):
        c_norm = _normalizar(ciudad)
        alias = {c_norm}
        alias.update(_normalizar(parte) for parte in re.split(r"[-/]", ciudad) if len(_normalizar(parte)) >= 4)
        for nom in alias:
            if nom and re.search(rf"(?<![a-z0-9]){re.escape(nom)}(?![a-z0-9])", consulta):
                coincidencias.append((len(nom), ciudad))
    if not coincidencias:
        return None
    max_len = max(l for l, _ in coincidencias)
    candidatos = sorted({ciudad for l, ciudad in coincidencias if l == max_len})
    return candidatos[0] if len(candidatos) == 1 else None


# Implementación de herramientas consultables por Gemini y por el respaldo local

def consultar_trafico_tampico(
    datos: DatosAsistente,
    anio_inicio: int = 2018,
    anio_fin: int = 2026,
    metrica: str = "pasajeros",
) -> str:
    col = metrica if metrica in ("pasajeros", "vuelos", "carga_kg") else "pasajeros"
    a1 = max(2018, min(2026, int(anio_inicio)))
    a2 = max(a1, min(2026, int(anio_fin)))
    df = datos.tam_mensual[datos.tam_mensual["anio"].between(a1, a2)].copy()
    if df.empty:
        return "No hay datos de Tampico para ese rango de años."

    anual = df.groupby("anio", as_index=False).agg(
        total=(col, "sum"),
        prom_mes=(col, "mean"),
        pax=("pasajeros", "sum"),
        pax_int=("pax_internacional", "sum"),
    )
    etq = {"pasajeros": "pasajeros", "vuelos": "vuelos", "carga_kg": "kg de carga"}[col]
    lineas = [
        f"- {int(r['anio'])}{' (Ene-Oct)' if int(r['anio']) == 2026 else ''}: {_numero(r['total'])} {etq} (promedio {_numero(r['prom_mes'])}/mes)"
        for _, r in anual.iterrows()
    ]

    v_19 = datos.tam_mensual[(datos.tam_mensual["anio"] == 2019) & (datos.tam_mensual["mes"] <= 10)][col].sum()
    v_26 = datos.tam_mensual[(datos.tam_mensual["anio"] == 2026) & (datos.tam_mensual["mes"] <= 10)][col].sum()
    recup_txt = f"{(v_26 / v_19) * 100:.1f}%" if v_19 else "N/D"

    idx_max = df[col].idxmax()
    idx_min = df[col].idxmin()
    f_max = df.loc[idx_max]
    f_min = df.loc[idx_min]

    total_periodo = df[col].sum()
    pax_int_tot = df["pax_internacional"].sum()
    pax_nac_tot = df["pasajeros"].sum() - pax_int_tot

    return (
        f"Tráfico histórico de Tampico ({a1}-{a2}) para {etq}:\n"
        f"- Total en el periodo: {_numero(total_periodo)} {etq} (promedio mensual {_numero(df[col].mean())}).\n"
        f"- Recuperación Ene-Oct 2026 vs. Ene-Oct 2019: {recup_txt} ({_numero(v_26)} vs. {_numero(v_19)}).\n"
        f"- Mes máximo: {f_max['mes_nombre']} {int(f_max['anio'])} ({_numero(f_max[col])} {etq}).\n"
        f"- Mes mínimo: {f_min['mes_nombre']} {int(f_min['anio'])} ({_numero(f_min[col])} {etq}).\n"
        f"- Pasajeros del periodo por mercado: Nacional {_numero(pax_nac_tot)} | Internacional {_numero(pax_int_tot)}.\n"
        "Desglose anual:\n" + "\n".join(lineas) + "\n"
        f"Fuente: tampico_mensual_historico.csv (AFAC) | Periodo: {datos.periodos['tam_mensual']}."
    )


def consultar_estacionalidad_tampico(datos: DatosAsistente, excluir_2020: bool = True) -> str:
    anios_ok = [2018, 2019, 2021, 2022, 2023, 2024, 2025] if excluir_2020 else list(range(2018, 2026))
    sub = datos.tam_mensual[datos.tam_mensual["anio"].isin(anios_ok)]
    res = sub.groupby(["mes", "mes_nombre"], as_index=False)["pasajeros_dia_prom"].mean().sort_values("mes")
    prom = res["pasajeros_dia_prom"].mean()
    pico = res.loc[res["pasajeros_dia_prom"].idxmax()]
    valle = res.loc[res["pasajeros_dia_prom"].idxmin()]
    lineas = [f"- {r['mes_nombre']}: {_numero(r['pasajeros_dia_prom'])} pasajeros/día" for _, r in res.iterrows()]
    nota = "excluyendo 2020 y 2026 incompleto" if excluir_2020 else "incluyendo 2020 (sin 2026 incompleto)"
    return (
        f"Estacionalidad diaria de Tampico ({nota}, ajustada por días de cada mes):\n"
        f"- Mes más alto: {pico['mes_nombre']} ({_numero(pico['pasajeros_dia_prom'])}/día).\n"
        f"- Mes más bajo: {valle['mes_nombre']} ({_numero(valle['pasajeros_dia_prom'])}/día).\n"
        f"- Promedio diario general: {_numero(prom)}/día.\n"
        + "\n".join(lineas)
        + "\nFuente: tampico_mensual_historico.csv (AFAC)."
    )


def consultar_rutas_tampico(
    datos: DatosAsistente,
    ciudad: str = "",
    sentido: str = "",
    solo_usa: bool = False,
    incluir_historico: bool = False,
) -> str:
    df = datos.tam_rutas_2026.copy()
    activas_2026 = set(df["Ciudad_Conectada"].dropna().astype(str).str.strip().str.upper())
    historicas = set(datos.tam_rutas_hist["ciudad_conectada"].dropna().astype(str).str.strip().str.upper())

    if solo_usa:
        usa = df[df["Pais_Conectado"].map(_normalizar).eq("estados unidos")]
        if usa.empty:
            return "No hay registros de conexiones con Estados Unidos en tam_rutas_2026.csv."
        resumen = usa.groupby("Ciudad_Conectada", as_index=False)[["Pasajeros", "Vuelos", "Carga_kg"]].sum().sort_values("Pasajeros", ascending=False)
        lineas = [
            f"- {r['Ciudad_Conectada']}: {_numero(r['Pasajeros'])} pasajeros, {_numero(r['Vuelos'])} vuelos, {_decimal(r['Carga_kg'])} kg carga"
            for _, r in resumen.iterrows()
        ]
        return (
            "Ciudades de Estados Unidos conectadas con Tampico en 2026 (salidas + llegadas):\n"
            + "\n".join(lineas)
            + f"\nFuente: tam_rutas_2026.csv | Periodo: {datos.periodos['tam_rutas']} (parcial 10 meses)."
        )

    ciudad_res = _buscar_ciudad_tam(ciudad, df) if ciudad else None
    if ciudad and not ciudad_res:
        return (
            f"No encontré '{ciudad}' en tam_rutas_2026.csv. Ciudades activas en 2026: "
            + ", ".join(sorted(activas_2026))
        )

    if ciudad_res:
        sub = df[df["Ciudad_Conectada"] == ciudad_res]
        if sentido and _normalizar(sentido) in ("salida", "llegada"):
            sub = sub[sub["Sentido"].map(_normalizar) == _normalizar(sentido)]
        pax = sub["Pasajeros"].sum()
        vuelos = sub["Vuelos"].sum()
        carga = sub["Carga_kg"].sum()
        dir_txt = f" ({sentido})" if sentido else " (llegadas y salidas sumadas)"
        return (
            f"Conexión Tampico - {ciudad_res}{dir_txt}: {_numero(vuelos)} vuelos, "
            f"{_numero(pax)} pasajeros y {_decimal(carga)} kg de carga.\n"
            f"Fuente: tam_rutas_2026.csv | Periodo: {datos.periodos['tam_rutas']}."
        )

    ranking = df.groupby("Ciudad_Conectada", as_index=False)[["Pasajeros", "Vuelos", "Carga_kg"]].sum().sort_values("Pasajeros", ascending=False)
    lineas = [
        f"{i}. {r['Ciudad_Conectada']}: {_numero(r['Pasajeros'])} pax ({_numero(r['Vuelos'])} vuelos, {_decimal(r['Carga_kg'])} kg)"
        for i, (_, r) in enumerate(ranking.head(10).iterrows(), start=1)
    ]
    extra_hist = ""
    if incluir_historico:
        suspendidas = sorted(historicas - activas_2026)
        extra_hist = f"\nCiudades históricas (2018-2026): {len(historicas)} totales vs. {len(activas_2026)} activas en 2026. Históricas inactivas en 2026: {', '.join(suspendidas)}."
    return (
        f"Principales rutas de Tampico en 2026 ({len(activas_2026)} ciudades activas):\n"
        + "\n".join(lineas)
        + extra_hist
        + f"\nFuente: tam_rutas_2026.csv | Periodo: {datos.periodos['tam_rutas']}."
    )


def consultar_operaciones_octubre_tampico(datos: DatosAsistente, anio: int | None = None) -> str:
    df = datos.tam_historico.sort_values("Anio")
    minimo = df.loc[df["Operaciones_Octubre"].idxmin()]
    maximo = df.loc[df["Operaciones_Octubre"].idxmax()]
    extremos = (
        f"Máximo de la serie: {int(maximo['Anio'])} ({_numero(maximo['Operaciones_Octubre'])} ops). "
        f"Mínimo de la serie: {int(minimo['Anio'])} ({_numero(minimo['Operaciones_Octubre'])} ops)."
    )
    if anio is not None:
        fila = df[df["Anio"] == int(anio)]
        if fila.empty:
            return f"No hay registro de octubre para Tampico en {anio}. {extremos} Periodo: {datos.periodos['tam_historico']}."
        cant = fila.iloc[0]["Operaciones_Octubre"]
        return (
            f"Tampico tuvo {_numero(cant)} operaciones en octubre de {int(anio)}. {extremos}\n"
            f"Fuente: tam_historico_2006_2026.csv | Periodo: {datos.periodos['tam_historico']}."
        )
    recientes = [f"{int(r['Anio'])}: {_numero(r['Operaciones_Octubre'])}" for _, r in df.tail(6).iterrows()]
    return (
        f"Operaciones de octubre en Tampico (2006-2026): {extremos}\n"
        f"Últimos años: {', '.join(recientes)}.\n"
        f"Fuente: tam_historico_2006_2026.csv | Periodo: {datos.periodos['tam_historico']}."
    )


def consultar_aerolineas_mexico(
    datos: DatosAsistente,
    aerolinea: str = "",
    anio: int | None = None,
    top_n: int = 5,
    evolucion: bool = False,
) -> str:
    df = datos.aerolineas
    top_n = max(1, min(15, int(top_n)))
    max_anio = int(df["Año"].max())

    if evolucion:
        base_ev = df
        etiqueta_ev = "en México (suma de todas las aerolíneas)"
        if aerolinea:
            nombres_ev = _buscar_aerolineas(aerolinea, df)
            if not nombres_ev:
                return f"No encontré la aerolínea '{aerolinea}' en afac_aerolineas_2016_2026.csv ({datos.periodos['aerolineas']})."
            base_ev = df[df["Aerolinea"].isin(nombres_ev)]
            etiqueta_ev = f"de {', '.join(nombres_ev[:3])}" + ("..." if len(nombres_ev) > 3 else "")
        anual = base_ev.groupby("Año", as_index=False)["Pasajeros"].sum().sort_values("Año")
        tot = anual.set_index("Año")["Pasajeros"]
        lineas = [
            f"- {int(a)}{' (Ene-Sep)' if int(a) == max_anio else ''}: {_numero(p)} pasajeros"
            for a, p in anual[["Año", "Pasajeros"]].itertuples(index=False, name=None)
        ]
        cambio_20 = ((tot.loc[2020] / tot.loc[2019]) - 1) * 100 if (2019 in tot.index and 2020 in tot.index and tot.loc[2019]) else 0.0
        extra_20 = f"\nEn 2020 hubo {_numero(tot.loc[2020])} pasajeros ({cambio_20:+.1f}% frente a 2019)." if 2020 in tot.index else ""
        return (
            f"Evolución anual de pasajeros {etiqueta_ev}:\n"
            + "\n".join(lineas)
            + extra_20
            + f"\nFuente: afac_aerolineas_2016_2026.csv | Periodo: {datos.periodos['aerolineas']} ({datos.periodos['aerolineas_cobertura']})."
        )

    if aerolinea:
        nombres = _buscar_aerolineas(aerolinea, df)
        if not nombres:
            return f"No encontré la aerolínea '{aerolinea}' en afac_aerolineas_2016_2026.csv ({datos.periodos['aerolineas']})."
        if len(nombres) > 1:
            partes = []
            for nom in nombres[:8]:
                sub = df[df["Aerolinea"] == nom]
                if anio is not None:
                    sub = sub[sub["Año"] == int(anio)]
                partes.append(f"- {nom}: {_numero(sub['Pasajeros'].sum())} pasajeros")
            return (
                f"Coincidencias para '{aerolinea}'" + (f" en {anio}" if anio else "") + ":\n"
                + "\n".join(partes)
                + f"\nFuente: afac_aerolineas_2016_2026.csv | Periodo: {datos.periodos['aerolineas']}."
            )
        nom = nombres[0]
        sub = df[df["Aerolinea"] == nom]
        if anio is not None:
            sub = sub[sub["Año"] == int(anio)]
        if sub.empty:
            return f"Sin registros para {nom} en {anio}."
        return (
            f"{nom} registró {_numero(sub['Pasajeros'].sum())} pasajeros"
            + (f" en {anio}" if anio else f" en el periodo completo ({datos.periodos['aerolineas']})")
            + f". Fuente: afac_aerolineas_2016_2026.csv ({datos.periodos['aerolineas_cobertura']})."
        )

    sub = df[df["Año"] == int(anio)] if anio is not None else df
    if sub.empty:
        return f"No hay registros para el año {anio} en afac_aerolineas_2016_2026.csv."
    ranking = sub.groupby("Aerolinea", as_index=False)["Pasajeros"].sum().sort_values("Pasajeros", ascending=False).head(top_n)
    lineas = [f"{i}. {r.Aerolinea}: {_numero(r.Pasajeros)} pasajeros" for i, r in enumerate(ranking.itertuples(), start=1)]
    total_filtro = sub["Pasajeros"].sum()
    return (
        f"Top {top_n} aerolíneas" + (f" en {anio}" if anio else " en el acumulado 2016-2026")
        + f" (total conjunto: {_numero(total_filtro)} pasajeros):\n"
        + "\n".join(lineas)
        + f"\nFuente: afac_aerolineas_2016_2026.csv | Periodo: {datos.periodos['aerolineas']} ({datos.periodos['aerolineas_cobertura']})."
    )


def consultar_top_rutas_mexico_2026(
    datos: DatosAsistente,
    servicio: str = "nacional",
    indicador: str = "pasajeros",
) -> str:
    serv_norm = _normalizar(servicio)
    ind_norm = _normalizar(indicador)
    if "carga" in ind_norm:
        ind_col, unidad = "Carga", "toneladas"
    elif "vuelo" in ind_norm:
        ind_col, unidad = "Vuelos", "vuelos"
    else:
        ind_col, unidad = "Pasajeros", "pasajeros"

    es_nac = bool(re.search(r"\bnacional(?:es)?\b", serv_norm))
    es_int = bool(re.search(r"\binternacional(?:es)?\b", serv_norm))
    if "ambos" in serv_norm or (es_nac and es_int):
        lista_serv = [("REG NAC", "nacional regular"), ("REG INT", "internacional regular")]
    elif es_int:
        lista_serv = [("REG INT", "internacional regular")]
    else:
        lista_serv = [("REG NAC", "nacional regular")]

    bloques = []
    if ind_col == "Vuelos":
        if datos.sase_rutas.empty:
            return "La tabla de vuelos SASE no está disponible."
        for cod, etq in lista_serv:
            base = datos.sase_rutas[datos.sase_rutas["Hoja"] == cod]
            top = base.groupby(["Origen", "Destino"], as_index=False)["Vuelos"].sum().sort_values("Vuelos", ascending=False).head(10)
            lineas = [f"{i}. {f.Origen} - {f.Destino}: {_numero(f.Vuelos)} {unidad}" for i, f in enumerate(top.itertuples(), start=1)]
            bloques.append(f"Top 10 por vuelos ({etq}):\n" + "\n".join(lineas))
    else:
        if datos.sase_top_ten.empty:
            return "La hoja Top Ten O-D Reg no está disponible."
        for cod, etq in lista_serv:
            top = datos.sase_top_ten[(datos.sase_top_ten["Servicio"] == cod) & (datos.sase_top_ten["Indicador"] == ind_col)].sort_values("Valor_2026", ascending=False).head(10)
            lineas = [f"{i}. {r.Ruta}: {_numero(r.Valor_2026)} {unidad}" for i, r in enumerate(top.itertuples(), start=1)]
            bloques.append(f"Top 10 por {ind_col.lower()} ({etq}):\n" + "\n".join(lineas))

    return (
        "\n\n".join(bloques)
        + f"\nFuente: sase-octubre-2026-27112026.xlsx | Periodo: {datos.periodos['sase']} (parcial 10 meses)."
    )


def consultar_vuelos_en_vivo_tampico(
    modo: str = "TAM_TODOS",
    fn_radar=None,
    fn_itinerario=None,
) -> str:
    modo_ok = modo if modo in ("TAM_TODOS", "TAM_LLEGADAS", "TAM_SALIDAS", "REGIONAL_RADIO") else "TAM_TODOS"
    partes = []
    if fn_radar is not None:
        try:
            r = fn_radar(modo=modo_ok, radio_nm=150)
            vuelos = r.get("vuelos") or []
            partes.append(f"Radar en vivo ({r.get('fuente')}, {r.get('hora')}): {len(vuelos)} vuelos detectados.")
            for v in vuelos[:8]:
                partes.append(
                    f"- {v['vuelo']} ({v['aerolinea']}) | {v['origen_texto']} -> {v['destino_texto']} | "
                    f"{v['sentido_tam']} | {v['alt_ft']} ft, {v['vel_kt']} kt, a {v['dist_nm']} nm de TAM"
                )
        except Exception as exc:
            partes.append(f"Error consultando radar en vivo: {exc}")
    if fn_itinerario is not None:
        try:
            it = fn_itinerario(limite=6)
            if it.get("ok"):
                arrs = it.get("llegadas") or []
                deps = it.get("salidas") or []
                partes.append("Próximas llegadas programadas a TAM:")
                for a in arrs[:5]:
                    partes.append(f"- {a['hora']} | {a['vuelo']} ({a['aerolinea']}) desde {a['aeropuerto']} | {a['estado']}")
                partes.append("Próximas salidas programadas desde TAM:")
                for d in deps[:5]:
                    partes.append(f"- {d['hora']} | {d['vuelo']} ({d['aerolinea']}) hacia {d['aeropuerto']} | {d['estado']}")
        except Exception:
            pass
    return "\n".join(partes) if partes else "Consulta en vivo de radar no disponible en este contexto."


def consultar_clima_tampico(fn_metar=None, fn_taf=None) -> str:
    partes = []
    if fn_metar is not None:
        try:
            m = fn_metar()
            if m.get("ok"):
                vis = m.get("visib")
                wspd = m.get("wspd")
                partes.append(
                    f"METAR actual Tampico MMTM ({m.get('modo')}, {m.get('hora')}): "
                    f"Temp {m.get('temp')}°C, Punto de rocío {m.get('dewp')}°C, "
                    f"Viento {m.get('wdir')}° a {wspd} kt, Visibilidad {vis} millas, "
                    f"Presión {m.get('altim')} hPa. Resumen: {m.get('traduccion')}"
                )
        except Exception as exc:
            partes.append(f"Error consultando METAR: {exc}")
    if fn_taf is not None:
        try:
            t = fn_taf()
            if t.get("ok"):
                partes.append(f"Pronóstico TAF ({t.get('modo')}):")
                for b in (t.get("bloques") or [])[:5]:
                    partes.append(
                        f"- {b['Periodo (TAM)']} ({b['Tipo']}): {b['Viento']}, "
                        f"visibilidad {b['Visibilidad']}, {b['Fenómenos y nubes']} [{b['Condición']}]"
                    )
        except Exception:
            pass
    return "\n".join(partes) if partes else "Consulta meteorológica no disponible en este contexto."


HERRAMIENTAS_GEMINI = [
    {
        "type": "function",
        "name": "consultar_trafico_tampico",
        "description": "Consulta estadísticas mensuales y anuales de pasajeros, vuelos o carga aérea en el Aeropuerto de Tampico (2018-oct 2026) y recuperación vs. 2019.",
        "parameters": {
            "type": "object",
            "properties": {
                "anio_inicio": {"type": "integer", "description": "Año inicial entre 2018 y 2026."},
                "anio_fin": {"type": "integer", "description": "Año final entre 2018 y 2026."},
                "metrica": {"type": "string", "enum": ["pasajeros", "vuelos", "carga_kg"], "description": "Métrica a consultar."},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_estacionalidad_tampico",
        "description": "Devuelve el promedio diario de pasajeros por mes en Tampico (enero a diciembre), mes pico y mes más bajo.",
        "parameters": {
            "type": "object",
            "properties": {
                "excluir_2020": {"type": "boolean", "description": "Si es True excluye 2020 (pandemia) para evitar sesgo."},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_rutas_tampico",
        "description": "Consulta vuelos, pasajeros y carga de rutas desde o hacia Tampico en 2026, conexiones a Estados Unidos y comparativa con las 29 ciudades históricas.",
        "parameters": {
            "type": "object",
            "properties": {
                "ciudad": {"type": "string", "description": "Ciudad conectada con Tampico (ej. Houston, Monterrey, Dallas, Mexico)."},
                "sentido": {"type": "string", "description": "Salida o Llegada (opcional)."},
                "solo_usa": {"type": "boolean", "description": "True para listar las rutas entre Tampico y Estados Unidos."},
                "incluir_historico": {"type": "boolean", "description": "True para incluir comparativa de 29 ciudades históricas vs. 15 activas 2026."},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_operaciones_octubre_tampico",
        "description": "Consulta operaciones comerciales de octubre en Tampico en la serie de 21 años (2006-2026), año puntual o récords máximo y mínimo.",
        "parameters": {
            "type": "object",
            "properties": {
                "anio": {"type": "integer", "description": "Año específico entre 2006 y 2026 (opcional)."},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_aerolineas_mexico",
        "description": "Consulta estadísticas AFAC de aerolíneas en México (2016-sep 2026): evolución anual de pasajeros, caída 2020, Top-N aerolíneas o búsqueda de aerolínea específica.",
        "parameters": {
            "type": "object",
            "properties": {
                "aerolinea": {"type": "string", "description": "Nombre o alias de aerolínea (ej. Aeromexico, Volaris, Viva)."},
                "anio": {"type": "integer", "description": "Año entre 2016 y 2026 (opcional)."},
                "top_n": {"type": "integer", "description": "Cantidad de aerolíneas en el ranking (ej. 5 o 10)."},
                "evolucion": {"type": "boolean", "description": "True para obtener evolución año por año 2016-2026 y efecto 2020."},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_top_rutas_mexico_2026",
        "description": "Consulta las 10 rutas principales de México en 2026 (libro SASE AFAC) en servicio nacional, internacional o ambos.",
        "parameters": {
            "type": "object",
            "properties": {
                "servicio": {"type": "string", "enum": ["nacional", "internacional", "ambos"]},
                "indicador": {"type": "string", "enum": ["pasajeros", "vuelos", "carga"]},
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_vuelos_en_vivo_tampico",
        "description": "Consulta en tiempo real vuelos activos con origen y destino hacia o desde Tampico (FlightRadar24) y próximas llegadas/salidas programadas.",
        "parameters": {
            "type": "object",
            "properties": {
                "modo": {
                    "type": "string",
                    "enum": ["TAM_TODOS", "TAM_LLEGADAS", "TAM_SALIDAS", "REGIONAL_RADIO"],
                    "description": "Filtro del radar en vivo.",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "consultar_clima_tampico",
        "description": "Consulta el reporte meteorológico METAR en vivo y pronóstico TAF de las próximas 24 horas para Tampico (MMTM).",
        "parameters": {"type": "object", "properties": {}},
    },
]


def ejecutar_herramienta(
    nombre: str,
    argumentos: dict,
    datos: DatosAsistente,
    fn_radar=None,
    fn_itinerario=None,
    fn_metar=None,
    fn_taf=None,
) -> str:
    args = argumentos or {}
    if nombre == "consultar_trafico_tampico":
        return consultar_trafico_tampico(
            datos,
            anio_inicio=args.get("anio_inicio", 2018),
            anio_fin=args.get("anio_fin", 2026),
            metrica=args.get("metrica", "pasajeros"),
        )
    if nombre == "consultar_estacionalidad_tampico":
        return consultar_estacionalidad_tampico(datos, excluir_2020=bool(args.get("excluir_2020", True)))
    if nombre == "consultar_rutas_tampico":
        return consultar_rutas_tampico(
            datos,
            ciudad=str(args.get("ciudad") or ""),
            sentido=str(args.get("sentido") or ""),
            solo_usa=bool(args.get("solo_usa", False)),
            incluir_historico=bool(args.get("incluir_historico", False)),
        )
    if nombre == "consultar_operaciones_octubre_tampico":
        return consultar_operaciones_octubre_tampico(datos, anio=args.get("anio"))
    if nombre == "consultar_aerolineas_mexico":
        return consultar_aerolineas_mexico(
            datos,
            aerolinea=str(args.get("aerolinea") or ""),
            anio=args.get("anio"),
            top_n=int(args.get("top_n") or 5),
            evolucion=bool(args.get("evolucion", False)),
        )
    if nombre == "consultar_top_rutas_mexico_2026":
        return consultar_top_rutas_mexico_2026(
            datos,
            servicio=str(args.get("servicio") or "nacional"),
            indicador=str(args.get("indicador") or "pasajeros"),
        )
    if nombre == "consultar_vuelos_en_vivo_tampico":
        return consultar_vuelos_en_vivo_tampico(
            modo=str(args.get("modo") or "TAM_TODOS"),
            fn_radar=fn_radar,
            fn_itinerario=fn_itinerario,
        )
    if nombre == "consultar_clima_tampico":
        return consultar_clima_tampico(fn_metar=fn_metar, fn_taf=fn_taf)
    return f"Herramienta desconocida: {nombre}"


def consultar_gemini(
    pregunta: str,
    api_key: str,
    modelo: str,
    datos: DatosAsistente,
    previous_interaction_id: str | None = None,
    fn_radar=None,
    fn_itinerario=None,
    fn_metar=None,
    fn_taf=None,
) -> dict:
    """Ejecuta una consulta conversacional usando Gemini Interactions API con Function Calling."""
    if genai is None:
        raise RuntimeError("El paquete google-genai no está instalado en este intérprete.")

    modelo_ok = modelo if modelo in MODELOS_GEMINI else "gemini-3.5-flash-lite"
    client = genai.Client(api_key=api_key.strip())

    kwargs = {
        "model": modelo_ok,
        "input": pregunta,
        "system_instruction": SYSTEM_INSTRUCTION,
        "tools": HERRAMIENTAS_GEMINI,
    }
    if modelo_ok == "gemini-4-hydrogen":
        kwargs["generation_config"] = {"thinking_level": "low"}
    if previous_interaction_id:
        kwargs["previous_interaction_id"] = previous_interaction_id

    interaction = client.interactions.create(**kwargs)
    usadas: list[str] = []

    for _ in range(4):
        llamadas = [
            s for s in (getattr(interaction, "steps", None) or [])
            if getattr(s, "type", None) == "function_call"
        ]
        if not llamadas:
            break

        resultados_entrada = []
        for fc in llamadas:
            fn_name = getattr(fc, "name", "")
            fn_args = getattr(fc, "arguments", None) or {}
            if isinstance(fn_args, str):
                try:
                    fn_args = json.loads(fn_args)
                except Exception:
                    fn_args = {}
            salida_txt = ejecutar_herramienta(
                fn_name,
                fn_args,
                datos,
                fn_radar=fn_radar,
                fn_itinerario=fn_itinerario,
                fn_metar=fn_metar,
                fn_taf=fn_taf,
            )
            usadas.append(fn_name)
            resultados_entrada.append({
                "type": "function_result",
                "name": fn_name,
                "call_id": getattr(fc, "id", ""),
                "result": [{"type": "text", "text": salida_txt}],
            })

        sig_kwargs = {
            "model": modelo_ok,
            "previous_interaction_id": interaction.id,
            "system_instruction": SYSTEM_INSTRUCTION,
            "tools": HERRAMIENTAS_GEMINI,
            "input": resultados_entrada,
        }
        if modelo_ok == "gemini-4-hydrogen":
            sig_kwargs["generation_config"] = {"thinking_level": "low"}
        interaction = client.interactions.create(**sig_kwargs)

    texto = (getattr(interaction, "output_text", None) or "").strip()
    if not texto:
        texto = "No se obtuvo texto de respuesta desde Gemini."
    return {
        "texto": texto,
        "interaction_id": getattr(interaction, "id", previous_interaction_id),
        "modelo": modelo_ok,
        "herramientas": usadas,
    }


def responder_local(
    pregunta: str,
    datos: DatosAsistente,
    fn_radar=None,
    fn_itinerario=None,
    fn_metar=None,
    fn_taf=None,
) -> str:
    """Motor determinista de respaldo sobre Pandas y APIs cuando no se usa Gemini."""
    q = _normalizar(pregunta)
    if not q:
        return "Escribe una pregunta sobre pasajeros, operaciones, rutas, clima o vuelos en vivo."

    anios = [int(x) for x in re.findall(r"\b20\d{2}\b", pregunta)]

    if any(k in q for k in ("clima", "metar", "taf", "tiempo", "visibilidad", "viento", "temperatura", "lluvia", "vfr", "ifr")):
        return consultar_clima_tampico(fn_metar=fn_metar, fn_taf=fn_taf)

    if any(k in q for k in ("en vivo", "radar", "ahora", "activos", "itinerario", "programad", "llegadas", "salidas")) and (
        "tampico" in q or "tam" in q.split() or "vuelo" in q
    ):
        modo = "TAM_LLEGADAS" if "llegad" in q and "salid" not in q else ("TAM_SALIDAS" if "salid" in q and "llegad" not in q else "TAM_TODOS")
        return consultar_vuelos_en_vivo_tampico(modo=modo, fn_radar=fn_radar, fn_itinerario=fn_itinerario)

    if any(k in q for k in ("estacionalidad", "temporada", "julio", "enero", "excluir 2020", "excluye 2020", "mes con mas")):
        return consultar_estacionalidad_tampico(datos, excluir_2020=True)

    if any(k in q for k in ("recuperacion", "carga aerea", "tampico")) and any(k in q for k in ("recupera", "2019", "carga")) and "houston" not in q:
        met = "carga_kg" if "carga" in q and "recupera" not in q else "pasajeros"
        return consultar_trafico_tampico(datos, 2018, 2026, metrica=met)

    if any(p in q for p in ("evolucion", "tendencia", "de 2016 a 2026", "entre 2016 y 2026")) or ("2020" in q and "paso" in q):
        nombres_ev = _buscar_aerolineas(pregunta, datos.aerolineas)
        if nombres_ev:
            return consultar_aerolineas_mexico(datos, aerolinea=pregunta, evolucion=True)
        return consultar_aerolineas_mexico(datos, evolucion=True)

    if ("operacion" in q and ("tampico" in q or "octubre" in q or "ano" in q)) or (
        "octubre" in q and "tampico" in q and any(x in q for x in ("2006", "historico", "historia", "serie"))
    ):
        anio_op = None if any(p in q for p in ("mas", "menos", "mayor", "menor", "maximo", "minimo", "record", "2006", "serie", "desde")) else (anios[-1] if anios else None)
        return consultar_operaciones_octubre_tampico(datos, anio=anio_op)

    if "tampico" in q and any(x in q for x in ("estados unidos", "usa", "ciudades conecta")):
        return consultar_rutas_tampico(datos, solo_usa=True)

    if "aeroline" in q and any(x in q for x in ("top", "cinco", "5", "diez", "10", "mas pasajeros", "mayor")):
        top_n = 10 if ("diez" in q or "10" in q) else 5
        return consultar_aerolineas_mexico(datos, anio=anios[-1] if anios else None, top_n=top_n)

    if any(x in q for x in ("top ten", "top 10", "top diez", "diez principales")) and any(x in q for x in ("ruta", "nacional", "internacional", "pasajero", "carga", "vuelo")):
        es_nac = bool(re.search(r"\bnacional(?:es)?\b", q))
        es_int = bool(re.search(r"\binternacional(?:es)?\b", q))
        serv = "ambos" if ("ambos" in q or (es_nac and es_int)) else ("internacional" if es_int else "nacional")
        ind = "carga" if "carga" in q else ("vuelos" if "vuelo" in q else "pasajeros")
        return consultar_top_rutas_mexico_2026(datos, servicio=serv, indicador=ind)

    if "tampico" in q or "tam" in q.split():
        ciudad = _buscar_ciudad_tam(pregunta, datos.tam_rutas_2026)
        if ciudad:
            sentido = "Salida" if ("desde tampico" in q or "salida" in q) else ("Llegada" if ("hacia tampico" in q or "llegada" in q) else "")
            return consultar_rutas_tampico(datos, ciudad=ciudad, sentido=sentido)
        return consultar_rutas_tampico(datos, incluir_historico=True)

    if "pasajero" in q or "aeroline" in q:
        nombres = _buscar_aerolineas(pregunta, datos.aerolineas)
        if nombres:
            return consultar_aerolineas_mexico(datos, aerolinea=pregunta, anio=anios[-1] if anios else None)
        if anios:
            total = datos.aerolineas[datos.aerolineas["Año"].isin(anios)].groupby("Año")["Pasajeros"].sum()
            if not total.empty:
                lineas = [f"- {int(a)}: {_numero(p)} pasajeros" for a, p in total.items()]
                return "Total de pasajeros en México:\n" + "\n".join(lineas) + f"\nFuente: afac_aerolineas_2016_2026.csv ({datos.periodos['aerolineas']})."

    return (
        "Puedo ayudarte con consultas estadísticas o en vivo sobre:\n"
        "- Tráfico histórico de Tampico (2018-2026), carga aérea y recuperación vs. 2019.\n"
        "- Estacionalidad mensual de Tampico y operaciones de octubre (2006-2026).\n"
        "- Rutas de Tampico, conexiones con Estados Unidos y Top Ten nacional/internacional 2026.\n"
        "- Aerolíneas en México (2016-2026), vuelos activos en vivo y clima METAR/TAF.\n\n"
        "Para preguntas abiertas más complejas, ingresa una API key de Gemini en el panel izquierdo."
    )


def responder_asistente(
    pregunta: str,
    datos: DatosAsistente,
    api_key: str = "",
    modelo: str = "gemini-3.5-flash-lite",
    previous_interaction_id: str | None = None,
    fn_radar=None,
    fn_itinerario=None,
    fn_metar=None,
    fn_taf=None,
) -> dict:
    """Punto de entrada unificado: usa Gemini si hay API key y cae a motor local si falla o falta clave."""
    t0 = time.perf_counter()
    clave = (api_key or "").strip()

    if clave and genai is not None:
        try:
            res_ai = consultar_gemini(
                pregunta=pregunta,
                api_key=clave,
                modelo=modelo,
                datos=datos,
                previous_interaction_id=previous_interaction_id,
                fn_radar=fn_radar,
                fn_itinerario=fn_itinerario,
                fn_metar=fn_metar,
                fn_taf=fn_taf,
            )
            return {
                "texto": res_ai["texto"],
                "interaction_id": res_ai["interaction_id"],
                "modo": f"Gemini ({res_ai['modelo']})",
                "herramientas": res_ai["herramientas"],
                "latencia": round(time.perf_counter() - t0, 3),
            }
        except Exception as exc:
            msg_err = str(exc)
            if "API_KEY_INVALID" in msg_err or "401" in msg_err or "403" in msg_err:
                aviso = "Aviso: la API key de Gemini fue rechazada o no es válida; respondiendo con el motor estadístico local.\n\n"
            else:
                aviso = f"Aviso: no se pudo completar la llamada a Gemini ({type(exc).__name__}); respondiendo con el motor local.\n\n"
            local_txt = responder_local(pregunta, datos, fn_radar=fn_radar, fn_itinerario=fn_itinerario, fn_metar=fn_metar, fn_taf=fn_taf)
            return {
                "texto": aviso + local_txt,
                "interaction_id": previous_interaction_id,
                "modo": "Respaldo local (error Gemini)",
                "herramientas": [],
                "latencia": round(time.perf_counter() - t0, 3),
            }

    local_txt = responder_local(pregunta, datos, fn_radar=fn_radar, fn_itinerario=fn_itinerario, fn_metar=fn_metar, fn_taf=fn_taf)
    return {
        "texto": local_txt,
        "interaction_id": previous_interaction_id,
        "modo": "Motor local (Pandas)",
        "herramientas": [],
        "latencia": round(time.perf_counter() - t0, 3),
    }
