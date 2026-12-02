"""
Drought Advisor AI Engine: Generates agronomic decision roadmaps
for farmers based on crop species, soil characteristics, and scientific research.
Supports bilingual output: lang="ru" (default) or lang="kk" (Kazakh).
"""

from typing import Dict, List, Optional, Any
from .dataset_loader import DroughtDataset, EVIDENCE_VALUES

# Short evidence labels shown next to every practice (see docs/science/REFERENCE_AUDIT.md).
EVIDENCE_LABELS: Dict[str, Dict[str, str]] = {
    "literature": {"ru": "Подтверждено литературой", "kk": "Әдебиетпен расталған"},
    "partial": {"ru": "Подтверждено частично", "kk": "Ішінара расталған"},
    "unverified": {"ru": "Требует проверки агрономом", "kk": "Агроном тексеруі қажет"},
}

_SYNTH_NOTE = {
    "ru": ("Для этой пары культура и почва в матрице нет проверенного сценария: рекомендации "
           "собраны по общему шаблону и требуют проверки агрономом."),
    "kk": ("Осы дақыл мен топырақ жұбы үшін матрицада тексерілген сценарий жоқ: ұсыныстар "
           "жалпы үлгі бойынша құрастырылған және агроном тексеруін қажет етеді."),
}
_OTHER_CROP_NOTE = {
    "ru": ("Сценарий матрицы составлен для другой культуры на этой же почве; для выбранной "
           "культуры он не проверялся и требует проверки агрономом."),
    "kk": ("Матрица сценарийі осы топырақтағы басқа дақыл үшін жасалған; таңдалған дақыл "
           "үшін тексерілмеген және агроном тексеруін қажет етеді."),
}
_SYNTH_BASIS = {
    "ru": ("Шаблонные рекомендации: прямого источника для этой пары культура и почва нет. "
           "FAO-56 используется только как методика расчета эвапотранспирации."),
    "kk": ("Үлгілік ұсыныстар: осы дақыл мен топырақ жұбы үшін тікелей дереккөз жоқ. "
           "FAO-56 тек эвапотранспирацияны есептеу әдістемесі ретінде қолданылады."),
}


def evidence_label(evidence: Optional[str], lang: str = "ru") -> str:
    """Short localized evidence label; unknown values fall back to 'unverified'."""
    key = evidence if evidence in EVIDENCE_VALUES else "unverified"
    return EVIDENCE_LABELS[key]["kk" if lang == "kk" else "ru"]


