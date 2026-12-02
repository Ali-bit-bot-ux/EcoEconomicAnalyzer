"""
Phase 12 - scripts/phase12_extract.py
=====================================
Сбор данных для проверки раннего предупреждения строго по
docs/science/PHASE12_PROTOCOL.md. Только чтение из GEE (getInfo), без assets
и без экспорта на Drive. Ничего не дополняется синтетически: нет данных -> нет строки.

Выход (data/processed/phase12/):
    points.parquet       point_id, region_id, lat, lon, cropland_fraction
    smap_daily.parquet   point_id, date, soil_moisture       (SPL3SMP_E/006, soil_moisture_am)
    ndvi_16day.parquet   point_id, year, doy, start, end, ndvi, n_valid, n_crop, valid_frac
    power_precip.parquet point_id, date, precip_mm           (NASA POWER PRECTOTCORR, май-июнь)
    extract_report.json  охват, пропуски, отброшенные значения

Решения (все зафиксированы здесь, не подбирались по результатам):
  * Ячейка = нативный пиксель SMAP в GEE (EPSG:4326, шаг 0.08 градуса; ~9 км по широте,
    ~5 км по долготе на 54 с.ш.). Точка = центр ячейки. Это отклонение от "9 км":
    в GEE нет сетки EASE-2 9 км, проект использует тот же пиксель.
  * Пашня: ESA WorldCover v200, класс 40. Доля пашни в ячейке: среднее индикатора
    "класс 40" по сетке 90 м (reduceRegions, scale=90) внутри бокса ячейки +-0.04 градуса.
    Центры ячеек считаются по transform проекции SMAP (проверено: совпадают с пикселями GEE).
  * Кандидаты: доля >= 0.60; жадный отбор по случайному порядку (seed) с расстоянием
    между центрами >= 18 км (гаверсинус); максимум 40 на область.
  * SMAP: полоса soil_moisture_am (утренний пролёт), как в scripts/build_real_2026.py;
    дополнительной маски по retrieval_qual_flag проект не применяет - не применяем и мы;
    значения вне [0, 1] отбрасываются и считаются. Окно выгрузки 1 мая - 31 июля.
  * NDVI: MODIS/061/MOD13Q1, пиксель хороший при SummaryQA == 0; пиксель 250 м считается
    пашней, если доля класса 40 внутри него >= 0.5. valid_frac = хорошие / все пиксели пашни.
    Дата композита: start (system:time_start); end = start + 15 дней (включительно).
    Выгружаются композиты со start с 1 мая по 31 августа. Допустимый NDVI: [-0.2, 1.0].
  * POWER: PRECTOTCORR, community=AG, в точке центра ячейки; -999 = пропуск (не заполняется).

Использование:  python scripts/phase12_extract.py
Кэш (возобновляемый): PHASE12_CACHE или <temp>/phase12_cache.
"""

import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

import ee
import numpy as np
import pandas as pd

from config.settings import GRAIN_BELT_REGIONS
from pipeline.gee_client import GEEClient

# --- Константы протокола -----------------------------------------------------
SEED = 20261203
REGION_IDS = ("sko", "kostanay", "akmola", "pavlodar")
YEARS = tuple(range(2015, 2025))
MAX_POINTS_PER_REGION = 40
MIN_CROPLAND_FRACTION = 0.60
MIN_SEPARATION_KM = 18.0
MODIS_CROP_PIXEL_THRESHOLD = 0.5
CELL_HALF_DEG = 0.04
NDVI_MIN, NDVI_MAX = -0.2, 1.0
NDVI_SCALE_FACTOR = 0.0001
COMPOSITE_LENGTH_DAYS = 15          # end = start + 15
SMAP_START_MD, SMAP_END_MD = "05-01", "08-01"       # end exclusive -> 31 июля
NDVI_START_MD, NDVI_END_MD = "05-01", "09-01"
POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
RETRIES = 4
CELL_CHUNK = 100
CELL_SCALE_M = 90
MODIS_SCALE_M = 231.65635826395825   # номинальный шаг MOD13Q1

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "processed" / "phase12"
CACHE_DIR = Path(os.environ.get("PHASE12_CACHE", Path(os.environ.get("TEMP", "/tmp")) / "phase12_cache"))


