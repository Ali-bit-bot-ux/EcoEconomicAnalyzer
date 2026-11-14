"""Report generators for the dashboard (Excel and Markdown)."""

import datetime
import io
from typing import Optional

import pandas as pd

from modules.executive_audit import generate_executive_audit_markdown


def generate_excel_report(
    year: int, region: str,
    psi_val: float, smai_val: float,
    wheat_price_val: float, grain_prod_val: float,
    risk_lvl: str, df_vuln_arg, df_econ_arg,
    lang: str = "kk",
    crop: str = "Пшеница яровая",
    crop_kc: float = 1.15,
) -> bytes:
    """Excel (.xlsx) форматында аналитикалық есепті жадта генерациялайды."""
    output = io.BytesIO()
    today = datetime.datetime.now().strftime("%d.%m.%Y")

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        if lang == "kk":
            # ─── 1-парақ: Түйіндеме ──────────────────────────────────
            risk_text = {
                "HIGH": "🔴 ЖОҒАРЫ — Астық қорын шұғыл қалыптастырып, фьючерстік бағаларды бекіту ұсынылады",
                "MEDIUM": "🟡 ОРТАША — Мониторингті күшейтіп, егінді сақтандыру мүмкіндігін қарастыру ұсынылады",
                "LOW": "🟢 ТӨМЕН — Қолайлы болжам. Экспорттық келісімшарттарды жоспарлауға болады",
            }.get(risk_lvl, "—")

            summary_data = {
                "Параметр": [
                    "Есептің жасалған күні",
                    "Талданатын маусым",
                    "Мониторинг өңірі",
                    "Негізгі дақыл (Multi-Crop)",
                    "PhenoShift Index (PSI)",
                    "Топырақ ылғалдылығының индикаторы (SMAI)",
                    "Агро-тәуекел деңгейі",
                    "Бидай бағасы (болжам)",
                    "Жалпы астық түсімі (болжам)",
                    "Деректер жүйесі",
                    "Ұсыныс",
                ],
                "Мәні": [
                    today,
                    str(year),
                    region,
                    f"{crop} (FAO Kc={crop_kc:.2f})",
                    f"{psi_val:+.3f} (10 жылдық нормадан ауытқу)",
                    f"{smai_val:.2f}",
                    risk_text,
                    f"${wheat_price_val:.0f}/т",
                    f"{grain_prod_val:.1f} млн т",
                    "Sentinel-2 NDVI · Sentinel-1 SAR · NASA SMAP · Google Earth Engine · FAOSTAT",
                    risk_text,
                ],
            }
            df_summary = pd.DataFrame(summary_data)
            df_summary.to_excel(writer, sheet_name="Түйіндеме", index=False)

            ws = writer.sheets["Түйіндеме"]
            ws.column_dimensions["A"].width = 38
            ws.column_dimensions["B"].width = 80

            # ─── 2-парақ: Үздік-10 осал шаруашылық ───────────────────
            if df_vuln_arg is not None and not df_vuln_arg.empty and "vuln_score" in df_vuln_arg.columns:
                vuln_cols = [c for c in ["name", "area_ha", "nearest_elevator_km", "vuln_score", "risk_level"] if c in df_vuln_arg.columns]
                top10 = df_vuln_arg.nlargest(10, "vuln_score")[vuln_cols].copy()
                top10.columns = ["Шаруашылық", "Ауданы (га)", "Элеваторға дейін (км)", "V-Index", "Тәуекел деңгейі"][:len(vuln_cols)]
            else:
                top10 = pd.DataFrame({
                    "Шаруашылық": [f"{i}-шаруашылық" for i in range(1, 11)],
                    "Ауданы (га)": [1200, 980, 1540, 870, 1100, 730, 1320, 960, 1050, 800],
                    "Элеваторға дейін (км)": [45, 112, 23, 78, 134, 56, 89, 167, 43, 91],
                    "V-Index": [91.2, 87.4, 84.1, 81.9, 79.3, 77.8, 76.5, 75.1, 74.8, 73.9],
                    "Тәуекел деңгейі": ["HIGH"] * 7 + ["MEDIUM"] * 3,
                })
            top10.to_excel(writer, sheet_name="Үздік-10 шаруашылық", index=False)
            ws2 = writer.sheets["Үздік-10 шаруашылық"]
            for col in ["A", "B", "C", "D", "E"]:
                ws2.column_dimensions[col].width = 25

            # ─── 3-парақ: Экономикалық деректер ─────────────────────
            if df_econ_arg is not None and not df_econ_arg.empty:
                cols_to_keep = [c for c in ["year", "wheat_price_usd_t", "grain_prod_mt"] if c in df_econ_arg.columns]
                if cols_to_keep:
                    econ_out = df_econ_arg[cols_to_keep].copy()
                else:
                    econ_out = df_econ_arg.iloc[:, :3].copy()
            else:
                econ_out = pd.DataFrame({
                    "year": list(range(2015, year + 1)),
                    "wheat_price_usd_t": [153, 148, 152, 168, 172, 175, 210, 290, 245, 220, 232][:year - 2014],
                    "grain_prod_mt": [18.6, 18.0, 22.7, 19.6, 20.6, 20.0, 16.4, 22.8, 17.0, 19.2, 18.5][:year - 2014],
                })
            econ_out.columns = ["Жыл", "Бидай бағасы ($/т)", "Астық өндірісі (млн т)"][:len(econ_out.columns)]
            econ_out.to_excel(writer, sheet_name="Экономика", index=False)
            ws3 = writer.sheets["Экономика"]
            for col in ["A", "B", "C"]:
                ws3.column_dimensions[col].width = 30
        else:
            # ─── Лист 1: Резюме (RU) ──────────────────────────────────
            risk_text = {
                "HIGH": "🔴 ВЫСОКИЙ — Рекомендуется немедленно сформировать зерновой резерв и зафиксировать фьючерсные цены",
                "MEDIUM": "🟡 УМЕРЕННЫЙ — Рекомендуется усилить мониторинг и рассмотреть страхование урожая",
                "LOW": "🟢 НИЗКИЙ — Благоприятный прогноз. Можно планировать экспортные контракты",
            }.get(risk_lvl, "—")

            summary_data = {
                "Параметр": [
                    "Дата формирования отчёта",
                    "Анализируемый сезон",
                    "Регион мониторинга",
                    "Целевая культура (Multi-Crop)",
                    "PhenoShift Index (PSI)",
                    "Индикатор влажности почвы (SMAI)",
                    "Уровень агрориска",
                    "Цена пшеницы (прогноз)",
                    "Валовой сбор зерна (прогноз)",
                    "Система данных",
                    "Рекомендация",
                ],
                "Значение": [
                    today,
                    str(year),
                    region,
                    f"{crop} (FAO Kc={crop_kc:.2f})",
                    f"{psi_val:+.3f} (отклонение от 10-летней нормы)",
                    f"{smai_val:.2f}",
                    risk_text,
                    f"${wheat_price_val:.0f}/т",
                    f"{grain_prod_val:.1f} млн т",
                    "Sentinel-2 NDVI · Sentinel-1 SAR · NASA SMAP · Google Earth Engine · FAOSTAT",
                    risk_text,
                ],
            }
            df_summary = pd.DataFrame(summary_data)
            df_summary.to_excel(writer, sheet_name="Резюме", index=False)

            ws = writer.sheets["Резюме"]
            ws.column_dimensions["A"].width = 38
            ws.column_dimensions["B"].width = 80

            # ─── Лист 2: Топ-10 уязвимых хозяйств ───────────────────
            if df_vuln_arg is not None and not df_vuln_arg.empty and "vuln_score" in df_vuln_arg.columns:
                vuln_cols = [c for c in ["name", "area_ha", "nearest_elevator_km", "vuln_score", "risk_level"] if c in df_vuln_arg.columns]
                top10 = df_vuln_arg.nlargest(10, "vuln_score")[vuln_cols].copy()
                top10.columns = ["Хозяйство", "Площадь (га)", "До элеватора (км)", "V-Index", "Уровень риска"][:len(vuln_cols)]
            else:
                top10 = pd.DataFrame({
                    "Хозяйство": [f"Хозяйство {i}" for i in range(1, 11)],
                    "Площадь (га)": [1200, 980, 1540, 870, 1100, 730, 1320, 960, 1050, 800],
                    "До элеватора (км)": [45, 112, 23, 78, 134, 56, 89, 167, 43, 91],
                    "V-Index": [91.2, 87.4, 84.1, 81.9, 79.3, 77.8, 76.5, 75.1, 74.8, 73.9],
                    "Уровень риска": ["HIGH"] * 7 + ["MEDIUM"] * 3,
                })
            top10.to_excel(writer, sheet_name="Топ-10 хозяйств", index=False)
            ws2 = writer.sheets["Топ-10 хозяйств"]
            for col in ["A", "B", "C", "D", "E"]:
                ws2.column_dimensions[col].width = 25

            # ─── Лист 3: Экономические данные ────────────────────────
            if df_econ_arg is not None and not df_econ_arg.empty:
                cols_to_keep = [c for c in ["year", "wheat_price_usd_t", "grain_prod_mt"] if c in df_econ_arg.columns]
                if cols_to_keep:
                    econ_out = df_econ_arg[cols_to_keep].copy()
                else:
                    econ_out = df_econ_arg.iloc[:, :3].copy()
            else:
                econ_out = pd.DataFrame({
                    "year": list(range(2015, year + 1)),
                    "wheat_price_usd_t": [153, 148, 152, 168, 172, 175, 210, 290, 245, 220, 232][:year - 2014],
                    "grain_prod_mt": [18.6, 18.0, 22.7, 19.6, 20.6, 20.0, 16.4, 22.8, 17.0, 19.2, 18.5][:year - 2014],
                })
            econ_out.columns = ["Год", "Цена пшеницы ($/т)", "Производство зерна (млн т)"][:len(econ_out.columns)]
            econ_out.to_excel(writer, sheet_name="Экономика", index=False)
            ws3 = writer.sheets["Экономика"]
            for col in ["A", "B", "C"]:
                ws3.column_dimensions[col].width = 30

    return output.getvalue()


