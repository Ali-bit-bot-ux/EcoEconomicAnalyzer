"""Reusable Streamlit components for the dashboard."""

import streamlit as st


def render_ai_summary(psi_val, smai_val, high_risk_count, moderate_risk_count, lang="kk"):
    total_risk = high_risk_count + moderate_risk_count
    if lang == "kk":
        if psi_val < -1.0 or smai_val < -1.0:
            headline = "⚠️ Гидрологиялық тапшылық тәуекелдері анықталды"
            details = (
                f"Топырақ ылғалдылығының ауытқуы тіркелді (SMAI = {smai_val:.2f}). "
                f"90 күндік лагпен өсімдік вегетациясының төмендеуі болжанады. "
                f"Жоғары тәуекел аймағында **{total_risk}** шаруашылық орналасқан "
                f"(жоғары тәуекел: {high_risk_count}, орташа тәуекел: {moderate_risk_count})."
            )
            action = "Ұсыныс: Астық қорын қалыптастыру және фьючерстік бағаларды бекіту қажет."
        else:
            headline = "✅ Қолайлы климаттық болжам"
            details = (
                f"Вегетация индексі (PSI = {psi_val:+.2f}) 10 жылдық климаттық қалыптан жоғары. "
                f"Өзен алаптарындағы ылғалдылық деңгейі тұрақты (SMAI = {smai_val:.2f})."
            )
            action = "Ұсыныс: Элеваторлар мол өнімді қабылдауға дайын. Экспорттық келісімшарттарды жоспарлауға болады."
        caption_text = "🤖 **AI AgroInsight** — Спутниктік деректер негізіндегі автоматты сараптама"
    else:
        if psi_val < -1.0 or smai_val < -1.0:
            headline = "⚠️ Обнаружены риски гидрологического дефицита"
            details = (
                f"Зафиксировано отклонение влажности почв (SMAI = {smai_val:.2f}). "
                f"С лагом в 90 дней прогнозируется снижение вегетации. "
                f"В зоне повышенного риска находится **{total_risk}** хозяйств "
                f"(высокий риск: {high_risk_count}, умеренный: {moderate_risk_count})."
            )
            action = "Рекомендация: Сформировать зерновой резерв и зафиксировать фьючерсные цены."
        else:
            headline = "✅ Благоприятный климатический прогноз"
            details = (
                f"Индекс вегетации (PSI = {psi_val:+.2f}) превышает 10-летнюю норму. "
                f"Уровень влаги в бассейнах рек стабилен (SMAI = {smai_val:.2f})."
            )
            action = "Рекомендация: Элеваторы готовы к приему высокого урожая. Можно планировать экспортные контракты."
        caption_text = "🤖 **AI AgroInsight** — Автоматическая аналитика на основе спутниковых данных"

    with st.container(border=True):
        st.caption(caption_text)
        st.subheader(headline)
        st.write(details)
        st.info(action)
