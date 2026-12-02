"""TAB 3 — SiloGrid: 207 elevators, rerouting and price transmission chain."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.common import PLOTLY_THEME, TACTICAL_MAP_ATTR, TACTICAL_MAP_TILES
from modules.elevator_logistics import (
    GrainLogisticsRouter,
    calculate_dynamic_silo_loads,
    calculate_price_transmission_chain,
)

try:
    import folium
    from streamlit_folium import st_folium
    FOLIUM_AVAILABLE = True
except ImportError:
    FOLIUM_AVAILABLE = False


@st.cache_resource
def _build_router() -> GrainLogisticsRouter:
    return GrainLogisticsRouter()


_DATA_STATUS_LABELS = {
    "generated": {"ru": "модельная точка", "kk": "модельдік нүкте"},
    "unverified": {"ru": "не сверено с реестром", "kk": "тізіліммен салыстырылмаған"},
}


def _data_status_label(row, lang) -> str:
    """Короткая подпись статуса данных ХПП (модельная точка / не сверено)."""
    labels = _DATA_STATUS_LABELS.get(str(row.get("data_status", "")), {})
    return labels.get("kk" if lang == "kk" else "ru", "")


def render_silogrid_tab(
    *,
    lang,
    selected_region_key,
    selected_reg_info,
    shock_factor,
    shock_ili_smai,
    crop_sensitivity,
):
    if lang == "kk":
        st.markdown("## 🏗️ SiloSentry — Элеваторлық логистикалық арбитраж (207 ХПП)")
        st.markdown(
            "Қазақстанның астық белдеуіндегі **207 астық қабылдау кәсіпорнының** (ХПП) жүктелу мониторингі. "
            "Толымдылық, дефицит аудандары, астық ағынын қайта бағыттау маршруттары (ҚТЖ / автожол) "
            "және астық→ ұн→ нан бойынша баға берілу тізбегі."
        )
    else:
        st.markdown("## 🏗️ SiloSentry — Логистический арбитраж (207 ХПП Зернового пояса)")
        st.markdown(
            "Мониторинг **207 хлебоприемных предприятий** (ХПП) четырёх зерновых областей. "
            "Загрузка, дефицитные районы, маршруты переброски зерна (КТЖ / автотранспорт) "
            "и модельная цепочка передачи цен зерно→мука→хлеб."
        )

    # ─── Phase 5: Загрузка 207 ХПП с динамическим стрессом (Step 5.1) ────
    _silo_region_filter = selected_region_key if selected_region_key != "all" else None
    df_207 = calculate_dynamic_silo_loads(
        region_filter=_silo_region_filter,
        shock_factor=shock_factor if shock_ili_smai < 0 else 0.0,
        crop_sensitivity=crop_sensitivity,
    )

    # ─── Статус данных: сколько показанных ХПП — модельные точки ─────────
    n_generated = int((df_207["data_status"] == "generated").sum())
    n_unverified = int((df_207["data_status"] == "unverified").sum())
    st.caption(
        f"ℹ️ Көрсетілген {len(df_207)} ХПП-ның **{n_generated}** — симуляция үшін генерацияланған модельдік нүктелер; "
        f"қалғаны **{n_unverified}** қолмен енгізілген және ресми тізіліммен салыстырылмаған. "
        "Толымдылық деңгейі барлық ХПП үшін модельденген."
        if lang == "kk" else
        f"ℹ️ Из показанных ХПП ({len(df_207)}) **{n_generated}** — модельные точки, сгенерированные для симуляции; "
        f"остальные **{n_unverified}** внесены вручную и не сверены с официальным реестром. "
        "Уровень заполнения смоделирован для всех ХПП."
    )

    # ─── Метрики-карточки: сводка по 207 ХПП ─────────────────────────────
    total_cap = int(df_207["capacity_t"].sum())
    total_stored = int(df_207["stored_grain_t"].sum())
    total_free = int(df_207["free_capacity_t"].sum())
    n_full = (df_207["status_code"] == "FULL").sum()
    n_optimal = (df_207["status_code"] == "OPTIMAL").sum()
    n_deficit = (df_207["status_code"] == "DEFICIT").sum()
    avg_fill = df_207["current_fill_pct"].mean()
    n_rail = df_207["railway_access"].sum()

    mc1, mc2, mc3, mc4 = st.columns(4)
    with mc1:
        st.metric(
            "🏗️ " + ("ХПП саны" if lang == "kk" else "ХПП всего"),
            f"{len(df_207)}",
            f"🟢{n_full} 🟡{n_optimal} 🔴{n_deficit}"
        )
    with mc2:
        st.metric(
            "📦 " + ("Жалпы сыйымдылық" if lang == "kk" else "Общая вместимость"),
            f"{total_cap/1e6:.2f} млн т",
            f"{avg_fill:.0f}% " + ("толымды" if lang == "kk" else "заполнено")
        )
    with mc3:
        st.metric(
            "🌾 " + ("Сақталған астық" if lang == "kk" else "Хранится зерна"),
            f"{total_stored/1e3:.0f} тыс. т",
            f"{total_free/1e3:.0f} тыс. т " + ("бос" if lang == "kk" else "свободно")
        )
    with mc4:
        st.metric(
            "🚂 " + ("Теміржол қолжетімділігі" if lang == "kk" else "Ж/д доступ"),
            f"{n_rail} ХПП",
            f"{n_rail/len(df_207)*100:.0f}% " + ("қамту" if lang == "kk" else "покрытие")
        )

    # ─── What-If баннер ───────────────────────────────────────────────────
    if shock_ili_smai < 0:
        drop_pct_display = int(shock_factor * crop_sensitivity * 45)
        st.warning(
            "⚡ **What-If (Step 5.1):** "
            + (f"Құрғақшылық болжамы — элеваторлардың орташа толымдылығы **-{drop_pct_display}%** төмендеді. "
               f"🔴 Тапшылық ХПП: **{n_deficit} бірлік**."
               if lang == "kk" else
               f"Прогноз засухи — заполненность ХПП снижена в среднем на **-{drop_pct_display}%**. "
               f"🔴 В дефиците: **{n_deficit} ХПП**."),
            icon="🌡️"
        )

    st.divider()

    # ═══ ВЕРХНИЙ БЛОК: карта 207 ХПП + таблица-лидерборд ════════════════
    col_map3, col_tbl3 = st.columns([3, 2])

    with col_map3:
        if lang == "kk":
            st.markdown("#### 🗺️ 207 ХПП-ның интерактивті картасы")
        else:
            st.markdown("#### 🗺️ Интерактивная карта 207 ХПП")

        if FOLIUM_AVAILABLE:
            # Центр карты — выбранный регион или весь зерновой пояс
            map_center = selected_reg_info["center"] if selected_region_key != "all" else [52.5, 68.5]
            map_zoom = 7 if selected_region_key != "all" else 5

            m_silos = folium.Map(
                location=map_center,
                zoom_start=map_zoom,
                tiles=TACTICAL_MAP_TILES,
                attr=TACTICAL_MAP_ATTR,
            )

            for _, row in df_207.iterrows():
                fill_val = float(row.get("current_fill_pct", 50.0))
                fill_str = f"{fill_val:.0f}%"
                color = str(row.get("color_hex", "#FF9500"))
                cap_t = int(row.get("capacity_t", 0))
                stored_t = int(row.get("stored_grain_t", 0))
                free_t = int(row.get("free_capacity_t", 0))
                rail_icon = "🚂" if row.get("railway_access") else "🚛"
                elev_type = str(row.get("type", ""))
                status_lbl = _data_status_label(row, lang)

                if lang == "kk":
                    popup_html = (
                        f"<div style='min-width:220px;font-family:sans-serif'>"
                        f"<b style='font-size:13px'>{row['name']}</b><br>"
                        f"<hr style='margin:4px 0'>"
                        f"📍 <b>{row.get('region_name_kk','')}</b><br>"
                        f"📦 Сыйымдылық: <b>{cap_t:,} т</b><br>"
                        f"🌾 Сақталған: <b>{stored_t:,} т</b><br>"
                        f"🔓 Бос: <b>{free_t:,} т</b><br>"
                        f"📊 Толымдылық: <b style='color:{color}'>{fill_str}</b><br>"
                        f"{rail_icon} {elev_type}<br>"
                        f"🏷️ <i>{status_lbl}</i>"
                        f"</div>"
                    )
                else:
                    popup_html = (
                        f"<div style='min-width:220px;font-family:sans-serif'>"
                        f"<b style='font-size:13px'>{row['name']}</b><br>"
                        f"<hr style='margin:4px 0'>"
                        f"📍 <b>{row.get('region_name_ru','')}</b><br>"
                        f"📦 Вместимость: <b>{cap_t:,} т</b><br>"
                        f"🌾 Хранится: <b>{stored_t:,} т</b><br>"
                        f"🔓 Свободно: <b>{free_t:,} т</b><br>"
                        f"📊 Загрузка: <b style='color:{color}'>{fill_str}</b><br>"
                        f"{rail_icon} {elev_type}<br>"
                        f"🏷️ <i>{status_lbl}</i>"
                        f"</div>"
                    )

                # Размер маркера — пропорционален вместимости ХПП
                r = max(5, min(18, cap_t / 12000))

                folium.CircleMarker(
                    location=[row["lat"], row["lon"]],
                    radius=r,
                    color=color,
                    fill=True,
                    fill_color=color,
                    fill_opacity=0.80,
                    weight=1.5,
                    popup=folium.Popup(popup_html, max_width=260),
                    tooltip=f"{row['name']} — {fill_str} · {status_lbl}",
                ).add_to(m_silos)

            st_folium(m_silos, height=430, returned_objects=[], use_container_width=True)
        else:
            # Fallback: Plotly scatter
            color_map = {"FULL": "#34C759", "OPTIMAL": "#FF9500", "DEFICIT": "#FF3B30"}
            df_207["_color"] = df_207["status_code"].map(color_map).fillna("#888")
            fig_map = px.scatter(
                df_207, x="lon", y="lat",
                size="capacity_t", color="status_code",
                color_discrete_map={"FULL": "#34C759", "OPTIMAL": "#FF9500", "DEFICIT": "#FF3B30"},
                hover_name="name",
                hover_data={"current_fill_pct": ":.1f", "capacity_t": ":,"},
                height=430,
                title="207 ХПП Зернового пояса"
            )
            fig_map.update_layout(**PLOTLY_THEME)
            st.plotly_chart(fig_map, width='stretch')

    with col_tbl3:
        if lang == "kk":
            st.markdown("#### 📋 ХПП рейтингі (ең жоғары тәуекел)")
        else:
            st.markdown("#### 📋 Топ ХПП по риску")

        # Лидерборд: сначала DEFICIT, потом FULL (переполненные тоже проблема)
        df_sorted = df_207.sort_values(["current_fill_pct"], ascending=True).head(12)
        for _, row in df_sorted.iterrows():
            fill_val = float(row["current_fill_pct"])
            status_lbl = str(row.get("status_label", ""))
            rail_icon = "🚂" if row.get("railway_access") else "🚛"
            cap_t = int(row.get("capacity_t", 0))
            free_t = int(row.get("free_capacity_t", 0))

            st.markdown(f"**{status_lbl[:2]} {row['name']}** {rail_icon}")
            st.progress(min(1.0, max(0.0, fill_val / 100.0)))
            if lang == "kk":
                st.caption(f"{fill_val:.0f}% толымды · {cap_t:,} т сыйымдылық · {free_t:,} т бос · {_data_status_label(row, lang)}")
            else:
                st.caption(f"{fill_val:.0f}% загружен · {cap_t:,} т вместимость · {free_t:,} т свободно · {_data_status_label(row, lang)}")

    st.divider()

    # ═══ НИЖНИЙ БЛОК: Rerouting (5.2) + Price Chain (5.3) ═══════════════
    col_rr, col_pc = st.columns(2)

    # ─── Step 5.2: Rerouting ─────────────────────────────────────────────
    with col_rr:
        if lang == "kk":
            st.markdown("#### 🔀 Астық ағынын қайта бағыттау (Step 5.2)")
            st.markdown(
                "Дефицит немесе өте жоғары толымдылық анықталған жағдайда жүйе "
                "NetworkX (Дейкстра алгоритмі) арқылы **баламалы ХПП-ға оңтайлы маршрутты** "
                "автоматты түрде есептейді."
            )
        else:
            st.markdown("#### 🔀 Перенаправление зернопотоков (Step 5.2)")
            st.markdown(
                "При обнаружении дефицитного или переполненного ХПП система автоматически "
                "рассчитывает **оптимальный маршрут переброски зерна** (алгоритм Дейкстры, NetworkX)."
            )

        # Выбор исходного ХПП
        deficit_silos = df_207[df_207["status_code"] == "DEFICIT"]
        if deficit_silos.empty:
            deficit_silos = df_207.head(5)

        rr_options = deficit_silos["name"].tolist()
        rr_sel = st.selectbox(
            "🔴 " + ("Шығу ХПП (тапшылық)" if lang == "kk" else "Исходный ХПП (дефицит)"),
            options=rr_options,
            key="rr_source"
        )
        rr_volume = st.slider(
            "📦 " + ("Тасымалданатын астық, тыс. т" if lang == "kk" else "Объём переброски, тыс. т"),
            min_value=5, max_value=100, value=25, step=5, key="rr_volume"
        ) * 1000

        if st.button("🚂 " + ("Оңтайлы маршрутты есептеу" if lang == "kk" else "Рассчитать маршрут"), key="btn_reroute"):
            with st.spinner("NetworkX…"):
                try:
                    router = _build_router()
                    source_id_sel = deficit_silos[deficit_silos["name"] == rr_sel]["id"].values[0]
                    rr_result = router.solve_rerouting(
                        source_id=source_id_sel,
                        volume_tons=rr_volume,
                        df_current_loads=df_207
                    )
                    st.session_state["rr_result"] = rr_result
                except Exception as e:
                    st.error(f"Маршруттау қатесі: {e}" if lang == "kk" else f"Ошибка маршрутизации: {e}")

        if "rr_result" in st.session_state:
            rr = st.session_state["rr_result"]
            st.success(
                f"✅ **{rr['source_name']}** → **{rr['target_name']}**"
            )
            r1, r2 = st.columns(2)
            with r1:
                st.metric("📏 " + ("Қашықтық" if lang == "kk" else "Расстояние"), f"{rr['distance_km']:.0f} км")
                st.metric("🚂 " + ("Вагон (ҚТЖ)" if lang == "kk" else "Вагоны КТЖ"), f"{rr['wagons_required']} шт.")
                st.metric("🚛 " + ("Автозерновоз" if lang == "kk" else "Автозерновозы"), f"{rr['trucks_required']} шт.")
            with r2:
                st.metric("💰 " + ("ҚТЖ тарифі" if lang == "kk" else "Тариф КТЖ"),
                          f"{rr['cost_rail_kzt']/1e6:.1f} млн ₸",
                          f"-{rr['savings_usd']:,.0f} USD " + ("үнемдеу" if lang == "kk" else "экономия"))
                st.metric("🌿 CO₂ " + ("үнемдеу" if lang == "kk" else "экономия"),
                          f"{rr['co2_saved_t']:.1f} т CO₂")
            if FOLIUM_AVAILABLE:
                m_rr = folium.Map(
                    location=rr["source_coords"],
                    zoom_start=6,
                    tiles=TACTICAL_MAP_TILES,
                    attr=TACTICAL_MAP_ATTR,
                )
                folium.Marker(rr["source_coords"], popup=rr["source_name"],
                              icon=folium.Icon(color="red", icon="home")).add_to(m_rr)
                folium.Marker(rr["target_coords"], popup=rr["target_name"],
                              icon=folium.Icon(color="green", icon="ok-sign")).add_to(m_rr)
                folium.PolyLine(
                    rr["path_coords"], color="#00E5FF",
                    weight=4, opacity=0.9, tooltip=f"{rr['distance_km']:.0f} км"
                ).add_to(m_rr)
                st_folium(m_rr, height=280, returned_objects=[], use_container_width=True)

    # ─── Step 5.3: Price Transmission Chain ──────────────────────────────
    with col_pc:
        if lang == "kk":
            st.markdown("#### 💸 Баға берілу тізбегі (Step 5.3)")
            st.markdown(
                "Қолмен орнатылған эластичтілік коэффициенттері негізінде (деректерден бағаланбаған): "
                "Өнімділіктің құлдырауы → Бидай → Ұн → Нан."
            )
        else:
            st.markdown("#### 💸 Цепочка передачи цен (Step 5.3)")
            st.markdown(
                "На основе заданных вручную коэффициентов эластичности (не оценены из данных): "
                "падение урожайности → пшеница → мука → хлеб."
            )

        pc_shock = st.slider(
            "📉 " + ("Өнімділіктің болжамды құлдырауы, %" if lang == "kk" else "Прогнозный шок урожайности, %"),
            min_value=-50, max_value=0,
            value=int(-shock_factor * 100) if shock_ili_smai < 0 else 0,
            step=5, key="pc_shock"
        )

        pc = calculate_price_transmission_chain(yield_shock_pct=float(pc_shock))

        # Уровень риска
        tier_color = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}[pc["risk_tier"]]
        st.markdown(
            f"{tier_color} **CPI Pressure Score: {pc['cpi_pressure_score']:.0f}/100** "
            f"— {'HIGH' if lang != 'kk' else 'ЖОҒАРЫ'}" if pc["risk_tier"] == "HIGH" else
            (f"{tier_color} **CPI Pressure Score: {pc['cpi_pressure_score']:.0f}/100** "
             f"— {'MEDIUM' if lang != 'kk' else 'ОРТАША'}" if pc["risk_tier"] == "MEDIUM" else
             f"{tier_color} **CPI Pressure Score: {pc['cpi_pressure_score']:.0f}/100** "
             f"— {'LOW' if lang != 'kk' else 'ТӨМЕН'}")
        )

        # Метрики цен
        p1, p2, p3 = st.columns(3)
        with p1:
            st.metric(
                "🌾 " + ("Бидай" if lang == "kk" else "Пшеница"),
                f"{pc['wheat_price_projected']:,.0f} ₸/т",
                f"+{pc['wheat_jump_pct']:.1f}%" if pc_shock < 0 else "0%",
                delta_color="inverse"
            )
        with p2:
            st.metric(
                "🏭 " + ("Ұн" if lang == "kk" else "Мука"),
                f"{pc['flour_price_projected']:.0f} ₸/кг",
                f"+{pc['flour_jump_pct']:.1f}%" if pc_shock < 0 else "0%",
                delta_color="inverse"
            )
        with p3:
            st.metric(
                "🍞 " + ("Нан" if lang == "kk" else "Хлеб"),
                f"{pc['bread_price_projected']:.0f} ₸/" + ("дана" if lang == "kk" else "бул."),
                f"+{pc['bread_jump_pct']:.1f}%" if pc_shock < 0 else "0%",
                delta_color="inverse"
            )

        # График временной траектории цен
        fig_pc = go.Figure()
        fig_pc.add_trace(go.Scatter(
            x=pc["timeline_days"], y=pc["wheat_curve"],
            name="🌾 " + ("Бидай (₸/т÷1000)" if lang == "kk" else "Пшеница (₸/т÷1000)"),
            line=dict(color="#00E5FF", width=2.5, shape="spline"),
            mode="lines",
        ))
        fig_pc.add_trace(go.Scatter(
            x=pc["timeline_days"], y=[v * 1000 for v in pc["flour_curve"]],
            name="🏭 " + ("Ұн (₸/кг×1000)" if lang == "kk" else "Мука (₸/кг×1000)"),
            line=dict(color="#FFB300", width=2, dash="dot", shape="spline"),
            mode="lines",
        ))
        fig_pc.add_trace(go.Scatter(
            x=pc["timeline_days"], y=[v * 1000 for v in pc["bread_curve"]],
            name="🍞 " + ("Нан (₸/дана×1000)" if lang == "kk" else "Хлеб (₸/бул.×1000)"),
            line=dict(color="#FF3D71", width=2, dash="dash", shape="spline"),
            mode="lines",
        ))
        fig_pc.update_layout(
            **PLOTLY_THEME,
            height=250,
            margin=dict(t=10, l=0, r=0, b=30),
            xaxis_title="Күн / День",
            yaxis_title="₸ (масштабталған / нормир.)",
            legend=dict(orientation="h", y=-0.4, font=dict(size=10)),
        )
        st.plotly_chart(fig_pc, width='stretch')

        # Рекомендация акимату
        with st.expander("📋 " + ("Акиматқа ұсыным" if lang == "kk" else "Рекомендация для акимата")):
            st.markdown(
                pc["recommendation_kk"] if lang == "kk" else pc["recommendation_ru"]
            )
