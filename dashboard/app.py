"""
AgriCascade — dashboard/app.py
==============================
AgriCascade жүйесінің интерактивті Streamlit-дашборды.
Интерактивный Streamlit-дашборд системы AgriCascade.

Іске қосу / Запуск:
  streamlit run dashboard/app.py

Қойындылар / Вкладки:
  1. 🌱 PhenoMap     — NDVI аномалиялары мен PhenoShift картасы (Солтүстік астық белдеуі)
  2. 💧 HydroRisk    — SMAP топырақ ылғалдылығының уақыттық қатарлары (Солтүстік алаптар)
  3. 🏗️ SiloGrid     — Элеваторлардың толымдылық картасы
  4. 📈 Contagion    — Тәуекелдер графы + Granger p-values
  5. 🚨 Vulnerability — Шаруашылықтардың осалдық картасы
  6. 🔙 Backtesting 2021 — 2021 жылғы құрғақшылық деректерінде модельді верификациялау
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import datetime
import streamlit as st

from config.settings import (
    CURRENT_YEAR,
    GRAIN_BELT_REGIONS,
    TARGET_CROPS,
)
from dashboard.space_segment_tab import render_space_segment_tab
from dashboard.agroadvisor_tab import render_agroadvisor_tab
from dashboard.data_access import load_data, get_demo_data
from dashboard.context import build_dashboard_data, compute_metrics
from dashboard.components import render_ai_summary, render_report_downloads, render_schema_issues
from dashboard.tabs.contagion import render_contagion_tab
from dashboard.tabs.backtest import render_backtest_tab
from dashboard.tabs.phenomap import render_phenomap_tab
from dashboard.tabs.silogrid import render_silogrid_tab
from dashboard.tabs.hydrorisk import render_hydrorisk_tab
from dashboard.tabs.vulnerability import render_vulnerability_tab
from dashboard.reporting import generate_excel_report, generate_markdown_report


# ─────────────────────────────────────────────
# Streamlit конфигурациясы
# ─────────────────────────────────────────────

st.set_page_config(
    page_title="AgriCascade — Агро-тәуекелдерді ерте ескерту жүйесі",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────
# CSS: Тактикалық дизайн жүйесі (Tactical Design System)
# ─────────────────────────────────────────────


st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

    /* Leaflet Attribution Bar Cleanup */
    .leaflet-control-attribution {
        background: rgba(10, 15, 29, 0.8) !important;
        color: #64748B !important;
        font-size: 9px !important;
        backdrop-filter: blur(4px);
    }
    .leaflet-control-attribution a {
        color: #94A3B8 !important;
        text-decoration: none !important;
    }

    /* Негізгі тақырып — Deep Obsidian Градиент */
    .stApp {
        background: radial-gradient(circle at 50% 0%, #0d1b30 0%, #070B12 60%, #05080E 100%) !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: #E2E8F0 !important;
    }

    /* Streamlit өзінің ақ хедерін жасырамыз */
    header[data-testid="stHeader"] {
        background: transparent !important;
    }
    [data-testid="stDecoration"] {
        display: none !important;
    }

    /* Контейнер кеңістігі */
    .block-container {
        padding-top: 1.2rem !important;
        padding-bottom: 2rem !important;
        max-width: 1440px !important;
    }

    /* Тақырып блогы (Tactical Glass Command Center) */
    .agri-header {
        background: linear-gradient(180deg, rgba(16, 26, 48, 0.85) 0%, rgba(9, 14, 28, 0.95) 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-top: 1px solid rgba(0, 229, 255, 0.5);
        border-radius: 16px;
        padding: 24px 32px;
        margin-bottom: 24px;
        backdrop-filter: blur(20px);
        -webkit-backdrop-filter: blur(20px);
        box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.08);
    }

    .agri-header-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }

    .agri-title {
        font-size: 2.2rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        background: linear-gradient(135deg, #FFFFFF 30%, #00E5FF 75%, #7C4DFF 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        margin: 0;
        line-height: 1.2;
    }

    .agri-subtitle {
        color: #94A3B8;
        font-size: 0.92rem;
        font-weight: 400;
        margin-top: 6px;
        line-height: 1.5;
        letter-spacing: -0.01em;
    }

    .header-status-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: rgba(0, 229, 255, 0.08);
        border: 1px solid rgba(0, 229, 255, 0.25);
        border-radius: 20px;
        padding: 4px 12px;
        font-size: 0.72rem;
        font-weight: 700;
        color: #00E5FF;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        font-family: 'JetBrains Mono', monospace;
    }

    @keyframes live-pulse {
        0% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(0, 229, 255, 0.7); }
        70% { transform: scale(1.15); box-shadow: 0 0 0 7px rgba(0, 229, 255, 0); }
        100% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(0, 229, 255, 0); }
    }

    .live-pulse-dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #00E5FF;
        box-shadow: 0 0 8px #00E5FF;
        animation: live-pulse 2s infinite cubic-bezier(0.4, 0, 0.6, 1);
    }

    .header-chips {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 12px;
        padding-top: 10px;
        border-top: 1px solid rgba(255, 255, 255, 0.05);
        font-size: 0.72rem;
        color: #64748B;
        font-family: 'JetBrains Mono', monospace;
        letter-spacing: 0.04em;
    }

    .header-chip {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.06);
        border-radius: 4px;
        padding: 2px 8px;
        color: #94A3B8;
    }

    /* Метрика-карталар (Streamlit st.metric overhaul) */
    [data-testid="stMetric"], .metric-card {
        background: rgba(13, 20, 38, 0.65) !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 12px !important;
        padding: 14px 18px !important;
        backdrop-filter: blur(16px) !important;
        -webkit-backdrop-filter: blur(16px) !important;
        box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35) !important;
        transition: all 0.22s cubic-bezier(0.16, 1, 0.3, 1) !important;
    }

    [data-testid="stMetric"]:hover, .metric-card:hover {
        border-color: rgba(0, 229, 255, 0.35) !important;
        transform: translateY(-2px) !important;
        box-shadow: 0 10px 30px rgba(0, 229, 255, 0.1) !important;
    }

    [data-testid="stMetricLabel"], .metric-label {
        font-size: 0.72rem !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.08em !important;
        color: #94A3B8 !important;
        margin-bottom: 4px !important;
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        line-height: 1.25 !important;
    }

    [data-testid="stMetricValue"], .metric-value {
        font-size: 1.85rem !important;
        font-weight: 700 !important;
        font-family: 'JetBrains Mono', 'Inter', monospace !important;
        font-variant-numeric: tabular-nums !important;
        color: #F8FAFC !important;
        letter-spacing: -0.02em !important;
    }

    [data-testid="stMetricDelta"] {
        font-size: 0.8rem !important;
        font-weight: 600 !important;
        font-family: 'Inter', sans-serif !important;
    }

    /* Тәуекел индикаторлары */
    .risk-high   { color: #FF3D71; font-weight: 700; }
    .risk-medium { color: #FFB300; font-weight: 700; }
    .risk-low    { color: #00E676; font-weight: 700; }

    /* Қойындылар (Segmented Tabs Bar) */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: rgba(10, 15, 29, 0.75);
        padding: 6px;
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.07);
        margin-bottom: 20px;
    }

    .stTabs [data-baseweb="tab"] {
        border-radius: 8px !important;
        font-size: 0.88rem !important;
        font-weight: 600 !important;
        color: #94A3B8 !important;
        padding: 8px 18px !important;
        transition: all 0.2s ease !important;
        border: 1px solid transparent !important;
        background: transparent !important;
    }

    .stTabs [data-baseweb="tab"]:hover {
        color: #F8FAFC !important;
        background: rgba(255, 255, 255, 0.04) !important;
    }

    .stTabs [aria-selected="true"] {
        background: rgba(0, 229, 255, 0.12) !important;
        color: #00E5FF !important;
        border: 1px solid rgba(0, 229, 255, 0.3) !important;
        box-shadow: 0 0 16px rgba(0, 229, 255, 0.15) !important;
    }

    .stTabs [data-baseweb="tab-border"] { display: none !important; }
    .stTabs [data-baseweb="tab-highlight"] { display: none !important; }

    /* Sidebar — Deep Obsidian Command Navigation */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #070B12 0%, #0A1124 100%) !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
    }

    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 {
        color: #00E5FF !important;
        font-size: 0.95rem !important;
        font-weight: 700 !important;
        letter-spacing: 0.04em !important;
        text-transform: uppercase !important;
    }

    /* Батырмалар (Cyber Buttons) */
    div.stButton > button, div.stDownloadButton > button {
        background: linear-gradient(135deg, rgba(0, 229, 255, 0.12) 0%, rgba(124, 77, 255, 0.12) 100%) !important;
        border: 1px solid rgba(0, 229, 255, 0.35) !important;
        color: #00E5FF !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        letter-spacing: 0.02em !important;
        padding: 8px 18px !important;
        transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1) !important;
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.3) !important;
    }

    div.stButton > button:hover, div.stDownloadButton > button:hover {
        background: linear-gradient(135deg, rgba(0, 229, 255, 0.25) 0%, rgba(124, 77, 255, 0.25) 100%) !important;
        border-color: #00E5FF !important;
        color: #FFFFFF !important;
        box-shadow: 0 0 20px rgba(0, 229, 255, 0.3) !important;
        transform: translateY(-1px) !important;
    }

    /* Селекторлар & Слайдерлер */
    div[data-baseweb="select"] > div {
        background: rgba(13, 20, 38, 0.8) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 8px !important;
        color: #F8FAFC !important;
    }

    div[data-baseweb="select"] > div:hover {
        border-color: rgba(0, 229, 255, 0.4) !important;
    }

    div[data-testid="stSlider"] [role="slider"] {
        background-color: #00E5FF !important;
        box-shadow: 0 0 10px #00E5FF !important;
    }

    /* Кестелер & Expanders */
    div[data-testid="stExpander"] {
        background: rgba(13, 20, 38, 0.5) !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 12px !important;
    }

    div[data-testid="stAlert"] {
        background: rgba(13, 20, 38, 0.65) !important;
        backdrop-filter: blur(14px) !important;
        border-radius: 10px !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
    }

    /* Прогресс-барлар */
    .progress-bar-container {
        background: rgba(255,255,255,0.05);
        border-radius: 4px;
        height: 8px;
        overflow: hidden;
    }

    /* Scrollbars */
    ::-webkit-scrollbar {
        width: 6px;
        height: 6px;
    }
    ::-webkit-scrollbar-track {
        background: #070B12;
    }
    ::-webkit-scrollbar-thumb {
        background: rgba(255, 255, 255, 0.15);
        border-radius: 3px;
    }
    ::-webkit-scrollbar-thumb:hover {
        background: #00E5FF;
    }

    /* Узкие экраны / планшет и телефон */
    @media (max-width: 768px) {
        .block-container {
            padding-left: 0.6rem !important;
            padding-right: 0.6rem !important;
            padding-top: 0.8rem !important;
        }
        .agri-header {
            padding: 16px !important;
            border-radius: 12px !important;
        }
        .agri-header-top {
            flex-direction: column;
            align-items: flex-start;
            gap: 8px;
        }
        .agri-title {
            font-size: 1.45rem !important;
            line-height: 1.25 !important;
        }
        .agri-subtitle {
            font-size: 0.82rem !important;
        }
        .header-status-pill {
            font-size: 0.62rem !important;
            white-space: normal !important;
        }
        [data-testid="stMetricValue"], .metric-value {
            font-size: 1.35rem !important;
        }
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: wrap !important;
            gap: 0.5rem !important;
        }
        div[data-testid="column"] {
            flex: 1 1 260px !important;
            min-width: 260px !important;
        }
        iframe, .stPlotlyChart, .stDataFrame {
            max-width: 100% !important;
        }
    }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
# SIDEBAR (БҮЙІРЛІК ПАНЕЛЬ)
# ─────────────────────────────────────────────

with st.sidebar:
    # Тіл ауыстырғыш / Переключатель языка (Әдепкі: kk)
    lang = st.selectbox(
        "Тіл / Язык",
        options=["kk", "ru"],
        format_func=lambda x: "🇰🇿 Қазақша" if x == "kk" else "🇷🇺 Русский",
        index=0,
        help="Интерфейс тілін таңдау / Выберите язык интерфейса",
    )

    st.markdown("## 🌾 AgriCascade")
    st.markdown("**Қазақстанның астық белдеуі**" if lang == "kk" else "**Зерновой пояс Казахстана**")
    st.divider()

    st.markdown("### ⚙️ Параметрлер" if lang == "kk" else "### ⚙️ Параметры")
    current_calendar_year = datetime.datetime.now().year
    year_options = [current_calendar_year] + [y for y in range(current_calendar_year - 1, 2014, -1)]

    DROUGHT_YEARS = {2021, 2023}
    RECORD_YEARS = {2017, 2022, 2024}

    def format_year_option(y):
        if y == current_calendar_year:
            return f"🟢 {y} (Ағымдағы маусым)" if lang == "kk" else f"🟢 {y} (Текущий сезон)"
        if y in DROUGHT_YEARS:
            return f"🔴 {y} — Құрғақшылық жылы" if lang == "kk" else f"🔴 {y} — Год засухи"
        if y in RECORD_YEARS:
            return f"🌾 {y} — Мол өнімді жыл" if lang == "kk" else f"🌾 {y} — Рекордный урожай"
        return f"{y} жыл" if lang == "kk" else f"{y} год"


    selected_year = st.selectbox(
        "Талданатын маусым" if lang == "kk" else "Анализируемый сезон",
        options=year_options,
        format_func=format_year_option,
        index=0,
    )
    
    # ── 1. Регион анализа (4 ключевые области Зернового пояса) ──
    region_keys = list(GRAIN_BELT_REGIONS.keys())
    selected_region_key = st.selectbox(
        "🌍 Талдау өңірі (Астық белдеуі)" if lang == "kk" else "🌍 Область анализа (Зерновой пояс)",
        options=region_keys,
        format_func=lambda k: GRAIN_BELT_REGIONS[k]["name_kk" if lang == "kk" else "name_ru"],
        index=0,
    )
    selected_reg_info = GRAIN_BELT_REGIONS[selected_region_key]
    selected_region = selected_reg_info["short_name_kk" if lang == "kk" else "short_name_ru"]

    # ── 2. Целевая сельхозкультура (Multi-crop Engine / FAO-56) ──
    crop_keys = list(TARGET_CROPS.keys())
    selected_crop_key = st.selectbox(
        "🌾 Негізгі дақыл (Multi-Crop)" if lang == "kk" else "🌾 Целевая культура (Multi-Crop)",
        options=crop_keys,
        format_func=lambda c: f"{'🌾' if 'wheat' in c or 'barley' in c else '🌻' if 'sun' in c else '🌱'} {TARGET_CROPS[c]['name_kk' if lang == 'kk' else 'name_ru']}",
        index=0,
    )
    selected_crop_info = TARGET_CROPS[selected_crop_key]
    crop_kc = selected_crop_info["kc"]
    crop_name = selected_crop_info["name_kk" if lang == "kk" else "name_ru"]

    # Био-карточка культуры в сайдбаре
    with st.expander("🌱 Био-параметрлер (FAO-56)" if lang == "kk" else "🌱 Био-параметры (FAO-56)", expanded=False):
        st.markdown(f"**{crop_name}**")
        st.markdown(f"- **Коэффициент $K_c$:** `{crop_kc:.2f}` ({selected_crop_info['fao_ref'].split(':')[0]})")
        st.markdown(f"- **Тамыр / Корни:** `{selected_crop_info['root_depth_meters']}` м")
        st.markdown(f"- **Төзімділік / Толерантность:** `{selected_crop_info['drought_tolerance_score']}/5.0`")
        st.markdown(f"- **Қауіпті кезең / Фаза:** {selected_crop_info['critical_phase_kk' if lang == 'kk' else 'critical_phase_ru']}")

    # Региональная сводка
    with st.expander("📍 Өңір сипаттамасы" if lang == "kk" else "📍 Характеристика региона", expanded=False):
        arable_lbl = "Егістік алқабы" if lang == "kk" else "Пашня"
        basin_lbl = "Өзен алабы" if lang == "kk" else "Бассейн"
        soil_lbl = "Топырақ түрі" if lang == "kk" else "Почва"
        districts_lbl = "Аудандар" if lang == "kk" else "Районы"
        st.markdown(f"- **{arable_lbl}:** `{selected_reg_info['arable_area_ha'] / 1e6:.1f}` млн га")
        st.markdown(f"- **{basin_lbl}:** {selected_reg_info['basin_kk' if lang == 'kk' else 'basin_ru']}")
        st.markdown(f"- **{soil_lbl}:** {selected_reg_info['dominant_soil_kk' if lang == 'kk' else 'dominant_soil_ru']}")
        st.markdown(f"- **{districts_lbl}:** {', '.join(selected_reg_info['districts_kk' if lang == 'kk' else 'districts_ru'][:3])}...")

    st.divider()
    st.markdown("### ⚡ Астық белдеуін стресс-тестілеу" if lang == "kk" else "### ⚡ Стресс-тестирование зернового пояса")
    st.markdown(
        "Солтүстік Қазақстандағы құрғақшылық пен ылғал тапшылығын модельдеу."
        if lang == "kk" else
        "Моделирование засухи и дефицита влаги на Севере Казахстана."
    )
    shock_ili_smai = st.slider(
        "Топырақ ылғалдылығының төмендеуі (Тобыл / Есіл / СҚО)" if lang == "kk" else "Снижение влажности почвы (Тобол / Ишим / СКО)",
        min_value=-50,
        max_value=0,
        value=0,
        step=5,
        format="%d%%",
        help="2021 жылғы Солтүстік Қазақстандағы құрғақшылық стресс-сценарийін модельдейді" if lang == "kk" else "Моделирует стресс-сценарий засухи 2021 года в Северном Казахстане",
    )

    st.divider()
    st.markdown("### 📡 Деректер көздері" if lang == "kk" else "### 📡 Источники данных")
    if lang == "kk":
        st.markdown("""
        - 🛰️ **Sentinel-2** (NDVI өсімдік жамылғысы)
        - 🌊 **SMAP** (топырақ ылғалдылығы)
        - 💰 **FAOSTAT** (биржалық бағалар)
        - 🗺️ **OSM** (элеваторлар инфрақұрылымы)
        """)
    else:
        st.markdown("""
        - 🛰️ **Sentinel-2** (NDVI)
        - 🌊 **SMAP** (влажность)
        - 💰 **FAOSTAT** (цены)
        - 🗺️ **OSM** (элеваторы)
        """)

    st.divider()
    st.divider()
    st.caption(f"AgriCascade платформасы v1.0 | {CURRENT_YEAR}" if lang == "kk" else f"Платформа AgriCascade v1.0 | {CURRENT_YEAR}")


# ─────────────────────────────────────────────
# HEADER (БАС ТАҚЫРЫП)
# ─────────────────────────────────────────────

header_subtitle = (
    "Қазақстанның астық белдеуіндегі азық-түлік қауіп-қатерлерін ерте ескерту жүйесі · "
    "Спутниктік деректер · Google Earth Engine · Эконометрика"
    if lang == "kk" else
    "Система раннего предупреждения продовольственных рисков зернового пояса Казахстана "
    "через спутниковые данные · Google Earth Engine · Эконометрика"
)

status_badge_text = "СПУТНИК ДЕРЕКТЕРІ" if lang == "kk" else "СПУТНИКОВЫЕ ДАННЫЕ"
chips_markup = (
    '<span class="header-chip">🛰️ SENTINEL-1 SAR</span> '
    '<span class="header-chip">🛰️ SENTINEL-2 NDVI</span> '
    '<span class="header-chip">💧 NASA SMAP</span> '
    '<span class="header-chip">🏗️ ЭЛЕВАТОР МОДЕЛІ</span> '
    '<span class="header-chip">📈 БАҒА МОДЕЛІ</span> '
    '<span class="header-chip">🏆 DARYN FINAL 2026</span>'
    if lang == "kk" else
    '<span class="header-chip">🛰️ SENTINEL-1 SAR</span> '
    '<span class="header-chip">🛰️ SENTINEL-2 NDVI</span> '
    '<span class="header-chip">💧 NASA SMAP</span> '
    '<span class="header-chip">🏗️ МОДЕЛЬ ЭЛЕВАТОРОВ</span> '
    '<span class="header-chip">📈 МОДЕЛЬ ЦЕН</span> '
    '<span class="header-chip">🏆 DARYN FINAL 2026</span>'
)

st.markdown(f"""
<div class="agri-header">
    <div class="agri-header-top">
        <p class="agri-title">🌾 AgriCascade — Early Warning System</p>
        <div class="header-status-pill">
            <span class="live-pulse-dot"></span>
            <span>{status_badge_text}</span>
        </div>
    </div>
    <p class="agri-subtitle">{header_subtitle}</p>
    <div class="header-chips">
        {chips_markup}
    </div>
