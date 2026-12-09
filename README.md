# Proyecto Aeropuerto Internacional de Tampico (TAM / MMTM)

Tablero interactivo desarrollado en **Shiny for Python** para analizar la operación histórica y en tiempo real del **Aeropuerto Internacional General Francisco Javier Mina** (Tampico, Tamaulipas, México | IATA: `TAM` | OACI: `MMTM` | Operador: **OMA**).

## Contenido de la aplicación (`app.py`)

La aplicación está organizada en 6 pestañas:

1. **Tráfico Histórico:** Serie mensual de la AFAC (enero 2018 a octubre 2026) con filtros por año y métrica (`Pasajeros`, `Vuelos` y `Carga aérea`), porcentaje de recuperación frente al mismo corte de 2019, desglose Nacional vs. Internacional y serie de 21 años (octubre 2006-2026).
2. **Temporadas y Operación 2026:** Estacionalidad diaria promedio (con opción de excluir el año 2020), mapa de calor Año x Mes, comparativa de 29 ciudades históricas frente a las 15 activas en 2026, y detalle 2026 por servicio (`REG NAC`, `REG INT`, `FLET NAC`) y sentido (`Salida` / `Llegada`).
3. **Radar y Mapas en Vivo:**
   - **Radar en Vivo:** Consulta en tiempo real a `FlightRadar24` con origen, destino y trazado de trayectoria, filtrado por defecto a vuelos hacia o desde Tampico (`TAM`), acompañado del itinerario de llegadas y salidas programadas y controles instantáneos en cliente para encuadrar vuelos o limpiar estelas/trayectorias. Incluye respaldo automático en `adsb.fi v3`, `OpenSky Network` y caché local CSV.
   - **Mapas de Rutas:** Mapa dinámico 2026 con filtros por servicio y sentido, más el mapa histórico comparativo (`mapas/mapa_rutas_tampico.html`).
4. **Clima en Vivo (METAR y TAF):** Consulta a `aviationweather.gov` (NOAA) para la estación `MMTM` con alerta operativa VFR/IFR, resumen en español, gráfica de evolución de las últimas 24 horas y pronóstico oficial TAF (con respaldo JSON local).
5. **Asistente IA:** Chatbot conversacional integrado mediante `asistente_ia.py` con **Gemini API** (`google-genai`, Interactions API y Function Calling con `gemini-3.5-flash-lite` por defecto o `gemini-4-hydrogen` opcional) y respaldo automático local en Pandas. Responde consultas sobre estadísticas históricas de Tampico (AFAC 2006-2026), estacionalidad, vuelos y clima en vivo (`MMTM`), aerolíneas en México (2016-2026) y rutas principales nacionales e internacionales.
6. **Telemetría:** Registro persistente en CSV de eventos relevantes y latencias de consulta, con opción para limpiar el historial.

## Estructura principal

```text
Proyecto aeropuerto/
├── app.py                                 # Aplicación principal en Shiny for Python
├── asistente_ia.py                        # Motor del chatbot (Gemini API + respaldo local Pandas)
├── Aeropuerto.ipynb                       # Cuaderno de análisis exploratorio
├── Guia_Exposicion_Aeropuerto_Tampico.pdf # Guía técnica y de exposición
├── README.md
├── mapas/
│   └── mapa_rutas_tampico.html            # Mapa histórico de rutas por época
├── scripts/
│   ├── descargar_datos.py
│   ├── descargar_historico_tampico.py
│   ├── construir_notebook.py
│   └── generar_guia_pdf.py
└── datos/
    ├── raw/                               # Fuentes originales (AFAC, METAR/TAF, ADS-B, OurAirports)
    └── processed/                         # Tablas limpias (incluye afac_aerolineas_2016_2026.csv) y telemetría
```

## Ejecución local

Entorno verificado en Python 3.14 (`shiny`, `google-genai`, `pandas`, `matplotlib`, `seaborn`, `folium`, `openpyxl`):

```powershell
C:\Users\rolca\AppData\Local\Programs\Python\Python314\python.exe -m shiny run --port 8000 "Proyecto aeropuerto\app.py"
```

Para activar las respuestas generativas con Gemini en la pestaña **Asistente IA**, la aplicación carga automáticamente `GEMINI_API_KEY` desde `.env` o las variables de entorno del sistema (también puedes editarla desde el panel desplegable de configuración). Si no hay clave configurada, el asistente responde automáticamente usando el motor determinístico sobre Pandas.
