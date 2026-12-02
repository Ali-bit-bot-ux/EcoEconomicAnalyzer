"""TAB 4 — AgriContagion: risk graph and Granger causality."""

import plotly.graph_objects as go
import streamlit as st

from dashboard.common import PLOTLY_THEME


def render_contagion_tab(lang, causality_data, df_psi, df_econ):
    if lang == "kk":
        st.markdown("## 📈 AgriContagion — Тәуекелдердің таралу графы")
        st.markdown(
            "Су мен климаттан жергілікті баға спредіне (FOB/DAP экспорттық базасына үстеме бағаға) дейінгі "
            "болжамды байланыстардың бағытталған графы. "
            "Бұл — сараптамалық модель: қолда бар деректерде (n = 8) Грейнджер сынағы байланысты растамады."
        )
    else:
        st.markdown("## 📈 AgriContagion — Граф распространения рисков")
        st.markdown(
            "Ориентированный граф предполагаемых связей от воды и климата "
            "до локального ценового спреда (премии к экспортной базе FOB/DAP). "
            "Это экспертная модель: на имеющихся данных (n = 8) тест Грейнджера связь не подтвердил."
        )

    col_graph, col_causality = st.columns([3, 2])

    with col_graph:
        if lang == "kk":
            sankey_nodes = [
                "Тобыл (Қостанай)", "Есіл (СҚО/Ақмола)", "Нұра (Орталық/Солтүстік)",
                "СҚО", "Ақмола", "Қостанай",
                "Петропавл ХПП", "Көкшетау элеваторы", "Қостанай ХПП",
                "Бидай", "Ұн", "Нан",
                "Ішкі нарық", "Экспорт",
            ]
            sankey_title = "Тәуекел жолы: Су → Егістік → Элеватор → Нарық"
        else:
            sankey_nodes = [
                "Тобол (Костанай)", "Ишим (СКО/Акмола)", "Нура (Центр/Север)",
                "СКО", "Акмолинская", "Костанайская",
                "Петропавл. ХПП", "Кокш. элеватор", "Костан. ХПП",
                "Пшеница", "Мука", "Хлеб",
                "Внутр. рынок", "Экспорт",
            ]
            sankey_title = "Путь риска: Вода → Поле → Элеватор → Рынок"

        sankey_colors = [
            "#40c4ff", "#7c4dff", "#34C759",
            "#FF9500", "#FF9500", "#FF9500",
            "#888", "#888", "#888",
            "#FFD700", "#FFA500", "#FF6347",
            "#34C759", "#40c4ff",
        ]

        source = [0, 1, 2, 0, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11]
        target = [3, 4, 5, 4, 6, 7, 8, 9, 9, 9, 10, 13, 11, 12]
        value = [5, 3, 2, 4, 4, 5, 5, 4, 5, 4, 8, 5, 6, 8]

        fig_sankey = go.Figure(go.Sankey(
            node=dict(
                pad=15,
                thickness=20,
                line=dict(color="rgba(255,255,255,0.2)", width=0.5),
                label=sankey_nodes,
                color=sankey_colors,
            ),
            link=dict(
                source=source,
                target=target,
                value=value,
                color="rgba(64,196,255,0.15)",
            ),
        ))

        fig_sankey.update_layout(
            title=sankey_title,
            height=480,
            **PLOTLY_THEME,
        )
        st.plotly_chart(fig_sankey, width="stretch")

    with col_causality:
        st.markdown("### 📊 Granger Causality" if lang != "kk" else "### 📊 Granger Causality (Грейнджер себептілігі)")
        st.markdown(
            "**Гипотеза**: PSI(t) → бидай бағасы(t + lag)"
            if lang == "kk" else
            "**Гипотеза**: PSI(t) → цена пшеницы(t + lag)"
        )
        st.divider()

        if causality_data and "granger_causality" in causality_data:
            gc = causality_data["granger_causality"]
            significant_lags = gc.get("significant_lags", [])
            per_lag = gc.get("per_lag", {})

            for lag_key, lag_data in per_lag.items():
                lag_num = lag_key.replace("lag_", "")
                p_val = lag_data.get("p_value", 1.0)
                significant = lag_data.get("significant", False)
                status = "✅" if significant else "❌"
                sig_note = "  ← МӘНДІ" if (significant and lang == "kk") else ("  ← ЗНАЧИМО" if significant else "")
                # Ряд годовой (n = 8 лет), поэтому лаг измеряется в годах.
                lag_lbl = f"{lag_num} жыл" if lang == "kk" else f"{lag_num} " + ("год" if lag_num == "1" else "года")
                st.markdown(f"{status} **Лаг {lag_lbl}**: p = `{p_val:.3f}`{sig_note}")

            n_obs = gc.get("n_observations", 0)
            best_p = gc.get("best_p_value")

            st.divider()
            if significant_lags and best_p is not None:
                if lang == "kk":
                    st.success(
                        "✅ **Қорытынды**: PSI мен бидай бағасы арасында статистикалық мәнді "
                        "Грейнджер байланысы табылды (p < 0.05)."
                    )
                else:
                    st.success(
                        "✅ **Вывод**: Обнаружена статистически значимая Granger-связь "
                        "между PSI и ценой пшеницы (p < 0.05)."
                    )
            else:
                if lang == "kk":
                    st.warning(
                        f"⚠️ **Әлсіз байланыс**: n={n_obs} бақылау, барлық p > 0.05. "
                        "Бұл деректер жиынтығы қорытынды үшін жеткіліксіз; синтетикалық p-мәндер қолданылмайды."
                    )
                else:
                    st.warning(
                        f"⚠️ **Слабая связь**: n={n_obs} наблюдений, все p > 0.05. "
                        "Данных недостаточно для вывода; синтетические p-значения не подставляются."
                    )
        else:
            st.warning(
                "⚠️ Грейнджер есебі табылмады; синтетикалық мәндер қолданылмайды."
                if lang == "kk" else
                "⚠️ Отчёт Granger не найден; синтетические значения не подставляются."
            )

        fig_scatter = go.Figure()
        if "psi" in df_psi.columns and "wheat_price_usd_t" in df_econ.columns:
            merged = df_psi.merge(df_econ[["year", "wheat_price_usd_t"]], on="year", how="inner")
            merged = merged.dropna(subset=["psi", "wheat_price_usd_t"])
            fig_scatter.add_trace(go.Scatter(
                x=merged["psi"],
                y=merged["wheat_price_usd_t"],
                mode="markers+text",
                text=merged["year"].astype(str),
                textposition="top center",
                marker=dict(
                    size=12,
                    color=merged["psi"],
                    colorscale="RdYlGn",
                    showscale=False,
                ),
                name="PSI vs Баға" if lang == "kk" else "PSI vs Цена",
            ))

        scatter_title = "PSI vs Бидай бағасы" if lang == "kk" else "PSI vs Цена пшеницы"
        fig_scatter.update_layout(
            title=scatter_title,
            xaxis_title="PSI",
            yaxis_title="USD/т",
            height=280,
            showlegend=False,
            **PLOTLY_THEME,
        )
        st.plotly_chart(fig_scatter, width="stretch")