class DroughtAdvisor:
    def __init__(self, dataset: Optional[DroughtDataset] = None):
        self.dataset = dataset or DroughtDataset()

    def generate_roadmap(
        self,
        crop_query: str,
        soil_query: Optional[str] = None,
        growth_stage: Optional[str] = None,
        lang: str = "ru"
    ) -> Dict[str, Any]:
        """
        Main recommendation engine for farmers:
        Takes farmer crop query and soil query, resolves scientific entities,
        and constructs an actionable, tiered drought mitigation roadmap.
        `lang` selects the language of all human-readable content ("ru" | "kk").
        Entity resolution always uses canonical Russian names internally.
        """
        kk = (lang == "kk")

        def L(obj: Dict[str, Any], key: str):
            """Return *_kk field when Kazakh is requested, with Russian fallback."""
            if kk:
                v = obj.get(key + "_kk")
                if v:
                    return v
            if key + "_ru" in obj:
                return obj[key + "_ru"]
            if key in obj:
                return obj[key]
            return obj.get(key + "_kz", "")

        # 1. Resolve crop
        crop = self.dataset.search_crop(crop_query)
        if not crop:
            available_crops = [c["name_kk" if kk and c.get("name_kk") else "name_ru"]
                               for c in self.dataset.crops.values()]
            message = (
                f"'{crop_query}' дақылы дерекқордан табылмады." if kk
                else f"Культура '{crop_query}' не найдена в базе данных."
            )
            return {
                "status": "error",
                "message": message,
                "available_crops": available_crops
            }

        # 2. Resolve soil (if not provided, choose default optimal soil for the crop)
        soil = None
        if soil_query:
            soil = self.dataset.search_soil(soil_query)
            if not soil:
                message = (
                    f"'{soil_query}' топырақ түрі танылмады." if kk
                    else f"Тип почвы '{soil_query}' не распознан."
                )
                return {
                    "status": "error",
                    "message": message,
                    "available_soils": [s["name_kk" if kk and s.get("name_kk") else "name_ru"]
                                        for s in self.dataset.soils.values()]
                }
        else:
            # Fallback to first optimal soil or chestnut
            default_soil_id = crop.get("optimal_soil_types", ["chestnut_dark_light"])[0]
            soil = self.dataset.soils.get(default_soil_id, list(self.dataset.soils.values())[0])

        # 3. Match or synthesize matrix solution
        matrix_entry = self.dataset.get_matrix_entry(crop["id"], soil["id"])

        if matrix_entry:
            risk_mechanism = L(matrix_entry, "drought_risk_mechanism")
            emergency_actions = list(L(matrix_entry, "emergency_actions_0_48h"))
            tactical_actions = list(L(matrix_entry, "seasonal_tactical_actions"))
            strategic_actions = list(L(matrix_entry, "long_term_strategic_actions"))
            practice_ids = matrix_entry.get("recommended_practice_ids", [])
            if kk:
                yield_effect = matrix_entry.get(
                    "expected_yield_loss_reduction_kk",
                    "Ауыр құрғақшылықта егістің 35–50%-ын сақтау")
                scientific_basis = matrix_entry.get("scientific_basis_kk",
                                                    matrix_entry.get("scientific_basis", ""))
            else:
                yield_effect = matrix_entry.get(
                    "expected_yield_loss_reduction", "Сохранение 35-50% урожая")
                scientific_basis = matrix_entry.get("scientific_basis", "")
            exact_match = matrix_entry.get("crop_id") == crop["id"]
            if exact_match:
                evidence = matrix_entry.get("evidence", "unverified")
                evidence_note = L(matrix_entry, "evidence_note")
            else:
                evidence = "unverified"
                evidence_note = _OTHER_CROP_NOTE["kk" if kk else "ru"]
        else:
            # Synthesize dynamic rule (bilingual templates)
            if kk:
                risk_mechanism = (
                    f"'{L(soil, 'name')}' топырағында '{L(crop, 'name')}' дақылы ылғал тапшылығына тап болады: "
                    f"{L(soil, 'primary_vulnerability')} Тамыр жүйесі ({L(crop, 'root_type')}, "
                    f"тереңдігі {crop['root_depth_meters']} м) топырақ ылғалы ең төменгі су сыйымдылығының "
                    f"{crop['wilting_threshold_swc_percent']}%-нан төмендегенде стресске ұшырайды."
                )
                emergency_actions = [
                    "Максималды температура толқыны басталардан (+32°C-тан жоғары) 24–48 сағат бұрын антитранспирантпен жапырақтық өңдеу жүргізу.",
                    "Жасуша тургорын сақтау үшін кешкі сағаттарда калий тұздары (K2SO4) мен антистресстік аминқышқылдарының қоспасын шашу.",
                    "Беттік қабыршақ пайда болған жағдайда капиллярларды бұзу үшін 3–4 см тереңдікке ұсақтап жұмсарту («құрғақ суару») жасау."
                ]
                tactical_actions = [
                    f"Дақыл дамуының сыни фазаларында топырақ ылғалын бақылау: {', '.join(L(crop, 'critical_water_phases'))}.",
                    "Гербицидтік арамшөптермен күрес арқылы даланы таза ұстап, қалдық топырақ ылғалына бәсекелестікті болдырмау.",
                    "Сеу кезінде ылғал ұстайтын гидрогельдерді енгізу немесе өсімдік қалдықтарымен мульчалау."
                ]
                strategic_actions = [
                    "Ылғалды сақтайтын сырғанақсыз топырақ өңдеуді немесе қар ұстаумен No-Till тікелей сеу технологиясын енгізу.",
                    f"Топырақ ерекшелігін ескере отырып, егістік қабат астын терең жару арқылы ылғал жинау: {L(soil, 'recommended_tillage_focus')}"
                ]
                yield_effect = "Агротехникалық регламенттер сақталған жағдайда өнімнің 30–45%-ын сақтау"
                scientific_basis = _SYNTH_BASIS["kk"]
            else:
                risk_mechanism = (
                    f"На почве '{soil['name_ru']}' культура '{crop['name_ru']}' сталкивается с дефицитом влаги: "
                    f"{soil['primary_vulnerability']}. Корневая система ({crop['root_type']}, глубина {crop['root_depth_meters']} м) "
                    f"испытывает стресс при снижении влажности ниже {crop['wilting_threshold_swc_percent']}% от наименьшей влагоемкости."
                )
                emergency_actions = [
                    "Провести внекорневую обработку антитранспирантом за 24-48 часов до наступления волны максимальной температуры (>+32°C).",
                    "Применить баковую смесь солей калия (K2SO4) и антистрессовых аминокислот в вечерние часы для поддержания тургора клеток.",
                    "При наличии поверхностной корки провести мелкое рыхление («сухой полив») на 3-4 см для разрушения капилляров."
                ]
                tactical_actions = [
                    f"Контролировать влажность почвы в критические фазы развития культуры: {', '.join(crop['critical_water_phases'])}.",
                    "Ограничить засоренность полей гербицидной прополкой, исключив конкуренцию за остаточную почвенную влагу.",
                    "При севе вносить влагоудерживающие гидрогели или применять мульчирование растительными остатками."
                ]
                strategic_actions = [
                    "Внедрение влагосберегающей безотвальной обработки или прямого посева No-Till со снегозадержанием.",
                    f"Глубокое щелевание подпахотного слоя с учетом специфики почвы: {soil['recommended_tillage_focus']}."
                ]
                yield_effect = "Сохранение 30-45% урожая при соблюдении агротехнических регламентов"
                scientific_basis = _SYNTH_BASIS["ru"]
            practice_ids = ["foliar_osmoprotectants", "antitranspirant_spraying", "no_till_stubble"]
            exact_match = False
            evidence = "unverified"
            evidence_note = _SYNTH_NOTE["kk" if kk else "ru"]

        # Collect detailed practice objects
        detailed_practices = []
        for pid in practice_ids:
            if pid in self.dataset.practices:
                detailed_practices.append(self.dataset.practices[pid])

        # Collect scientific literature citations (ordered, deduplicated)
        citations = []
        seen_refs = set()
        for p in detailed_practices:
            for ref_id in p.get("reference_ids", []):
                if ref_id in seen_refs or ref_id not in self.dataset.references:
                    continue
                seen_refs.add(ref_id)
                citations.append(self._reference_view(self.dataset.references[ref_id], lang))

        # If specific growth stage is specified, highlight relevant critical phase
        # (matching is done against canonical Russian phase names, then
        #  the Kazakh phase at the same index is used for display)
        stage_warning = None
        if growth_stage:
            matched_idx = [
                i for i, p in enumerate(crop["critical_water_phases"])
                if growth_stage.lower() in p.lower()
            ]
            if matched_idx:
                i = matched_idx[0]
                if kk:
                    phases_kk = crop.get("critical_water_phases_kk", crop["critical_water_phases"])
                    phase_label = phases_kk[i] if i < len(phases_kk) else crop["critical_water_phases"][i]
                    stage_warning = (
                        f"НАЗАР АУДАРЫҢЫЗ: '{phase_label}' — {L(crop, 'name')} дақылының су тұтынуының "
                        f"сыни кезеңі! Бұл кезеңдегі ылғал тапшылығы генеративті мүшелердің "
                        f"қалыптасуына қайтымсыз зақым келтіреді."
                    )
                else:
                    stage_warning = (
                        f"ВНИМАНИЕ: Фаза '{crop['critical_water_phases'][i]}' является критической фазой водопотребления для культуры {crop['name_ru']}! "
                        f"Дефицит влаги в этот период наносит необратимый ущерб формированию репродуктивных органов."
                    )

        crop_name = L(crop, "name")
        soil_name = L(soil, "name")
        root_system = (
            f"{L(crop, 'root_type')}, тереңдігі {crop['root_depth_meters']} м" if kk
            else f"{crop['root_type']}, глубина {crop['root_depth_meters']} м"
        )
        wilting_threshold = (
            f"{crop['wilting_threshold_swc_percent']}% ЕТС-тен төмен" if kk
            else f"{crop['wilting_threshold_swc_percent']}% от НВ"
        )

        return {
            "status": "success",
            "lang": lang,
            "query": {
                "crop": crop_query,
                "soil": soil_query,
                "growth_stage": growth_stage
            },
            "crop_profile": {
                "id": crop["id"],
                "name": crop_name,
                "latin_name": crop["latin_name"],
                "crop_type": L(crop, "crop_type"),
                "drought_tolerance_score": f"{crop['drought_tolerance_score']} / 5.0",
                "drought_mechanism": L(crop, "drought_mechanism"),
                "root_system": root_system,
                "transpiration_rate": crop["transpiration_coefficient"],
                "critical_water_phases": L(crop, "critical_water_phases"),
                "wilting_threshold": wilting_threshold,
                "visual_stress_symptoms": L(crop, "drought_symptoms")
            },
            "soil_profile": {
                "id": soil["id"],
                "name": soil_name,
                "wrb_classification": soil["wrb_classification"],
                "regions": soil.get("region_kk", soil["region_kz"]) if kk else soil["region_kz"],
                "texture": L(soil, "texture"),
                "available_water_capacity": f"{soil['available_water_capacity_mm_per_m']} мм/метр",
                "cracking_tendency": L(soil, "cracking_tendency"),
                "crust_formation_risk": L(soil, "crust_formation_risk"),
                "primary_vulnerability": L(soil, "primary_vulnerability"),
                "tillage_recommendation": L(soil, "recommended_tillage_focus")
            },
            "drought_risk_mechanism": risk_mechanism,
            "stage_warning": stage_warning,
            "action_roadmap": {
                "emergency_0_48h": emergency_actions,
                "seasonal_tactical": tactical_actions,
                "long_term_strategic": strategic_actions
            },
            "recommended_practices": [
                {
                    "id": p["id"],
                    "name": L(p, "name"),
                    "category": L(p, "category"),
                    "horizon": L(p, "action_horizon"),
                    "cost": p["cost_level"],
                    "efficiency": L(p, "estimated_water_saving_percent"),
                    "protocol": L(p, "implementation_protocol"),
                    "limitations": L(p, "practical_limitations") if p.get("practical_limitations") else "",
                    "evidence": p.get("evidence", "unverified"),
                    "evidence_label": evidence_label(p.get("evidence"), lang),
                    "evidence_note": L(p, "evidence_note"),
                    "references": [
                        self._reference_view(self.dataset.references[r], lang)
                        for r in p.get("reference_ids", []) if r in self.dataset.references
                    ],
                }
                for p in detailed_practices
            ],
            "expected_yield_loss_reduction": yield_effect,
            "scientific_basis": scientific_basis,
            "evidence": evidence,
            "evidence_label": evidence_label(evidence, lang),
            "evidence_note": evidence_note,
            "scenario_exact_match": exact_match,
            "academic_citations": citations
        }

    @staticmethod
    def _reference_view(ref: Dict[str, Any], lang: str) -> Dict[str, Any]:
        """Reference record with the key finding in the requested language and a DOI/URL link."""
        view = dict(ref)
        view["findings"] = (ref.get("key_findings_kk") if lang == "kk" else None) or ref.get("key_findings", "")
        view["link"] = ref.get("url") or (("https://doi.org/" + ref["doi"]) if ref.get("doi") else "")
        return view

    def format_roadmap_markdown(self, roadmap: Dict[str, Any]) -> str:
        """Renders roadmap dictionary as Markdown report in the roadmap's language."""
        if roadmap.get("status") == "error":
            return ("Қате: " if roadmap.get("lang") == "kk" else "Ошибка: ") + str(roadmap.get("message"))

        kk = roadmap.get("lang") == "kk"
        T = _MD_KK if kk else _MD_RU
        c = roadmap["crop_profile"]
        s = roadmap["soil_profile"]
        r = roadmap["action_roadmap"]
        cost_names = T["cost"]

        lines = [
            T["title"].format(crop=c["name"], soil=s["name"]),
            "",
            f"**{T['latin']}:** *{c['latin_name']}* | **{T['crop_type']}:** {c['crop_type']} | **{T['tolerance']}:** {c['drought_tolerance_score']}",
            f"**{T['wrb']}:** {s['wrb_classification']} | **{T['regions']}:** {s['regions']}",
            ""
        ]

        if roadmap.get("stage_warning"):
            lines.extend(["> [!WARNING]", f"> {roadmap['stage_warning']}", ""])

        lines.extend([
            f"## 1. {T['h_risk']}",
            f"**{T['vulnerability']}:** {s['primary_vulnerability']}",
            f"**{T['roots']}:** {c['root_system']}",
            f"**{T['phases']}:** {', '.join(c['critical_water_phases'])}",
            f"**{T['symptoms']}:** {c['visual_stress_symptoms']}",
            f"**{T['mechanism']}:** {roadmap['drought_risk_mechanism']}",
            "",
            "---",
            f"## 2. {T['h_roadmap']}",
            "",
            f"### {T['phase1']}",
            T["phase1_sub"]
        ])
        for act in r["emergency_0_48h"]:
            lines.append(f"- [ ] {act}")

        lines.extend(["", f"### {T['phase2']}", T["phase2_sub"]])
        for act in r["seasonal_tactical"]:
            lines.append(f"- [ ] {act}")

        lines.extend(["", f"### {T['phase3']}", T["phase3_sub"]])
        for act in r["long_term_strategic"]:
            lines.append(f"- [ ] {act}")

        lines.extend(["", "---", f"## 3. {T['h_practices']}", ""])
        for p in roadmap["recommended_practices"]:
            cost_badge = cost_names.get(p["cost"], p["cost"])
            lines.extend([
                f"### • {p['name']}",
                f"- **{T['category']}:** `{p['category']}` | **{T['horizon']}:** `{p['horizon']}` | **{T['costs']}:** {cost_badge}",
                f"- **{T['efficiency']}:** **{p['efficiency']}**",
                f"- **{T['evidence']}:** **{p['evidence_label']}**. {p['evidence_note']}",
                f"- **{T['protocol']}:** {p['protocol']}",
                f"- **{T['limitations']}:** *{p['limitations']}*",
                ""
            ])

        lines.extend([
            "---",
            f"## 4. {T['h_science']}",
            f"**{T['effect']}:** {roadmap['expected_yield_loss_reduction']}",
            f"**{T['basis']}:** {roadmap['scientific_basis']}",
            f"**{T['scenario_evidence']}:** **{roadmap['evidence_label']}**. {roadmap['evidence_note']}",
            ""
        ])
        for cite in roadmap.get("academic_citations", []):
            link = cite.get("link", "")
            ident = f"[{cite['doi']}]({link})" if cite.get("doi") and link else (link or "")
            lines.extend([
                f"- *{cite['title']}* ({cite['authors']}, {cite['year']}).",
                f"  - *{T['journal']}:* {cite['journal_or_publisher']} {ident}".rstrip(),
                f"  - *{T['finding']}:* {cite['findings']}",
                ""
            ])

        return "\n".join(lines)