</div>
""", unsafe_allow_html=True)

# Деректерді жүктейміз (dashboard/context.py)
demo = get_demo_data()
raw_data = load_data()
data = build_dashboard_data(
    raw_data,
    demo,
    region_key=selected_region_key,
    selected_year=selected_year,
    lang=lang,
)
df_psi = data.df_psi
df_norm = data.df_norm
df_ndvi_cur = data.df_ndvi_cur
df_ndvi_baseline = data.df_ndvi_baseline
df_econ = data.df_econ
df_hydro = data.df_hydro
hydro_regions_all = data.hydro_regions_all
df_backtest = data.df_backtest
causality_data = data.causality_data
regional_data_available = data.regional_data_available
using_demo = data.using_demo

# SMAP 2025–2026 расходится с ERA5-Land и NASA POWER: docs/science/PHASE12_PROTOCOL.md
SMAP_SUSPECT_FROM_YEAR = 2025
if selected_year >= SMAP_SUSPECT_FROM_YEAR:
    st.warning(
        "⚠️ 2025–2026 жылдардағы SMAP ылғалдылығы ERA5-Land және NASA POWER деректерінен төмен. "
        "Себебі анықталмаған, сондықтан осы жылдардағы SMAI мәні құрғақшылықты асыра көрсетуі мүмкін."
        if lang == "kk" else
        "⚠️ Влажность SMAP за 2025–2026 годы ниже, чем по ERA5-Land и NASA POWER. "
        "Причина не установлена, поэтому SMAI за эти годы может завышать засуху."
    )

# ─── Жедел Live-мәртебе блогы ──────────────────────────────
is_live_season = (selected_year == current_calendar_year)
if is_live_season:
    today_str = datetime.datetime.now().strftime("%d.%m.%Y")
    current_doy = datetime.datetime.now().timetuple().tm_yday
    live_title = "🟢 АҒЫМДАҒЫ МАУСЫМ МОНИТОРИНГІ" if lang == "kk" else "🟢 МОНИТОРИНГ ТЕКУЩЕГО СЕЗОНА"
    smap_until = (
        f"{data.hydro_regions_all['date'].max():%d.%m.%Y}"
        if data.hydro_regions_all is not None else "—"
    )
    live_today_lbl = f"📅 Бүгін: {today_str} · Жыл күні: DOY {current_doy}" if lang == "kk" else f"📅 Сегодня: {today_str} · День года: DOY {current_doy}"
    live_desc = (
        "🛰️ <b>Sentinel-2 & Sentinel-1 SAR + NASA SMAP</b>: ағымдағы маусымның сақталған деректері. "
        f"SMAP соңғы күні: {smap_until}."
        if lang == "kk" else
        "🛰️ <b>Sentinel-2 & Sentinel-1 SAR + NASA SMAP</b>: сохранённые данные текущего сезона. "
        f"Последняя дата SMAP: {smap_until}."
    )
    season_badge = f"● АҒЫМДАҒЫ МАУСЫМ {selected_year}" if lang == "kk" else f"● ТЕКУЩИЙ СЕЗОН {selected_year}"

    st.markdown(f"""
    <div style="background: linear-gradient(90deg, rgba(52,199,89,0.15) 0%, rgba(13,27,42,0.6) 100%); border-left: 4px solid #34C759; border-radius: 8px; padding: 14px 18px; margin-bottom: 20px;">
        <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;">
            <div>
                <span style="color: #34C759; font-weight: bold; font-size: 1rem; letter-spacing: 0.5px;">{live_title}</span>
                <span style="color: rgba(255,255,255,0.5); font-size: 0.85rem; margin-left: 12px;">{live_today_lbl}</span>
                <div style="color: rgba(255,255,255,0.85); font-size: 0.88rem; margin-top: 5px;">
                    {live_desc}
                </div>
            </div>
            <div style="background: rgba(52,199,89,0.2); border: 1px solid rgba(52,199,89,0.4); padding: 4px 12px; border-radius: 20px; color: #34C759; font-weight: bold; font-size: 0.82rem;">
                {season_badge}
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

