"""
Descarga archivos históricos anuales Origen-Destino de la AFAC (2018-2026)
y recopila noticias históricas por año (2018-2026) sobre el Aeropuerto de Tampico
desde Google News RSS.
"""

from __future__ import annotations

import email.utils
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
AFAC_DIR = BASE_DIR / "datos" / "raw" / "afac"
NLP_DIR = BASE_DIR / "datos" / "raw" / "nlp_noticias"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
}

DIAS_ES = {
    0: "Lunes",
    1: "Martes",
    2: "Miércoles",
    3: "Jueves",
    4: "Viernes",
    5: "Sábado",
    6: "Domingo",
}


def validar_excel(contenido: bytes, ext: str) -> bool:
    if not contenido:
        return False
    ini = contenido[:256].lstrip().lower()
    if ini.startswith((b"<!doctype html", b"<html", b"<head")):
        return False
    if ext == ".xlsx":
        return contenido[:2] == b"PK"
    if ext == ".xls":
        return contenido[:4] == b"\xd0\xcf\x11\xe0"
    return False


def descargar_afac_historico() -> None:
    AFAC_DIR.mkdir(parents=True, exist_ok=True)
    paginas = [
        "https://www.gob.mx/afac/acciones-y-programas/estadistica-mensual-operativa-monthly-traffic-statistics",
        "https://www.gob.mx/afac/acciones-y-programas/estadisticas-280404",
    ]
    enlaces_por_anio: dict[int, tuple[str, str]] = {}

    for pag in paginas:
        try:
            r = requests.get(pag, headers=HEADERS, timeout=30)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            for a in soup.find_all("a", href=True):
                href = urllib.parse.urljoin(pag, a["href"].strip())
                path_l = urllib.parse.urlparse(href).path.lower()
                if not path_l.endswith((".xlsx", ".xls")):
                    continue
                txt = " ".join(a.get_text(" ", strip=True).split())
                comb = f"{txt} {href}".lower()
                if not any(k in comb for k in ("origen", "city", "sase")):
                    continue
                for anio in range(2018, 2027):
                    if str(anio) in txt or f"sase{str(anio)[2:]}" in path_l or f"diciembre-{anio}" in path_l or f"octubre-{anio}" in path_l:
                        # Priorizar xlsx sobre xls si hubiera duplicado
                        prev = enlaces_por_anio.get(anio)
                        if not prev or (path_l.endswith(".xlsx") and not prev[1].lower().endswith(".xlsx")):
                            enlaces_por_anio[anio] = (txt, href)
        except Exception as exc:
            print(f"[WARN] Error leyendo {pag}: {exc}")

    print("Años Origen-Destino detectados en AFAC:", sorted(enlaces_por_anio.keys()))
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")

    for anio in range(2018, 2027):
        # Verificar si ya existe un archivo válido de ese año (evitar coincidir con fecha de subida en el nombre)
        existentes = [
            p for p in AFAC_DIR.glob("*.xls*")
            if p.name.startswith(f"sase_{anio}.")
            or f"destino_{anio}__" in p.name
            or f"diciembre-{anio}" in p.name
            or f"octubre-{anio}" in p.name
        ]
        if any(validar_excel(p.read_bytes(), p.suffix.lower()) for p in existentes):
            print(f"  [OK] Año {anio} ya disponible en caché local: {existentes[0].name}")
            continue

        if anio not in enlaces_por_anio:
            print(f"  [MISS] No se encontró enlace para el año {anio}")
            continue

        txt, url = enlaces_por_anio[anio]
        ext = Path(urllib.parse.urlparse(url).path).suffix.lower() or ".xlsx"
        destino = AFAC_DIR / f"sase_{anio}{ext}"
        ok = False
        for intento in range(2):
            try:
                resp = requests.get(url, headers=HEADERS, timeout=45)
                resp.raise_for_status()
                if validar_excel(resp.content, ext):
                    destino.write_bytes(resp.content)
                    print(f"  [DL] {anio} -> {destino.name} ({len(resp.content):,} bytes)")
                    ok = True
                    break
            except Exception as exc:
                print(f"  [RETRY {intento+1}] {anio}: {exc}")
                time.sleep(1.5)
        if not ok and curl_bin:
            try:
                subprocess.run(
                    [curl_bin, "-sSL", "--max-time", "45", "-A", HEADERS["User-Agent"], "-o", str(destino), url],
                    check=True,
                )
                if validar_excel(destino.read_bytes(), ext):
                    print(f"  [DL curl] {anio} -> {destino.name} ({destino.stat().st_size:,} bytes)")
                    ok = True
                elif destino.exists():
                    destino.unlink()
            except Exception as exc:
                print(f"  [ERR curl] {anio}: {exc}")