# --- Вспомогательное ---------------------------------------------------------
def cached(name: str, producer):
    """Возобновляемый кэш: JSON на диске; producer() вызывается только при промахе."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    value = producer()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value), encoding="utf-8")
    os.replace(tmp, path)
    return value


def retry(fn, label: str):
    """Вызов с экспоненциальной паузой."""
    last = None
    for attempt in range(RETRIES):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - сеть/GEE: повторяем любые сбои
            last = exc
            wait = 2 ** (attempt + 1)
            print(f"  retry {label} ({attempt + 1}/{RETRIES}): {str(exc)[:120]} -> {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"не удалось: {label}") from last


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def smap_projection():
    sample = ee.ImageCollection("NASA/SMAP/SPL3SMP_E/006").filterDate("2018-07-01", "2018-07-03").first()
    return sample.select("soil_moisture_am").projection()


def cropland_mask_image():
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    return wc.eq(40)


# --- 1. Точки ----------------------------------------------------------------
def smap_grid_centres(region_id: str) -> list:
    """Центры ячеек сетки SMAP (EPSG:4326, шаг 0.08), лежащие в прямоугольнике области."""
    t = smap_projection().getInfo()["transform"]           # [0.08, 0, -180, 0, -0.08, 85.0445...]
    step, lon0, lat0 = t[0], t[2], t[5]
    west, east = GRAIN_BELT_REGIONS[region_id]["lon_bounds"]
    south, north = GRAIN_BELT_REGIONS[region_id]["lat_bounds"]
    centres = []
    for col in range(int(math.floor((west - lon0) / step)), int(math.ceil((east - lon0) / step)) + 1):
        lon = lon0 + step * (col + 0.5)
        for row in range(int(math.floor((lat0 - north) / step)), int(math.ceil((lat0 - south) / step)) + 1):
            lat = lat0 - step * (row + 0.5)
            if west <= lon <= east and south <= lat <= north:
                centres.append((round(lat, 6), round(lon, 6)))
    return centres


def candidate_cells(region_id: str) -> list:
    """Доля пашни (WorldCover класс 40) для всех ячеек области: среднее индикатора на сетке 90 м."""
    crop = cropland_mask_image().rename("frac")
    centres = smap_grid_centres(region_id)
    out = []
    for i in range(0, len(centres), CELL_CHUNK):
        chunk = centres[i:i + CELL_CHUNK]
        boxes = ee.FeatureCollection([
            ee.Feature(ee.Geometry.Rectangle([lon - CELL_HALF_DEG, lat - CELL_HALF_DEG,
                                              lon + CELL_HALF_DEG, lat + CELL_HALF_DEG]), {"i": j})
            for j, (lat, lon) in enumerate(chunk)])
        payload = retry(lambda b=boxes: crop.reduceRegions(
            collection=b, reducer=ee.Reducer.mean(), scale=CELL_SCALE_M).getInfo(),
            f"cells {region_id} {i}")
        for f in payload["features"]:
            frac = f["properties"].get("mean")
            if frac is not None:
                lat, lon = chunk[f["properties"]["i"]]
                out.append([lat, lon, frac])
    return out


def select_points(region_idx: int, region_id: str, cells: list) -> list:
    """Жадный случайный отбор: порог пашни, расстояние >= 18 км, не более 40."""
    eligible = sorted((c for c in cells if c[2] >= MIN_CROPLAND_FRACTION), key=lambda c: (c[0], c[1]))
    order = np.random.default_rng([SEED, region_idx]).permutation(len(eligible))
    chosen = []
    for idx in order:
        lat, lon, frac = eligible[int(idx)]
        if all(haversine_km(lat, lon, p[0], p[1]) >= MIN_SEPARATION_KM for p in chosen):
            chosen.append([lat, lon, frac])
        if len(chosen) == MAX_POINTS_PER_REGION:
            break
    return chosen


def build_points() -> pd.DataFrame:
    rows = []
    for idx, region_id in enumerate(REGION_IDS):
        cells = cached(f"cells_{region_id}", lambda r=region_id: candidate_cells(r))
        chosen = select_points(idx, region_id, cells)
        n_elig = sum(1 for c in cells if c[2] >= MIN_CROPLAND_FRACTION)
        print(f"{region_id}: ячеек {len(cells)}, с пашней >= {MIN_CROPLAND_FRACTION}: {n_elig}, выбрано {len(chosen)}",
              flush=True)
        for i, (lat, lon, frac) in enumerate(chosen):
            rows.append({"point_id": f"{region_id}_{i:02d}", "region_id": region_id,
                         "lat": round(lat, 4), "lon": round(lon, 4),
                         "cropland_fraction": round(frac, 4)})
    return pd.DataFrame(rows)


def points_fc(points: pd.DataFrame, region_id: str, boxes: bool):
    sub = points[points["region_id"] == region_id]
    feats = []
    for r in sub.itertuples():
        geom = (ee.Geometry.Rectangle([r.lon - CELL_HALF_DEG, r.lat - CELL_HALF_DEG,
                                       r.lon + CELL_HALF_DEG, r.lat + CELL_HALF_DEG])
                if boxes else ee.Geometry.Point([r.lon, r.lat]))
        feats.append(ee.Feature(geom, {"point_id": r.point_id}))
    return ee.FeatureCollection(feats)


# --- 2. SMAP -----------------------------------------------------------------
def smap_region_year(points: pd.DataFrame, region_id: str, year: int) -> list:
    proj = smap_projection()
    pts = points_fc(points, region_id, boxes=False)
    coll = (ee.ImageCollection("NASA/SMAP/SPL3SMP_E/006")
            .filterDate(f"{year}-{SMAP_START_MD}", f"{year}-{SMAP_END_MD}")
            .select("soil_moisture_am"))

    def per_image(img):
        d = img.date().format("YYYY-MM-dd")
        return img.sampleRegions(collection=pts, properties=["point_id"], projection=proj).map(
            lambda f: ee.Feature(f).set("d", d))

    fc = coll.map(per_image).flatten()
    payload = retry(lambda: fc.getInfo(), f"smap {region_id} {year}")
    return [[f["properties"]["point_id"], f["properties"]["d"], f["properties"].get("soil_moisture_am")]
            for f in payload["features"]]


def build_smap(points: pd.DataFrame, report: dict) -> pd.DataFrame:
    rows, dropped = [], 0
    for region_id in REGION_IDS:
        for year in YEARS:
            data = cached(f"smap_{region_id}_{year}", lambda r=region_id, y=year: smap_region_year(points, r, y))
            print(f"smap {region_id} {year}: {len(data)} строк", flush=True)
            for pid, d, v in data:
                if v is None or not np.isfinite(v) or v < 0.0 or v > 1.0:
                    dropped += 1
                    continue
                rows.append((pid, d, float(v)))
    report["smap_values_dropped_out_of_range"] = dropped
    df = pd.DataFrame(rows, columns=["point_id", "date", "soil_moisture"])
    df["date"] = pd.to_datetime(df["date"])
    df["soil_moisture"] = df["soil_moisture"].astype("float32")
    dup = int(df.duplicated(["point_id", "date"]).sum())
    if dup:
        raise ValueError(f"smap: {dup} дубликатов (point_id, date)")
    return df.sort_values(["point_id", "date"]).reset_index(drop=True)


# --- 3. NDVI -----------------------------------------------------------------
def ndvi_region_year(points: pd.DataFrame, region_id: str, year: int) -> list:
    cells = points_fc(points, region_id, boxes=True)
    modis = ee.ImageCollection("MODIS/061/MOD13Q1")
    crop_px = cropland_mask_image().reduceResolution(ee.Reducer.mean(), maxPixels=4096)
    is_crop = crop_px.gte(MODIS_CROP_PIXEL_THRESHOLD)
    coll = modis.filterDate(f"{year}-{NDVI_START_MD}", f"{year}-{NDVI_END_MD}")
    reducer = ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True)

    def per_image(img):
        d = img.date().format("YYYY-MM-dd")
        good = img.select("SummaryQA").eq(0)
        ndvi = img.select("NDVI").multiply(NDVI_SCALE_FACTOR).updateMask(good).updateMask(is_crop).rename("ndvi")
        crop1 = ee.Image(1).updateMask(is_crop).rename("crop")
        stacked = ndvi.addBands(crop1)

        def per_cell(f):
            stats = stacked.reduceRegion(reducer, f.geometry(), scale=MODIS_SCALE_M, maxPixels=int(1e8))
            return ee.Feature(None, {
                "point_id": f.get("point_id"), "d": d, "ndvi_mean": stats.get("ndvi_mean"),
                "n_valid": stats.get("ndvi_count"), "n_crop": stats.get("crop_count")})

        return cells.map(per_cell)

    payload = retry(lambda: coll.map(per_image).flatten().getInfo(), f"ndvi {region_id} {year}")
    return [[f["properties"]["point_id"], f["properties"]["d"], f["properties"].get("ndvi_mean"),
             f["properties"].get("n_valid"), f["properties"].get("n_crop")] for f in payload["features"]]


def build_ndvi(points: pd.DataFrame, report: dict) -> pd.DataFrame:
    rows, dropped_range, no_valid = [], 0, 0
    for region_id in REGION_IDS:
        for year in YEARS:
            data = cached(f"ndvi_{region_id}_{year}", lambda r=region_id, y=year: ndvi_region_year(points, r, y))
            print(f"ndvi {region_id} {year}: {len(data)} строк", flush=True)
            for pid, d, mean, n_valid, n_crop in data:
                n_valid = int(n_valid or 0)
                n_crop = int(n_crop or 0)
                if mean is None or n_valid <= 0 or n_crop <= 0:
                    no_valid += 1
                    continue
                if not (NDVI_MIN <= mean <= NDVI_MAX):
                    dropped_range += 1
                    continue
                rows.append((pid, d, float(mean), n_valid, n_crop))
    report["ndvi_composites_without_valid_pixels"] = no_valid
    report["ndvi_values_dropped_out_of_range"] = dropped_range
    df = pd.DataFrame(rows, columns=["point_id", "start", "ndvi", "n_valid", "n_crop"])
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = df["start"] + pd.Timedelta(COMPOSITE_LENGTH_DAYS, unit="D")
    df["year"] = df["start"].dt.year.astype("int32")
    df["doy"] = df["start"].dt.dayofyear.astype("int32")
    df["valid_frac"] = (df["n_valid"] / df["n_crop"]).round(4)
    if (df["valid_frac"] > 1.0 + 1e-9).any():
        raise ValueError("ndvi: valid_frac > 1")
    dup = int(df.duplicated(["point_id", "start"]).sum())
    if dup:
        raise ValueError(f"ndvi: {dup} дубликатов (point_id, start)")
    cols = ["point_id", "year", "doy", "start", "end", "ndvi", "n_valid", "n_crop", "valid_frac"]
    return df[cols].sort_values(["point_id", "start"]).reset_index(drop=True)


# --- 4. NASA POWER -----------------------------------------------------------
def power_point(lat: float, lon: float) -> list:
    query = urllib.parse.urlencode({
        "parameters": "PRECTOTCORR", "community": "AG", "longitude": lon, "latitude": lat,
        "start": f"{YEARS[0]}0101", "end": f"{YEARS[-1]}1231", "format": "JSON"})

    def fetch():
        with urllib.request.urlopen(f"{POWER_URL}?{query}", timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))

    payload = retry(fetch, f"power {lat},{lon}")
    series = payload["properties"]["parameter"]["PRECTOTCORR"]
    return [[d, v] for d, v in series.items() if d[4:6] in ("05", "06")]


def build_power(points: pd.DataFrame, report: dict) -> pd.DataFrame:
    rows, missing = [], 0
    for r in points.itertuples():
        data = cached(f"power_{r.point_id}", lambda lat=r.lat, lon=r.lon: power_point(lat, lon))
        for d, v in data:
            if v is None or v < -990 or not np.isfinite(v) or v < 0:
                missing += 1
                continue
            rows.append((r.point_id, d, float(v)))
    report["power_values_missing_or_invalid"] = missing
    df = pd.DataFrame(rows, columns=["point_id", "date", "precip_mm"])
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    df["precip_mm"] = df["precip_mm"].astype("float32")
    return df.sort_values(["point_id", "date"]).reset_index(drop=True)


# --- main --------------------------------------------------------------------
def warm(region_id: str, stage: str) -> None:
    """Только заполняет кэш (для параллельного запуска нескольких процессов по областям)."""
    points = build_points()
    for year in YEARS:
        if stage == "smap":
            cached(f"smap_{region_id}_{year}", lambda y=year: smap_region_year(points, region_id, y))
        else:
            cached(f"ndvi_{region_id}_{year}", lambda y=year: ndvi_region_year(points, region_id, y))
        print(f"warm {stage} {region_id} {year}", flush=True)


def main() -> None:
    if not GEEClient().initialize():
        raise RuntimeError("GEE не инициализирован")
    if len(sys.argv) == 4 and sys.argv[1] == "--warm":
        warm(sys.argv[2], sys.argv[3])
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {"seed": SEED, "years": [YEARS[0], YEARS[-1]]}

    points = build_points()
    report["points_per_region"] = points.groupby("region_id").size().to_dict()
    points.to_parquet(OUT_DIR / "points.parquet", index=False)

    smap = build_smap(points, report)
    smap.to_parquet(OUT_DIR / "smap_daily.parquet", index=False)
    ndvi = build_ndvi(points, report)
    ndvi.to_parquet(OUT_DIR / "ndvi_16day.parquet", index=False)
    power = build_power(points, report)
    power.to_parquet(OUT_DIR / "power_precip.parquet", index=False)

    report["rows"] = {"smap": len(smap), "ndvi": len(ndvi), "power": len(power)}
    report["smap_days_per_point_year_median"] = float(
        smap.assign(y=smap["date"].dt.year).groupby(["point_id", "y"]).size().median())
    report["points_without_any_smap"] = sorted(set(points["point_id"]) - set(smap["point_id"]))
    report["points_without_any_ndvi"] = sorted(set(points["point_id"]) - set(ndvi["point_id"]))
    (OUT_DIR / "extract_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