# ─── Базалық метрикалар және What-If шогы (dashboard/context.py) ───
metrics = compute_metrics(
    data,
    selected_year=selected_year,
    shock_ili_smai=shock_ili_smai,
    crop_kc=crop_kc,
    crop_info=selected_crop_info,
    lang=lang,
)
current_psi = metrics.current_psi
delay_days = metrics.delay_days
wheat_price = metrics.wheat_price
grain_prod = metrics.grain_prod
smai_current = metrics.smai_current
crop_sensitivity = metrics.crop_sensitivity
shock_factor = metrics.shock_factor
df_vuln = metrics.df_vuln
risk_level = metrics.risk_level
risk_level_text = metrics.risk_level_text
risk_emoji = metrics.risk_emoji
high_risk_count = metrics.high_risk_count
moderate_risk_count = metrics.moderate_risk_count

# ─── KPI-панелі ──────────────────────────────────────────────


col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    delta_days_str = f"{delay_days:+d} күн" if lang == "kk" else f"{delay_days:+d} дней"
    st.metric(
        "PhenoShift NDVI",
        f"{current_psi:+.3f}",
        delta=delta_days_str,
        delta_color="inverse",
    )
with col2:
    st.metric(
        "Тәуекел мәртебесі" if lang == "kk" else "Статус риска",
        f"{risk_emoji} {risk_level_text}"
    )