def _norm_dedup(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", "", t)).strip()


def _parse_fecha(pub_date: str) -> tuple[int | None, int | None, str | None]:
    if not pub_date:
        return None, None, None
    try:
        dt = email.utils.parsedate_to_datetime(pub_date)
        return dt.year, dt.month, DIAS_ES.get(dt.weekday())
    except Exception:
        ts = pd.to_datetime(pub_date, errors="coerce", utc=True)
        if pd.isna(ts):
            return None, None, None
        return int(ts.year), int(ts.month), DIAS_ES.get(int(ts.weekday()))


def descargar_noticias_historicas() -> None:
    NLP_DIR.mkdir(parents=True, exist_ok=True)
    registros: list[dict] = []
    vistos_tit: set[str] = set()
    vistos_url: set[str] = set()

    # 1. Incorporar noticias ya existentes
    prev_csv = NLP_DIR / "noticias_aeropuerto_tampico.csv"
    if prev_csv.exists():
        df_prev = pd.read_csv(prev_csv)
        for row in df_prev.to_dict("records"):
            tit = str(row.get("titulo", "")).strip()
            url = str(row.get("enlace", "")).strip()
            clave = _norm_dedup(tit)
            if not tit or clave in vistos_tit or (url and url in vistos_url):
                continue
            vistos_tit.add(clave)
            if url:
                vistos_url.add(url)
            anio, mes, dia = _parse_fecha(str(row.get("fecha_publicacion", "")))
            registros.append({
                "titulo": tit,
                "descripcion": str(row.get("descripcion", "")),
                "fuente": str(row.get("fuente", "")),
                "fecha_publicacion": str(row.get("fecha_publicacion", "")),
                "anio": anio,
                "mes": mes,
                "dia_semana": dia,
                "enlace": url,
                "consulta": str(row.get("consulta", "")),
            })

    # 2. Consultar año por año (2018-2026) en Google News RSS
    plantillas = [
        '"Aeropuerto de Tampico" after:{y}-01-01 before:{y}-12-31',
        '"Aeropuerto Internacional de Tampico" after:{y}-01-01 before:{y}-12-31',
        '"OMA" "Tampico" vuelos OR pasajeros after:{y}-01-01 before:{y}-12-31',
    ]

    for anio in range(2018, 2027):
        for pl in plantillas:
            q = pl.format(y=anio)
            url = (
                "https://news.google.com/rss/search?"
                + urllib.parse.urlencode({"q": q, "hl": "es-419", "gl": "MX", "ceid": "MX:es-419"})
            )
            try:
                r = requests.get(url, headers=HEADERS, timeout=25)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                for item in root.findall("./channel/item"):
                    tit = (item.findtext("title") or "").strip()
                    lnk = (item.findtext("link") or "").strip()
                    fch = (item.findtext("pubDate") or "").strip()
                    src_el = item.find("source")
                    src = (src_el.text or "").strip() if src_el is not None else ""
                    desc = BeautifulSoup(item.findtext("description") or "", "lxml").get_text(" ", strip=True)

                    clave = _norm_dedup(tit)
                    if not tit or clave in vistos_tit or (lnk and lnk in vistos_url):
                        continue
                    vistos_tit.add(clave)
                    if lnk:
                        vistos_url.add(lnk)

                    y_p, m_p, d_p = _parse_fecha(fch)
                    registros.append({
                        "titulo": tit,
                        "descripcion": desc,
                        "fuente": src,
                        "fecha_publicacion": fch,
                        "anio": y_p,
                        "mes": m_p,
                        "dia_semana": d_p,
                        "enlace": lnk,
                        "consulta": q,
                    })
            except Exception as exc:
                print(f"  [WARN RSS {anio}] {exc}")
            time.sleep(0.3)

    df_out = pd.DataFrame(registros)
    out_csv = NLP_DIR / "noticias_historicas_tampico.csv"
    df_out.to_csv(out_csv, index=False, encoding="utf-8-sig")
    print(f"\nNoticias históricas guardadas en: {out_csv} ({len(df_out)} únicas)")
    print("Conteo por año:")
    print(df_out["anio"].value_counts().sort_index())


if __name__ == "__main__":
    print("=== Descargando Excel históricos AFAC (2018-2026) ===")
    descargar_afac_historico()
    print("\n=== Descargando noticias históricas Tampico (2018-2026) ===")
    descargar_noticias_historicas()
