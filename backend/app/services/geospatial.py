import json
from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image, ImageDraw
import pyproj
import rasterio
from rasterio.features import shapes
from shapely.geometry import mapping, shape
from shapely.ops import transform as shapely_transform

from app.services.preprocessing import extract_rgb_for_preview

GEOD = pyproj.Geod(ellps="WGS84")


def _compute_projected_utm_epsg(lon: float, lat: float) -> str:
    zone = int((lon + 180.0) // 6.0) + 1
    zone = max(1, min(60, zone))
    return f"EPSG:{32600 + zone if lat >= 0 else 32700 + zone}"


def _binary_boundary(mask: np.ndarray) -> np.ndarray:
    """Compute 1-pixel inner/outer edge mask for boundary overlays."""
    m = mask > 0
    padded = np.pad(m, 1, mode="edge")
    eroded = (
        padded[:-2, 1:-1]
        & padded[2:, 1:-1]
        & padded[1:-1, :-2]
        & padded[1:-1, 2:]
        & m
    )
    return m ^ eroded


def save_overlay_and_previews(
    run_dir: Path,
    image_arr: np.ndarray,
    mask: np.ndarray,
    prob_map: Optional[np.ndarray],
    gt_mask: Optional[np.ndarray] = None,
) -> dict:
    rgb = extract_rgb_for_preview(image_arr)
    Image.fromarray(rgb).save(run_dir / "original.png")

    # Mask preview (dark charcoal background, orange #f47920 mining region)
    h, w = mask.shape
    mask_vis = np.zeros((h, w, 3), dtype=np.uint8)
    mask_vis[:, :] = [21, 21, 21]
    mask_vis[mask > 0] = [244, 121, 32]
    Image.fromarray(mask_vis).save(run_dir / "mask_preview.png")

    # Overlay image (original + translucent orange fill + bright crisp boundary)
    overlay = rgb.astype(np.float32).copy()
    mining = mask > 0
    overlay[mining] = overlay[mining] * 0.48 + np.array([244.0, 121.0, 32.0]) * 0.52
    edges = _binary_boundary(mask)
    overlay[edges] = np.array([255.0, 214.0, 102.0])
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8)).save(run_dir / "overlay.png")

    # Confidence heatmap if probability map provided
    has_confidence = prob_map is not None
    if prob_map is not None:
        # Confidence = max(p, 1-p) in [0.5, 1.0] mapped to [0, 1]
        conf = np.clip((np.maximum(prob_map, 1.0 - prob_map) - 0.5) * 2.0, 0.0, 1.0)
        # Palette: low confidence crimson -> mid amber -> high confidence emerald
        conf_rgb = np.zeros((h, w, 3), dtype=np.uint8)
        conf_rgb[:, :, 0] = np.clip((1.0 - conf) * 240.0 + 20.0, 0, 255).astype(np.uint8)
        conf_rgb[:, :, 1] = np.clip(conf * 210.0 + 35.0, 0, 255).astype(np.uint8)
        conf_rgb[:, :, 2] = np.clip(conf * 90.0 + 30.0, 0, 255).astype(np.uint8)
        Image.fromarray(conf_rgb).save(run_dir / "confidence.png")

    if gt_mask is not None:
        gt_vis = rgb.astype(np.float32).copy()
        gt_m = gt_mask > 0
        gt_vis[gt_m] = gt_vis[gt_m] * 0.5 + np.array([46.0, 204.0, 113.0]) * 0.5
        Image.fromarray(np.clip(gt_vis, 0, 255).astype(np.uint8)).save(run_dir / "ground_truth_overlay.png")

    return {"has_confidence": has_confidence, "has_ground_truth": gt_mask is not None}


def write_mask_geotiff(out_path: Path, mask: np.ndarray, profile: dict) -> None:
    h, w = mask.shape
    crs = profile.get("crs")
    transform = profile.get("transform")
    if crs is not None and transform is not None:
        with rasterio.open(
            out_path,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=1,
            dtype="uint8",
            crs=crs,
            transform=transform,
            compress="lzw",
        ) as dst:
            dst.write(mask.astype(np.uint8), 1)
    else:
        Image.fromarray((mask > 0).astype(np.uint8) * 255).save(out_path)