with col3:
    st.metric(
        "Бидай бағасы" if lang == "kk" else "Цена пшеницы",
        f"${wheat_price:.0f}/т"
    )

with col4:
    prod_suffix = "млн т"
    st.metric(
        "Астық түсімі" if lang == "kk" else "Урожай зерна",
        f"{grain_prod:.1f} {prod_suffix}"
    )

with col5:
    basins_monitored = 4
    st.metric(
        "Алаптар" if lang == "kk" else "Бассейны",
        f"{basins_monitored}",
        help="Тобыл, Есіл (Ишим), Нұра, Ертіс (Иртыш) — 4 негізгі өзен артериясы" if lang == "kk" else "Тобол, Ишим, Нура, Иртыш — 4 ключевые речные артерии зернового пояса"
    )

if selected_year >= 2025:
    st.caption(
        "ℹ️ 2025–2026 баға мен өнім — болжамдық бағалау; ресми статистикалық жиынтық емес."
        if lang == "kk" else
        "ℹ️ Цены и урожай 2025–2026 — прогнозная оценка, а не официальный статистический ряд."
    )

st.divider()

# ─── AI Executive Summary ────────────────────────────────────


render_ai_summary(
    psi_val=current_psi, 
    smai_val=smai_current, 
    high_risk_count=high_risk_count,
    moderate_risk_count=moderate_risk_count,
    lang=lang,
)

