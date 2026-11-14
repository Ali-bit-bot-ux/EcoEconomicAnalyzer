"""TAB 1 — PhenoMap: NDVI anomaly, PhenoShift bars and district choropleth."""

import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import PSI_THRESHOLD_HIGH, PSI_THRESHOLD_LOW
from dashboard.common import PLOTLY_THEME, TACTICAL_MAP_ATTR, TACTICAL_MAP_TILES, psi_color
from dashboard.data_access import load_ndvi_timeseries
from modules.gis_engine import compute_district_choropleth_geojson

try:
    import folium
    from streamlit_folium import st_folium
    FOLIUM_AVAILABLE = True
except ImportError:
    FOLIUM_AVAILABLE = False

DROUGHT_YEARS = {2021, 2023}


def render_phenomap_tab(
    *,
    lang,
    selected_year,
    selected_region,
    selected_region_key,
    selected_reg_info,
    df_norm,
    df_ndvi_baseline,
    df_ndvi_cur,
    regional_data_available,
    df_psi,
    current_psi,
    crop_kc,
    crop_name,
    selected_crop_info,
    shock_factor,
):
    if lang == "kk":
        st.markdown("## 🌱 PhenoShift Index — Фенологиялық мониторинг")
        st.markdown(
            "Ағымдағы өсімдік вегетациясының 10 жылдық климаттық қалыптан (нормадан) ауытқуы. "
            "Қызыл аймақтар = ресми статистика жарияланғанға дейін 45–90 күн бұрын өнімге төнген қатерді білдіреді."
        )
        st.info("📡 **100% Барлық ауа райына төзімді мониторинг**: Sentinel-2 оптикалық деректері **Sentinel-1 (SAR)** радарлық суреттерімен толықтырылады. Радиотолқындар бұлтты кедергісіз тесіп өтіп, топырақтың кедір-бұдырлығы мен ылғалдылығын дәл өлшейді және жылдың 365 күнінде деректердің үздіксіздігіне кепілдік береді.", icon="🛰️")
        st.caption("ℹ️ Бұл жердегі PhenoShift — NDVI қалыптан ауытқуы. PSI_radar = σ°VH/(σ°VV+σ°VH) — бөлек радарлық индекс, «Ғарыштық сегмент» бөлімінде.")
    else:
        st.markdown("## 🌱 PhenoShift Index — Фенологический мониторинг")
        st.markdown(
            "Отклонение текущей вегетации от 10-летней климатической нормы. "
            "Красные зоны = угроза урожаю за 45–90 дней до официальной статистики."
        )
        st.info("📡 **100% Всепогодный мониторинг**: Оптические данные Sentinel-2 дополняются радарными снимками **Sentinel-1 (SAR)**. Радиоволны пробивают облака, измеряя шершавость и влажность почвы, гарантируя непрерывность данных 365 дней в году.", icon="🛰️")
        st.caption("ℹ️ PhenoShift здесь — аномалия NDVI. PSI_radar = σ°VH/(σ°VV+σ°VH) — отдельный радарный индекс в блоке «Космический сегмент».")

    col_a, col_b = st.columns([3, 2])

    with col_a:
        fig_ndvi = go.Figure()

        norm_corridor_name = "Климаттық қалып ±σ (2015–2023)" if lang == "kk" else "Норма ±σ (2015–2023)"
        norm_mean_name = "Климаттық қалып (μ)" if lang == "kk" else "Норма (μ)"
        cur_year_ndvi_name = f"NDVI {selected_year}"
        today_annotation = f"📍 Бүгін (DOY {datetime.datetime.now().timetuple().tm_yday})" if lang == "kk" else f"📍 Сегодня (DOY {datetime.datetime.now().timetuple().tm_yday})"

        if df_norm is not None and "doy" in df_norm.columns:
            fig_ndvi.add_trace(go.Scatter(
                x=df_norm["doy"],
                y=df_norm["ndvi_upper"],
                name="",
                fill=None,
                line=dict(color="rgba(64,196,255,0)", width=0),
                showlegend=False,
            ))
            fig_ndvi.add_trace(go.Scatter(
                x=df_norm["doy"],
                y=df_norm["ndvi_lower"],
                name=norm_corridor_name,
                fill="tonexty",
                fillcolor="rgba(64,196,255,0.12)",
                line=dict(color="rgba(64,196,255,0)", width=0),
            ))
            fig_ndvi.add_trace(go.Scatter(
                x=df_norm["doy"],
                y=df_norm["ndvi_mean"],
                name=norm_mean_name,
                line=dict(color="#00E5FF", width=2.5, dash="dot", shape="spline"),
            ))

        # Таңдалған жылдың NDVI қисығы (Тарихи деректерден немесе модельдеу)
        df_year_plot = pd.DataFrame()
        if df_ndvi_baseline is not None and "year" in df_ndvi_baseline.columns and selected_year in df_ndvi_baseline["year"].values:
            df_year_plot = df_ndvi_baseline[df_ndvi_baseline["year"] == selected_year].sort_values("doy").groupby("doy")["ndvi"].mean().reset_index()
        else:
            df_ts_all = load_ndvi_timeseries()
            if df_ts_all is not None and "year" in df_ts_all.columns and selected_year in df_ts_all["year"].values:
                df_year_plot = df_ts_all[df_ts_all["year"] == selected_year].sort_values("doy").groupby("doy")["ndvi"].mean().reset_index()

        if df_year_plot.empty and df_ndvi_cur is not None and "doy" in df_ndvi_cur.columns:
            df_year_plot = df_ndvi_cur.copy()
            if not regional_data_available:
                if selected_year == 2021:
                    df_year_plot["ndvi"] = np.clip(df_year_plot["ndvi"] * 0.70 - 0.03, 0.05, 0.9)
                elif selected_year == 2023:
                    df_year_plot["ndvi"] = np.clip(df_year_plot["ndvi"] * 0.80 - 0.02, 0.05, 0.9)
                elif selected_year in {2017, 2022, 2024}:
                    df_year_plot["ndvi"] = np.clip(df_year_plot["ndvi"] * 1.15 + 0.02, 0.05, 0.9)

        if not df_year_plot.empty and "doy" in df_year_plot.columns:
            trace_color = "#FF3D71" if selected_year in DROUGHT_YEARS else ("#00E676" if selected_year in {2017, 2022, 2024} else "#FFB300")
            fig_ndvi.add_trace(go.Scatter(
                x=df_year_plot["doy"],
                y=df_year_plot["ndvi"],
                name=cur_year_ndvi_name,
                line=dict(color=trace_color, width=3, shape="spline"),
                mode="lines",
            ))

        now_doy = datetime.datetime.now().timetuple().tm_yday
        fig_ndvi.add_vline(
            x=now_doy, line_dash="dash",
            line_color="#00E676",
            annotation_text=today_annotation,
            annotation_font_color="#00E676",
        )

        chart_title = (
            f"NDVI {selected_year} vs Климаттық қалып — {selected_region}"
            if lang == "kk" else
            f"NDVI {selected_year} vs Климатическая норма — {selected_region}"
        )
        xaxis_lbl = "Жыл күні (DOY)" if lang == "kk" else "День года (DOY)"

        fig_ndvi.update_layout(
            title=chart_title,
            xaxis_title=xaxis_lbl,
            yaxis_title="NDVI",
            height=380,
            **PLOTLY_THEME,
        )
        st.plotly_chart(fig_ndvi, width='stretch')

    with col_b:
        fig_psi_bar = go.Figure()
        psi_plot = df_psi.copy()
        psi_plot = psi_plot[psi_plot["psi"].notna()]

        colors = [psi_color(v) for v in psi_plot["psi"].tolist()]
        bar_opacities = [1.0 if y == selected_year else 0.7 for y in psi_plot["year"].tolist()]

        fig_psi_bar.add_trace(go.Bar(
            x=psi_plot["year"],
            y=psi_plot["psi"],
            marker_color=colors,
            marker_opacity=bar_opacities,
            text=[f"{v:+.2f}" for v in psi_plot["psi"]],
            textposition="outside",
            name="PSI",
        ))

        high_text = "Озу" if lang == "kk" else "Опережение"
        low_text = "Кешігу" if lang == "kk" else "Отставание"
        bar_title = f"Жылдар бойынша PhenoShift Index (таңдалған: {selected_year})" if lang == "kk" else f"PhenoShift Index по годам (выбран: {selected_year})"
        xaxis_year = "Жыл" if lang == "kk" else "Год"

        fig_psi_bar.add_hline(y=PSI_THRESHOLD_HIGH, line_dash="dash", line_color="#FF9500", annotation_text=high_text)
        fig_psi_bar.add_hline(y=PSI_THRESHOLD_LOW, line_dash="dash", line_color="#FF3B30", annotation_text=low_text)
        fig_psi_bar.add_hline(y=0, line_color="rgba(255,255,255,0.2)")

        fig_psi_bar.update_layout(
            title=bar_title,
            xaxis_title=xaxis_year,
            yaxis_title="PSI",
            height=380,
            showlegend=False,
            **PLOTLY_THEME,
        )
        st.plotly_chart(fig_psi_bar, width='stretch')

    # NDVI-аномалияларының картасы
    st.markdown("### 🗺️ NDVI-аномалияларының географиялық картасы" if lang == "kk" else "### 🗺️ Географическая карта NDVI-аномалий")

    if FOLIUM_AVAILABLE:
        reg_center = selected_reg_info["center"]
        reg_zoom = selected_reg_info["zoom"]
        m = folium.Map(
            location=reg_center,
            zoom_start=reg_zoom,
            tiles=TACTICAL_MAP_TILES,
            attr=TACTICAL_MAP_ATTR,
        )

        # ─── Choropleth GeoJSON Layer (Phase 4: Реактивная ГИС-карта) ───
        active_shock_factor = shock_factor
        geojson_data = compute_district_choropleth_geojson(
            region_id=selected_region_key,
            lang=lang,
            current_psi=current_psi,
            crop_kc=crop_kc,
            crop_tolerance=selected_crop_info.get("drought_tolerance_score", 3.5),
            crop_name=crop_name,
            shock_factor=active_shock_factor,
        )

        def style_fn(feat):
            fill_c = feat["properties"]["fill_color"]
            return {
                "fillColor": fill_c,
                "color": fill_c,
                "weight": 2.5,
                "fillOpacity": 0.38,
            }

        def highlight_fn(feat):
            return {
                "fillColor": feat["properties"]["fill_color"],
                "color": "#ffffff",
                "weight": 3.5,
                "fillOpacity": 0.65,
            }

        folium.GeoJson(
            geojson_data,
            style_function=style_fn,
            highlight_function=highlight_fn,
            tooltip=folium.GeoJsonTooltip(
                fields=["name", "risk_label", "psi", "available_moisture_pct"],
                aliases=[
                    "Аудан / Район:" if lang == "kk" else "Район:",
                    "Тәуекел / Риск:" if lang == "kk" else "Статус риска:",
                    "PSI:" if lang == "kk" else "Индекс PSI:",
                    "Ылғал қоры / Влага:" if lang == "kk" else "Влага в почве:",
                ],
                style="background-color: rgba(13, 27, 42, 0.95); color: white; font-size: 12px; padding: 8px; border-radius: 6px; border: 1px solid #40c4ff;",
            ),
            popup=folium.GeoJsonPopup(
                fields=["tooltip_html"],
                labels=False,
            ),
        ).add_to(m)

        # Маркеры центров районов с плашками статуса
        for feat in geojson_data["features"]:
            props = feat["properties"]
            coords = feat["geometry"]["coordinates"][0]
            c_lon = sum(p[0] for p in coords) / len(coords)
            c_lat = sum(p[1] for p in coords) / len(coords)
            color = props["fill_color"]
            folium.map.Marker(
                [c_lat, c_lon],
                icon=folium.DivIcon(
                    html=f'''<div style="color: #fff; font-size: 11px; font-weight: 700; white-space: nowrap; background: rgba(10, 15, 30, 0.9); padding: 3px 8px; border-radius: 4px; border: 1.5px solid {color}; box-shadow: 0 2px 6px rgba(0,0,0,0.7); display: inline-block;">{props["name"]} (R={props["risk_score"]:.0f})</div>''',
                    icon_size=(100, 20),
                    icon_anchor=(50, 10),
                ),
            ).add_to(m)

        col_map, col_legend = st.columns([3, 1])
        with col_map:
            st_folium(m, height=430, returned_objects=[], use_container_width=True)
        with col_legend:
            st.markdown("#### 🗺️ " + ("Аудандар мониторингі" if lang == "kk" else "Мониторинг районов"))
            for feat in geojson_data["features"]:
                p = feat["properties"]
                emoji = "🔴" if p["risk_level"] == "HIGH" else ("🟡" if p["risk_level"] == "MEDIUM" else "🟢")
                st.markdown(f"**{emoji} {p['name']}**")
                st.caption(f"{p['arable_ha'] // 1000:,}k га | PSI: `{p['psi']:+.2f}` | R: `{p['risk_score']:.0f}`")

            st.divider()
            if lang == "kk":
                st.caption("Кез келген ауданды басып, кеңейтілген агрономиялық диагноз бен ХПП қашықтығын көріңіз.")
            else:
                st.caption("Кликните на любой район для детальной агрономической справки и плеча до ХПП.")
    else:
        st.warning("Интерактивті карта үшін `folium` және `streamlit-folium` кітапханаларын орнатыңыз" if lang == "kk" else "Установи `folium` и `streamlit-folium` для интерактивной карты")
