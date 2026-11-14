# ARCHITECTURE.md — AgriCascade

**Статус:** 2026-11-14. Документ описывает целевую архитектуру и текущий прогресс миграции.
**Канонический запуск:** `streamlit run dashboard/app.py`
**Канонические проверки:** `python tests/run_all_daryn_tests.py`, `python -m py_compile <files>`

---

## 1. Принципы

1. **UI не считает данные.** Streamlit-слой только читает подготовленные parquet/JSON, рисует графики и обрабатывает виджеты.
2. **Домен не знает про Streamlit.** Модули расчётов не импортируют `streamlit`, `folium` и не читают виджеты.
3. **Внешние источники изолированы.** GEE, NOAA, OSM и экономические API живут в `pipeline/` или `modules/*_cache.py`, а не в UI.
4. **Один источник истины для данных.** `data/processed/*.parquet` — подготовленные региональные ряды; `dataset/` — агрономическая база знаний.
5. **Никаких synthetic-подстановок в production.** Fallback либо явно помечен, либо запрещён.
6. **Один экран = один модуль.** `dashboard/app.py` — оркестратор, а не место для 3000 строк.

---

## 2. Целевые слои

```
Presentation (Streamlit)
  dashboard/app.py          — конфиг, CSS, сайдбар, загрузка данных, вызов вкладок
  dashboard/common.py       — тема Plotly, цвета, картографические константы
  dashboard/components.py   — переиспользуемые блоки (AI-сводка)
  dashboard/data_access.py  — load_data(), region_frame(), demo fallback
  dashboard/context.py      — выбор данных региона и What-If метрики (без Streamlit)
  dashboard/reporting.py    — Excel/Markdown-отчёты
  dashboard/tabs/*.py       — изолированные экраны

Domain (расчёты)
  modules/m1_phenoshift.py
  modules/m2_hydroborder.py
  modules/m3_silosentry.py
  modules/m4_agricontagion.py
  modules/m5_microvulnerability.py
  modules/elevator_logistics.py
  modules/gis_engine.py
  modules/space_segment.py
  modules/space_cache.py
  modules/executive_audit.py
  src/dataset_loader.py, src/drought_advisor.py

Integrations
  pipeline/gee_client.py
  pipeline/economic_fetcher.py

Data jobs
  scripts/build_real_2026.py
  scripts/build_backtest_2021.py
  scripts/build_usda_backtest_2021.py
  scripts/build_district_vulnerability.py
  scripts/prefetch_space_cache_stac.py
  scripts/sync_silos_207.py

Knowledge base
  dataset/*.json / *.csv

Tests
  tests/run_all_daryn_tests.py + 11 test modules
```

Зависимости направлены только вниз: Presentation → Domain → Integrations/Data. Обратные импорты запрещены.

---

## 3. Поток данных дашборда

```
data/processed/*.parquet
        │
        ▼
dashboard.data_access.load_data()   (кэш 10 сек)
        │
        ▼
dashboard.app: выбор региона/культуры/года, What-If
        │
        ├── dashboard.tabs.phenomap
        ├── dashboard.tabs.hydrorisk
        ├── dashboard.tabs.silogrid
        ├── dashboard.tabs.contagion
        ├── dashboard.tabs.vulnerability
        ├── dashboard.tabs.backtest
        ├── dashboard.tabs.agroadvisor
        └── dashboard.tabs.space
```

Дашборд не должен сам строить GEE-запросы. Если нужен новый ряд — он появляется в `data/processed/` через скрипт, а UI только читает его.

---

## 4. Что уже сделано (2026-11-14)

- Удалены недостижимые дубли: `dashboard/src/`, `dashboard/dataset/`, `cache/`.
- Удалён легаси Telegram-бот и его вызов из `main.py`.
- `tests/test_gee.py` перенесён в `scripts/gee_auth.py`; `tests/inspect_phase5.py` удалён.
- Общие части вынесены из `dashboard/app.py`:
  - `dashboard/common.py` — `PLOTLY_THEME`, `psi_color`, картографические константы;
  - `dashboard/data_access.py` — `load_data`, `region_frame`, детерминированный demo fallback;
  - `dashboard/components.py` — `render_ai_summary`;
  - `dashboard/reporting.py` — Excel/Markdown-отчёты.