# ─── Реактивті What-If стресс карточкасы (Step 3.3) ────────────
if shock_ili_smai < 0:
    shock_pct = abs(shock_ili_smai)
    yield_loss_cwt = round((shock_factor * crop_sensitivity) * 5.2, 1)
    yield_loss_pct = round(shock_factor * crop_sensitivity * 38.0, 1)
    arable_area_m = selected_reg_info["arable_area_ha"] / 1e6
    elevator_deficit_k_ton = int(shock_factor * crop_sensitivity * arable_area_m * 190.0)
    price_impact_usd = int(wheat_price - (wheat_price / (1.0 + shock_factor * 0.6)))

    if lang == "kk":
        st.warning(f"""
        ⚡ **What-If Симуляторы белсенді: Топырақ ылғалдылығының {shock_pct}%-ға төмендеуі**  
        • **Нысаналы дақыл:** {crop_name} (FAO $K_c={crop_kc:.2f}$, Төзімділік: {selected_crop_info['drought_tolerance_score']}/5)  
        • **Болжамды өнімділік шығыны:** `- {yield_loss_cwt} ц/га` (`-{yield_loss_pct}%`)  
        • **{selected_reg_info['name_kk']} элеваторларындағы дефицит:** `- {elevator_deficit_k_ton:,} мың тонна`  
        • **Биржалық баға қысымы (лаг 90 күн):** `+${price_impact_usd}/т` (өсім)  
        """, icon="⚠️")
    else:
        st.warning(f"""
        ⚡ **Активен What-If Симулятор: Снижение почвенной влаги на {shock_pct}%**  
        • **Целевая культура:** {crop_name} (FAO $K_c={crop_kc:.2f}$, Толерантность: {selected_crop_info['drought_tolerance_score']}/5)  
        • **Прогнозируемые потери урожайности:** `- {yield_loss_cwt} ц/га` (`-{yield_loss_pct}%`)  
        • **Ожидаемый дефицит на элеваторах ({selected_reg_info['name_ru']}):** `- {elevator_deficit_k_ton:,} тыс. тонн`  
        • **Давление на биржевую цену (лаг 90 дней):** `+${price_impact_usd}/т` к котировкам  
        """, icon="⚠️")