_MD_RU = {
    "title": "# План защиты посевов от засухи: {crop} на почве «{soil}»",
    "latin": "Латинское название", "crop_type": "Тип культуры", "tolerance": "Индекс засухоустойчивости",
    "wrb": "Почвенная классификация WRB", "regions": "Регионы",
    "h_risk": "Анализ рисков и физика взаимодействия почвы и растения",
    "vulnerability": "Уязвимость почвы", "roots": "Корневая система",
    "phases": "Критические фазы влагопотребления", "symptoms": "Визуальные симптомы стресса",
    "mechanism": "Механизм кризиса",
    "h_roadmap": "Пошаговая дорожная карта (Action Roadmap)",
    "phase1": "Фаза 1: Неотложные экстренные меры (0 – 48 часов)",
    "phase1_sub": "*(Действия при наступлении волны жары / суховея для сохранения вегетации)*",
    "phase2": "Фаза 2: Тактические меры текущего сезона",
    "phase2_sub": "*(Агроприемы в период вегетации для максимального удержания влаги)*",
    "phase3": "Фаза 3: Долгосрочные стратегические меры",
    "phase3_sub": "*(Подготовка почвы, севооборот и инфраструктура на следующие сезоны)*",
    "h_practices": "Регламент рекомендованных агротехнических практик",
    "category": "Категория", "horizon": "Горизонт", "costs": "Затраты",
    "cost": {"low": "Низкие", "medium": "Средние", "high": "Высокие"},
    "efficiency": "Эффективность влагосбережения (оценка датасета)",
    "evidence": "Статус доказательности", "protocol": "Технологический регламент",
    "limitations": "Ограничения",
    "h_science": "Научное обоснование и проверенные источники",
    "effect": "Оценка эффекта (экспертная)", "basis": "Научный базис",
    "scenario_evidence": "Статус доказательности сценария",
    "journal": "Журнал / ресурс", "finding": "Что прочитано в источнике",
}

