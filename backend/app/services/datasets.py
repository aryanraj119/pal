import json
import uuid
from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image
import rasterio
from rasterio.warp import transform_bounds

from app.config import ALLOWED_IMAGE_EXTENSIONS, DATA_DIR, SAMPLES_DIR, UPLOADS_DIR
from app.services.preprocessing import extract_rgb_for_preview, load_image_array, load_mask_array

DATASET_REGISTRY_FILE = DATA_DIR / "datasets_registry.json"


def _default_registry() -> dict:
    samples = {}
    s2_img = SAMPLES_DIR / "s2_tci_patch.tif"
    s2_msk = SAMPLES_DIR / "s2_msk_patch.tif"
    if s2_img.exists():
        samples["mineseg_s2_patch"] = {
            "id": "mineseg_s2_patch",
            "name": "MineSeg Sentinel-2 Patch (Chile)",
            "source": "zhu-xlab/mineseg/sample_data",
            "sensor": "Sentinel-2 TCI (4-band RGBA)",
            "acquisition_date": "2023-06-15",
            "image_path": str(s2_img),
            "mask_path": str(s2_msk) if s2_msk.exists() else None,
            "uploaded": False,
        }
    hr_img = SAMPLES_DIR / "hires_tci_patch.png"
    hr_msk = SAMPLES_DIR / "hires_msk_patch.png"
    if hr_img.exists():
        samples["mineseg_hires_patch"] = {
            "id": "mineseg_hires_patch",
            "name": "MineSeg High-Res Optical Patch",
            "source": "zhu-xlab/mineseg/sample_data",
            "sensor": "High-Resolution RGB",
            "acquisition_date": "2023-08-20",
            "image_path": str(hr_img),
            "mask_path": str(hr_msk) if hr_msk.exists() else None,
            "uploaded": False,
        }
    ind_t1 = DATA_DIR / "india_neyveli_t1_2018.tif"
    ind_t2 = DATA_DIR / "india_neyveli_t2_2024.tif"
    ind_msk = DATA_DIR / "india_neyveli_v2_mask.tif"
    if ind_t1.exists():
        samples["india_neyveli_t1_2018"] = {
            "id": "india_neyveli_t1_2018",
            "name": "India Neyveli Mine — T1 (2018-09-08 Sentinel-2)",
            "source": "Earth Search Sentinel-2 L2A + Maus V2 GT",
            "sensor": "Sentinel-2 L2A RGB (UTM 44N)",
            "acquisition_date": "2018-09-08",
            "image_path": str(ind_t1),
            "mask_path": str(ind_msk) if ind_msk.exists() else None,
            "uploaded": False,
        }
    if ind_t2.exists():
        samples["india_neyveli_t2_2024"] = {
            "id": "india_neyveli_t2_2024",
            "name": "India Neyveli Mine — T2 (2024-09-16 Sentinel-2)",
            "source": "Earth Search Sentinel-2 L2A + Maus V2 GT",
            "sensor": "Sentinel-2 L2A RGB (UTM 44N)",
            "acquisition_date": "2024-09-16",
            "image_path": str(ind_t2),
            "mask_path": str(ind_msk) if ind_msk.exists() else None,
            "uploaded": False,
        }
    return samples