try:
    report_xlsx = generate_excel_report(
        year=selected_year,
        region=selected_region,
        psi_val=current_psi,
        smai_val=smai_current,
        wheat_price_val=wheat_price,
        grain_prod_val=grain_prod,
        risk_lvl=risk_level,
        df_vuln_arg=df_vuln,
        df_econ_arg=df_econ,
        lang=lang,
        crop=crop_name,
        crop_kc=crop_kc,
    )
    report_xlsx_error = None
except Exception as e:
    report_xlsx, report_xlsx_error = None, e

report_md = generate_markdown_report(
    year=selected_year,
    region=selected_region,
    psi_val=current_psi,
    smai_val=smai_current,
    wheat_price_val=wheat_price,
    grain_prod_val=grain_prod,
    risk_lvl=risk_level,
    high_risk=high_risk_count,
    moderate_risk=moderate_risk_count,
    lang=lang,
    crop=crop_name,
    crop_kc=crop_kc,
    region_key=selected_region_key,
    crop_key=selected_crop_key,
    shock_factor=shock_factor if shock_ili_smai < 0 else 0.0,
)
report_kwargs = dict(
    lang=lang,
    xlsx_bytes=report_xlsx,
    xlsx_error=report_xlsx_error,
    md_text=report_md,
    xlsx_name=f"AgriCascade_{selected_year}_{selected_region[:3]}_Report.xlsx",
    md_name=f"AgriCascade_{selected_year}_{selected_region_key}_Executive_Audit.md",
)

