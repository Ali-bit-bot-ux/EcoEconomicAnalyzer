"""Reusable Streamlit components for the dashboard."""

import streamlit as st

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def render_schema_issues(issues, lang):
    """Name broken data files instead of letting a tab fail later."""
    if not issues:
        return
    rows = []
    for item in issues:
        if item.get("missing"):
            detail = ("жоқ бағандар: " if lang == "kk" else "нет колонок: ") + ", ".join(item["missing"])
        else:
            detail = ("оқу қатесі: " if lang == "kk" else "ошибка чтения: ") + str(item.get("error"))
        rows.append(f"- `{item['file']}` — {detail}")
    header = (
        "⚠️ Кейбір деректер файлдары жарамсыз, олар қолданылмайды (тиісті блоктар fallback немесе «деректер жоқ» көрсетеді):"
        if lang == "kk" else
        "⚠️ Часть файлов данных повреждена и не используется (соответствующие блоки показывают fallback или «нет данных»):"
    )
    st.warning(header + "\n\n" + "\n".join(rows))


def render_report_downloads(*, lang, xlsx_bytes, xlsx_error, md_text, xlsx_name, md_name, key_prefix, columns=False):
    """Excel + Markdown download buttons; reports are generated once by the caller."""
    xlsx_help = (
        "Excel-есеп: Түйіндеме, Үздік-10 шаруашылық, Экономика" if lang == "kk"
        else "Excel-отчёт: Резюме, Топ-10 хозяйств, Экономика"
    )
    md_help = (
        "Әкімдік пен АШМ үшін толық талдамалық анықтама" if lang == "kk"
        else "Полная аналитическая записка для руководства акимата и МСХ"
    )
    col_xlsx, col_md = st.columns(2) if columns else (st.container(), st.container())

    with col_xlsx:
        if xlsx_bytes is not None:
            st.download_button(
                label="📊 Есепті жүктеу (.xlsx)" if lang == "kk" else "📊 Скачать отчёт (.xlsx)",
                data=xlsx_bytes,
                file_name=xlsx_name,
                mime=XLSX_MIME,
                width="stretch",
                key=f"{key_prefix}_btn_xlsx",
                help=xlsx_help,
            )
        else:
            st.warning(f"Excel қолжетімсіз: {xlsx_error}" if lang == "kk" else f"Excel недоступен: {xlsx_error}")

    with col_md:
        st.download_button(
            label="📥 Экспресс-аудит (.md)" if lang == "kk" else "📥 Экспресс-аудит региона (.md)",
            data=md_text.encode("utf-8"),
            file_name=md_name,
            mime="text/markdown",
            width="stretch",
            key=f"{key_prefix}_btn_md",
            help=md_help,
        )


def render_ai_summary(psi_val, smai_val, high_risk_count, moderate_risk_count, lang="kk"):
    total_risk = high_risk_count + moderate_risk_count
    if lang == "kk":
        if psi_val < -1.0 or smai_val < -1.0:
            headline = "⚠️ Гидрологиялық тапшылық тәуекелдері анықталды"
            details = (
                f"Топырақ ылғалдылығының ауытқуы тіркелді (SMAI = {smai_val:.2f}). "
                "SMAI дабылы әлі құрғақшылық емес: тексеруде 100 дабылдың шамамен 35-і расталды. "
                f"Жоғары тәуекел аймағында **{total_risk}** шаруашылық орналасқан "
                f"(жоғары тәуекел: {high_risk_count}, орташа тәуекел: {moderate_risk_count})."
            )
            action = "Ұсыныс: мамыр–маусымдағы жауын-шашынды және егістіктің жағдайын тексеріңіз."
        else:
            headline = "✅ Айқын тапшылық белгілері жоқ"
            details = (
                f"Вегетация индексі PSI = {psi_val:+.2f} (шек: −1). "
                f"Топырақ ылғалдылығы: SMAI = {smai_val:.2f}."
            )
            action = "Ұсыныс: бақылауды жалғастырыңыз; бұл өнім болжамы емес."
        caption_text = "**AgroInsight** — спутник деректері бойынша ережеге негізделген қорытынды"
    else:
        if psi_val < -1.0 or smai_val < -1.0:
            headline = "⚠️ Обнаружены риски гидрологического дефицита"
            details = (
                f"Зафиксировано отклонение влажности почв (SMAI = {smai_val:.2f}). "
                "Тревога SMAI ещё не означает засуху: в проверке подтвердились около 35 из 100 тревог. "
                f"В зоне повышенного риска находится **{total_risk}** хозяйств "
                f"(высокий риск: {high_risk_count}, умеренный: {moderate_risk_count})."
            )
            action = "Рекомендация: проверьте осадки за май–июнь и состояние посевов на месте."
        else:
            headline = "✅ Явных признаков дефицита нет"
            details = (
                f"Индекс вегетации PSI = {psi_val:+.2f} (порог: −1). "
                f"Влажность почвы: SMAI = {smai_val:.2f}."
            )
            action = "Рекомендация: продолжайте наблюдение; это не прогноз урожая."
        caption_text = "**AgroInsight** — вывод по правилам на основе спутниковых данных"

    with st.container(border=True):
        st.caption(caption_text)
        st.subheader(headline)
        st.write(details)
        st.info(action)