def generate_markdown_report(
    year: int, region: str,
    psi_val: float, smai_val: float,
    wheat_price_val: float, grain_prod_val: float,
    risk_lvl: str, high_risk: int, moderate_risk: int,
    lang: str = "kk",
    crop: str = "Пшеница яровая",
    crop_kc: float = 1.15,
    region_key: Optional[str] = None,
    crop_key: Optional[str] = None,
    shock_factor: float = 0.0,
) -> str:
    """
    Генерирует официальную аналитическую записку экспресс-аудита региона
    (Step 6.2) для акимата и Министерства сельского хозяйства РК.
    """
    # Робастное сопоставление региона с ключом по основе слова
    if not region_key:
        r_lower = region.lower()
        if "акмол" in r_lower or "ақмол" in r_lower:
            region_key = "akmola"
        elif "костан" in r_lower or "қостан" in r_lower:
            region_key = "kostanay"
        elif "павлод" in r_lower:
            region_key = "pavlodar"
        elif "ско" in r_lower or "сқо" in r_lower or "север" in r_lower or "солтүст" in r_lower:
            region_key = "sko"
        else:
            region_key = "sko"

    if not crop_key:
        c_lower = crop.lower()
        if "пшениц" in c_lower or "бидай" in c_lower:
            crop_key = "spring_wheat"
        elif "ячмен" in c_lower or "арпа" in c_lower:
            crop_key = "spring_barley"
        elif "подсолн" in c_lower or "күнбағ" in c_lower:
            crop_key = "sunflower"
        elif "лен" in c_lower or "зығыр" in c_lower:
            crop_key = "flax_linseed"
        elif "нут" in c_lower or "ноқат" in c_lower or "бұршақ" in c_lower:
            crop_key = "chickpea"
        else:
            crop_key = "spring_wheat"

    try:
        return generate_executive_audit_markdown(
            year=year,
            region_key=region_key,
            crop_key=crop_key,
            current_psi=psi_val,
            smai_val=smai_val,
            shock_factor=shock_factor,
            lang=lang,
        )
    except Exception as e:
        # Fallback к базовой сводке
        today = datetime.datetime.now().strftime("%d.%m.%Y")
        return f"# AgriCascade — Экспресс-аудит ({today})\n\n**Регион:** {region}\n**Ошибка расширенной генерации:** {e}"