- Из `app.py` вынесены все шесть вычислительных вкладок:
  - `dashboard/tabs/phenomap.py` (чтение `ndvi_timeseries.parquet` перенесено в кэшированный `data_access.load_ndvi_timeseries`);
  - `dashboard/tabs/hydrorisk.py`;
  - `dashboard/tabs/silogrid.py` (вместе с кэшированным `GrainLogisticsRouter`);
  - `dashboard/tabs/contagion.py`;
  - `dashboard/tabs/vulnerability.py`;
  - `dashboard/tabs/backtest.py`.
- `app.py` сокращён с 2825 до ~930 строк: конфиг, CSS, сайдбар, KPI-разметка и регистрация вкладок.
- Выбор данных и What-If расчёт вынесены в чистый модуль `dashboard/context.py` без Streamlit: `build_dashboard_data` → `DashboardData`, `compute_metrics` → `DashboardMetrics`. Перед заменой новый код сверен со старым на 600 комбинациях регион × культура × год × шок × язык — 0 расхождений. Покрыт `tests/test_dashboard_context.py` (9 тестов).
- Убраны проверки `'shock_factor' in locals()`; shock-фактор передаётся явно.
- AgroAdvisor импортируется напрямую; удалены fallback-пути, включая хардкод `D:/legion/...`.
- HydroRisk больше не показывает неподтверждённые «27 дней» и синтетические Pearson p-values; Vulnerability больше не строит synthetic heatmap fallback.
- Исправлен пропущенный `Optional` (потенциальный `NameError`).
- `src/`, `dataset/`, `pipeline/` остаются каноническими; дубли удалены.
- FieldShift вынесен из этого репозитория — это отдельный проект.

---

## 5. Следующие шаги миграции

1. ~~Убрать дублирование блока скачивания отчётов~~ — сделано: Excel/Markdown генерируются один раз за rerun, обе точки (сайдбар и низ страницы) рисует `components.render_report_downloads`.
2. ~~Вынести производные метрики~~ — сделано: `dashboard/context.py`.
3. Разделить `config/settings.py` на чистые константы и загрузку `.env`; убрать `mkdir` и логирование на import-time.
4. ~~Реестр файлов и проверка колонок~~ — сделано в `dashboard/data_access.py`: `DATA_FILES` + `REQUIRED_COLUMNS`, `read_processed()` превращает нечитаемые файлы и файлы без нужных колонок в `None` и пишет их в `schema_issues`; UI называет файл и колонки (`components.render_schema_issues`). Неиспользуемые `silos`, `agricontagion`, `backtest_2021_summary` больше не читаются; синтетический fallback `vuln_map.parquet` удалён.
5. Убрать legacy-путь `main.py` из README как основной; оставить как CLI для сборки данных.
6. Добавить `pytest`/CI-конфиг и отделить медленные soak/UI-тесты (`RUN_SOAK=1`, `RUN_UI=1`).

---

## 6. Правила для новых изменений

- Новый экран — новый файл в `dashboard/tabs/`, `app.py` только регистрирует вызов.
- Новый расчёт — новый модуль в `modules/` с юнит-тестом; не добавлять расчёты в `app.py`.
- Новый источник данных — функция в `pipeline/` + скрипт в `scripts/` + parquet в `data/processed/`; UI читает только parquet.
- Не коммитить `reports/`, `cache/`, `*.docx`, `.env`, `__pycache__`.
- Не возвращать synthetic p-values, synthetic grid и неподтверждённые метрики.
- Перед коммитом: `py_compile`, полный тест-раннер, браузерная проверка 8 вкладок и KK/RU.

---

## 7. Вне области этого репозитория

- **FieldShift** — отдельный проект; его спецификации и код здесь не развиваются.
- **Research .docx** — документы исследования хранятся в `D:/legion/Projects/AgriCascade` и не коммитятся в этот репозиторий.
- **Презентационные материалы** — вне платформенного роудмапа.
