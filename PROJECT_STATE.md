# PROJECT_STATE.md — Текущее состояние AgriCascade

**Дата обновления:** 2026-11-14
**Текущий рубеж:** Phase 9 закрыт локально; 9.11 заблокирован отсутствием исходной геометрии 42 полей.
**Статус:** PSI разведён на `PSI_radar` и PhenoShift NDVI; SMAI-backtest переведён на декадную норму 2015–2020; 130/130 тестов. README, requirements, адаптивность и synthetic-fallback закрыты. Архитектурная чистка: удалены дубли и легаси, `app.py` сокращён с 2825 до ~930 строк, вынесены `common/data_access/context/components/reporting` и все шесть вычислительных вкладок; загрузка данных проверяет схемы. Остались внешний smoke Streamlit Cloud, 42-полевая валидация (нет исходников), 10.7–10.8 и опциональный реальный ряд цен. Коммиты начиная с `fbcdabb` пока не отправлены: `git push` зависает на интерактивном Git Credential Manager, пушить нужно из терминала пользователя.

## 1. Сохранённая база
- Phase 3–6: 4 региона, 5 культур, 20 районов, 207 ХПП, реактивная карта и экспресс-аудит.
- Все прежние 31 тест проходят; семь исходных вкладок сохранены.
- Добавлена восьмая вкладка «Ғарыштық сегмент / Космический сегмент».
- **Реальные 2026 данные:** `ndvi_current_2026.parquet` (514 наблюдений, 4 региона), `ndvi_baseline_regions.parquet` (2015–2025, месячные композиты), `phenological_norm_regions.parquet`, `phenoshift_regions.parquet` (2016–2026), `hydroborder_regions.parquet` (12 102 строки SMAP, 4 бассейна), `smap_current_2026.parquet` (919 строк). Источники: GEE `COPERNICUS/S2_SR_HARMONIZED` и `NASA/SMAP/SPL3SMP_E/006`.
- Дашборд выбирает NDVI, норму, PSI и SMAP по выбранному региону; районная картограмма детерминирована по AWC, без `random`. Synthetic p-values Granger удалены: при n=8 показывается честный вывод о недостатке данных.
- **Vulnerability:** `vuln_map_regions.parquet` — 20 реальных районов из `DISTRICT_REGISTRY`; PSI/SMAI по регионам, расстояния до 207 элеваторов; source `district_registry`, synthetic grid больше не используется. Economics 2025–2026 помечена в UI как прогнозная оценка.
- **PSI разведён:** `modules/space_segment.py` теперь считает `PSI_radar = σVH/(σVV+σVH)` (0–1); `RVI = 4 × PSI_radar`. PhenoShift в PhenoMap — отдельная NDVI-аномалия, подписана как NDVI, а не PSI.
- **Backtesting 2021 (SMAP, leak-free, dekad):** baseline строго 2015–2020, декадная норма, порог −1.5. Текущая платформа на SPL3SMP_E/006 9 км: СКО — 10.05.2021 / 66 дней, Костанай — 30.05.2021 / 46, Акмола — 20.06.2021 / 25, Павлодар — 10.06.2021 / 35.
- **Research-reference NASA-USDA:** добавлен legacy-продукт `NASA_USDA/HSL/SMAP10KM_soil_moisture` (снят с GEE в 2022, заменён SPL4SMGP). По региональным средним первое SSMA < −1.5: СКО 21.04.2021, Костанай 15.05.2021, Акмола 03.05.2021, Павлодар — нет. Цель 18.06/SMAI −1.68 относится к 42 конкретным полям, а не к среднему региона; downscaling сам по себе не изменит региональное среднее. Нужны исходные 42 полигона.