def _load_registry() -> dict:
    base = _default_registry()
    if DATASET_REGISTRY_FILE.exists():
        try:
            saved = json.loads(DATASET_REGISTRY_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for k, v in saved.items():
                    if Path(v.get("image_path", "")).exists():
                        base[k] = v
        except Exception:
            pass
    _save_registry(base)
    return base


def _save_registry(reg: dict) -> None:
    DATASET_REGISTRY_FILE.write_text(json.dumps(reg, indent=2), encoding="utf-8")


def inspect_dataset_record(rec: dict) -> dict:
    img_path = Path(rec["image_path"])
    msk_path = Path(rec["mask_path"]) if rec.get("mask_path") else None
    arr, profile = load_image_array(img_path)
    h, w, c = arr.shape

    crs_obj = profile.get("crs")
    crs_str = crs_obj.to_string() if crs_obj is not None else None
    transform = profile.get("transform")

    bounds_native = None
    bounds_wgs84 = None
    pixel_size_m = None
    if crs_obj is not None and transform is not None:
        with rasterio.open(img_path) as src:
            b = src.bounds
            bounds_native = [float(b.left), float(b.bottom), float(b.right), float(b.top)]
            try:
                wgs = transform_bounds(src.crs, "EPSG:4326", b.left, b.bottom, b.right, b.top)
                bounds_wgs84 = [round(float(x), 6) for x in wgs]
            except Exception:
                bounds_wgs84 = None
            pixel_size_m = [round(abs(float(src.res[0])), 3), round(abs(float(src.res[1])), 3)]

    annotation_stats = None
    has_annotations = bool(msk_path and msk_path.exists())
    if has_annotations:
        msk = load_mask_array(msk_path)
        mining_px = int((msk > 0).sum())
        total_px = int(msk.size)
        annotation_stats = {
            "shape": [int(msk.shape[0]), int(msk.shape[1])],
            "mining_pixels": mining_px,
            "background_pixels": total_px - mining_px,
            "mining_ratio_pct": round(100.0 * mining_px / max(total_px, 1), 2),
            "dimensions_match": msk.shape[0] == h and msk.shape[1] == w,
        }

    # Spectral band evaluation: 4-band TCI has RGB+Alpha; true multispectral S2 has >=12 bands
    is_multispectral_s2 = c >= 12
    has_rgb = c >= 3
    compatibility = {
        "unet_mineseg": {
            "compatible": has_rgb,
            "reason": "Compatible (RGB channels extracted)" if has_rgb else f"Requires >= 3 RGB channels, found {c}",
        },
        "segformer_minesegsat": {
            "compatible": is_multispectral_s2 or has_rgb,
            "reason": (
                "Full 12-band Sentinel-2 stack available"
                if is_multispectral_s2
                else f"Dataset has {c} bands (RGB/TCI); requires 3-band checkpoint or 12-band Sentinel-2 stack for full MineSegSAT compatibility"
            ),
            "multispectral_12band": is_multispectral_s2,
        },
        "rf_verification": {
            "compatible": has_rgb,
            "reason": "RGB spectral + texture features available" + (" (NIR/NDVI skipped: <6 bands)" if c < 6 else " (incl. NIR/NDVI)"),
        },
        "temporal_change": {
            "compatible": has_rgb,
            "reason": "Requires a second aligned T2 acquisition for comparison",
        },
    }

    return {
        "id": rec["id"],
        "name": rec["name"],
        "source": rec.get("source", "User upload"),
        "sensor": rec.get("sensor", "Optical Satellite"),
        "acquisition_date": rec.get("acquisition_date", "Unknown"),
        "uploaded": bool(rec.get("uploaded", False)),
        "width": int(w),
        "height": int(h),
        "bands": int(c),
        "dtype": str(arr.dtype),
        "georeferenced": crs_str is not None,
        "crs": crs_str,
        "bounds_native": bounds_native,
        "bounds_wgs84": bounds_wgs84,
        "pixel_size_m": pixel_size_m,
        "has_annotations": has_annotations,
        "annotation_stats": annotation_stats,
        "spectral_bands": {
            "rgb": has_rgb,
            "nir": c >= 6,
            "swir": c >= 10,
            "multispectral_12band": is_multispectral_s2,
        },
        "compatibility": compatibility,
        "preview_url": f"/api/datasets/{rec['id']}/preview",
    }


def list_datasets() -> list[dict]:
    reg = _load_registry()
    return [inspect_dataset_record(rec) for rec in reg.values()]


def get_dataset_raw(dataset_id: str) -> Optional[dict]:
    reg = _load_registry()
    return reg.get(dataset_id)


def get_dataset_inspection(dataset_id: str) -> Optional[dict]:
    rec = get_dataset_raw(dataset_id)
    if not rec:
        return None
    return inspect_dataset_record(rec)


def render_dataset_preview_png(dataset_id: str) -> Optional[bytes]:
    import io

    rec = get_dataset_raw(dataset_id)
    if not rec:
        return None
    arr, _ = load_image_array(Path(rec["image_path"]))
    rgb = extract_rgb_for_preview(arr)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


def save_uploaded_dataset(
    image_filename: str,
    image_bytes: bytes,
    name: str,
    acquisition_date: str,
    sensor: str,
    mask_filename: Optional[str] = None,
    mask_bytes: Optional[bytes] = None,
) -> dict:
    ext = Path(image_filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError(f"Unsupported image extension '{ext}'. Allowed: {sorted(ALLOWED_IMAGE_EXTENSIONS)}")

    dataset_id = f"ds_{uuid.uuid4().hex[:10]}"
    ds_dir = UPLOADS_DIR / dataset_id
    ds_dir.mkdir(parents=True, exist_ok=True)

    img_path = ds_dir / f"image{ext}"
    img_path.write_bytes(image_bytes)

    msk_path: Optional[Path] = None
    if mask_filename and mask_bytes:
        m_ext = Path(mask_filename).suffix.lower()
        if m_ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise ValueError(f"Unsupported mask extension '{m_ext}'.")
        msk_path = ds_dir / f"mask{m_ext}"
        msk_path.write_bytes(mask_bytes)

    # Validate image can actually be loaded before registering
    try:
        arr, _ = load_image_array(img_path)
        if arr.ndim != 3 or arr.shape[0] < 16 or arr.shape[1] < 16:
            raise ValueError("Image must be at least 16x16 pixels.")
        if msk_path is not None:
            _ = load_mask_array(msk_path)
    except Exception:
        import shutil
        shutil.rmtree(ds_dir, ignore_errors=True)
        raise

    reg = _load_registry()
    rec = {
        "id": dataset_id,
        "name": name.strip() or Path(image_filename).stem,
        "source": "Uploaded by user",
        "sensor": sensor.strip() or "Optical Satellite",
        "acquisition_date": acquisition_date.strip() or "Unspecified",
        "image_path": str(img_path),
        "mask_path": str(msk_path) if msk_path else None,
        "uploaded": True,
    }
    reg[dataset_id] = rec
    _save_registry(reg)
    return inspect_dataset_record(rec)


def validate_temporal_alignment(t1_id: str, t2_id: str) -> dict:
    d1 = get_dataset_inspection(t1_id)
    d2 = get_dataset_inspection(t2_id)
    if not d1 or not d2:
        return {
            "aligned": False,
            "reasons": ["Both T1 and T2 datasets must exist."],
            "t1": d1,
            "t2": d2,
        }

    reasons: list[str] = []
    warnings: list[str] = []

    if t1_id == t2_id:
        warnings.append("T1 and T2 point to the same dataset; expected net change is 0.0%.")

    if d1["width"] != d2["width"] or d1["height"] != d2["height"]:
        reasons.append(
            f"Dimension mismatch: T1 is {d1['width']}x{d1['height']} px, T2 is {d2['width']}x{d2['height']} px."
        )

    if d1["georeferenced"] != d2["georeferenced"]:
        reasons.append("Georeferencing mismatch: one acquisition has a CRS and the other is unprojected.")
    elif d1["georeferenced"] and d1["crs"] != d2["crs"]:
        reasons.append(f"CRS mismatch: T1 is {d1['crs']}, T2 is {d2['crs']}.")

    if d1["bounds_wgs84"] and d2["bounds_wgs84"]:
        b1, b2 = d1["bounds_wgs84"], d2["bounds_wgs84"]
        # Check geographic overlap
        overlap_x = min(b1[2], b2[2]) - max(b1[0], b2[0])
        overlap_y = min(b1[3], b2[3]) - max(b1[1], b2[1])
        if overlap_x <= 0 or overlap_y <= 0:
            reasons.append("Geographic bounds do not overlap.")

    return {
        "aligned": len(reasons) == 0,
        "reasons": reasons,
        "warnings": warnings,
        "t1": d1,
        "t2": d2,
    }