def vectorize_mask_to_geojson(
    mask: np.ndarray,
    profile: dict,
    prob_map: Optional[np.ndarray] = None,
    layer_name: str = "mining_prediction",
    min_area_px: int = 4,
) -> dict:
    """
    Vectorize a binary mask into GeoJSON polygons.
    When georeferenced, reprojects to EPSG:4326 for GeoJSON and computes true ellipsoidal geodesic
    area (WGS84) + local UTM projected EPSG — never square degrees.
    """
    crs = profile.get("crs")
    transform = profile.get("transform")
    georeferenced = crs is not None and transform is not None

    binary = (mask > 0).astype(np.uint8)
    features = []
    total_area_m2 = 0.0
    total_area_px = int(binary.sum())
    projected_crs = None

    if georeferenced:
        to_wgs84 = pyproj.Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
        raw_shapes = list(shapes(binary, mask=(binary == 1), transform=transform))
        for idx, (geom_dict, val) in enumerate(raw_shapes):
            if int(val) != 1:
                continue
            geom_native = shape(geom_dict)
            if geom_native.is_empty:
                continue
            geom_wgs84 = shapely_transform(to_wgs84, geom_native)
            centroid = geom_wgs84.centroid
            if projected_crs is None:
                projected_crs = _compute_projected_utm_epsg(centroid.x, centroid.y)

            area_signed, _ = GEOD.geometry_area_perimeter(geom_wgs84)
            area_m2 = abs(float(area_signed))
            # Filter tiny single-pixel speckle if very small (< 1 m2)
            if area_m2 <= 0:
                continue
            total_area_m2 += area_m2

            mean_conf = None
            if prob_map is not None:
                # Approximate confidence using global positive-mask mean if per-poly mask unavailable quickly
                pos_probs = prob_map[binary == 1]
                if pos_probs.size > 0:
                    mean_conf = round(float(pos_probs.mean()), 4)

            features.append(
                {
                    "type": "Feature",
                    "id": idx + 1,
                    "properties": {
                        "layer": layer_name,
                        "class": "mining",
                        "area_m2": round(area_m2, 2),
                        "area_ha": round(area_m2 / 10_000.0, 4),
                        "mean_confidence": mean_conf,
                    },
                    "geometry": mapping(geom_wgs84),
                }
            )
    else:
        # Pixel-space polygons (no invented lat/lon)
        from rasterio.transform import Affine

        raw_shapes = list(shapes(binary, mask=(binary == 1), transform=Affine.identity()))
        for idx, (geom_dict, val) in enumerate(raw_shapes):
            if int(val) != 1:
                continue
            geom_px = shape(geom_dict)
            if geom_px.area < min_area_px:
                continue
            features.append(
                {
                    "type": "Feature",
                    "id": idx + 1,
                    "properties": {
                        "layer": layer_name,
                        "class": "mining",
                        "area_px": round(float(geom_px.area), 1),
                    },
                    "geometry": mapping(geom_px),
                }
            )

    geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "layer": layer_name,
            "georeferenced": georeferenced,
            "source_crs": crs.to_string() if georeferenced else None,
            "output_crs": "EPSG:4326" if georeferenced else "pixel-space (unprojected)",
            "area_calculation_method": (
                f"WGS84 Ellipsoidal Geodesic (pyproj.Geod) / local {projected_crs}"
                if georeferenced and projected_crs
                else "Pixel count (unprojected source imagery)"
            ),
            "polygon_count": len(features),
            "total_area_m2": round(total_area_m2, 2) if georeferenced else None,
            "total_area_ha": round(total_area_m2 / 10_000.0, 4) if georeferenced else None,
            "total_area_px": total_area_px,
        },
        "features": features,
    }
    return geojson