## 2. Phase 7 — Реализация
- **7.1 done (локально):** `modules/space_segment.py` — VV/VH в дБ, перевод в линейную мощность, dual-pol RVI, VH/VV, валидация наблюдений.
- `pipeline/gee_client.py` — явный запрос Sentinel-1/2, единая относительная орбита, общая маска VV/VH, усреднение мощности до перевода в дБ; независимые даты NDVI.
- `dashboard/space_segment_tab.py` — переключатель NDVI/VV/VH/RVI, временные ряды, цвет последнего среднего по AOI, CSV с идентификаторами региона/района. Без наблюдений — пустой ряд и серый контур.
- **7.2 done (локально):** паспорта KazEOSat-1/2, JSON Tasking Request с WGS84 AOI, спектральными каналами, источником SMAI и контекстом сценария.
- Запрос — локальный черновик, не отправка оператору. Без SMAI — ручное планирование; триггер требует SMAI < −1.5, источник и дату.
- Отклонение от надира рассчитывается по введённому расстоянию на сферической Земле; горизонт и паспортный предел 35° проверяются. Крен, окно и покрытие без эфемерид не выдумываются.
- **7.3 done (локально):** загрузка реального NOAA Kp, отметка времени/устаревания, ввод STEC и B∥, расчёт задержки и фарадеевского вращения.
- Интерактивный Plotly 3D-срез: 693 км → ионосфера → облака → растительность → 0–5 см → модельная корневая зона выбранной культуры. Масштаб высот условный.
- Двуязычие KK/RU. Наблюдения не меняются от сценария засухи; сценарий сохраняется отдельно в запросе.
- **GEE live:** проект `Daryn` (`daryn-505019`) авторизован; `GEEClient.initialize()` → `True`, health check → `ok`. Тестовый запрос за 2026-08-15…10-01 вернул 4 SAR и 38 NDVI сцен.
- **Оффлайн-защита:** `modules/space_cache.py` хранит наблюдения в `data/processed/space_cache/` с привязкой к AOI, датам и орбите. Кэш загружается при открытии вкладки без сети; при сбое GEE остаётся на экране с явной отметкой времени. NOAA Kp также кэшируется.
- **Реальный оффлайн-ряд Sentinel-1 RTC:** `scripts/prefetch_space_cache_stac.py` заполнил кэш через публичный Copernicus RTC (Microsoft Planetary Computer) для 4 регионов/сезона 2026: СКО — 16 сцен, Костанай — 17, Акмола — 16, Павлодар — 16 (одна сцена на acquisition, без дублей срезов). Это резерв на случай отсутствия GEE/сети; источник явно указан в UI, не выдаётся за GEE.
- Существующие `data/processed/*.parquet` только читаются: NDVI-климатология 2015–2023 (СКО) и SMAP-архив Тобола — явно помеченный fallback, не наблюдение выбранного поля/года. Синтетика в production-кэш не попадает.

## 3. Научные уточнения относительно исходных спецификаций
- RVI = 4 VH/(VV+VH) вычисляется в линейной мощности; математический диапазон [0,4], не [0,1]. Это dual-pol proxy, не полнополяриметрический RVI.
- VV/VH — обратное рассеяние, не прямое измерение диэлектрической проницаемости, влажности или биомассы.
- Оператор публикует **750 км для KazEOSat-1**, 630 км для KazEOSat-2. 675 км из исходного ТЗ не подтверждены.
- KazEOSat-1: 1 м PAN / 4 м MS, без RedEdge; KazEOSat-2: 6.5 м, с RedEdge. 1 м не является субметровым разрешением.
- TEC не выводится из Kp. Для формул нужен наклонный TEC на пути до LEO и электронно-взвешенное B∥; полный GNSS-столб нельзя подставлять без адаптации.
- Расчёт вращения не исправляет SMAP и не валидирует влажность: требуются QA-флаги и метаданные продукта. «99.2% качества» не используется.
- SMAP L3 — поверхностная влага; L4 0–1 м — модель/ассимиляция. Прямого SAR-зондирования корней нет.
- Первоисточники доступны в раскрываемом блоке новой вкладки; 2026-11-12 Phase 7 в ROADMAP синхронизирована с проверенной реализацией и научными уточнениями. Исходные спецификации сохранены; их противоречия перечислены выше.