_MD_KK = {
    "title": "# Құрғақшылықтан егісті қорғау жоспары: «{soil}» топырағындағы {crop}",
    "latin": "Латынша атауы", "crop_type": "Дақыл түрі", "tolerance": "Құрғақшылыққа төзімділік индексі",
    "wrb": "WRB топырақ жіктемесі", "regions": "Аймақтар",
    "h_risk": "Тәуекелдерді талдау және топырақ пен өсімдік өзара әрекеті",
    "vulnerability": "Топырақтың осал тұсы", "roots": "Тамыр жүйесі",
    "phases": "Ылғал тұтынудың сыни кезеңдері", "symptoms": "Стресстің көрнекі белгілері",
    "mechanism": "Дағдарыс механизмі",
    "h_roadmap": "Қадамдық жол картасы (Action Roadmap)",
    "phase1": "1-кезең: Шұғыл шаралар (0 – 48 сағат)",
    "phase1_sub": "*(Ыстық толқыны / құрғақ жел кезінде өсімдікті сақтау әрекеттері)*",
    "phase2": "2-кезең: Ағымдағы маусымның тактикалық шаралары",
    "phase2_sub": "*(Вегетация кезінде ылғалды барынша ұстап қалу тәсілдері)*",
    "phase3": "3-кезең: Ұзақ мерзімді стратегиялық шаралар",
    "phase3_sub": "*(Келесі маусымдарға топырақты, ауыспалы егісті және инфрақұрылымды дайындау)*",
    "h_practices": "Ұсынылатын агротехникалық тәсілдер регламенті",
    "category": "Санат", "horizon": "Кезең", "costs": "Шығындар",
    "cost": {"low": "Төмен", "medium": "Орташа", "high": "Жоғары"},
    "efficiency": "Ылғал үнемдеу тиімділігі (датасет бағасы)",
    "evidence": "Дәлелділік мәртебесі", "protocol": "Технологиялық регламент",
    "limitations": "Шектеулер",
    "h_science": "Ғылыми негіздеме және тексерілген дереккөздер",
    "effect": "Әсер бағасы (сараптамалық)", "basis": "Ғылыми негіз",
    "scenario_evidence": "Сценарийдің дәлелділік мәртебесі",
    "journal": "Журнал / ресурс", "finding": "Дереккөзде оқылғаны",
}
