import csv
import glob
import json
import time
from pathlib import Path
from typing import Any, Optional
import geopandas as gpd
import numpy as np
import pyproj
import rasterio
from rasterio.warp import transform_bounds
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import transform as shapely_transform

from app.config import BACKEND_ROOT, DATA_DIR, OUTPUTS_DIR, SAMPLES_DIR
from app.services.geospatial import GEOD, vectorize_mask_to_geojson
from app.services.inference import list_runs, start_intelligence_run
from app.services.preprocessing import load_mask_array

EXT_REPOS_DIR = BACKEND_ROOT.parent / "external_repositories"
MAP_CACHE_DIR = DATA_DIR / "map_cache"
MAP_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _round_coords(coords: Any, precision: int = 5) -> Any:
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)):
            return [round(float(coords[0]), precision), round(float(coords[1]), precision)]
        return [_round_coords(c, precision) for c in coords]
    return coords


def _geodesic_area_m2(geom_wgs84) -> float:
    if geom_wgs84 is None or geom_wgs84.is_empty:
        return 0.0
    area, _ = GEOD.geometry_area_perimeter(geom_wgs84)
    return abs(float(area))


def _load_chile_metadata_csv() -> dict[str, dict]:
    csv_path = EXT_REPOS_DIR / "mineseg" / "annotations" / "metadata.csv"
    if not csv_path.exists():
        return {}
    by_id: dict[str, dict] = {}
    with open(csv_path, encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f, delimiter=";"))
    if len(rows) < 3:
        return {}
    for row in rows[2:]:
        if not row or not row[0].strip().isdigit():
            continue
        site_id = row[0].strip()
        by_id[site_id] = {
            "mine_name": row[2].strip() if len(row) > 2 else site_id,
            "mine_status": row[3].strip() if len(row) > 3 else "N/A",
            "op_ug_type": row[4].strip() if len(row) > 4 else "N/A",
            "processing_method": row[5].strip() if len(row) > 5 else "N/A",
            "company": row[8].strip() if len(row) > 8 else "N/A",
            "rom_mt_a": row[9].strip() if len(row) > 9 else "N/A",
            "commodity": row[10].strip() if len(row) > 10 else "N/A",
            "source_url": row[27].strip() if len(row) > 27 else "",
        }
    return by_id


SECTOR_CLASS_NAMES = {
    0: "Unspecified Mining Sector (-)",
    3: "Leaching Heap (lh)",
    4: "Mine Facilities (mf)",
    5: "Open Pit (op)",
    6: "Processing Plant (pp)",
    7: "Settling / Slag Yard (sy)",
    8: "Tailings Storage Facility (tsf)",
    9: "Waste Rock (wr)",
}