## 4. Проверки
- `python tests/run_all_daryn_tests.py`: **115/115**, 0 ошибок, 0 сбоев; 87.32 с с реальными 2026-данными и SMAP-backtest.
- Research-работа синхронизирована по Granger: исходные F=6.84/p=0.012 оставлены как исторический результат, добавлено явное ограничение n=8/current report no significance. Backup: `..._backup_before_granger_sync.docx`.
- Deploy: commit `11eb20c` создан и отправлен в `origin/main`; новые parquet и `space_cache` в репозитории (~1.5 MB). Streamlit Cloud должен подхватить ветку; smoke-проверка облака остаётся внешним шагом.
- Research-работа обновлена отдельно (вне git-репозитория): roadmap, Telegram исключён, Granger-противоречие синхронизировано; backup `..._backup_before_granger_sync.docx`.
- Из них 31 прежний, 67 космических, 9 оффлайн-кэша и 8 контрактов реальных данных; новые включают 40 комбинаций регион × культура × язык, состояния Streamlit, повреждённый кэш и проверки NDVI/SMAP/Vulnerability/2021/PSI_radar.
- `python -m py_compile` для всех затронутых Python-файлов проходит.
- Раннер исправлен для UTF-8: без исправления обычная Windows-консоль падала на Unicode ещё до запуска тестов.
- NOAA проверен реальным HTTP-запросом: поддержаны текущий JSON-массив объектов и табличная форма, проверяются время и границы Kp.
- GEE проверен живьём: `GEE_PROJECT=daryn-505019`, `initialize=True`, health `ok`; реальный запрос Sentinel-1/2 вернул 4 SAR и 38 оптических сцен.
- Chrome: реальные клики KK/RU, 4 канала, загрузка синтетического CSV только для теста, проверка VV/VH/RVI по числам, оба KazEOSat и скачанный JSON, SMAI normal/error, TEC 0/14/1000, NOAA, 4 региона, смена культуры и все 8 вкладок. В финальном сценарии нет JS-ошибок.
- Chrome на реальном RTC-кэше: СКО по умолчанию RVI 0.695; VV −11.295 дБ; VH −18.067 дБ; переключение всех 4 регионов показывает реальные ряды и не даёт Streamlit-исключений.
- Chrome на реальных 2026-данных: СКО → Костанай меняет PSI с +0.436 на +0.233; HydroRisk показывает 4 реальных бассейна без предупреждения о synthetic; Contagion больше не показывает подставные p=0.038/0.021; Vulnerability показывает 20 реальных районов; Backtesting 2021 показывает SMAP-дабыл Костаная 19.06.2021 / 26 дней и СКО 01.06.2021 / 44 дня; все 8 вкладок открываются без исключений.
- Найден и исправлен браузерный сбой селектора орбиты после смены языка. Для нового блока локально улучшен контраст подписей, остальные вкладки не переоформлены.
- Проверены скриншоты desktop/узкого viewport; полный 3D-куб содержит 6 слоёв и 2 связи, прямой SAR-луч заканчивается у поверхности, не у корней.
- QA-артефакты: `D:/Temp/agricascade-phase7-browser-results.json`, `agricascade-final-tasking.json`, `agricascade-phase7-full-cube.png` и скриншоты SAR/узкого viewport в той же папке.
- **2026-11-14 Phase 9 closure:** README переписан под 8 вкладок, 4 региона, реальные 2026-данные и раздел ограничений; невалидированные «18.06/−1.68/27 дней» и Granger p<0.05 больше не подаются как факт. `requirements.txt` очищен от неиспользуемых пакетов и дополнен `google-auth`. `m5_microvulnerability.py` больше не подставляет synthetic grid. Добавлены адаптивный CSS (≤768 px), тёмный Streamlit-хедер и предупреждение при demo-fallback.
- **Браузер 2026-11-14:** Playwright/Chrome, viewport 390×844 и 1440×900; все 8 вкладок кликаются, KK/RU переключается, `scrollWidth == innerWidth`, console/page errors = 0. Артефакты: `D:/Temp/agricascade_phase9_browser.json`, `agricascade-narrow-390-top-kk.png`, `agricascade-narrow-390-ru.png`, `agricascade-desktop-1440.png`.
- **42 поля:** повторный поиск в `EcoEconomicAnalyzer` и `d:\legion\Projects\AgriCascade` не нашёл GeoJSON/shp/KML/GPKG с полигонами 42 полей. Есть только региональные `backtest_2021_usda_*.parquet`; 9.11 остаётся внешним блокером.
- В окружение установлены уже объявленные зависимости earthengine-api, shapely, loguru, rasterio, pyproj и отдельный инструмент проверки Playwright; requirements.txt не изменён. `python -m pip check` проходит.

