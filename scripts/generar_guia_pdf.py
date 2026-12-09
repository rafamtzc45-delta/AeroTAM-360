"""
Genera la guía de exposición en PDF para la aplicación Shiny for Python
(`Proyecto aeropuerto/app.py`, 5 pestañas, 9 gráficas y 3 mapas).
Salida: `Proyecto aeropuerto/Guia_Exposicion_Aeropuerto_Tampico.pdf`
"""

from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_PDF = BASE_DIR / "Guia_Exposicion_Aeropuerto_Tampico.pdf"

NAVY = colors.HexColor("#1A365D")
BLUE = colors.HexColor("#2B6CB0")
GREEN = colors.HexColor("#2F855A")
INDIGO = colors.HexColor("#4C51BF")
SLATE = colors.HexColor("#2D3748")
MUTED = colors.HexColor("#4A5568")
LIGHT_BG = colors.HexColor("#EDF2F7")
CALLOUT_BG = colors.HexColor("#EBF8FF")
TIP_BG = colors.HexColor("#F0FFF4")
CODE_BG = colors.HexColor("#F7FAFC")
BORDER = colors.HexColor("#CBD5E0")


def dibujar_encabezado_pie(canvas, doc):
    canvas.saveState()
    w, h = letter
    if doc.page > 1:
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.6)
        canvas.line(0.70 * inch, h - 0.56 * inch, w - 0.70 * inch, h - 0.56 * inch)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(0.70 * inch, h - 0.46 * inch, "Guía de Exposición - Aeropuerto Internacional de Tampico (app.py)")
        canvas.drawRightString(w - 0.70 * inch, h - 0.46 * inch, "Programación para Ciencia de Datos | ITCM")

    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(0.70 * inch, 0.54 * inch, w - 0.70 * inch, 0.54 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.70 * inch, 0.37 * inch, "Rolando Nahomy Castillo Moreno - Shiny for Python (5 Pestañas, 9 Gráficas, 3 Mapas)")
    canvas.drawRightString(w - 0.70 * inch, 0.37 * inch, f"Página {doc.page}")
    canvas.restoreState()


def caja_texto(titulo: str, contenido: str, bg_color, border_color, styles):
    p_tit = Paragraph(f"<b>{titulo}</b>", styles["CajaTitulo"])
    p_txt = Paragraph(contenido, styles["CajaTexto"])
    t = Table([[p_tit], [p_txt]], colWidths=[7.1 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg_color),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, border_color),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (0, 0), 6),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("TOPPADDING", (0, 1), (0, 1), 2),
        ("BOTTOMPADDING", (0, 1), (0, 1), 7),
    ]))
    return KeepTogether([t, Spacer(1, 6)])


def bloque_elemento(codigo: str, titulo: str, muestra: str, como_funciona: str, guion: str, styles):
    return [
        Paragraph(f"<font color='#2B6CB0'><b>{codigo}</b></font>  {titulo}", styles["Subtitulo"]),
        Paragraph(f"<b>Qué muestra:</b> {muestra}", styles["Cuerpo"]),
        caja_texto("Cómo funciona en el código:", como_funciona, CODE_BG, INDIGO, styles),
        caja_texto("Explicación sugerida:", guion, CALLOUT_BG, BLUE, styles),
        Spacer(1, 2),
    ]