with st.sidebar:
    st.markdown("### 📥 Есептерді жүктеу" if lang == "kk" else "### 📥 Выгрузка отчёта")
    render_report_downloads(key_prefix="sidebar", **report_kwargs)
    with st.expander("👁️ " + ("Анықтаманы оқу" if lang == "kk" else "Просмотреть записку"), expanded=False):
        st.markdown(report_md)

st.divider()

# ─────────────────────────────────────────────
# TABS (ҚОЙЫНДЫЛАР)
# ─────────────────────────────────────────────

tab1_lbl = "🌱 PhenoMap"
tab2_lbl = "💧 HydroRisk"
tab3_lbl = "🏗️ SiloGrid"
tab4_lbl = "📈 Contagion"
tab5_lbl = "🚨 Vulnerability"
tab6_lbl = "🔙 Backtesting 2021"
tab7_lbl = "🌾 AgroAdvisor"
tab8_lbl = "Ғарыштық сегмент" if lang == "kk" else "Космический сегмент"

tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
    tab1_lbl, tab2_lbl, tab3_lbl, tab4_lbl, tab5_lbl, tab6_lbl, tab7_lbl, tab8_lbl
])

if using_demo:
    st.warning(
        "⚠️ 2026 жылғы аймақтық деректер табылмады: көрсетіліп тұрған сандар — демонстрациялық fallback, "
        "нақты өлшеу емес."
        if lang == "kk" else
        "⚠️ Региональные данные 2026 не найдены: показанные значения — демонстрационный fallback, "
        "а не реальные измерения."
    )