## 5. GEE и кэш
- **GEE live:** правильный проект — `Daryn` (`daryn-505019`), не `daryn-agro`. После `earthengine authenticate --force`, `set_project` и выдачи Service Usage Consumer инициализация проходит; health check `ok`.
- Проверка: `GEEClient().get_space_observations(...)` за короткое окно вернул 4 SAR и 38 NDVI сцен. GEE-значения могут отличаться от RTC-кэша из-за разной обработки; оба источника реальные, без синтетики.
- `GEE_PROJECT` в `.env` — `daryn-505019`; при смене проекта обновить и перезапустить дашборд.
- **Оффлайн-кэш:** `data/processed/space_cache/` (37 KB); JSON привязан к region/district/year/pass/AOI SHA-256 и датам. Загружается автоматически без сети; после успешного GEE/CSV/STAC сохраняется атомарно. Повреждённый или чужой кэш отвергается.
- **NOAA Kp:** последний успешный ответ сохраняется в `space_cache/noaa_kp.json`; при сбое сети показывается с датой и пометкой «локальный кэш».
- **Региональные 2026-ряды:** NDVI/SMAP выбираются по `region_id`; старые SKO-климатология и SMAP-архив остаются fallback только при отсутствии региональных файлов. Synthetic p-values Granger удалены — при n=8 показывается честный вывод о недостатке данных.
- **SAR-кэш заполнен реальными RTC-сценами:** 65 acquisition за сезон 2026 по 4 регионам (по одному району на регион). Это Sentinel-1 RTC gamma0 из Copernicus/Planetary Computer, не GEE; UI явно указывает провайдера. GEE-путь теперь работает; RTC-кэш остаётся резервом для offline; CSV-импорт поддерживается, синтетические радарные ряды в production не подставляются.
- AOI — приближённый контур района из реестра, не сегментированный очаг. Карта показывает среднее по валидным пикселям AOI, не растр.
- TEC вводится из внешнего измерения; GNSS/IONEX-поток не подключён. Телеметрия/операторский API KazEOSat не подключены.
- Унаследованные демонстрационные данные старых вкладок не используются в новом космическом блоке и не переработаны в рамках Phase 7.