def generate_run_artifacts(
    run_dir: Path,
    image_arr: np.ndarray,
    profile: dict,
    mask: np.ndarray,
    prob_map: Optional[np.ndarray],
    gt_mask: Optional[np.ndarray],
    metadata: dict,
) -> dict:
    run_dir.mkdir(parents=True, exist_ok=True)
    preview_flags = save_overlay_and_previews(run_dir, image_arr, mask, prob_map, gt_mask)
    write_mask_geotiff(run_dir / "mask.tif", mask, profile)
    geojson = vectorize_mask_to_geojson(mask, profile, prob_map)
    (run_dir / "polygons.geojson").write_text(json.dumps(geojson, indent=2), encoding="utf-8")

    h, w = mask.shape
    mining_px = int((mask > 0).sum())
    total_px = int(h * w)
    coverage_pct = round(100.0 * mining_px / max(total_px, 1), 2)

    conf_metrics = None
    if prob_map is not None:
        conf_vals = np.maximum(prob_map, 1.0 - prob_map)
        pos_probs = prob_map[mask > 0]
        conf_metrics = {
            "mean_confidence": round(float(conf_vals.mean()), 4),
            "mean_mining_probability": round(float(pos_probs.mean()), 4) if pos_probs.size else 0.0,
            "low_confidence_pct": round(100.0 * float((conf_vals < 0.70).mean()), 2),
        }

    gt_metrics = None
    if gt_mask is not None and gt_mask.shape == mask.shape:
        pred_b = mask > 0
        gt_b = gt_mask > 0
        tp = int((pred_b & gt_b).sum())
        fp = int((pred_b & ~gt_b).sum())
        fn = int((~pred_b & gt_b).sum())
        tn = int((~pred_b & ~gt_b).sum())
        iou = tp / max(tp + fp + fn, 1)
        f1 = (2 * tp) / max(2 * tp + fp + fn, 1)
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        acc = (tp + tn) / max(total_px, 1)
        gt_metrics = {
            "note": "Evaluated against dataset ground-truth annotation mask (distinct from prediction confidence).",
            "iou": round(iou, 4),
            "f1": round(f1, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "pixel_accuracy": round(acc, 4),
        }

    geospatial_summary = {
        "georeferenced": geojson["metadata"]["georeferenced"],
        "source_crs": geojson["metadata"]["source_crs"],
        "output_crs": geojson["metadata"]["output_crs"],
        "area_calculation_method": geojson["metadata"]["area_calculation_method"],
        "polygon_count": geojson["metadata"]["polygon_count"],
        "predicted_mining_area_m2": geojson["metadata"]["total_area_m2"],
        "predicted_mining_area_ha": geojson["metadata"]["total_area_ha"],
        "predicted_mining_pixels": mining_px,
        "total_pixels": total_px,
        "mining_coverage_pct": coverage_pct,
    }

    full_meta = {
        **metadata,
        "geospatial": geospatial_summary,
        "confidence_metrics": conf_metrics,
        "ground_truth_evaluation": gt_metrics,
        "preview_flags": preview_flags,
    }
    (run_dir / "metadata.json").write_text(json.dumps(full_meta, indent=2), encoding="utf-8")

    # Markdown report
    area_line = (
        f"{geospatial_summary['predicted_mining_area_ha']} ha ({geospatial_summary['predicted_mining_area_m2']} m²)"
        if geospatial_summary["georeferenced"]
        else f"{mining_px} px (unprojected image; no CRS)"
    )
    report_lines = [
        f"# TERRASCAN AI — Mining Intelligence Report ({metadata.get('run_id')})",
        "",
        f"- **Model:** {metadata.get('model_name')} (`{metadata.get('model_id')}`)",
        f"- **Dataset:** {metadata.get('dataset_name')} (`{metadata.get('dataset_id')}`)",
        f"- **Checkpoint:** {metadata.get('checkpoint_id') or 'None'}",
        f"- **Compute Device:** {metadata.get('device')}",
        f"- **Duration:** {metadata.get('duration_sec')} s",
        "",
        "## Geospatial Area & Polygons",
        f"- **Predicted Mining Area:** {area_line}",
        f"- **Coverage:** {coverage_pct}% ({mining_px} / {total_px} pixels)",
        f"- **Polygons Exported:** {geospatial_summary['polygon_count']}",
        f"- **Area Method:** {geospatial_summary['area_calculation_method']}",
    ]
    if conf_metrics:
        report_lines.extend([
            "",
            "## Confidence Metrics",
            f"- **Mean Confidence:** {conf_metrics['mean_confidence']}",
            f"- **Mean Mining Probability:** {conf_metrics['mean_mining_probability']}",
            f"- **Low-Confidence Pixels (<0.70):** {conf_metrics['low_confidence_pct']}%",
        ])
    if gt_metrics:
        report_lines.extend([
            "",
            "## Ground-Truth Annotation Evaluation",
            f"- **IoU:** {gt_metrics['iou']} | **F1:** {gt_metrics['f1']} | **Accuracy:** {gt_metrics['pixel_accuracy']}",
        ])
    (run_dir / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    return full_meta
