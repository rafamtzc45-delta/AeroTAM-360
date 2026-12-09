"""
Script modular e idempotente para descargar y verificar fuentes de datos abiertas
sobre el Aeropuerto Internacional de Tampico (IATA: TAM / OACI: MMTM).

Genera los archivos crudos en `datos/raw/` y un registro de estado en
`datos/catalogo_fuentes.json`.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
import pdfplumber
import pymupdf
import requests
import xlrd
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "datos" / "raw"
CATALOGO_PATH = BASE_DIR / "datos" / "catalogo_fuentes.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
}

TIMEOUT = 25
TAMPICO_LAT = 22.2964
TAMPICO_LON = -97.8659
HUBS_INTERNACIONALES = {
    "IAH", "DFW", "MIA", "ORD", "LAX", "JFK", "ATL", "LAS", "HOU", "SAT", "AUS"
}


def asegurar_directorios() -> None:
    """Crea la estructura de carpetas esperada si no existe."""
    subcarpetas = [
        "afac",
        "datatur",
        "oma_pdf",
        "clima_metar",
        "radar_adsb",
        "geoespacial",
        "nlp_noticias",
    ]
    for sub in subcarpetas:
        (RAW_DIR / sub).mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "datos" / "processed").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "modelos").mkdir(parents=True, exist_ok=True)


def limpiar_nombre_archivo(nombre: str, max_len: int = 100) -> str:
    """Normaliza un nombre de archivo para evitar caracteres inválidos en Windows."""
    nombre = urllib.parse.unquote(nombre).strip()
    nombre = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", nombre).strip("_")
    if len(nombre) > max_len:
        stem, ext = Path(nombre).stem, Path(nombre).suffix
        nombre = f"{stem[: max_len - len(ext)]}{ext}"
    return nombre or "archivo"


def validar_binario(contenido: bytes, extension: str) -> tuple[bool, str]:
    """Verifica magic bytes para asegurar que el archivo no sea HTML de error."""
    if not contenido:
        return False, "Archivo vacío"
    inicio = contenido[:256].lstrip().lower()
    if inicio.startswith((b"<!doctype html", b"<html", b"<head", b"<script")):
        return False, "Respuesta HTML en lugar de archivo binario"

    ext = extension.lower()
    if ext in (".xlsx", ".zip"):
        if contenido[:2] == b"PK":
            return True, "Magic bytes PK válidos"
        return False, f"Magic bytes inválidos para {ext}: {contenido[:8]!r}"
    if ext == ".xls":
        if contenido[:4] == b"\xd0\xcf\x11\xe0":
            return True, "Magic bytes OLE2 (.xls) válidos"
        return False, f"Magic bytes inválidos para .xls: {contenido[:8]!r}"
    if ext == ".pdf":
        if b"%PDF" in contenido[:1024]:
            return True, "Magic bytes %PDF válidos"
        return False, f"Magic bytes inválidos para .pdf: {contenido[:16]!r}"
    if ext == ".csv":
        return True, "CSV de texto recibido"
    return True, "Formato aceptado"


def descargar_binario(url: str, destino: Path, extension_esperada: str, headers_extra: dict[str, str] | None = None) -> dict[str, Any]:
    """Descarga un archivo, valida sus magic bytes y lo guarda solo si es válido."""
    req_headers = dict(HEADERS)
    if headers_extra:
        req_headers.update(headers_extra)
    resp = requests.get(url, headers=req_headers, timeout=45, allow_redirects=True)
    resp.raise_for_status()
    ok, detalle = validar_binario(resp.content, extension_esperada)
    if not ok:
        if destino.exists():
            destino.unlink()
        raise ValueError(f"Validación fallida para {url}: {detalle}")
    destino.write_bytes(resp.content)
    return {
        "archivo": str(destino.relative_to(BASE_DIR)).replace("\\", "/"),
        "url": url,
        "bytes": len(resp.content),
        "validacion": detalle,
    }


def descargar_clima_metar() -> dict[str, Any]:
    """Descarga METAR (24h) y TAF de MMTM desde AviationWeather.gov."""
    carpeta = RAW_DIR / "clima_metar"
    resultado: dict[str, Any] = {"fuente": "AviationWeather.gov (NOAA)", "estacion": "MMTM"}
    archivos = []

    try:
        url_metar = "https://aviationweather.gov/api/data/metar?ids=MMTM&format=json&hours=24"
        r_metar = requests.get(url_metar, headers=HEADERS, timeout=TIMEOUT)
        r_metar.raise_for_status()
        metar_data = r_metar.json()
        metar_json_path = carpeta / "metar_mmtm_24h.json"
        metar_json_path.write_text(
            json.dumps(metar_data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        archivos.append("datos/raw/clima_metar/metar_mmtm_24h.json")

        df_metar = pd.json_normalize(metar_data) if isinstance(metar_data, list) else pd.DataFrame()
        metar_csv_path = carpeta / "metar_mmtm_24h.csv"
        df_metar.to_csv(metar_csv_path, index=False, encoding="utf-8-sig")
        archivos.append("datos/raw/clima_metar/metar_mmtm_24h.csv")

        estaciones = sorted(set(df_metar["icaoId"].dropna().astype(str))) if "icaoId" in df_metar.columns else []
        resultado["metar_registros"] = len(df_metar)
        resultado["estaciones_metar"] = estaciones

        url_taf = "https://aviationweather.gov/api/data/taf?ids=MMTM&format=json"
        r_taf = requests.get(url_taf, headers=HEADERS, timeout=TIMEOUT)
        r_taf.raise_for_status()
        taf_data = r_taf.json()
        taf_json_path = carpeta / "taf_mmtm.json"
        taf_json_path.write_text(
            json.dumps(taf_data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        archivos.append("datos/raw/clima_metar/taf_mmtm.json")
        resultado["taf_registros"] = len(taf_data) if isinstance(taf_data, list) else 0
        resultado["archivos"] = archivos
        resultado["estado"] = "ok" if len(df_metar) > 0 and "MMTM" in estaciones else "parcial"
    except Exception as exc:
        resultado["estado"] = "error"
        resultado["error"] = str(exc)
        resultado["archivos"] = archivos
    return resultado


def descargar_radar_adsb() -> dict[str, Any]:
    """Descarga snapshot ADS-B en radio de 150 nm alrededor de Tampico."""
    carpeta = RAW_DIR / "radar_adsb"
    endpoints = [
        f"https://opendata.adsb.fi/api/v3/lat/{TAMPICO_LAT}/lon/{TAMPICO_LON}/dist/150",
        f"https://api.adsb.lol/v2/lat/{TAMPICO_LAT}/lon/{TAMPICO_LON}/dist/150",
        f"https://api.adsb.one/v2/point/{TAMPICO_LAT}/{TAMPICO_LON}/150",
        f"https://api.airplanes.live/v2/point/{TAMPICO_LAT}/{TAMPICO_LON}/150",
    ]
    errores = []
    for url in endpoints:
        try:
            r = requests.get(url, headers={**HEADERS, "Accept": "application/json"}, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or "ac" not in data:
                raise ValueError("Respuesta JSON sin clave 'ac'")

            json_path = carpeta / "radar_tampico.json"
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

            ac_list = data.get("ac") or []
            df = pd.json_normalize(ac_list) if ac_list else pd.DataFrame(
                columns=["hex", "flight", "alt_baro", "gs", "track", "lat", "lon", "seen"]
            )
            csv_path = carpeta / "vuelos_adsb_tampico.csv"
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")

            return {
                "fuente": url,
                "estado": "ok",
                "aeronaves_detectadas": len(ac_list),
                "archivos": [
                    "datos/raw/radar_adsb/radar_tampico.json",
                    "datos/raw/radar_adsb/vuelos_adsb_tampico.csv",
                ],
            }
        except Exception as exc:
            errores.append(f"{url}: {exc}")

    return {
        "fuente": "ADS-B (adsb.fi / adsb.lol / adsb.one / airplanes.live)",
        "estado": "error",
        "error": " | ".join(errores),
        "archivos": [],
    }


def descargar_geoespacial() -> dict[str, Any]:
    """Descarga airports.csv de OurAirports y filtra México + hubs internacionales."""
    carpeta = RAW_DIR / "geoespacial"
    url = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        mask = (df["iso_country"] == "MX") | (df["iata_code"].isin(HUBS_INTERNACIONALES))
        df_filtrado = df.loc[mask].copy()
        out_path = carpeta / "aeropuertos_mx_y_conexiones.csv"
        df_filtrado.to_csv(out_path, index=False, encoding="utf-8-sig")

        tiene_mmtm = bool(
            ((df_filtrado["ident"] == "MMTM") | (df_filtrado["iata_code"] == "TAM")).any()
        )
        return {
            "fuente": "OurAirports (GitHub)",
            "estado": "ok" if tiene_mmtm else "parcial",
            "registros_totales_origen": len(df),
            "registros_filtrados": len(df_filtrado),
            "contiene_MMTM_TAM": tiene_mmtm,
            "archivos": ["datos/raw/geoespacial/aeropuertos_mx_y_conexiones.csv"],
        }
    except Exception as exc:
        return {
            "fuente": "OurAirports (GitHub)",
            "estado": "error",
            "error": str(exc),
            "archivos": [],
        }


def _normalizar_texto_dedup(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", "", t)).strip()


def descargar_noticias_nlp() -> dict[str, Any]:
    """Recopila noticias sobre el Aeropuerto de Tampico desde Google News RSS."""
    carpeta = RAW_DIR / "nlp_noticias"
    consultas = [
        '"Aeropuerto Internacional de Tampico"',
        '"Aeropuerto de Tampico" vuelos OR pasajeros',
        '"OMA" "Tampico" aeropuerto',
        '"Aeropuerto de Tampico" clima OR retrasos OR cancelado OR rutas',
        '"Aeropuerto de Tampico" remodelacion OR inversion OR turismo',
    ]

    registros: list[dict[str, str]] = []
    vistos_titulos: set[str] = set()
    vistos_links: set[str] = set()
    errores_consulta: list[str] = []

    for q in consultas:
        url = (
            "https://news.google.com/rss/search?"
            + urllib.parse.urlencode({"q": q, "hl": "es-419", "gl": "MX", "ceid": "MX:es-419"})
        )
        try:
            r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            for item in root.findall("./channel/item"):
                titulo = (item.findtext("title") or "").strip()
                enlace = (item.findtext("link") or "").strip()
                fecha = (item.findtext("pubDate") or "").strip()
                fuente_el = item.find("source")
                fuente = (fuente_el.text or "").strip() if fuente_el is not None else ""
                desc_raw = item.findtext("description") or ""
                desc_limpia = BeautifulSoup(desc_raw, "lxml").get_text(" ", strip=True)

                clave_titulo = _normalizar_texto_dedup(titulo)
                if not titulo or clave_titulo in vistos_titulos or enlace in vistos_links:
                    continue
                vistos_titulos.add(clave_titulo)
                if enlace:
                    vistos_links.add(enlace)

                registros.append(
                    {
                        "titulo": titulo,
                        "descripcion": desc_limpia,
                        "fuente": fuente,
                        "fecha_publicacion": fecha,
                        "enlace": enlace,
                        "consulta": q,
                    }
                )
        except Exception as exc:
            errores_consulta.append(f"{q}: {exc}")

    out_path = carpeta / "noticias_aeropuerto_tampico.csv"
    df = pd.DataFrame(
        registros,
        columns=["titulo", "descripcion", "fuente", "fecha_publicacion", "enlace", "consulta"],
    )
    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    estado = "ok" if len(df) > 0 and not errores_consulta else ("parcial" if len(df) > 0 else "error")
    res: dict[str, Any] = {
        "fuente": "Google News RSS (MX es-419)",
        "estado": estado,
        "noticias_unicas": len(df),
        "archivos": ["datos/raw/nlp_noticias/noticias_aeropuerto_tampico.csv"],
    }
    if errores_consulta:
        res["errores"] = errores_consulta
    return res


def _extraer_enlaces_pagina(url: str, extensiones: tuple[str, ...]) -> list[tuple[str, str]]:
    """Extrae enlaces (texto, url_absoluta) cuya extensión coincida."""
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")
    encontrados: list[tuple[str, str]] = []
    vistos: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        abs_url = urllib.parse.urljoin(url, href)
        path_lower = urllib.parse.urlparse(abs_url).path.lower()
        if any(path_lower.endswith(ext) for ext in extensiones) and abs_url not in vistos:
            vistos.add(abs_url)
            texto = " ".join(a.get_text(" ", strip=True).split())
            encontrados.append((texto, abs_url))
    return encontrados


def _inspeccionar_excel(ruta: Path) -> dict[str, Any]:
    """Lista las hojas del Excel y busca menciones a Tampico / TAM."""
    info: dict[str, Any] = {"hojas": [], "menciona_tampico": False}
    ext = ruta.suffix.lower()
    if ext == ".xlsx":
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        info["hojas"] = wb.sheetnames
        for sheet_name in wb.sheetnames[:10]:
            ws = wb[sheet_name]
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i > 400:
                    break
                fila_txt = " ".join(str(c) for c in row if c is not None).upper()
                if "TAMPICO" in fila_txt or re.search(r"\bTAM\b", fila_txt):
                    info["menciona_tampico"] = True
                    break
            if info["menciona_tampico"]:
                break
        wb.close()
    elif ext == ".xls":
        book = xlrd.open_workbook(ruta, on_demand=True)
        info["hojas"] = book.sheet_names()
        for name in info["hojas"][:10]:
            sh = book.sheet_by_name(name)
            for r_idx in range(min(sh.nrows, 400)):
                fila_txt = " ".join(str(sh.cell_value(r_idx, c)) for c in range(sh.ncols)).upper()
                if "TAMPICO" in fila_txt or re.search(r"\bTAM\b", fila_txt):
                    info["menciona_tampico"] = True
                    break
            if info["menciona_tampico"]:
                break
    return info


def descargar_afac() -> dict[str, Any]:
    """Busca y descarga archivos Excel clave de Estadística Operacional de la AFAC."""
    carpeta = RAW_DIR / "afac"
    paginas = [
        "https://www.gob.mx/afac/acciones-y-programas/estadisticas-280404",
        "https://www.gob.mx/afac/acciones-y-programas/estadistica-mensual-operativa-monthly-traffic-statistics",
    ]
    candidatos: list[tuple[int, str, str]] = []
    vistos_urls: set[str] = set()
    errores_paginas: list[str] = []

    for pag in paginas:
        try:
            enlaces = _extraer_enlaces_pagina(pag, (".xlsx", ".xls", ".csv"))
            for texto, url in enlaces:
                if url in vistos_urls:
                    continue
                vistos_urls.add(url)
                comb = f"{texto} {url}".lower()
                score = 0
                if "aeropuerto" in comb or "airport" in comb:
                    score += 5
                if "origen" in comb or "destino" in comb or "city_pairs" in comb or "city-pairs" in comb:
                    score += 4
                if "aerolinea" in comb or "airline" in comb:
                    score += 3
                if "2026" in comb or "2025" in comb or "2024" in comb or "2006" in comb:
                    score += 3
                if "operacional" in comb or "operativa" in comb:
                    score += 2
                candidatos.append((score, texto, url))
        except Exception as exc:
            errores_paginas.append(f"{pag}: {exc}")

    candidatos.sort(key=lambda x: x[0], reverse=True)
    seleccionados = candidatos[:5]

    descargados = []
    errores_descarga = []
    for _, texto, url in seleccionados:
        nombre_orig = Path(urllib.parse.urlparse(url).path).name
        prefijo = limpiar_nombre_archivo(texto, max_len=45)
        nombre_final = f"{prefijo}__{limpiar_nombre_archivo(nombre_orig, max_len=60)}" if prefijo else limpiar_nombre_archivo(nombre_orig)
        ext = Path(nombre_orig).suffix.lower() or ".xlsx"
        if not nombre_final.lower().endswith(ext):
            nombre_final += ext
        destino = carpeta / nombre_final
        try:
            meta = descargar_binario(url, destino, ext)
            meta["titulo_enlace"] = texto
            if ext in (".xlsx", ".xls"):
                meta.update(_inspeccionar_excel(destino))
            descargados.append(meta)
        except Exception as exc:
            errores_descarga.append(f"{url}: {exc}")

    estado = "ok" if descargados else ("parcial" if candidatos else "error")
    if not descargados:
        existentes = sorted(list(carpeta.glob("*.xlsx")) + list(carpeta.glob("*.xls")) + list(carpeta.glob("*.csv")))
        for ruta_ex in existentes:
            try:
                ok_b, det_b = validar_binario(ruta_ex.read_bytes(), ruta_ex.suffix.lower())
                if ok_b:
                    meta_ex: dict[str, Any] = {
                        "archivo": str(ruta_ex.relative_to(BASE_DIR)).replace("\\", "/"),
                        "bytes": ruta_ex.stat().st_size,
                        "validacion": det_b,
                        "origen": "cache_local",
                    }
                    if ruta_ex.suffix.lower() in (".xlsx", ".xls"):
                        meta_ex.update(_inspeccionar_excel(ruta_ex))
                    descargados.append(meta_ex)
            except Exception:
                pass
        if descargados:
            estado = "ok"

    return {
        "fuente": "AFAC (gob.mx)",
        "estado": estado,
        "enlaces_encontrados": len(candidatos),
        "descargados": descargados,
        "errores_paginas": errores_paginas,
        "errores_descarga": errores_descarga,
    }


def descargar_datatur() -> dict[str, Any]:
    """Inspecciona DataTur SECTUR buscando enlaces directos descargables."""
    carpeta = RAW_DIR / "datatur"
    url = "https://datatur.sectur.gob.mx/SitePages/afac.aspx"
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        enlaces_directos: list[tuple[str, str]] = []
        iframes_pbi: list[str] = []

        for a in soup.find_all("a", href=True):
            abs_url = urllib.parse.urljoin(url, a["href"].strip())
            if urllib.parse.urlparse(abs_url).path.lower().endswith((".xlsx", ".xls", ".csv")):
                enlaces_directos.append((a.get_text(" ", strip=True), abs_url))

        for iframe in soup.find_all("iframe", src=True):
            src = iframe["src"].strip()
            if "powerbi" in src.lower() or "app.powerbi" in src.lower():
                iframes_pbi.append(src)

        descargados = []
        for texto, dl_url in enlaces_directos[:3]:
            nombre = limpiar_nombre_archivo(Path(urllib.parse.urlparse(dl_url).path).name)
            ext = Path(nombre).suffix.lower() or ".xlsx"
            destino = carpeta / nombre
            meta = descargar_binario(dl_url, destino, ext)
            meta["titulo_enlace"] = texto
            descargados.append(meta)

        if descargados:
            return {
                "fuente": "DataTur SECTUR",
                "estado": "ok",
                "descargados": descargados,
                "powerbi_embeds": iframes_pbi,
            }
        return {
            "fuente": "DataTur SECTUR",
            "estado": "parcial",
            "nota": "El portal utiliza tableros interactivos (Power BI / JS) sin enlaces directos .xlsx/.csv en HTML estático.",
            "powerbi_embeds": iframes_pbi,
            "descargados": [],
        }
    except Exception as exc:
        return {
            "fuente": "DataTur SECTUR",
            "estado": "error",
            "error": str(exc),
            "descargados": [],
        }


def _inspeccionar_pdf(ruta: Path) -> dict[str, Any]:
    """Verifica número de páginas y presencia de 'Tampico' en el PDF usando PyMuPDF."""
    with pymupdf.open(ruta) as doc:
        texto_total = "\n".join(page.get_text() for page in doc)
        compacto = re.sub(r"\s+", "", texto_total).lower()
        return {
            "paginas": len(doc),
            "menciona_tampico": ("tampico" in texto_total.lower()) or ("tampico" in compacto),
            "caracteres_extraidos": len(texto_total),
        }


def descargar_oma_pdfs() -> dict[str, Any]:
    """Busca y descarga los 3 reportes mensuales de tráfico más recientes de OMA."""
    carpeta = RAW_DIR / "oma_pdf"
    paginas = [
        "https://ir.oma.aero/reportes-de-trafico/",
    ]
    oma_headers = {
        "User-Agent": HEADERS["User-Agent"],
        "Connection": "close",
    }
    enlaces_pdf: list[tuple[str, str]] = []
    vistos: set[str] = set()
    errores: list[str] = []

    for pag in paginas:
        for intento in range(2):
            try:
                r = requests.get(pag, headers=oma_headers, timeout=45)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "lxml")
                for a in soup.find_all("a", href=True):
                    abs_url = urllib.parse.urljoin(pag, a["href"].strip())
                    texto = " ".join(a.get_text(" ", strip=True).split())
                    if ".pdf" in abs_url.lower() and abs_url not in vistos:
                        comb = f"{texto} {abs_url}".lower()
                        if any(k in comb for k in ("trafico", "traffic", "reporte", "report", "2026", "2025")):
                            vistos.add(abs_url)
                            enlaces_pdf.append((texto, abs_url))
                if enlaces_pdf:
                    break
            except Exception as exc:
                errores.append(f"{pag} (intento {intento + 1}): {exc}")
                time.sleep(1.5)

    # Respaldo con URLs oficiales de los 3 reportes mensuales más recientes de OMA 2026
    if not enlaces_pdf:
        enlaces_pdf = [
            ("OMA Reporte de Tráfico Octubre 2026", "https://ir.oma.aero/wp-content/uploads/2026/11/OMA_Reporte_Trafico_Oct26_vf-1-1.pdf"),
            ("OMA Reporte de Tráfico Septiembre 2026", "https://ir.oma.aero/wp-content/uploads/2026/11/OMA_Reporte_Trafico_Sep26_vf.pdf"),
            ("OMA Reporte de Tráfico Agosto 2026", "https://ir.oma.aero/wp-content/uploads/2026/11/OMA_Reporte_Trafico_Ago26_vf.pdf"),
        ]

    descargados = []
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")
    for texto, pdf_url in enlaces_pdf[:3]:
        nombre = limpiar_nombre_archivo(Path(urllib.parse.urlparse(pdf_url).path).name)
        if not nombre.lower().endswith(".pdf"):
            nombre += ".pdf"
        destino = carpeta / nombre
        descargado_ok = False
        for intento in range(2):
            try:
                meta = descargar_binario(pdf_url, destino, ".pdf", headers_extra={"Connection": "close"})
                meta["titulo_enlace"] = texto
                meta.update(_inspeccionar_pdf(destino))
                descargados.append(meta)
                descargado_ok = True
                break
            except Exception as exc:
                if intento == 1:
                    errores.append(f"{pdf_url}: {exc}")
                time.sleep(1.0)
        if not descargado_ok and curl_bin:
            try:
                subprocess.run(
                    [curl_bin, "-sSL", "--max-time", "30", "-A", HEADERS["User-Agent"], "-o", str(destino), pdf_url],
                    check=True,
                )
                ok_b, det_b = validar_binario(destino.read_bytes(), ".pdf")
                if ok_b:
                    meta = {
                        "archivo": str(destino.relative_to(BASE_DIR)).replace("\\", "/"),
                        "url": pdf_url,
                        "bytes": destino.stat().st_size,
                        "validacion": det_b,
                        "titulo_enlace": texto,
                    }
                    meta.update(_inspeccionar_pdf(destino))
                    descargados.append(meta)
                elif destino.exists():
                    destino.unlink()
            except Exception as exc:
                errores.append(f"curl {pdf_url}: {exc}")

    if not descargados:
        for pdf_local in sorted(carpeta.glob("*.pdf")):
            try:
                ok_b, det_b = validar_binario(pdf_local.read_bytes(), ".pdf")
                if ok_b:
                    meta = {
                        "archivo": str(pdf_local.relative_to(BASE_DIR)).replace("\\", "/"),
                        "bytes": pdf_local.stat().st_size,
                        "validacion": det_b,
                        "origen": "cache_local",
                    }
                    meta.update(_inspeccionar_pdf(pdf_local))
                    descargados.append(meta)
            except Exception:
                pass

    estado = "ok" if descargados else "error"
    return {
        "fuente": "OMA Inversionistas (Reportes de Tráfico PDF)",
        "estado": estado,
        "enlaces_pdf_encontrados": len(enlaces_pdf),
        "descargados": descargados,
        "errores": errores,
    }


def main() -> None:
    asegurar_directorios()
    catalogo: dict[str, Any] = {
        "aeropuerto": {
            "nombre": "Aeropuerto Internacional General Francisco Javier Mina (Tampico)",
            "iata": "TAM",
            "oaci": "MMTM",
            "lat": TAMPICO_LAT,
            "lon": TAMPICO_LON,
        },
        "ultima_ejecucion_utc": datetime.now(timezone.utc).isoformat(),
        "fuentes": {},
    }

    tareas = [
        ("clima_metar", descargar_clima_metar),
        ("radar_adsb", descargar_radar_adsb),
        ("geoespacial", descargar_geoespacial),
        ("nlp_noticias", descargar_noticias_nlp),
        ("afac", descargar_afac),
        ("datatur", descargar_datatur),
        ("oma_pdf", descargar_oma_pdfs),
    ]

    for clave, fn in tareas:
        print(f"==> Ejecutando descarga: {clave}...")
        res = fn()
        catalogo["fuentes"][clave] = res
        print(f"    Estado {clave}: {res.get('estado')}")

    CATALOGO_PATH.write_text(
        json.dumps(catalogo, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nCatálogo guardado en: {CATALOGO_PATH}")


if __name__ == "__main__":
    main()