## 6. Изменённые файлы
- `modules/space_segment.py` — расчётный модуль SAR, tasking, TEC и 3D.
- `modules/space_cache.py` — оффлайн-кэш наблюдений/NOAA и читатели архива.
- `dashboard/space_segment_tab.py` — изолированный экран и fallback-логика.
- `dashboard/app.py` — тонкое подключение восьмой вкладки.
- `pipeline/gee_client.py` — реальное получение наблюдений и исправление инициализации.
- `tests/test_phase7_space_segment.py`, `tests/test_phase7_offline_cache.py` — новые тесты.
- `tests/run_all_daryn_tests.py` — регистрация тестов и UTF-8.
- `scripts/prefetch_space_cache_stac.py` — заполнение оффлайн-кэша реальными Sentinel-1 RTC.
- `scripts/build_real_2026.py` — GEE-сбор NDVI/SMAP 2026 и региональных baseline/norm/PSI.
- `data/processed/ndvi_current_2026.parquet`, `ndvi_baseline_regions.parquet`, `phenological_norm_regions.parquet`, `phenoshift_regions.parquet`, `hydroborder_regions.parquet`, `smap_current_2026.parquet` — реальные региональные данные 2026.
- `data/processed/space_cache/*.json` — 4 региональных кэша + NOAA; локальные данные, не коммит.
- `scripts/build_district_vulnerability.py` — районный V-Index из реестра, PSI/SMAI и элеваторов.
- `data/processed/vuln_map_regions.parquet` — 20 реальных районов.
- `scripts/build_backtest_2021.py` — реальный дневной PSI 2021 из GEE; `backtest_2021_regions.parquet`, `backtest_2021_summary.parquet`.
- SiloGrid: в UI добавлена явная пометка, что capacity/fill/status — реестр/модель, не live-телеметрия.
- `tests/test_real_2026_data.py` — контракты региональных данных.
- `README.md` — актуальные 8 вкладок, архитектура, данные 2026 и раздел «Ограничения».
- `requirements.txt` — добавлен `google-auth`; удалены неиспользуемые geemap, scikit-learn, matplotlib, seaborn, faostat, tqdm.
- `modules/m5_microvulnerability.py` — synthetic-grid fallback заменён на явную ошибку.
- `dashboard/app.py` — адаптивный CSS ≤768 px, тёмный хедер, предупреждение demo-fallback, короткая подпись метрики; после архитектурной чистки — оркестратор без дублей.
- `dashboard/common.py` — тема Plotly, цвета, картографические константы.
- `dashboard/data_access.py` — `load_data`, `region_frame`, детерминированный demo fallback.
- `dashboard/components.py` — `render_ai_summary`.
- `dashboard/reporting.py` — Excel/Markdown-отчёты; `app.py` реэкспортирует их для тестов.
- `dashboard/tabs/phenomap.py`, `hydrorisk.py`, `silogrid.py`, `contagion.py`, `vulnerability.py`, `backtest.py` — вынесенные вкладки; `data_access.load_ndvi_timeseries` — кэшированное чтение legacy-архива NDVI.
- Браузер 2026-11-14 (10.5b): смена региона СКО → Костанай перерисовывает районы PhenoMap; кнопка маршрута SiloGrid строит маршрут; folium-карта рисует 5 районов; 8 вкладок, KK/RU, 0 JS-ошибок.
- `ARCHITECTURE.md` — слои, правила, поток данных и план миграции.
- Удалены недостижимые дубли `dashboard/src/`, `dashboard/dataset/`, устаревший `cache/`, легаси `modules/telegram_bot.py`, `tests/inspect_phase5.py`; `tests/test_gee.py` → `scripts/gee_auth.py`.
- `PROJECT_STATE.md`, `ROADMAP.md` — актуальные статусы.
- Временный браузерный скрипт удалён; QA-артефакты вне репозитория.

## 7. Следующее атомарное действие (платформа)
- Deploy: внешний smoke Streamlit Cloud после пуша; локальные README/requirements/адаптивность уже закрыты.
- 9.11 (blocked): пользователю нужно предоставить исходную геометрию 42 полей (GeoJSON/shp) и/или исходный NASA-USDA 2021. Без них field-level проверка 18.06/−1.68/27 ± 4.5 невозможна; региональный бэктест уже честно показан в UI.
- Economics (optional): подключить реальный месячный ряд цен, если появится API; иначе оставить прогнозную пометку.
- FieldShift: вынесен из этого репозитория как отдельный проект; в AgriCascade не развивается.
- Архитектура: следующий шаг — 10.7 (config без import-time побочных эффектов), затем 10.8 (тестовая гигиена).
- Схемы данных: `data_access.read_processed` + `REQUIRED_COLUMNS`; `tests/test_data_schema.py` (6 тестов, мутационная проверка пройдена). AppTest с испорченными `hydroborder_regions` (нет `smai`) и `vuln_map_regions` (битый файл): 0 исключений на KK и RU, предупреждение называет оба файла.
- `dashboard/context.py` — чистые `build_dashboard_data`/`compute_metrics`; эквивалентность старому коду проверена на 600 комбинациях; `tests/test_dashboard_context.py` (9 тестов, мутационная проверка пройдена). Браузер: шок −30% меняет KPI (PSI +0.436 → −1.760, цена $225 → $266, урожай 20.5 → 16.7 млн т).
- Поведенческое изменение: без данных уязвимости AI-сводка показывает 0 хозяйств вместо выдуманных «12 + …».
- Презентационные материалы пользователь готовит самостоятельно; платформенный роудмап их не включает.

## 8. Resume Script
```bash
python -m py_compile modules/space_segment.py modules/space_cache.py dashboard/space_segment_tab.py pipeline/gee_client.py dashboard/app.py scripts/build_real_2026.py tests/test_phase7_space_segment.py tests/test_phase7_offline_cache.py tests/test_real_2026_data.py tests/run_all_daryn_tests.py
python tests/run_all_daryn_tests.py
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```