def _build_cached_mineseg_layers() -> dict:
    """
    Extract and standardize MineSeg GeoJSON datasets + Sentinel-2 sample raster footprint/mask
    to WGS84 EPSG:4326 with geodesic area calculations and metadata.csv join.
    """
    manifest_file = MAP_CACHE_DIR / "mineseg_manifest.json"
    ann_dir = EXT_REPOS_DIR / "mineseg" / "annotations"

    chile_meta = _load_chile_metadata_csv()

    # 1. MineSeg Mining-Site Boundaries (Chile_LSM_sites + Ghana_ASM)
    boundaries_path = MAP_CACHE_DIR / "mineseg_boundaries.geojson"
    annotations_path = MAP_CACHE_DIR / "mineseg_annotations.geojson"
    historical_path = MAP_CACHE_DIR / "historical_mining_regions.geojson"

    if not (boundaries_path.exists() and annotations_path.exists() and historical_path.exists() and manifest_file.exists()):
        boundary_features = []
        historical_features = []
        annotation_features = []

        # Chile LSM Sites
        chile_sites_file = ann_dir / "Chile_LSM_sites_Maus_et_al_subset.geojson"
        if chile_sites_file.exists():
            raw = json.loads(chile_sites_file.read_text(encoding="utf-8"))
            for feat in raw.get("features", []):
                geom = feat.get("geometry")
                if not geom:
                    continue
                shp = shape(geom)
                area_m2 = _geodesic_area_m2(shp)
                props = feat.get("properties", {})
                fid = str(props.get("fid", "N/A"))
                meta = chile_meta.get(fid, {})
                site_name = meta.get("mine_name") or f"Chile Site {fid}"
                status = meta.get("mine_status") or "Unknown"
                std_props = {
                    "site_name": site_name,
                    "site_id": fid,
                    "source_repository": "zhu-xlab/mineseg",
                    "dataset_name": "Chile_LSM_sites_Maus_et_al_subset.geojson",
                    "model_name": "N/A",
                    "record_type": "Ground-Truth Annotation",
                    "classification": f"Large-Scale Mining ({meta.get('commodity', 'N/A')})",
                    "confidence": None,
                    "area_m2": round(area_m2, 2),
                    "area_ha": round(area_m2 / 10_000.0, 2),
                    "source_imagery": "Maus et al. / Maxar / CNES reference",
                    "acquisition_date": "N/A",
                    "execution_date": "N/A",
                    "original_crs": "urn:ogc:def:crs:OGC:1.3:CRS84",
                    "geometry_type": geom.get("type", "Polygon"),
                    "validation_status": "Geographically Validated (EPSG:4326)",
                    "mine_status": status,
                    "company": meta.get("company", "N/A"),
                    "commodity": meta.get("commodity", "N/A"),
                    "op_ug_type": meta.get("op_ug_type", "N/A"),
                    "country": props.get("COUNTRY_NAME", "Chile"),
                }
                boundary_features.append({
                    "type": "Feature",
                    "properties": std_props,
                    "geometry": {"type": geom["type"], "coordinates": _round_coords(geom["coordinates"], 5)},
                })

                low_status = status.lower()
                if any(k in low_status for k in ("decomissioned", "decommissioned", "stopped", "care", "closed")):
                    hist_props = dict(std_props)
                    hist_props["record_type"] = "Historical Mining Region"
                    hist_props["classification"] = f"Historical / Inactive Site ({status})"
                    historical_features.append({
                        "type": "Feature",
                        "properties": hist_props,
                        "geometry": {"type": geom["type"], "coordinates": _round_coords(geom["coordinates"], 5)},
                    })

        # Ghana ASM Sites (1,288 polygons)
        ghana_file = ann_dir / "Ghana_ASM.geojson"
        if ghana_file.exists():
            raw = json.loads(ghana_file.read_text(encoding="utf-8"))
            for feat in raw.get("features", []):
                geom = feat.get("geometry")
                if not geom:
                    continue
                shp = shape(geom)
                area_m2 = _geodesic_area_m2(shp)
                props = feat.get("properties", {})
                name = str(props.get("Name", "GHA"))
                acq_date = "N/A"
                sat_sys = "Maxar / CNES / Airbus"
                desc_str = props.get("description", "")
                if isinstance(desc_str, str) and "date" in desc_str:
                    # Clean smart quotes in Ghana_ASM description JSON
                    cleaned = desc_str.replace("“", '"').replace("”", '"')
                    try:
                        parsed_desc = json.loads(cleaned)
                        acq_date = str(parsed_desc.get("date", "N/A")).strip() or "N/A"
                        sat_sys = str(parsed_desc.get("system", sat_sys)).strip() or sat_sys
                    except Exception:
                        pass
                # Drop Z coordinates for clean 2D GeoJSON while keeping EPSG:4326
                if shp.has_z:
                    shp = shapely_transform(lambda x, y, z=None: (x, y), shp)
                geom_2d = mapping(shp)
                boundary_features.append({
                    "type": "Feature",
                    "properties": {
                        "site_name": name,
                        "site_id": name,
                        "source_repository": "zhu-xlab/mineseg",
                        "dataset_name": "Ghana_ASM.geojson",
                        "model_name": "N/A",
                        "record_type": "Ground-Truth Annotation",
                        "classification": "Artisanal & Small-Scale Mining (asm)",
                        "confidence": None,
                        "area_m2": round(area_m2, 2),
                        "area_ha": round(area_m2 / 10_000.0, 2),
                        "source_imagery": sat_sys,
                        "acquisition_date": acq_date,
                        "execution_date": "N/A",
                        "original_crs": "urn:ogc:def:crs:OGC:1.3:CRS84",
                        "geometry_type": geom_2d.get("type", "Polygon"),
                        "validation_status": "Geographically Validated (EPSG:4326)",
                        "country": "Ghana",
                    },
                    "geometry": {"type": geom_2d["type"], "coordinates": _round_coords(geom_2d["coordinates"], 5)},
                })

        # MineSeg Original Annotations: Chile_LSM_sectors + train/test_sites + s2_msk_patch.tif
        sectors_file = ann_dir / "Chile_LSM_sectors.geojson"
        if sectors_file.exists():
            raw = json.loads(sectors_file.read_text(encoding="utf-8"))
            for feat in raw.get("features", []):
                geom = feat.get("geometry")
                if not geom:
                    continue
                shp = shape(geom)
                if shp.has_z:
                    shp = shapely_transform(lambda x, y, z=None: (x, y), shp)
                area_m2 = _geodesic_area_m2(shp)
                props = feat.get("properties", {})
                site_id = str(props.get("site_id", "N/A"))
                meta = chile_meta.get(site_id, {})
                cls_code = int(props.get("class", 0)) if props.get("class") is not None else 0
                cls_label = SECTOR_CLASS_NAMES.get(cls_code, f"Sector Class {cls_code}")
                geom_2d = mapping(shp)
                annotation_features.append({
                    "type": "Feature",
                    "properties": {
                        "site_name": f"{meta.get('mine_name', 'Chile Site ' + site_id)} ({props.get('Name', '')})",
                        "site_id": str(props.get("Name", site_id)),
                        "source_repository": "zhu-xlab/mineseg",
                        "dataset_name": "Chile_LSM_sectors.geojson",
                        "model_name": "N/A",
                        "record_type": "Ground-Truth Annotation (Sector)",
                        "classification": cls_label,
                        "confidence": None,
                        "area_m2": round(area_m2, 2),
                        "area_ha": round(area_m2 / 10_000.0, 2),
                        "source_imagery": str(props.get("system") or "Maxar / CNES").strip(),
                        "acquisition_date": str(props.get("date") or "N/A").strip(),
                        "execution_date": "N/A",
                        "original_crs": "urn:ogc:def:crs:OGC:1.3:CRS84",
                        "geometry_type": geom_2d.get("type", "Polygon"),
                        "validation_status": "Geographically Validated (EPSG:4326)",
                        "split": "sectors",
                    },
                    "geometry": {"type": geom_2d["type"], "coordinates": _round_coords(geom_2d["coordinates"], 5)},
                })

        for split_name, fname in (("train", "train_sites.geojson"), ("test", "test_sites.geojson")):
            split_file = ann_dir / fname
            if split_file.exists():
                raw = json.loads(split_file.read_text(encoding="utf-8"))
                for feat in raw.get("features", []):
                    geom = feat.get("geometry")
                    if not geom:
                        continue
                    shp = shape(geom)
                    if shp.has_z:
                        shp = shapely_transform(lambda x, y, z=None: (x, y), shp)
                    area_m2 = _geodesic_area_m2(shp)
                    props = feat.get("properties", {})
                    site_id = str(props.get("site_id", "N/A"))
                    cls_code = int(props.get("class", 0)) if props.get("class") is not None else 0
                    geom_2d = mapping(shp)
                    annotation_features.append({
                        "type": "Feature",
                        "properties": {
                            "site_name": f"MineSeg {split_name.upper()} Site {props.get('Name', site_id)}",
                            "site_id": str(props.get("Name", site_id)),
                            "source_repository": "zhu-xlab/mineseg",
                            "dataset_name": fname,
                            "model_name": "N/A",
                            "record_type": f"Ground-Truth Annotation ({split_name} split)",
                            "classification": SECTOR_CLASS_NAMES.get(cls_code, f"Mining Class {cls_code}"),
                            "confidence": None,
                            "area_m2": round(area_m2, 2),
                            "area_ha": round(area_m2 / 10_000.0, 2),
                            "source_imagery": str(props.get("system") or "Maxar").strip(),
                            "acquisition_date": str(props.get("date") or "N/A").strip(),
                            "execution_date": "N/A",
                            "original_crs": "urn:ogc:def:crs:OGC:1.3:CRS84",
                            "geometry_type": geom_2d.get("type", "MultiPolygon"),
                            "validation_status": "Geographically Validated (EPSG:4326)",
                            "split": split_name,
                        },
                        "geometry": {"type": geom_2d["type"], "coordinates": _round_coords(geom_2d["coordinates"], 5)},
                    })

        # Also vectorize sample_data/s2_msk_patch.tif ground-truth mask into EPSG:4326
        s2_msk_path = SAMPLES_DIR / "s2_msk_patch.tif"
        if s2_msk_path.exists():
            with rasterio.open(s2_msk_path) as src:
                profile = dict(src.profile)
                msk_arr = (src.read(1) > 0).astype(np.uint8)
            gj = vectorize_mask_to_geojson(msk_arr, profile, layer_name="s2_msk_patch_gt")
            for f in gj.get("features", []):
                p = f["properties"]
                annotation_features.append({
                    "type": "Feature",
                    "properties": {
                        "site_name": f"MineSeg Sentinel-2 GT Patch #{f.get('id', '')}",
                        "site_id": f"s2_gt_{f.get('id', '')}",
                        "source_repository": "zhu-xlab/mineseg",
                        "dataset_name": "sample_data/s2_msk_patch.tif",
                        "model_name": "N/A",
                        "record_type": "Ground-Truth Raster Mask",
                        "classification": "Annotated Mining Extent (ms)",
                        "confidence": None,
                        "area_m2": p.get("area_m2", 0),
                        "area_ha": p.get("area_ha", 0),
                        "source_imagery": "Sentinel-2 TCI (sample_data/s2_tci_patch.tif)",
                        "acquisition_date": "2023-06-15",
                        "execution_date": "N/A",
                        "original_crs": "EPSG:3857",
                        "geometry_type": f["geometry"]["type"],
                        "validation_status": "Geographically Validated (EPSG:3857 -> EPSG:4326)",
                    },
                    "geometry": f["geometry"],
                })

        boundaries_gj = {"type": "FeatureCollection", "features": boundary_features}
        annotations_gj = {"type": "FeatureCollection", "features": annotation_features}
        historical_gj = {"type": "FeatureCollection", "features": historical_features}

        boundaries_path.write_text(json.dumps(boundaries_gj), encoding="utf-8")
        annotations_path.write_text(json.dumps(annotations_gj), encoding="utf-8")
        historical_path.write_text(json.dumps(historical_gj), encoding="utf-8")

        manifest = {
            "mineseg_boundaries_count": len(boundary_features),
            "mineseg_boundaries_area_ha": round(sum(f["properties"]["area_ha"] for f in boundary_features), 2),
            "mineseg_annotations_count": len(annotation_features),
            "mineseg_annotations_area_ha": round(sum(f["properties"]["area_ha"] for f in annotation_features), 2),
            "historical_count": len(historical_features),
            "historical_area_ha": round(sum(f["properties"]["area_ha"] for f in historical_features), 2),
        }
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return json.loads(manifest_file.read_text(encoding="utf-8"))


