"""TAB 2 — HydroRisk: SMAP/SMAI basin monitoring."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from dashboard.common import PLOTLY_THEME


REGION_LEAD_DAYS = {"sko": 66, "kostanay": 46, "akmola": 25, "pavlodar": 35}


def render_hydrorisk_tab(
    lang,
    selected_region_key,
    smai_current,
    shock_ili_smai,
    hydro_regions_all,
    df_hydro,
    demo_smap,
):
    if lang == "kk":
        st.markdown("## 💧 HydroRisk — Астық белдеуінің су теңгерімі")
        st.markdown(
            "Солтүстік Қазақстанның негізгі өзен алаптарындағы топырақ ылғалдылығының спутниктік мониторингі (NASA SMAP 9 км). "
            "Тобыл, Есіл, Нұра және Ертіс өзендері алаптарындағы ылғал тапшылығы — егін орағына дейін 60–90 күн бұрын өнімділіктің төмендеуінің ерте индикаторы болып табылады."
        )
    else:
        st.markdown("## 💧 HydroRisk — Водный баланс зернового пояса")
        st.markdown(
            "Спутниковый мониторинг влажности почв (NASA SMAP 9 км) в ключевых речных бассейнах Северного Казахстана. "
            "Дефицит влаги в бассейнах рек Тобол, Ишим, Нура и Иртыш — ранний индикатор падения урожайности за 60–90 дней до уборочной."
        )

    region_to_basin = {
        "sko": ("ishim", "Есіл / Ишим", "СҚО / Петропавл"),
        "kostanay": ("tobol", "Тобыл / Тобол", "Қостанай обл."),
        "akmola": ("nura", "Нұра / Нура", "Ақмола обл."),
        "pavlodar": ("irtysh", "Ертіс / Иртыш", "Павлодар обл."),
    }
    cur_basin_id, cur_basin_name, cur_basin_region = region_to_basin.get(
        selected_region_key, ("ishim", "Есіл / Ишим", "СҚО")
    )
    reg_smai_val = smai_current
    smai_delta_pct = int(reg_smai_val * 18)

    col_h1, col_h2, col_h3 = st.columns(3)
    with col_h1:
        smai_status_kk = "🔴 Критикалық тапшылық" if reg_smai_val < -1.0 else ("🟡 Орташа стресс" if reg_smai_val < 0 else "🟢 Қалыпты қор")
        smai_status_ru = "🔴 Критический дефицит" if reg_smai_val < -1.0 else ("🟡 Умеренный стресс" if reg_smai_val < 0 else "🟢 Норма влажности")
        basin_prefix = "Өзен алабы: " if lang == "kk" else "Бассейн: "
        st.metric(
            label="💧 Ылғал қоры (NASA SMAP)" if lang == "kk" else "💧 Запас влаги (NASA SMAP)",
            value=f"{reg_smai_val:+.2f} SMAI",
            delta=f"{smai_delta_pct:+d}% нормадан" if lang == "kk" else f"{smai_delta_pct:+d}% от нормы",
            delta_color="normal" if reg_smai_val >= 0 else "inverse",
            help=f"{basin_prefix}{cur_basin_name} ({cur_basin_region})",
        )
        st.caption(f"**Мәртебе:** {smai_status_kk}" if lang == "kk" else f"**Статус:** {smai_status_ru}")

    with col_h2:
        lead_value = f"{min(REGION_LEAD_DAYS.values())}–{max(REGION_LEAD_DAYS.values())} " + ("күн" if lang == "kk" else "дней")
        lead_delta = ("2021 SMAP-бэктесті" if lang == "kk" else "SMAP-бэктест 2021") if reg_smai_val < -1.0 else None
        st.metric(
            label="⏱️ Ерте ескерту уақыты" if lang == "kk" else "⏱️ Гандикап упреждения",
            value=lead_value if reg_smai_val < -1.0 else "—",
            delta=lead_delta,
            delta_color="normal",
            help=(
                "2021 жылғы аймақтық SMAP-бэктесті бойынша диапазон; ағымдағы маусымның кепілдігі емес."
                if lang == "kk" else
                "Диапазон по региональному SMAP-бэктесту 2021; не гарантия текущего сезона."
            ),
        )
        st.caption("✅ **Шешім қабылдау терезесі**" if lang == "kk" else "✅ **Окно принятия мер**")

    with col_h3:
        price_pred_pct = int(abs(min(reg_smai_val, 0.0)) * 14 + (abs(shock_ili_smai) * 0.4))
        stable_lbl = "0% (Тұрақты)" if lang == "kk" else "0% (Стабильно)"
        st.metric(
            label="📈 Биржалық баға қысымы" if lang == "kk" else "📈 Прогноз цен (Лаг 90 дней)",
            value=f"+{price_pred_pct}%" if price_pred_pct > 0 else stable_lbl,
            delta="Модельдік баға, ресми статистика емес" if lang == "kk" else "Модельная оценка, не официальная статистика",
            delta_color="off",
            help=(
                "Эконометрика: ылғал тапшылығының бағаға ықтимал әсері; бұл ресми статистика емес."
                if lang == "kk" else
                "Эконометрика: модельная оценка возможного влияния дефицита влаги на цену; не официальная статистика."
            ),
        )
        st.caption("Фьючерстер мен резервке әсері" if lang == "kk" else "Влияние на резервы и форварды")

    with st.expander(
        "💡 Ғылыми құндылық: Неліктен оптика (NDVI) емес, топырақ ылғалы (SMAP)?" if lang == "kk"
        else "💡 Научная ценность: Почему почвенная влага (SMAP), а не оптика (NDVI)?",
        expanded=False,
    ):
        if lang == "kk":
            st.markdown("""
            **1. Диагноз емес, алдын алу:**  
            Өсімдік жапырағы (NDVI) топырақта ылғал біткен соң кейінірек сарғаяды. Оптика қызарған кезде өсімдік тіндері зақымдалған болады. **SMAP радары** топырақтың тамыр қабатындағы суды өлшейді және тарихи 2021 бэктестінде 25–66 күн аралығында ертерек сигнал берді.

            **2. Трансшекаралық байланыс:**  
            Қазақстанның астық белдеуі (Тобыл, Ертіс) көрші елдерден бастау алатын трансшекаралық өзендерге тәуелді. Жоғарғы ағыстағы ылғал тапшылығы — Қазақстан үшін құрғақшылықтың ерте сигналы.

            **3. Эконометрика:**  
            Баға әсері модельдік баға ретінде көрсетіледі. Ағымдағы қысқа ряд (n=8) статистикалық маңыздылықты растамайды; синтетикалық p-мәндер қолданылмайды.
            """)
        else:
            st.markdown("""
            **1. Предупреждение, а не констатация:**  
            Оптический индекс зелени (NDVI) падает позже исчерпания влаги в земле. Когда поле пожелтело на снимке — растение уже повреждено. **Радиометр NASA SMAP** фиксирует влагу корневого слоя; в историческом бэктесте 2021 сигнал срабатывал за 25–66 дней в зависимости от региона.

            **2. Трансграничные речные артерии (РФ и КНР → РК):**  
            Главные зерновые бассейны (Тобол, Иртыш) берут начало за пределами страны. Падение влажности в верховьях — ранний предвестник дефицита воды на полях Казахстана.

            **3. Эконометрика:**  
            Ценовой эффект показан как модельная оценка. Текущий короткий ряд (n=8) не подтверждает статистическую значимость; синтетические p-values не используются.
            """)

    st.markdown("---")

    df_smap_plot = hydro_regions_all if hydro_regions_all is not None else (df_hydro if df_hydro is not None else demo_smap)

    basins = ["tobol", "ishim", "nura", "irtysh"]
    if lang == "kk":
        basin_labels = {
            "tobol": "Тобыл өзенінің алабы (Қостанай обл. / Астық белдеуі)",
            "ishim": "Есіл өзенінің алабы (СҚО / Петропавл / Ақмола)",
            "nura": "Нұра өзенінің алабы (Ақмола обл. / Орталық-Солтүстік)",
            "irtysh": "Ертіс өзенінің алабы (Павлодар обл. / Шығыс-Солтүстік)",
        }
    else:
        basin_labels = {
            "tobol": "Бассейн р. Тобол (Костанайская обл. / Зерновой пояс)",
            "ishim": "Бассейн р. Ишим / Есиль (СКО / Петропавловск / Акмолинская)",
            "nura": "Бассейн р. Нура (Акмолинская обл. / Центрально-Северный)",
            "irtysh": "Бассейн р. Иртыш (Павлодарская обл. / Северо-Восточный)",
        }
    basin_colors = {"tobol": "#40c4ff", "ishim": "#7c4dff", "nura": "#34C759", "irtysh": "#FF9500"}

    fig_hydro = make_subplots(
        rows=4, cols=1,
        subplot_titles=[basin_labels.get(b, b) for b in basins],
        shared_xaxes=True,
        vertical_spacing=0.05,
    )

    missing_basins = []
    for i, basin in enumerate(basins, 1):
        df_b = pd.DataFrame()
        if "basin" in df_smap_plot.columns:
            df_b = df_smap_plot[df_smap_plot["basin"] == basin].copy()
            if df_b.empty:
                missing_basins.append(basin)
        else:
            df_b = df_smap_plot.copy()

        if df_b.empty:
            continue

        x_col = "date" if "date" in df_b.columns else df_b.index
        y_col = "smai" if "smai" in df_b.columns else "soil_moisture"
        color = basin_colors.get(basin, "#40c4ff")

        fig_hydro.add_trace(go.Scatter(
            x=df_b[x_col],
            y=df_b[y_col],
            name=basin_labels.get(basin, basin),
            line=dict(color=color, width=1.5),
            fill="tozeroy",
            fillcolor=f"rgba{tuple(int(color.lstrip('#')[i:i+2], 16) for i in (0, 2, 4)) + (0.1,)}",
            showlegend=(i == 1),
        ), row=i, col=1)

        fig_hydro.add_hline(y=-1, line_dash="dash", line_color="#FF3B30", line_width=1, row=i, col=1)
        fig_hydro.add_hline(y=0, line_color="rgba(255,255,255,0.15)", line_width=1, row=i, col=1)

    if missing_basins:
        st.warning(
            ("SMAP деректері жоқ алаптар: " if lang == "kk" else "Нет данных SMAP для бассейнов: ")
            + ", ".join(missing_basins)
        )

    hydro_title = (
        "SMAP топырақ ылғалдылығының аномалиясы индексі (SMAI) — Солтүстік астық белдеуі алаптары"
        if lang == "kk" else
        "SMAP Soil Moisture Anomaly Index (SMAI) — Бассейны Северного зернового пояса"
    )
    fig_hydro.update_layout(
        height=600,
        showlegend=False,
        title=hydro_title,
        **PLOTLY_THEME,
    )
    st.plotly_chart(fig_hydro, width="stretch")

    st.markdown("### 🔗 SMAI → Бидай бағасының корреляциясы" if lang == "kk" else "### 🔗 Корреляция SMAI → Цена пшеницы")
    st.warning(
        "Корреляциялық талдау келтірілмейді: ағымдағы ряд n=8 тұрақты p-мәндер үшін жеткіліксіз. "
        "Синтетикалық p-мәндер қолданылмайды."
        if lang == "kk" else
        "Корреляционный анализ не приводится: текущий ряд n=8 недостаточен для устойчивых p-values. "
        "Синтетические p-значения не используются."
    )