def construir_pdf():
    doc = SimpleDocTemplate(
        str(OUT_PDF),
        pagesize=letter,
        leftMargin=0.70 * inch,
        rightMargin=0.70 * inch,
        topMargin=0.72 * inch,
        bottomMargin=0.70 * inch,
        title="Guía Técnica y de Exposición - App Shiny Aeropuerto de Tampico",
        author="Rolando Nahomy Castillo Moreno",
    )

    base = getSampleStyleSheet()
    styles = {
        "Institucion": ParagraphStyle("Institucion", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=BLUE, alignment=TA_CENTER, spaceAfter=4),
        "TituloPortada": ParagraphStyle("TituloPortada", parent=base["Title"], fontName="Helvetica-Bold", fontSize=19, leading=24, textColor=NAVY, alignment=TA_CENTER, spaceAfter=8),
        "SubPortada": ParagraphStyle("SubPortada", parent=base["Normal"], fontName="Helvetica", fontSize=11, leading=15, textColor=MUTED, alignment=TA_CENTER, spaceAfter=12),
        "Seccion": ParagraphStyle("Seccion", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=13, leading=16.5, textColor=NAVY, spaceBefore=9, spaceAfter=4, keepWithNext=True),
        "Subtitulo": ParagraphStyle("Subtitulo", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=SLATE, spaceBefore=6, spaceAfter=2, keepWithNext=True),
        "Cuerpo": ParagraphStyle("Cuerpo", parent=base["Normal"], fontName="Helvetica", fontSize=9.4, leading=13.4, textColor=SLATE, alignment=TA_JUSTIFY, spaceAfter=4),
        "CajaTitulo": ParagraphStyle("CajaTitulo", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9.0, leading=12, textColor=NAVY),
        "CajaTexto": ParagraphStyle("CajaTexto", parent=base["Normal"], fontName="Helvetica", fontSize=9.0, leading=12.8, textColor=SLATE, alignment=TA_JUSTIFY),
        "Pregunta": ParagraphStyle("Pregunta", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9.5, leading=13, textColor=NAVY, spaceBefore=5, spaceAfter=2),
        "Respuesta": ParagraphStyle("Respuesta", parent=base["Normal"], fontName="Helvetica", fontSize=9.1, leading=12.9, textColor=SLATE, alignment=TA_JUSTIFY, leftIndent=10, spaceAfter=5),
        "TablaHdr": ParagraphStyle("TablaHdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.6, leading=10.5, textColor=colors.white),
        "TablaCel": ParagraphStyle("TablaCel", parent=base["Normal"], fontName="Helvetica", fontSize=8.4, leading=11.0, textColor=SLATE),
    }

    story = []

    # Portada y resumen
    story.append(Spacer(1, 0.1 * inch))
    story.append(Paragraph("INSTITUTO TECNOLÓGICO DE CIUDAD MADERO", styles["Institucion"]))
    story.append(Paragraph("Guía Completa de Exposición y Arquitectura", styles["TituloPortada"]))
    story.append(Paragraph(
        "Explicación detallada de la aplicación <b>Shiny for Python</b> (<font name='Courier'>app.py</font>),<br/>"
        "sus funciones en Python y JavaScript, las <b>9 gráficas</b> y los <b>3 mapas interactivos</b><br/>"
        "del <b>Aeropuerto Internacional de Tampico \"General Francisco Javier Mina\" (TAM / MMTM)</b>",
        styles["SubPortada"],
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=BLUE, spaceAfter=10))

    datos_ficha = [
        [Paragraph("<b>Materia / Docente:</b>", styles["TablaCel"]), Paragraph("Programación para Ciencia de Datos - Dra. Claudia Guadalupe Gómez Santillán", styles["TablaCel"])],
        [Paragraph("<b>Alumno:</b>", styles["TablaCel"]), Paragraph("Rolando Nahomy Castillo Moreno", styles["TablaCel"])],
        [Paragraph("<b>Archivo principal:</b>", styles["TablaCel"]), Paragraph("Proyecto aeropuerto/app.py y asistente_ia.py (6 pestañas, 9 gráficas, 3 mapas y 5 tablas)", styles["TablaCel"])],
        [Paragraph("<b>Librerías clave:</b>", styles["TablaCel"]), Paragraph("shiny, google-genai, pandas, matplotlib, seaborn, folium, asyncio, urllib.request, Leaflet.js", styles["TablaCel"])],
        [Paragraph("<b>Fuentes de datos:</b>", styles["TablaCel"]), Paragraph("AFAC (2006-oct 2026), FlightRadar24, adsb.fi v3, OpenSky, NOAA (METAR/TAF) y OurAirports", styles["TablaCel"])],
    ]
    t_ficha = Table(datos_ficha, colWidths=[1.65 * inch, 5.45 * inch])
    t_ficha.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(t_ficha)
    story.append(Spacer(1, 10))

    story.append(Paragraph("1. Introducción sugerida (primer minuto)", styles["Seccion"]))
    story.append(caja_texto(
        "Qué decir al presentar la pantalla inicial:",
        "\"Buenos días, doctora. Desarrollamos una aplicación en Shiny for Python centrada en el Aeropuerto Internacional de "
        "Tampico (TAM / MMTM). El sistema combina análisis histórico oficial, monitoreo en vivo y asistencia analítica en seis "
        "pestañas: primero, más de veinte años de estadísticas de la AFAC sobre pasajeros, vuelos y carga aérea; segundo, "
        "estacionalidad y operación detallada de 2026; tercero, un radar aéreo en tiempo real con actualizaciones en streaming "
        "que muestra origen y destino de los vuelos hacia o desde Tampico junto con mapas de rutas; cuarto, monitoreo "
        "meteorológico METAR y pronóstico TAF de NOAA; quinto, un Asistente IA con Gemini y respaldo local conectado a todas las bases; "
        "y sexto, un registro de telemetría y latencias.\"",
        CALLOUT_BG, BLUE, styles,
    ))

    story.append(Paragraph("Cifras clave verificadas en los datos", styles["Seccion"]))
    filas_kpi = [
        [Paragraph("Indicador", styles["TablaHdr"]), Paragraph("Valor exacto en los datos", styles["TablaHdr"]), Paragraph("Interpretación", styles["TablaHdr"])],
        [Paragraph("Serie AFAC mensual", styles["TablaCel"]), Paragraph("Ene 2018 - Oct 2026 (106 meses)", styles["TablaCel"]), Paragraph("Tablas Origen-Destino AFAC; complementadas con la serie de octubre 2006-2026.", styles["TablaCel"])],
        [Paragraph("Máximo y caída 2020", styles["TablaCel"]), Paragraph("2019: 729,915 pax | 2020: 264,180 pax", styles["TablaCel"]), Paragraph("Descenso de -63.8% en 2020; mínimo histórico en mayo 2020 (2,273 pax).", styles["TablaCel"])],
        [Paragraph("Corte 2026 y carga 2021", styles["TablaCel"]), Paragraph("Ene-Oct 2026: 513,064 pax (6,252 vuelos)", styles["TablaCel"]), Paragraph("Promedio de 51,306 pax/mes; en 2021 la carga aérea repuntó a 613,712 kg.", styles["TablaCel"])],
        [Paragraph("Estacionalidad diaria", styles["TablaCel"]), Paragraph("Julio (~1,764/día) vs. Enero (~1,290/día)", styles["TablaCel"]), Paragraph("Calculada sin 2020 y dividida entre los días reales de cada mes.", styles["TablaCel"])],
        [Paragraph("Conectividad Tampico", styles["TablaCel"]), Paragraph("29 ciudades históricas | 15 activas 2026", styles["TablaCel"]), Paragraph("CDMX, MTY, CUN e IAH lideran; destacan Santa Lucía (AIFA) y Dallas.", styles["TablaCel"])],
    ]
    t_kpi = Table(filas_kpi, colWidths=[1.6 * inch, 2.3 * inch, 3.2 * inch], repeatRows=1)
    t_kpi.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_kpi)

    # Arquitectura y funciones
    story.append(PageBreak())
    story.append(Paragraph("2. Estructura del código en app.py y reactividad", styles["Seccion"]))
    story.append(Paragraph(
        "El archivo <font name='Courier'>Proyecto aeropuerto/app.py</font> se divide en cuatro bloques claros para separar "
        "los datos, las consultas externas, la interfaz gráfica y la lógica reactiva del servidor:",
        styles["Cuerpo"],
    ))

    bloques_arq = [
        [Paragraph("Bloque", styles["TablaHdr"]), Paragraph("Responsabilidad en app.py", styles["TablaHdr"]), Paragraph("Detalles clave", styles["TablaHdr"])],
        [Paragraph("<b>1. Rutas y Carga de Datos</b>", styles["TablaCel"]), Paragraph("Construye rutas relativas con <font name='Courier'>Path(__file__).resolve().parent</font>, carga los 4 CSV procesados (<font name='Courier'>df_mensual</font>, <font name='Courier'>df_rutas</font>, <font name='Courier'>df_rutas_2026</font>, <font name='Courier'>df_hist_2006</font>) y arma el catálogo de 110 aeropuertos.", styles["TablaCel"]), Paragraph("Sin rutas absolutas fijas; diccionarios de aerolíneas OACI/IATA y ciudades.", styles["TablaCel"])],
        [Paragraph("<b>2. Funciones de Radar y Clima</b>", styles["TablaCel"]), Paragraph("Funciones de cálculo geodésico (<font name='Courier'>haversine_nm</font>), lectura en vivo de vuelos con origen y destino, itinerario TAM, clima METAR/TAF y bitácora CSV.", styles["TablaCel"]), Paragraph("Respaldo en cascada: API primaria &rarr; secundaria &rarr; caché local.", styles["TablaCel"])],
        [Paragraph("<b>3. Estilos, Mapa JS e Interfaz</b>", styles["TablaCel"]), Paragraph("Hoja de estilos (<font name='Courier'>ESTILOS_CSS</font>), script cliente de Leaflet (<font name='Courier'>RADAR_LIVE_JS</font>) y <font name='Courier'>ui.page_navbar</font> con las 6 pestañas (incluye <font name='Courier'>ui.chat_ui</font>).", styles["TablaCel"]), Paragraph("<font name='Courier'>ResizeObserver</font> e <font name='Courier'>invalidateSize()</font> para evitar mapas en blanco.", styles["TablaCel"])],
        [Paragraph("<b>4. Servidor Reactivo y Asistente IA</b>", styles["TablaCel"]), Paragraph("Coordina filtros, gráficas, mapas Folium, streaming hacia Leaflet y consultas conversacionales delegadas a <font name='Courier'>asistente_ia.py</font>.", styles["TablaCel"]), Paragraph("<font name='Courier'>@reactive.calc</font>, <font name='Courier'>@chat_asistente.on_user_submit</font>, <font name='Courier'>Interactions API</font>, <font name='Courier'>asyncio.to_thread</font>.", styles["TablaCel"])],
    ]
    t_arq = Table(bloques_arq, colWidths=[1.45 * inch, 3.25 * inch, 2.40 * inch], repeatRows=1)
    t_arq.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(t_arq)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Primitivas de Shiny y concurrencia usadas", styles["Subtitulo"]))
    story.append(caja_texto(
        "Conceptos técnicos clave del servidor:",
        "• <b><font name='Courier'>@reactive.calc</font>:</b> <font name='Courier'>mensual_filtrado()</font> y <font name='Courier'>rutas_2026_op()</font> filtran el DataFrame una sola vez por cambio de filtro y comparten el resultado con todos los KPIs, gráficas y tablas.<br/>"
        "• <b><font name='Courier'>reactive.invalidate_later(segundos)</font>:</b> Reactiva las consultas del Radar (5-30 s) y Clima (60 s) solo mientras esa pestaña está visible en pantalla.<br/>"
        "• <b><font name='Courier'>await asyncio.to_thread(...)</font> y <font name='Courier'>asyncio.gather(...)</font>:</b> Ejecutan peticiones HTTP bloqueantes de <font name='Courier'>urllib.request</font> en hilos secundarios para no detener la interfaz.<br/>"
        "• <b><font name='Courier'>session.send_custom_message('radar_update', payload)</font>:</b> Envía solo datos JSON al navegador para mover marcadores y estelas en Leaflet sin recargar el mapa.",
        TIP_BG, GREEN, styles,
    ))

    story.append(Paragraph("3. Funciones principales (Python y JavaScript)", styles["Seccion"]))
    funcs = [
        [Paragraph("Función", styles["TablaHdr"]), Paragraph("Entradas / Fuente", styles["TablaHdr"]), Paragraph("Qué hace en el código", styles["TablaHdr"])],
        [Paragraph("<font name='Courier'>cargar_catalogo_aeropuertos()</font><br/><font name='Courier'>describir_aeropuerto(iata)</font>", styles["TablaCel"]), Paragraph("<font name='Courier'>aeropuertos_mx_y_conexiones.csv</font> + <font name='Courier'>CIUDADES_ES_IATA</font>", styles["TablaCel"]), Paragraph("Carga 110 aeropuertos IATA priorizando aeropuertos grandes, asigna nombres de ciudad en español y devuelve coordenadas para dibujar líneas de ruta.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>haversine_nm(lat1, lon1, lat2, lon2)</font>", styles["TablaCel"]), Paragraph("Coordenadas del avión y TAM (<font name='Courier'>22.2926, -97.8671</font>)", styles["TablaCel"]), Paragraph("Calcula distancia ortodrómica en millas náuticas usando radio medio <font name='Courier'>3440.065</font> nm.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>decodificar_aerolinea()</font><br/><font name='Courier'>_normalizar_aeronave()</font>", styles["TablaCel"]), Paragraph("Datos crudos de FlightRadar24, <font name='Courier'>adsb.fi</font>, OpenSky o CSV", styles["TablaCel"]), Paragraph("Estandariza campos: aerolínea (OACI/IATA), estado vertical (Ascenso, Descenso, Crucero, En tierra), origen/destino y rol (<font name='Courier'>llegada</font>, <font name='Courier'>salida</font>, <font name='Courier'>local</font>, <font name='Courier'>regional</font>).", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>obtener_vuelos_adsb_tampico()</font>", styles["TablaCel"]), Paragraph("<font name='Courier'>modo</font> (<font name='Courier'>TAM_TODOS</font>, etc.) y <font name='Courier'>radio_nm</font>", styles["TablaCel"]), Paragraph("Consulta FlightRadar24 (<font name='Courier'>?airport=TAM</font> o <font name='Courier'>?bounds</font>). Si falla, usa <font name='Courier'>adsb.fi v3</font>, luego OpenSky Network y por último el respaldo CSV local.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>obtener_itinerario_tam()</font><br/><font name='Courier'>traducir_estado_fr24()</font>", styles["TablaCel"]), Paragraph("Endpoint de horarios de aeropuerto en FlightRadar24", styles["TablaCel"]), Paragraph("Descarga llegadas y salidas programadas de Tampico, convierte marcas UNIX a hora local <font name='Courier'>UTC-6</font> (<font name='Courier'>TZ_TAMPICO</font>) y traduce los estados.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>obtener_metar_24h_mmtm()</font><br/><font name='Courier'>traducir_metar_espanol()</font>", styles["TablaCel"]), Paragraph("NOAA <font name='Courier'>metar?ids=MMTM&amp;hours=24</font> + JSON local", styles["TablaCel"]), Paragraph("Obtiene el historial de 24 horas en MMTM ordenado por <font name='Courier'>obsTime</font>, extrae el reporte más reciente y genera el resumen en español.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>obtener_taf_mmtm()</font><br/><font name='Courier'>traducir_fenomenos_clima()</font>", styles["TablaCel"]), Paragraph("NOAA <font name='Courier'>taf?ids=MMTM</font> + JSON local", styles["TablaCel"]), Paragraph("Decodifica periodos TAF, traduce nubes (<font name='Courier'>FEW</font>, <font name='Courier'>SCT</font>, <font name='Courier'>BKN</font>, <font name='Courier'>OVC</font>) y fenómenos (<font name='Courier'>TS</font>, <font name='Courier'>RA</font>, <font name='Courier'>FG</font>, <font name='Courier'>BR</font>, <font name='Courier'>HZ</font>) y clasifica VFR o IFR.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>RADAR_LIVE_JS</font> (JavaScript)", styles["TablaCel"]), Paragraph("Mensajes JSON <font name='Courier'>radar_update</font> y <font name='Courier'>radar_fit_bounds</font>", styles["TablaCel"]), Paragraph("Actualiza marcadores SVG rotados por rumbo, líneas sólidas/punteadas Origen-Avión-Destino, estelas de 20 puntos y encuadre del mapa.", styles["TablaCel"])],
        [Paragraph("<font name='Courier'>guardar_evento_csv()</font><br/><font name='Courier'>limpiar_eventos_csv()</font>", styles["TablaCel"]), Paragraph("Eventos relevantes de Radar, Clima y Mapas", styles["TablaCel"]), Paragraph("Registra eventos en <font name='Courier'>telemetria_tampico.csv</font> evitando repetir ciclos automáticos con <font name='Courier'>ultimo_log_radar</font> y <font name='Courier'>ultimo_log_clima</font>.", styles["TablaCel"])],
    ]
    t_fn = Table(funcs, colWidths=[1.85 * inch, 1.70 * inch, 3.55 * inch], repeatRows=1)
    t_fn.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
    ]))
    story.append(t_fn)

    # Pestañas 1 y 2: Gráficas 1 a 8
    story.append(PageBreak())
    story.append(Paragraph("4. Explicación de Gráficas y Mapas (Pestaña por Pestaña)", styles["Seccion"]))

    story.append(Paragraph("Pestaña 1: Tráfico Histórico (Controles: <font name='Courier'>rango_anios</font>, <font name='Courier'>metrica_trafico</font>)", styles["Subtitulo"]))
    story.append(Paragraph(
        "Los 4 KPIs muestran pasajeros totales, promedio mensual, carga aérea total (kg) y el porcentaje de recuperación frente a 2019 "
        "(<font name='Courier'>kpi_recuperacion_2019</font>), calculado comparando exactamente enero-octubre de 2026 contra enero-octubre de 2019.",
        styles["Cuerpo"],
    ))

    story.extend(bloque_elemento(
        "Gráfica 1",
        "Promedio mensual por año (<font name='Courier'>plot_anual</font>)",
        "Barras verticales por año (2018-2026) según la métrica seleccionada: Pasajeros, Vuelos o Carga aérea (kg). Destaca 2020 en rojo y 2019/2026 en verde.",
        "Agrupa <font name='Courier'>mensual_filtrado()</font> por <font name='Courier'>anio</font> con <font name='Courier'>.mean()</font>. Cuando la métrica es <font name='Courier'>carga_kg</font>, muestra los valores sobre las barras en toneladas (<font name='Courier'>v/1000</font> + <font name='Courier'>'t'</font>).",
        "\"Comparamos promedio mensual en lugar del total bruto porque 2026 llega hasta octubre (10 meses). Así se ve la recuperación a 51,306 pasajeros/mes en 2026 y, al elegir Carga aérea, destaca el pico de 2021 con más de 613 toneladas.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 2",
        "Evolución mensual y promedio móvil de 6 meses (<font name='Courier'>plot_mensual</font>)",
        "Línea azul clara con la serie mes a mes, línea azul marino suavizada y sombreado rojo en 2020.",
        "Calcula <font name='Courier'>df[col].rolling(6, min_periods=1).mean()</font> sobre <font name='Courier'>fecha_mes</font> y agrega <font name='Courier'>axvspan</font> entre marzo y diciembre de 2020.",
        "\"La serie real refleja picos y valles de cada temporada, mientras que el promedio móvil de 6 meses muestra la tendencia de recuperación continua después del mínimo de mayo de 2020 (2,273 pasajeros).\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 3",
        "Pasajeros anuales: Nacional vs. Internacional (<font name='Courier'>plot_nac_int</font>)",
        "Barras apiladas en miles de pasajeros separando tráfico nacional (azul) e internacional (verde).",
        "Obtiene <font name='Courier'>pax_nacional = pasajeros - pax_internacional</font>, suma por año y apila con <font name='Courier'>ax.bar(..., bottom=pax_nacional/1000)</font>.",
        "\"El mercado doméstico es la base del aeropuerto, pero aquí se aprecia el crecimiento internacional en 2025 y 2026 impulsado por los vuelos hacia Houston y Dallas.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 4",
        "Serie de 21 años: Operaciones de octubre (<font name='Courier'>plot_hist_21</font>)",
        "Línea continua con relleno verde claro de 2006 a 2026 tomando octubre como mes de referencia y línea vertical en 2020.",
        "Lee <font name='Courier'>tam_historico_2006_2026.csv</font> (<font name='Courier'>Operaciones_Octubre</font>), grafica con <font name='Courier'>ax.plot</font> + <font name='Courier'>fill_between</font> y traza <font name='Courier'>axvline(2020)</font>.",
        "\"Amplía la vista histórica a 21 años usando octubre como punto homogéneo de comparación en la AFAC; en octubre de 2026 Tampico alcanzó 1,210 operaciones.\"",
        styles,
    ))

    story.append(PageBreak())
    story.append(Paragraph("Pestaña 2: Temporadas y Operación 2026", styles["Subtitulo"]))

    story.extend(bloque_elemento(
        "Gráfica 5",
        "Promedio diario de pasajeros por mes (<font name='Courier'>plot_estacionalidad</font>)",
        "12 barras de enero a diciembre coloreadas en verde cuando superan el promedio anual y en azul cuando están por debajo.",
        "Cuando <font name='Courier'>excluir_2020</font> está activo, toma 2018, 2019 y 2021-2025 y promedia <font name='Courier'>pasajeros_dia_prom = pasajeros / dias_mes</font>.",
        "\"Excluimos 2020 y medimos pasajeros por día para que meses de 31 días no tengan ventaja sobre febrero de 28. Julio es el mes más alto con ~1,764 pasajeros diarios y enero el más bajo con ~1,290.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 6",
        "Mapa de calor Año x Mes (<font name='Courier'>plot_heatmap</font>)",
        "Tabla de colores de 2018 a 2026 (Ene-Dic) con el volumen en miles de pasajeros anotado dentro de cada celda.",
        "Reorganiza <font name='Courier'>df_mensual</font> con <font name='Courier'>pivot(index='anio', columns='mes_nombre', values='pasajeros') / 1000.0</font> y usa <font name='Courier'>sns.heatmap(..., cmap='YlGnBu', annot=True)</font>.",
        "\"Permite ver de un vistazo los 106 meses: la banda clara en abril-junio de 2020 marca el cierre sanitario y los tonos oscuros de verano y diciembre confirman la estacionalidad.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 7 + Tabla",
        "Principales destinos acumulados y Estado 2026 (<font name='Courier'>plot_top_destinos</font>)",
        "Barras horizontales del Top-N de ciudades (5 a 15), aviso comparativo y tabla de las 29 ciudades etiquetadas como Activa 2026 o Solo histórica.",
        "Agrupa <font name='Courier'>df_rutas</font> por <font name='Courier'>ciudad_conectada</font> y contrasta cada destino contra <font name='Courier'>CIUDADES_ACTIVAS_2026</font> obtenido de <font name='Courier'>tam_rutas_2026.csv</font>.",
        "\"De 29 ciudades que conectaron con Tampico desde 2018, 15 operan en 2026. CDMX y Monterrey concentran el tráfico principal y resalta la incorporación reciente de Santa Lucía (AIFA).\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Gráfica 8 + Tabla 2026",
        "Operación detallada 2026 por servicio y sentido (<font name='Courier'>plot_rutas_2026</font>)",
        "Barras horizontales enero-octubre 2026, 4 KPIs operativos y tabla filtrable por modalidad y dirección.",
        "<font name='Courier'>rutas_2026_op()</font> filtra <font name='Courier'>tam_rutas_2026.csv</font> por <font name='Courier'>Servicio</font> (<font name='Courier'>REG NAC</font>, <font name='Courier'>REG INT</font>, <font name='Courier'>FLET NAC</font>) y <font name='Courier'>Sentido</font> (<font name='Courier'>Salida</font> / <font name='Courier'>Llegada</font>).",
        "\"Sirve para separar vuelos comerciales regulares de vuelos de fletamento o carga contratada, y revisar el balance entre salidas y llegadas por ciudad.\"",
        styles,
    ))

    # Pestañas 3, 4 y 5: Los 3 mapas y Gráfica 9
    story.append(PageBreak())
    story.append(Paragraph("Pestaña 3: Radar y Mapas en Vivo (Los 3 Mapas)", styles["Subtitulo"]))

    story.extend(bloque_elemento(
        "Mapa 1 (Streaming)",
        "Radar Aéreo en Tiempo Real (<font name='Courier'>RADAR_LIVE_JS</font> + <font name='Courier'>_stream_radar</font>)",
        "Mapa Leaflet con aviones orientados por su rumbo real, trayectoria sólida desde el origen, línea punteada al destino, estelas e itinerario programado de Tampico debajo.",
        "Cada 5-30 s <font name='Courier'>_stream_radar</font> llama con <font name='Courier'>asyncio.to_thread</font> a <font name='Courier'>obtener_vuelos_adsb_tampico()</font> (FlightRadar24 <font name='Courier'>?airport=TAM</font> por defecto o <font name='Courier'>?bounds</font> en modo regional), cruza IATA contra 110 aeropuertos y envía <font name='Courier'>radar_update</font> al cliente JS para actualizar marcadores sin recargar el mapa. Los botones <b>Encuadrar vuelos en mapa</b> (<font name='Courier'>encuadrarVuelos</font>) y <b>Limpiar estelas</b> (<font name='Courier'>limpiarEstelas</font>) actúan directo en el navegador sin esperar al servidor. <font name='Courier'>_actualizar_itinerario_tam</font> llena las tablas de llegadas y salidas.",
        "\"Aquí aplicamos actualizaciones en streaming: filtramos por defecto los vuelos que vienen a Tampico (verde) o salen de Tampico (azul) con su aeropuerto de origen y destino, y debajo mostramos el itinerario programado del día.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Mapa 2 (Dinámico)",
        "Mapa de Rutas 2026 con Filtros (<font name='Courier'>mapa_rutas_2026_ui</font>)",
        "Mapa Folium con Tampico en el centro y rutas nacionales (azul) o internacionales (ámbar) cuyo grosor refleja los pasajeros.",
        "Genera un <font name='Courier'>folium.Map</font> con capas de Esri, calcula <font name='Courier'>grosor = max(2.5, min(10.0, (Pasajeros/max_pax)*10))</font> según los filtros activos y agrega ventanas emergentes con vuelos y carga.",
        "\"Permite aislar al instante rutas nacionales, internacionales (Houston y Dallas) o de fletamento para ver su peso en la red aérea de 2026.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Mapa 3 (Histórico)",
        "Mapa de Rutas Históricas por Época (<font name='Courier'>mapas/mapa_rutas_tampico.html</font>)",
        "Mapa Folium pre-exportado en iframe con control de capas en la esquina superior derecha para comparar Acumulado, 2026, 2019 y 2020.",
        "Servido como recurso estático con <font name='Courier'>static_assets={'/mapas': MAPAS_DIR}</font> desde <font name='Courier'>App(...)</font>.",
        "\"Con las capas del panel derecho podemos encender 2019 contra 2020 para ver visualmente cómo se contrajo la conectividad en pandemia y compararlo con 2026.\"",
        styles,
    ))

    story.append(Paragraph("Pestaña 4 (Clima), Pestaña 5 (Asistente IA) y Pestaña 6 (Telemetría)", styles["Subtitulo"]))

    story.extend(bloque_elemento(
        "Gráfica 9 + Tablero",
        "Clima actual, Historial 24 h (<font name='Courier'>plot_clima_24h</font>) y Pronóstico TAF (<font name='Courier'>tabla_taf_mmtm</font>)",
        "Semáforo operativo VFR/IFR, 4 indicadores actuales, resumen en español, gráfica de dos paneles de las últimas 24 h y tabla traducida del pronóstico TAF.",
        "<font name='Courier'>_actualizar_clima()</font> descarga en paralelo METAR 24 h y TAF de NOAA mediante <font name='Courier'>asyncio.gather</font> (con respaldo JSON local). <font name='Courier'>plot_clima_24h</font> grafica arriba Temperatura y Punto de rocío (°C) y abajo Viento (kt) junto con Visibilidad (mi) en eje secundario (<font name='Courier'>twinx()</font>) en hora local <font name='Courier'>TZ_TAMPICO</font>.",
        "\"Si la visibilidad baja de 3 millas o el viento alcanza 20 nudos se activa la alerta IFR. La gráfica de 24 horas muestra si el viento va en aumento o si la temperatura se acerca al punto de rocío, y la tabla inferior traduce el pronóstico TAF.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Pestaña 5",
        "Asistente IA (<font name='Courier'>asistente_ia.py</font> + <font name='Courier'>ui.chat_ui</font>)",
        "Barra compacta con selector de modelo (<font name='Courier'>gemini-3.5-flash-lite</font> por defecto y <font name='Courier'>gemini-4-hydrogen</font> opcional), carga automática de clave desde <font name='Courier'>.env</font>, 8 botones rápidos (<font name='Courier'>ETIQUETAS_EJEMPLO_CHAT</font>), indicador en tiempo real de herramientas/latencia y área amplia de conversación.",
        "Usa la API de Interactions del SDK <font name='Courier'>google-genai</font> con 8 herramientas declaradas (Function Calling) conectadas a Tampico (AFAC 2006-2026), aerolíneas de México (<font name='Courier'>afac_aerolineas_2016_2026.csv</font>), rutas nacionales/internacionales 2026, radar y clima en vivo; muestra indicador de progreso con <font name='Courier'>message_stream_context()</font> y cae a <font name='Courier'>responder_local()</font> si falta clave o red.",
        "\"Integramos un Asistente IA que no inventa estadísticas: Gemini decide qué herramienta Python ejecutar sobre las tablas oficiales de Tampico y México o sobre el clima y radar en vivo, y devuelve el cálculo exacto; además funciona sin clave usando el motor local en Pandas.\"",
        styles,
    ))

    story.extend(bloque_elemento(
        "Pestaña 6",
        "Telemetría (<font name='Courier'>telemetria_tampico.csv</font>)",
        "3 KPIs (eventos acumulados, latencia promedio y último módulo), tabla filtrable y botón Limpiar bitácora.",
        "Guarda eventos relevantes mediante <font name='Courier'>guardar_evento_csv()</font> filtrando repeticiones automáticas con <font name='Courier'>ultimo_log_radar</font> y <font name='Courier'>ultimo_log_clima</font>; registra también consultas y modo usado por el Asistente IA sin exponer la clave API.",
        "\"Permite auditar en segundos cuánto tardan las consultas reales a FlightRadar24, NOAA y el Asistente IA, y reiniciar la bitácora antes de cada prueba.\"",
        styles,
    ))

    # Preguntas frecuentes y checklist
    story.append(PageBreak())
    story.append(Paragraph("5. Preguntas frecuentes de evaluación", styles["Seccion"]))

    preguntas_respuestas = [
        (
            "1. ¿Cómo funcionan las actualizaciones en streaming sin recargar toda la página?",
            "El servidor ejecuta un bucle con reactive.invalidate_later() y envía únicamente datos JSON al navegador usando "
            "session.send_custom_message('radar_update', payload). En el cliente, Leaflet mueve los marcadores existentes con setLatLng(), "
            "actualiza la rotación del ícono y extiende la estela sin reiniciar el mapa ni el nivel de zoom."
        ),
        (
            "2. ¿Por qué usaste asyncio.to_thread() y asyncio.gather()?",
            "Las peticiones de urllib.request son síncronas. Ejecutarlas en hilos secundarios con asyncio.to_thread mantiene libre el "
            "bucle principal de Shiny para responder a clics de inmediato, y asyncio.gather permite consultar METAR 24 h y TAF en paralelo."
        ),
        (
            "3. ¿Por qué las señales ADS-B tradicionales no incluyen origen ni destino?",
            "Los transpondedores ADS-B transmiten posición, altitud, velocidad, rumbo e identificador (callsign), pero no el aeropuerto de "
            "origen ni destino. Para mostrarlos usamos FlightRadar24 filtrado a TAM y lo cruzamos con el catálogo de aeropuertos OurAirports."
        ),
        (
            "4. ¿Cómo resiste la aplicación una caída de internet durante la exposición?",
            "Cuenta con respaldo automático en cascada: el radar intenta FlightRadar24 &rarr; adsb.fi v3 &rarr; OpenSky Network &rarr; CSV local; "
            "y el clima intenta NOAA en vivo &rarr; respaldos JSON locales de METAR 24 h y TAF."
        ),
        (
            "5. ¿Por qué la recuperación vs. 2019 compara únicamente Ene-Oct de ambos años?",
            "Porque los registros más recientes publicados por la AFAC para 2026 abarcan de enero a octubre. Comparar 10 meses contra los "
            "12 meses de 2019 subestimaría la recuperación real; al comparar enero-octubre de ambos años la medición es equivalente."
        ),
        (
            "6. ¿Qué criterio determina la alerta VFR vs. IFR en la pestaña de clima?",
            "Se usa el umbral operativo visual estándar: si la visibilidad es menor a 3 millas o el viento sostenido es igual o superior "
            "a 20 nudos (o hay tormenta/niebla densa en TAF), el indicador cambia de verde (VFR) a alerta ámbar (IFR / Precaución)."
        ),
        (
            "7. ¿Cómo evitas que el Asistente IA invente cifras o alucine estadísticas?",
            "Por medio de Function Calling en la Interactions API de google-genai: Gemini no responde de memoria, sino que invoca "
            "funciones Python verificadas (consultar_trafico_tampico, consultar_aerolineas_mexico, consultar_top_rutas_mexico_2026, "
            "consultar_clima_tampico, etc.) sobre los DataFrames y APIs reales; además existe respaldo local determinístico en Pandas."
        ),
    ]

    for preg, resp in preguntas_respuestas:
        story.append(KeepTogether([
            Paragraph(preg, styles["Pregunta"]),
            Paragraph(resp, styles["Respuesta"]),
        ]))

    story.append(Spacer(1, 8))
    story.append(Paragraph("Checklist antes de exponer", styles["Seccion"]))
    items_check = [
        "Ejecuta <font name='Courier'>python -m shiny run --port 8000 \"Proyecto aeropuerto\\app.py\"</font> y abre las 6 pestañas para confirmar que cargan bien.",
        "Si deseas iniciar con métricas limpias, abre <b>Telemetría</b> y presiona <b>Limpiar bitácora</b>.",
        "En <b>Radar en Vivo</b>, usa primero <b>Todos hacia / desde Tampico (TAM)</b> y el botón <b>Encuadrar vuelos en mapa</b>; si en ese instante no hay vuelos en el aire hacia TAM, muestra el itinerario inferior y cambia a <b>Tráfico regional con rutas</b>.",
        "En <b>Asistente IA</b>, si usarás Gemini en vivo ingresa tu <font name='Courier'>GEMINI_API_KEY</font> en la barra lateral o prueba los botones rápidos para mostrar tanto el modo Gemini como el motor local.",
        "Tiempo sugerido (~10 min): <b>1 min</b> introducción y arquitectura, <b>2.5 min</b> Pestañas 1 y 2, <b>2.5 min</b> Pestaña 3 (Streaming y mapas), <b>1.5 min</b> Pestaña 4 (METAR/TAF), <b>2 min</b> Pestaña 5 (Asistente IA) y <b>0.5 min</b> Telemetría y cierre.",
    ]
    story.append(ListFlowable(
        [ListItem(Paragraph(it, styles["Cuerpo"]), leftIndent=14) for it in items_check],
        bulletType="bullet",
        start="circle",
    ))

    doc.build(story, onFirstPage=dibujar_encabezado_pie, onLaterPages=dibujar_encabezado_pie)
    print(f"PDF generado exitosamente en: {OUT_PDF}")


if __name__ == "__main__":
    construir_pdf()