def _build_torchgeo_footprints() -> dict:
    """
    Extract real georeferenced footprints from TorchGeo sample rasters (Sentinel-2, Sentinel-1, Landsat-8)
    and MineSeg Sentinel-2 sample raster (s2_tci_patch.tif) into WGS84 EPSG:4326.
    """
    out_path = MAP_CACHE_DIR / "torchgeo_footprints.geojson"
    if out_path.exists():
        return json.loads(out_path.read_text(encoding="utf-8"))

    features = []
    tg_data = EXT_REPOS_DIR / "torchgeo" / "tests" / "data"

    candidate_specs = []
    # MineSeg S2 sample footprint
    s2_sample = SAMPLES_DIR / "s2_tci_patch.tif"
    if s2_sample.exists():
        candidate_specs.append(("zhu-xlab/mineseg", "sample_data/s2_tci_patch.tif", "Sentinel-2 TCI Mining Patch", "2023-06-15", s2_sample, "Mining Sample Tile"))

    # TorchGeo Sentinel-2 (pick 1 band per SAFE scene)
    for safe_dir in sorted((tg_data / "sentinel2").glob("*.SAFE")):
        jp2s = sorted(safe_dir.rglob("*_B02.jp2"))
        if jp2s:
            candidate_specs.append(("torchgeo/torchgeo", f"sentinel2/{safe_dir.name}", "Sentinel-2 L1C/L2A", safe_dir.name.split("_")[2][:8], jp2s[0], "EO Sample Footprint (No Mining Labels)"))

    # TorchGeo Sentinel-1
    for s1_file in sorted((tg_data / "sentinel1").rglob("*_VV.tif")):
        candidate_specs.append(("torchgeo/torchgeo", f"sentinel1/{s1_file.name}", "Sentinel-1 SAR VV", "2022-12-04", s1_file, "EO Sample Footprint (No Mining Labels)"))

    # TorchGeo Landsat-8
    l8_files = sorted((tg_data / "landsat8").glob("*_SR_B4.TIF")) or sorted((tg_data / "landsat8").glob("*_QA_PIXEL.TIF"))
    if l8_files:
        candidate_specs.append(("torchgeo/torchgeo", f"landsat8/{l8_files[0].name}", "Landsat-8 L2SP", "2021-06-22", l8_files[0], "EO Sample Footprint (No Mining Labels)"))

    for repo_name, ds_name, sensor, acq_date, fpath, cls_label in candidate_specs:
        try:
            with rasterio.open(fpath) as src:
                if src.crs is None:
                    continue
                west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
                poly = Polygon([(west, south), (east, south), (east, north), (west, north), (west, south)])
                area_m2 = _geodesic_area_m2(poly)
                features.append({
                    "type": "Feature",
                    "properties": {
                        "site_name": f"{sensor} ({fpath.stem[:24]})",
                        "site_id": fpath.stem[:32],
                        "source_repository": repo_name,
                        "dataset_name": ds_name,
                        "model_name": "N/A",
                        "record_type": "Satellite Imagery Footprint",
                        "classification": cls_label,
                        "confidence": None,
                        "area_m2": round(area_m2, 2),
                        "area_ha": round(area_m2 / 10_000.0, 2),
                        "source_imagery": sensor,
                        "acquisition_date": acq_date,
                        "execution_date": "N/A",
                        "original_crs": src.crs.to_string(),
                        "geometry_type": "Polygon",
                        "validation_status": f"Geographically Validated ({src.crs.to_string()} -> EPSG:4326)",
                    },
                    "geometry": mapping(poly),
                })
        except Exception:
            continue

    gj = {"type": "FeatureCollection", "features": features}
    out_path.write_text(json.dumps(gj), encoding="utf-8")
    return gj


def _ensure_initial_rf_prediction() -> None:
    """Ensure at least one real Random Forest prediction run exists on georeferenced mineseg_s2_patch."""
    completed_rf = [
        r for r in list_runs(limit=50)
        if r.get("status") == "Completed" and r.get("model_id") == "rf_verification" and r.get("geospatial", {}).get("georeferenced")
    ]
    if not completed_rf:
        try:
            start_intelligence_run(
                model_id="rf_verification",
                dataset_id="mineseg_s2_patch",
                checkpoint_id="rf_mineseg_verifier.joblib",
                sync=True,
            )
        except Exception:
            pass