render_schema_issues(raw_data.get("schema_issues", []), lang)


# ══════════════════════════════════════════════
# TAB 1: PhenoMap
# ══════════════════════════════════════════════

with tab1:
    render_phenomap_tab(
        lang=lang,
        selected_year=selected_year,
        selected_region=selected_region,
        selected_region_key=selected_region_key,
        selected_reg_info=selected_reg_info,
        df_norm=df_norm,
        df_ndvi_baseline=df_ndvi_baseline,
        df_ndvi_cur=df_ndvi_cur,
        regional_data_available=regional_data_available,
        df_psi=df_psi,
        current_psi=current_psi,
        crop_kc=crop_kc,
        crop_name=crop_name,
        selected_crop_info=selected_crop_info,
        shock_factor=shock_factor if shock_ili_smai < 0 else 0.0,
    )


with tab2:
    render_hydrorisk_tab(lang, selected_region_key, smai_current, shock_ili_smai, hydro_regions_all, df_hydro, demo["smap_demo"], df_backtest)


# ══════════════════════════════════════════════
# TAB 3: SiloGrid — Phase 5 (207 ХПП + Rerouting + Price Chain)
# ══════════════════════════════════════════════

with tab3:
    render_silogrid_tab(
        lang=lang,
        selected_region_key=selected_region_key,
        selected_reg_info=selected_reg_info,
        shock_factor=shock_factor if shock_ili_smai < 0 else 0.0,
        shock_ili_smai=shock_ili_smai,
        crop_sensitivity=crop_sensitivity,
    )


with tab4:
    render_contagion_tab(lang, causality_data, df_psi, df_econ)

# ══════════════════════════════════════════════
with tab5:
    render_vulnerability_tab(lang, df_vuln, shock_ili_smai, selected_reg_info)


with tab6:
    render_backtest_tab(lang, df_backtest, selected_region_key)


# ─────────────────────────────────────────────
# FOOTER: Есептер + Тұсаукесер
# ─────────────────────────────────────────────

st.divider()

# ── Ресми есептерді жүктеу блогы ─────────────
st.markdown("## 📥 Есептер" if lang == "kk" else "## 📥 Отчёты")
st.markdown(
    "Агрохолдинг немесе Ауыл шаруашылығы министрлігі үшін аналитикалық материалдарды жүктеп алыңыз."
    if lang == "kk" else
    "Скачайте аналитические материалы для агрохолдинга или Министерства сельского хозяйства."
)

render_report_downloads(key_prefix="footer", columns=True, **report_kwargs)


# ══════════════════════════════════════════════
# TAB 7: AgroAdvisor (Quareo Drought Knowledge Base)
# ══════════════════════════════════════════════

with tab7:
    render_agroadvisor_tab(lang=lang)

with tab8, st.container(key="space_segment"):
    render_space_segment_tab(
        lang=lang, region_id=selected_region_key, crop_id=selected_crop_key,
        year=selected_year, shock_percent=abs(shock_ili_smai),
    )


# ── Төменгі қолтаңба (Footer) ────────────────
st.divider()
footer_note = (
    "🌾 AgriCascade — Азық-түлік тәуекелдерін ерте ескерту жүйесі &nbsp;·&nbsp; "
    "Деректер: Google Earth Engine · NASA SMAP · FAOSTAT · OpenStreetMap · Sentinel-1/2 SAR &nbsp;·&nbsp; "
    "Әдіс: PhenoShift NDVI · SMAI (SMAP) · NetworkX Routing"
    if lang == "kk" else
    "🌾 AgriCascade — Система раннего предупреждения продовольственных рисков &nbsp;·&nbsp; "
    "Данные: Google Earth Engine · NASA SMAP · FAOSTAT · OpenStreetMap · Sentinel-1/2 SAR &nbsp;·&nbsp; "
    "Метод: PhenoShift NDVI · SMAI (SMAP) · NetworkX Routing"
)

st.markdown(f"""
<div style="text-align: center; color: rgba(255,255,255,0.4); font-size: 0.82rem; padding: 12px">
    {footer_note}
</div>
""", unsafe_allow_html=True)
