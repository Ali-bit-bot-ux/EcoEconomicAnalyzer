"""TAB 6 — 2021 drought backtesting on NASA SMAP."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.common import PLOTLY_THEME
from dashboard.context import OFFICIAL_DROUGHT_DATE, backtest_lead


def render_backtest_tab(lang, df_backtest, selected_region_key):
    if lang == "kk":
        st.markdown("## 🔙 Тарихи бэктестинг модулі (2021 жылғы құрғақшылық)")
        st.markdown(
            "Нақты NASA SMAP 2021 және 2015–2020 аймақтық норма бойынша ретроспективті тексеру. "
            "2021 жыл нормаға кірмейді: data leakage жоқ. Дабыл күні деректен есептеледі."
        )
    else:
        st.markdown("## 🔙 Модуль исторического бэктестинга (Засуха 2021)")
        st.markdown(
            "Ретроспективный тест на реальном NASA SMAP 2021 и региональной норме 2015–2020. "
            "2021 год не входит в baseline: data leakage отсутствует. Дата сигнала считается из данных."
        )

    df_bt = pd.DataFrame()
    if df_backtest is not None and "region_id" in df_backtest.columns:
        df_bt = df_backtest[df_backtest["region_id"] == selected_region_key].copy()
    if not df_bt.empty:
        df_bt["date"] = pd.to_datetime(df_bt["date"])
    lead = backtest_lead(df_backtest, selected_region_key)
    trigger_date = lead.date if lead is not None else None
    official_date = OFFICIAL_DROUGHT_DATE

    col_bt1, col_bt2 = st.columns([3, 1])
    with col_bt1:
        fig_bt = go.Figure()
        if not df_bt.empty:
            fig_bt.add_trace(go.Scatter(
                x=df_bt["date"], y=df_bt["smai"], mode="lines+markers",
                name="SMAI (SMAP, декада)",
                line=dict(color="#FF3D71", width=3, shape="spline"),
                marker=dict(size=5, color="#FF3D71"),
            ))
        crit_threshold_lbl = "Критикалық шек" if lang == "kk" else "Критический порог"
        fig_bt.add_hline(y=-1.5, line_dash="dash", line_color="#FFB300", annotation_text=crit_threshold_lbl)
        fig_bt.add_hline(y=0, line_color="rgba(255,255,255,0.2)")
        fig_bt.add_vline(x=official_date, line_width=2, line_color="rgba(255,255,255,0.7)")
        official_text = "Ресми жариялау<br>(15 шілде)" if lang == "kk" else "Официальное признание<br>(15 июля)"
        fig_bt.add_annotation(x=official_date, y=-3.0, text=official_text, showarrow=True,
                              arrowhead=1, ax=40, ay=40, font=dict(color="white", size=12))
        if trigger_date is not None:
            fig_bt.add_vline(x=trigger_date, line_width=2, line_dash="dash", line_color="#00E5FF")
            alarm_text = f"AgriCascade: SMAI < -1.5<br>({trigger_date:%d.%m.%Y})"
            fig_bt.add_annotation(x=trigger_date, y=-1.5, text=alarm_text, showarrow=True,
                                  arrowhead=1, ax=-40, ay=-40, font=dict(color="#00E5FF", size=12))
            if trigger_date < official_date:
                fig_bt.add_vrect(x0=trigger_date, x1=official_date,
                                 fillcolor="rgba(0,229,255,0.12)", layer="below", line_width=0)
        bt_title = (
            "Әрекет ету уақытын салыстыру: AgriCascade vs ресми жариялау (2021)"
            if lang == "kk" else
            "Сравнение времени реакции: AgriCascade vs официальное признание (2021)"
        )
        fig_bt.update_layout(
            title=bt_title,
            xaxis_title="Күні" if lang == "kk" else "Дата",
            yaxis_title="SMAI",
            height=400,
            **PLOTLY_THEME,
        )
        st.plotly_chart(fig_bt, width="stretch")
        st.caption(
            "Дереккөз: NASA SMAP 9 км, декадалық SMAI; baseline 2015–2020, 2021 кірмейді. "
            "Зерттеу мақсаты: 18.06.2021 / SMAI −1.68 (дезагрегацияланған SMAP); платформа әзірге 9 км қолданады, сондықтан дата өзгеше."
            if lang == "kk" else
            "Источник: NASA SMAP 9 км, декадный SMAI; baseline 2015–2020, 2021 не входит. "
            "Цель исследования: 18.06.2021 / SMAI −1.68 (дезагрегированный SMAP); платформа пока использует 9 км, поэтому дата отличается."
        )

    with col_bt2:
        st.info("⏱️ **Ерте ескерту**" if lang == "kk" else "⏱️ **Раннее предупреждение**")
        if df_bt.empty:
            st.warning("Бұл аймақ үшін 2021 бэктест деректері жоқ." if lang == "kk" else "Нет данных бэктеста 2021 для этого региона.")
        else:
            if trigger_date is not None:
                st.metric("SMAP дабылы" if lang == "kk" else "Сигнал SMAP",
                          f"{trigger_date:%d.%m.%Y}",
                          delta=f"{lead.text(lang)} ерте" if lang == "kk" else f"{lead.text(lang)} раньше")
                if lang == "kk":
                    st.markdown(
                        f"SMAI < -1.5 бірінші рет **{trigger_date:%d.%m.%Y}** тіркелді. "
                        f"Ресми жариялау: **15.07.2021**. Айырма: **{lead.text(lang)}**."
                    )
                else:
                    st.markdown(
                        f"SMAI < -1.5 впервые зафиксирован **{trigger_date:%d.%m.%Y}**. "
                        f"Официальная дата: **15.07.2021**. Разница: **{lead.text(lang)}**."
                    )
                if lead.is_lower_bound:
                    st.caption(
                        "Дабыл қатардың бірінші декадасында-ақ тұр, сондықтан бұл — тек төменгі баға."
                        if lang == "kk" else
                        "Тревога стоит уже в первой декаде ряда, поэтому это только нижняя оценка."
                    )
            else:
                st.warning("2021 жылы SMAI шегінен төмен түсу тіркелген жоқ." if lang == "kk" else "В 2021 году порог SMAI не был пересечён.")
        st.caption(
            "2021 жыл baseline-қа кірмейді: data leakage жоқ. Сигнал SMAP-тан есептелді."
            if lang == "kk" else
            "2021 год не входит в baseline: data leakage отсутствует. Сигнал рассчитан по SMAP."
        )