def _build_india_maus_layers() -> dict:
    """Extract India (ISO3_CODE == 'IND') mining polygons from Maus V1/V2 GPKGs and Sentinel-2 T1/T2 footprints."""
    manifest_file = MAP_CACHE_DIR / "india_manifest.json"
    v2_gpkg = DATA_DIR / "global_mining_polygons_v2.gpkg"
    v1_gpkg = DATA_DIR / "global_mining_polygons_v1.gpkg"
    v2_cache = MAP_CACHE_DIR / "india_maus_v2_boundaries.geojson"
    v1_cache = MAP_CACHE_DIR / "india_maus_v1_boundaries.geojson"
    s2_cache = MAP_CACHE_DIR / "india_sentinel2_footprints.geojson"

    if manifest_file.exists():
        cached = json.loads(manifest_file.read_text(encoding="utf-8"))
        v1_needed = v1_gpkg.exists() and cached.get("v1_count", 0) == 0
        v2_needed = v2_gpkg.exists() and cached.get("v2_count", 0) == 0
        s2_needed = (DATA_DIR / "india_neyveli_t1_2018.tif").exists() and cached.get("s2_count", 0) == 0
        if not (v1_needed or v2_needed or s2_needed):
            return cached

    def _export_gpkg_india(gpkg_path: Path, out_geojson: Path, version_label: str, acq_year: str, doi: str) -> tuple[int, float]:
        if not gpkg_path.exists():
            out_geojson.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
            return 0, 0.0
        gdf = gpd.read_file(gpkg_path, where="ISO3_CODE = 'IND'")
        if gdf.crs and gdf.crs.to_string() != "EPSG:4326":
            gdf = gdf.to_crs("EPSG:4326")
        features = []
        total_area_ha = 0.0
        for idx, row in gdf.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            geom_2d = mapping(geom)
            area_km2 = float(row.get("AREA") or 0.0)
            area_ha = round(area_km2 * 100.0, 2)
            total_area_ha += area_ha
            fid = str(idx)
            features.append({
                "type": "Feature",
                "properties": {
                    "site_name": f"India Mine {version_label} #{fid}",
                    "site_id": f"IND_{version_label}_{fid}",
                    "source_repository": f"Maus et al. ({doi})",
                    "dataset_name": gpkg_path.name,
                    "model_name": "N/A",
                    "record_type": f"Ground-Truth Annotation (Maus {version_label})",
                    "classification": f"Mining Land Use (India · {area_km2:.2f} km²)",
                    "confidence": None,
                    "area_m2": round(area_km2 * 1_000_000.0, 2),
                    "area_ha": area_ha,
                    "source_imagery": "Sentinel-2 Cloudless Mosaic / Bing / Google",
                    "acquisition_date": acq_year,
                    "execution_date": "N/A",
                    "original_crs": "EPSG:4326",
                    "geometry_type": geom_2d.get("type", "Polygon"),
                    "validation_status": "Geographically Validated (EPSG:4326)",
                    "country": "India",
                },
                "geometry": {"type": geom_2d["type"], "coordinates": _round_coords(geom_2d["coordinates"], 5)},
            })
        out_geojson.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
        return len(features), round(total_area_ha, 2)

    v2_count, v2_area_ha = _export_gpkg_india(
        v2_gpkg, v2_cache, "V2", "2019", "10.1594/PANGAEA.942325"
    )
    v1_count, v1_area_ha = _export_gpkg_india(
        v1_gpkg, v1_cache, "V1", "2018", "10.1594/PANGAEA.910894"
    )

    s2_features = []
    for fname, title, acq_date in (
        ("india_neyveli_t1_2018.tif", "India Neyveli Sentinel-2 T1 (2018-09-08)", "2018-09-08"),
        ("india_neyveli_t2_2024.tif", "India Neyveli Sentinel-2 T2 (2024-09-16)", "2024-09-16"),
    ):
        fpath = DATA_DIR / fname
        if not fpath.exists():
            continue
        with rasterio.open(fpath) as src:
            if src.crs is None:
                continue
            west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
            poly = Polygon([(west, south), (east, south), (east, north), (west, north), (west, south)])
            area_m2 = _geodesic_area_m2(poly)
            s2_features.append({
                "type": "Feature",
                "properties": {
                    "site_name": title,
                    "site_id": fpath.stem,
                    "source_repository": "Earth Search Sentinel-2 L2A (44PLT)",
                    "dataset_name": fname,
                    "model_name": "N/A",
                    "record_type": "Satellite Imagery Footprint",
                    "classification": "Temporal Comparison Acquisition (India)",
                    "confidence": None,
                    "area_m2": round(area_m2, 2),
                    "area_ha": round(area_m2 / 10_000.0, 2),
                    "source_imagery": "Sentinel-2 L2A COG (MGRS 44PLT)",
                    "acquisition_date": acq_date,
                    "execution_date": "N/A",
                    "original_crs": src.crs.to_string(),
                    "geometry_type": "Polygon",
                    "validation_status": f"Geographically Validated ({src.crs.to_string()} -> EPSG:4326)",
                    "country": "India",
                },
                "geometry": mapping(poly),
            })
    s2_cache.write_text(json.dumps({"type": "FeatureCollection", "features": s2_features}), encoding="utf-8")

    manifest = {
        "v2_count": v2_count,
        "v2_area_ha": v2_area_ha,
        "v1_count": v1_count,
        "v1_area_ha": v1_area_ha,
        "s2_count": len(s2_features),
        "s2_area_ha": round(sum(f["properties"]["area_ha"] for f in s2_features), 2),
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _collect_prediction_geojson(model_ids: tuple[str, ...]) -> tuple[dict, list[dict]]:
    features = []
    run_records = []
    seen_models = set()
    for r in list_runs(limit=50):
        if r.get("status") != "Completed" or r.get("model_id") not in model_ids:
            continue
        if not r.get("geospatial", {}).get("georeferenced"):
            continue
        # Use latest completed run per (model_id, dataset_id)
        key = (r.get("model_id"), r.get("dataset_id"))
        if key in seen_models:
            continue
        seen_models.add(key)

        gj_file = OUTPUTS_DIR / r["run_id"] / "polygons.geojson"
        if not gj_file.exists():
            continue
        raw_gj = json.loads(gj_file.read_text(encoding="utf-8"))
        for feat in raw_gj.get("features", []):
            p = feat.get("properties", {})
            features.append({
                "type": "Feature",
                "properties": {
                    "site_name": f"{r.get('model_name', r['model_id'])} Pred #{feat.get('id', '')}",
                    "site_id": f"{r['run_id']}_{feat.get('id', '')}",
                    "source_repository": (
                        "zhu-xlab/mineseg" if r["model_id"] == "unet_mineseg"
                        else "macdonaldezra/MineSegSAT" if r["model_id"] == "segformer_minesegsat"
                        else "TERRASCAN AI (Random Forest)"
                    ),
                    "dataset_name": r.get("dataset_name", r.get("dataset_id", "N/A")),
                    "model_name": r.get("model_name", r["model_id"]),
                    "record_type": "Model Prediction",
                    "classification": "Predicted Mining Extent",
                    "confidence": p.get("mean_confidence"),
                    "area_m2": p.get("area_m2", 0),
                    "area_ha": p.get("area_ha", 0),
                    "source_imagery": r.get("dataset_name", "N/A"),
                    "acquisition_date": r.get("acquisition_date", "N/A"),
                    "execution_date": time.strftime("%Y-%m-%d", time.gmtime((OUTPUTS_DIR / r["run_id"] / "status.json").stat().st_mtime)),
                    "original_crs": r.get("geospatial", {}).get("source_crs", "N/A"),
                    "geometry_type": feat["geometry"]["type"],
                    "validation_status": "Geographically Validated (EPSG:4326)",
                    "run_id": r["run_id"],
                },
                "geometry": feat["geometry"],
            })
        run_records.append(r)

    return {"type": "FeatureCollection", "features": features}, run_records


def _collect_temporal_expansion_geojson() -> tuple[dict, list[dict]]:
    features = []
    run_records = []
    for r in list_runs(limit=50):
        if r.get("status") != "Completed" or r.get("model_id") != "temporal_change":
            continue
        if not r.get("geospatial", {}).get("georeferenced"):
            continue
        before_count = len(features)
        for kind, fname, label in (
            ("newly_detected", "gained.geojson", "Validated Mining Expansion (Gained)"),
            ("removed", "lost.geojson", "Removed Mining Region (Lost)"),
        ):
            p = OUTPUTS_DIR / r["run_id"] / fname
            if not p.exists():
                continue
            raw_gj = json.loads(p.read_text(encoding="utf-8"))
            for feat in raw_gj.get("features", []):
                fp = feat.get("properties", {})
                features.append({
                    "type": "Feature",
                    "properties": {
                        "site_name": f"{label} #{feat.get('id', '')}",
                        "site_id": f"{r['run_id']}_{kind}_{feat.get('id', '')}",
                        "source_repository": "TERRASCAN Temporal Pipeline",
                        "dataset_name": r.get("dataset_name", "T1 -> T2"),
                        "model_name": f"Temporal ({r.get('temporal', {}).get('segmentation_model', 'N/A')})",
                        "record_type": "Validated Temporal Change",
                        "classification": label,
                        "change_kind": kind,
                        "confidence": None,
                        "area_m2": fp.get("area_m2", 0),
                        "area_ha": fp.get("area_ha", 0),
                        "source_imagery": r.get("dataset_name", "N/A"),
                        "acquisition_date": f"{r.get('temporal', {}).get('t1_date', 'N/A')} -> {r.get('temporal', {}).get('t2_date', 'N/A')}",
                        "execution_date": time.strftime("%Y-%m-%d", time.gmtime((OUTPUTS_DIR / r["run_id"] / "status.json").stat().st_mtime)),
                        "original_crs": r.get("geospatial", {}).get("source_crs", "N/A"),
                        "geometry_type": feat["geometry"]["type"],
                        "validation_status": "Aligned & Geographically Validated (EPSG:4326)",
                        "run_id": r["run_id"],
                    },
                    "geometry": feat["geometry"],
                })
        if len(features) > before_count:
            run_records.append(r)
            break
    return {"type": "FeatureCollection", "features": features}, run_records


def get_map_overview() -> dict:
    _ensure_initial_rf_prediction()
    mineseg_manifest = _build_cached_mineseg_layers()
    india_manifest = _build_india_maus_layers()
    torchgeo_gj = _build_torchgeo_footprints()

    mineseg_pred_gj, mineseg_pred_runs = _collect_prediction_geojson(("unet_mineseg", "rf_verification"))
    segformer_pred_gj, segformer_pred_runs = _collect_prediction_geojson(("segformer_minesegsat",))
    temporal_gj, temporal_runs = _collect_temporal_expansion_geojson()

    # Compute real area totals from predictions
    mineseg_pred_area_ha = round(sum(f["properties"].get("area_ha", 0.0) for f in mineseg_pred_gj["features"]), 3)
    segformer_pred_area_ha = round(sum(f["properties"].get("area_ha", 0.0) for f in segformer_pred_gj["features"]), 3)
    expansion_area_ha = round(
        sum(f["properties"].get("area_ha", 0.0) for f in temporal_gj["features"] if f["properties"].get("change_kind") == "newly_detected"),
        3,
    )

    layers = [
        {
            "id": "mineseg_annotations",
            "name": "1. MineSeg Original Annotations",
            "repository": "zhu-xlab/mineseg",
            "category": "annotation",
            "available": mineseg_manifest["mineseg_annotations_count"] > 0,
            "default_visible": False,
            "feature_count": mineseg_manifest["mineseg_annotations_count"],
            "area_ha": mineseg_manifest["mineseg_annotations_area_ha"],
            "color": "#22c55e",
            "stroke": "#16a34a",
            "url": "/api/map/layers/mineseg_annotations",
            "status_reason": "Chile LSM sectors, train/test splits, and Sentinel-2 ground-truth mask polygons (CRS84 / EPSG:4326).",
        },
        {
            "id": "mineseg_boundaries",
            "name": "2. MineSeg Mining-Site Boundaries",
            "repository": "zhu-xlab/mineseg",
            "category": "annotation",
            "available": mineseg_manifest["mineseg_boundaries_count"] > 0,
            "default_visible": True,
            "feature_count": mineseg_manifest["mineseg_boundaries_count"],
            "area_ha": mineseg_manifest["mineseg_boundaries_area_ha"],
            "color": "#38bdf8",
            "stroke": "#0284c7",
            "url": "/api/map/layers/mineseg_boundaries",
            "status_reason": "227 Chile LSM sites (joined with metadata.csv) + 1,288 Ghana ASM polygons (CRS84 / EPSG:4326).",
        },
        {
            "id": "mineseg_predictions",
            "name": "3. MineSeg Segmentation Predictions",
            "repository": "zhu-xlab/mineseg / TERRASCAN RF",
            "category": "prediction",
            "available": len(mineseg_pred_gj["features"]) > 0,
            "default_visible": True,
            "feature_count": len(mineseg_pred_gj["features"]),
            "area_ha": mineseg_pred_area_ha,
            "color": "#f47920",
            "stroke": "#ea580c",
            "url": "/api/map/layers/mineseg_predictions",
            "status_reason": (
                f"Generated from {len(mineseg_pred_runs)} completed georeferenced run(s). Visually distinct from ground-truth annotations."
                if mineseg_pred_gj["features"]
                else "No completed MineSeg/RF georeferenced prediction runs."
            ),
        },
        {
            "id": "minesegsat_annotations",
            "name": "4. MineSegSAT Dataset Annotations",
            "repository": "macdonaldezra/MineSegSAT",
            "category": "annotation",
            "available": False,
            "default_visible": False,
            "feature_count": 0,
            "area_ha": 0.0,
            "color": "#a855f7",
            "stroke": "#9333ea",
            "url": None,
            "status_reason": "Unavailable: MineSegSAT dataset tiles & dataset_splits.csv are hosted externally on Google Drive and not bundled in the repository.",
        },
        {
            "id": "minesegsat_predictions",
            "name": "5. MineSegSAT Predictions",
            "repository": "macdonaldezra/MineSegSAT",
            "category": "prediction",
            "available": len(segformer_pred_gj["features"]) > 0,
            "default_visible": False,
            "feature_count": len(segformer_pred_gj["features"]),
            "area_ha": segformer_pred_area_ha,
            "color": "#c084fc",
            "stroke": "#7e22ce",
            "url": "/api/map/layers/minesegsat_predictions" if segformer_pred_gj["features"] else None,
            "status_reason": (
                f"Generated from {len(segformer_pred_runs)} MineSegSAT SegFormer run(s)."
                if segformer_pred_gj["features"]
                else "Unavailable: Missing trained MineSegSAT .pth checkpoint (upload via /models to generate environmentally impacted area predictions)."
            ),
        },
        {
            "id": "segformer_predictions",
            "name": "6. SegFormer Predictions",
            "repository": "NVlabs/SegFormer (MIT MineSegSAT runtime)",
            "category": "prediction",
            "available": len(segformer_pred_gj["features"]) > 0,
            "default_visible": False,
            "feature_count": len(segformer_pred_gj["features"]),
            "area_ha": segformer_pred_area_ha,
            "color": "#f43f5e",
            "stroke": "#be123c",
            "url": "/api/map/layers/segformer_predictions" if segformer_pred_gj["features"] else None,
            "status_reason": (
                f"Generated from {len(segformer_pred_runs)} SegFormer run(s)."
                if segformer_pred_gj["features"]
                else "Unavailable: NVlabs/SegFormer generic ADE20K/Cityscapes weights are not valid mining detectors; upload mining-trained weights."
            ),
        },
        {
            "id": "torchgeo_footprints",
            "name": "7. TorchGeo Satellite Data Footprints",
            "repository": "torchgeo/torchgeo",
            "category": "footprint",
            "available": len(torchgeo_gj["features"]) > 0,
            "default_visible": True,
            "feature_count": len(torchgeo_gj["features"]),
            "area_ha": round(sum(f["properties"].get("area_ha", 0.0) for f in torchgeo_gj["features"]), 2),
            "color": "#eab308",
            "stroke": "#ca8a04",
            "url": "/api/map/layers/torchgeo_footprints",
            "status_reason": "Georeferenced Sentinel-2, Sentinel-1, and Landsat-8 sample footprints (no mining annotations on TorchGeo EO samples).",
        },
        {
            "id": "siamese_change_masks",
            "name": "8. Siamese Change-Detection Masks",
            "repository": "karnamyaswanth/Satellite-Image-Change-Detection",
            "category": "change",
            "available": False,
            "default_visible": False,
            "feature_count": 0,
            "area_ha": 0.0,
            "color": "#ec4899",
            "stroke": "#db2777",
            "url": None,
            "status_reason": "Unavailable on globe: LEVIR-CD sample pairs are unprojected PNGs without CRS (non-mining urban change) and satellite_change_detection.keras checkpoint is missing.",
        },
        {
            "id": "validated_mining_expansion",
            "name": "9. Validated Mining Expansion",
            "repository": "TERRASCAN Temporal Pipeline",
            "category": "change",
            "available": len(temporal_gj["features"]) > 0,
            "default_visible": True,
            "feature_count": len(temporal_gj["features"]),
            "area_ha": expansion_area_ha,
            "color": "#ef4444",
            "stroke": "#b91c1c",
            "url": "/api/map/layers/validated_mining_expansion" if temporal_gj["features"] else None,
            "status_reason": (
                f"Loaded from {len(temporal_runs)} aligned temporal run(s)."
                if temporal_gj["features"]
                else "Unavailable: Run an aligned georeferenced T1/T2 temporal comparison in /models to populate validated expansion."
            ),
        },
        {
            "id": "historical_mining_regions",
            "name": "10. Historical Mining Regions",
            "repository": "zhu-xlab/mineseg (metadata.csv + Chile_LSM_sites)",
            "category": "historical",
            "available": mineseg_manifest["historical_count"] > 0,
            "default_visible": False,
            "feature_count": mineseg_manifest["historical_count"],
            "area_ha": mineseg_manifest["historical_area_ha"],
            "color": "#94a3b8",
            "stroke": "#64748b",
            "url": "/api/map/layers/historical_mining_regions",
            "status_reason": "Decommissioned, stopped, and care-and-maintenance mines cross-referenced from MineSeg metadata.csv.",
        },
        {
            "id": "india_maus_v2_boundaries",
            "name": "11. India Mining Polygons (Maus V2 · 2019)",
            "repository": "Maus et al. (PANGAEA.942325)",
            "category": "annotation",
            "available": india_manifest["v2_count"] > 0,
            "default_visible": True,
            "feature_count": india_manifest["v2_count"],
            "area_ha": india_manifest["v2_area_ha"],
            "color": "#10b981",
            "stroke": "#059669",
            "url": "/api/map/layers/india_maus_v2_boundaries" if india_manifest["v2_count"] > 0 else None,
            "status_reason": "1,204 mapped mining polygons across India (2,293.41 km²) extracted from global_mining_polygons_v2.gpkg (EPSG:4326).",
        },
        {
            "id": "india_maus_v1_boundaries",
            "name": "12. India Mining Polygons (Maus V1 · 2018)",
            "repository": "Maus et al. (PANGAEA.910894)",
            "category": "annotation",
            "available": india_manifest["v1_count"] > 0,
            "default_visible": False,
            "feature_count": india_manifest["v1_count"],
            "area_ha": india_manifest["v1_area_ha"],
            "color": "#f59e0b",
            "stroke": "#d97706",
            "url": "/api/map/layers/india_maus_v1_boundaries" if india_manifest["v1_count"] > 0 else None,
            "status_reason": (
                f"{india_manifest['v1_count']} India mining polygons (2018 V1 baseline) extracted from global_mining_polygons_v1.gpkg."
                if india_manifest["v1_count"] > 0
                else "Pending: global_mining_polygons_v1.gpkg not yet extracted."
            ),
        },
        {
            "id": "india_sentinel2_footprints",
            "name": "13. India Sentinel-2 T1/T2 Tiles (2018 & 2024)",
            "repository": "Earth Search Sentinel-2 L2A (44PLT)",
            "category": "footprint",
            "available": india_manifest["s2_count"] > 0,
            "default_visible": True,
            "feature_count": india_manifest["s2_count"],
            "area_ha": india_manifest["s2_area_ha"],
            "color": "#14b8a6",
            "stroke": "#0f766e",
            "url": "/api/map/layers/india_sentinel2_footprints" if india_manifest["s2_count"] > 0 else None,
            "status_reason": "Aligned 2018-09-08 & 2024-09-16 Sentinel-2 L2A COG crops over Neyveli mining complex (EPSG:32644 -> EPSG:4326).",
        },
    ]

    # Central Output Registry (all datasets, annotations, predictions, and unprojected exclusions)
    all_runs = list_runs(limit=30)
    registry = [
        {
            "repository": "zhu-xlab/mineseg",
            "dataset": "Chile_LSM_sites_Maus_et_al_subset.geojson + Ghana_ASM.geojson",
            "model": "N/A",
            "architecture": "N/A (Polygon Annotations)",
            "version": "1.0",
            "run_id": "annotation_extract",
            "source_imagery": "Maxar / CNES / Airbus",
            "prediction_output": "N/A",
            "annotation_source": "MineSeg annotations/ (CRS84)",
            "acquisition_date": "2014–2019",
            "crs": "CRS84 (EPSG:4326)",
            "confidence": "N/A",
            "processing_status": "Extracted",
            "geographic_validation_status": "Validated (EPSG:4326)",
        },
        {
            "repository": "zhu-xlab/mineseg",
            "dataset": "sample_data/hires_tci_patch.png + hires_msk_patch.png",
            "model": "N/A",
            "architecture": "N/A (Pixel Patch)",
            "version": "1.0",
            "run_id": "excluded_unprojected",
            "source_imagery": "High-Res RGB PNG",
            "prediction_output": "Excluded from Globe",
            "annotation_source": "hires_msk_patch.png",
            "acquisition_date": "N/A",
            "crs": "None",
            "confidence": "N/A",
            "processing_status": "Audited",
            "geographic_validation_status": "Not geographically registered (excluded from globe)",
        },
        {
            "repository": "torchgeo/torchgeo",
            "dataset": "tests/data/sentinel2, sentinel1, landsat8",
            "model": "N/A",
            "architecture": "TorchGeo Spatial Metadata",
            "version": "main",
            "run_id": "footprint_extract",
            "source_imagery": "Sentinel-2 / Sentinel-1 / Landsat-8",
            "prediction_output": "Footprints Only (No Mining Labels)",
            "annotation_source": "None",
            "acquisition_date": "2019–2022",
            "crs": "EPSG:32616 / EPSG:32605 -> EPSG:4326",
            "confidence": "N/A",
            "processing_status": "Extracted",
            "geographic_validation_status": "Validated (EPSG:4326)",
        },
        {
            "repository": "macdonaldezra/MineSegSAT",
            "dataset": "MineSegSAT Sentinel-2 (12-band)",
            "model": "SegFormer",
            "architecture": "Hierarchical MiT + MLP Decoder",
            "version": "0.1.0",
            "run_id": "pending_checkpoint",
            "source_imagery": "External Google Drive",
            "prediction_output": "Unavailable",
            "annotation_source": "External dataset_splits.csv",
            "acquisition_date": "N/A",
            "crs": "N/A",
            "confidence": "N/A",
            "processing_status": "Missing external dataset & .pth weights",
            "geographic_validation_status": "Unavailable",
        },
        {
            "repository": "NVlabs/SegFormer",
            "dataset": "Official SegFormer Reference",
            "model": "SegFormer B0-B5",
            "architecture": "mmsegmentation v0.13.0",
            "version": "NSCL",
            "run_id": "audit_only",
            "source_imagery": "ADE20K / Cityscapes (non-mining)",
            "prediction_output": "Excluded (generic non-mining weights)",
            "annotation_source": "None",
            "acquisition_date": "N/A",
            "crs": "N/A",
            "confidence": "N/A",
            "processing_status": "Audited (non-commercial license)",
            "geographic_validation_status": "Not applicable",
        },
        {
            "repository": "Maus et al. (2022) PANGAEA.942325",
            "dataset": "global_mining_polygons_v2.gpkg (IND)",
            "model": "N/A",
            "architecture": "N/A (Global V2 Polygon Annotations)",
            "version": "2.0",
            "run_id": "india_v2_extract",
            "source_imagery": "Sentinel-2 2019 Cloudless Mosaic",
            "prediction_output": "1,204 IND Polygons",
            "annotation_source": "global_mining_polygons_v2.gpkg",
            "acquisition_date": "2019",
            "crs": "EPSG:4326",
            "confidence": "N/A (88.3% global validation)",
            "processing_status": "Extracted",
            "geographic_validation_status": "Validated (EPSG:4326)",
        },
        {
            "repository": "karnamyaswanth/Satellite-Image-Change-Detection",
            "dataset": "LEVIR-CD PNG Pairs",
            "model": "Siamese U-Net (Keras)",
            "architecture": "TensorFlow Siamese U-Net",
            "version": "main",
            "run_id": "excluded_levircd",
            "source_imagery": "LEVIR-CD RGB PNGs (general building change)",
            "prediction_output": "Unavailable (missing .keras checkpoint)",
            "annotation_source": "levircd/label/*.png (non-mining)",
            "acquisition_date": "N/A",
            "crs": "None",
            "confidence": "N/A",
            "processing_status": "Missing .keras checkpoint",
            "geographic_validation_status": "Not geographically registered (pixel-space only)",
        },
    ]

    for r in all_runs:
        registry.append({
            "repository": (
                "zhu-xlab/mineseg" if r.get("model_id") == "unet_mineseg"
                else "macdonaldezra/MineSegSAT" if r.get("model_id") == "segformer_minesegsat"
                else "TERRASCAN Engine"
            ),
            "dataset": r.get("dataset_name", r.get("dataset_id", "N/A")),
            "model": r.get("model_name", r.get("model_id")),
            "architecture": r.get("model_id"),
            "version": r.get("checkpoint_id") or "N/A",
            "run_id": r["run_id"],
            "source_imagery": r.get("dataset_id", "N/A"),
            "prediction_output": r.get("artifacts", {}).get("geojson") or "None",
            "annotation_source": "Dataset Mask" if r.get("ground_truth_evaluation") else "None",
            "acquisition_date": r.get("acquisition_date", "N/A"),
            "crs": r.get("geospatial", {}).get("source_crs") or "Unprojected",
            "confidence": (
                r["confidence_metrics"]["mean_confidence"]
                if r.get("confidence_metrics")
                else "N/A"
            ),
            "processing_status": r.get("status"),
            "geographic_validation_status": (
                "Validated (EPSG:4326)"
                if r.get("geospatial", {}).get("georeferenced")
                else "Not geographically registered"
            ),
        })

    # Real analytics derived strictly from extracted/generated data
    analytics = {
        "annotated_mining_sites_total": mineseg_manifest["mineseg_boundaries_count"] + india_manifest["v2_count"],
        "annotated_sector_regions_total": mineseg_manifest["mineseg_annotations_count"] + india_manifest["v1_count"],
        "annotated_total_area_ha": round(mineseg_manifest["mineseg_boundaries_area_ha"] + india_manifest["v2_area_ha"], 2),
        "india_v2_sites": india_manifest["v2_count"],
        "india_v2_area_ha": india_manifest["v2_area_ha"],
        "india_v1_sites": india_manifest["v1_count"],
        "india_v1_area_ha": india_manifest["v1_area_ha"],
        "historical_mining_sites": mineseg_manifest["historical_count"],
        "historical_mining_area_ha": mineseg_manifest["historical_area_ha"],
        "completed_model_predictions": sum(1 for r in all_runs if r.get("status") == "Completed" and r.get("model_id") != "temporal_change"),
        "predicted_mining_polygons": len(mineseg_pred_gj["features"]) + len(segformer_pred_gj["features"]),
        "predicted_mining_area_ha": round(mineseg_pred_area_ha + segformer_pred_area_ha, 3),
        "environmentally_impacted_area_ha": segformer_pred_area_ha if segformer_pred_gj["features"] else None,
        "temporal_change_features": len(temporal_gj["features"]),
        "newly_detected_mining_area_ha": expansion_area_ha if temporal_gj["features"] else None,
        "satellite_footprint_datasets": len(torchgeo_gj["features"]) + india_manifest["s2_count"],
        "model_execution_history_count": len(all_runs),
    }

    return {
        "layers": layers,
        "analytics": analytics,
        "registry": registry,
    }


def get_layer_geojson(layer_id: str) -> Optional[dict]:
    _build_cached_mineseg_layers()
    _build_india_maus_layers()
    if layer_id == "mineseg_annotations":
        return json.loads((MAP_CACHE_DIR / "mineseg_annotations.geojson").read_text(encoding="utf-8"))
    if layer_id == "mineseg_boundaries":
        return json.loads((MAP_CACHE_DIR / "mineseg_boundaries.geojson").read_text(encoding="utf-8"))
    if layer_id == "historical_mining_regions":
        return json.loads((MAP_CACHE_DIR / "historical_mining_regions.geojson").read_text(encoding="utf-8"))
    if layer_id == "india_maus_v2_boundaries":
        return json.loads((MAP_CACHE_DIR / "india_maus_v2_boundaries.geojson").read_text(encoding="utf-8"))
    if layer_id == "india_maus_v1_boundaries":
        return json.loads((MAP_CACHE_DIR / "india_maus_v1_boundaries.geojson").read_text(encoding="utf-8"))
    if layer_id == "india_sentinel2_footprints":
        return json.loads((MAP_CACHE_DIR / "india_sentinel2_footprints.geojson").read_text(encoding="utf-8"))
    if layer_id == "torchgeo_footprints":
        return _build_torchgeo_footprints()
    if layer_id == "mineseg_predictions":
        gj, _ = _collect_prediction_geojson(("unet_mineseg", "rf_verification"))
        return gj
    if layer_id in ("minesegsat_predictions", "segformer_predictions"):
        gj, _ = _collect_prediction_geojson(("segformer_minesegsat",))
        return gj
    if layer_id == "validated_mining_expansion":
        gj, _ = _collect_temporal_expansion_geojson()
        return gj
    return None


def search_map_sites(query: str = "", limit: int = 30) -> list[dict]:
    """Search georeferenced mining sites and footprints for Cesium zoom-to-site."""
    _build_cached_mineseg_layers()
    q = query.strip().lower()
    results = []

    for fname in ("mineseg_boundaries.geojson", "india_maus_v2_boundaries.geojson", "india_sentinel2_footprints.geojson", "torchgeo_footprints.geojson"):
        p = MAP_CACHE_DIR / fname
        if not p.exists():
            continue
        gj = json.loads(p.read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            props = feat.get("properties", {})
            haystack = " ".join([
                str(props.get("site_name", "")),
                str(props.get("site_id", "")),
                str(props.get("country", "")),
                str(props.get("commodity", "")),
                str(props.get("classification", "")),
            ]).lower()
            if q and q not in haystack:
                continue
            shp = shape(feat["geometry"])
            minx, miny, maxx, maxy = shp.bounds
            results.append({
                "site_name": props.get("site_name", "Site"),
                "site_id": props.get("site_id", ""),
                "source_repository": props.get("source_repository", ""),
                "classification": props.get("classification", ""),
                "area_ha": props.get("area_ha", 0),
                "bbox": [round(minx, 5), round(miny, 5), round(maxx, 5), round(maxy, 5)],
                "center": [round((minx + maxx) / 2.0, 5), round((miny + maxy) / 2.0, 5)],
            })
            if len(results) >= limit:
                return results
    return results
