from concurrent.futures import ThreadPoolExecutor
import json
import time
import uuid
from pathlib import Path
from typing import Optional
import joblib
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
import segmentation_models_pytorch as smp
import torch

from app.config import CHECKPOINTS_DIR, OUTPUTS_DIR
from app.models_arch.segformer import SegFormer
from app.services.checkpoints import get_checkpoint, list_checkpoints, write_checkpoint_metadata
from app.services.datasets import (
    get_dataset_inspection,
    get_dataset_raw,
    validate_temporal_alignment,
)
from app.services.geospatial import (
    generate_run_artifacts,
    vectorize_mask_to_geojson,
    write_mask_geotiff,
)
from app.services.preprocessing import (
    extract_rf_features,
    extract_rgb_for_preview,
    load_image_array,
    load_mask_array,
    prepare_torch_tensor,
)

EXECUTOR = ThreadPoolExecutor(max_workers=2)


class MissingCheckpointError(RuntimeError):
    pass


class IncompatibleDatasetError(ValueError):
    pass


def _save_run_state(run_dir: Path, state: dict) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "status.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_run_state(run_id: str) -> Optional[dict]:
    status_file = OUTPUTS_DIR / Path(run_id).name / "status.json"
    if not status_file.exists():
        return None
    return json.loads(status_file.read_text(encoding="utf-8"))


def list_runs(limit: int = 30) -> list[dict]:
    runs = []
    for d in sorted(OUTPUTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir() and (d / "status.json").exists():
            try:
                runs.append(json.loads((d / "status.json").read_text(encoding="utf-8")))
            except Exception:
                continue
        if len(runs) >= limit:
            break
    return runs


def get_models_catalog(
    dataset_id: Optional[str] = None,
    t1_id: Optional[str] = None,
    t2_id: Optional[str] = None,
) -> list[dict]:
    ds_info = get_dataset_inspection(dataset_id) if dataset_id else None
    all_ckpts = list_checkpoints()

    unet_ckpts = [c for c in all_ckpts if c["model_id"] == "unet_mineseg" and c["inspected"].get("loadable")]
    segformer_ckpts = [c for c in all_ckpts if c["model_id"] == "segformer_minesegsat" and c["inspected"].get("loadable")]
    rf_ckpts = [c for c in all_ckpts if c["model_id"] == "rf_verification" and c["inspected"].get("loadable")]

    def _ds_compat(key: str) -> dict:
        if not ds_info:
            return {"compatible": False, "reason": "No dataset selected"}
        return ds_info["compatibility"].get(key, {"compatible": False, "reason": "Unknown"})

    unet_compat = _ds_compat("unet_mineseg")
    unet_ready = bool(unet_ckpts) and unet_compat["compatible"]

    seg_compat = _ds_compat("segformer_minesegsat")
    seg_ready = bool(segformer_ckpts) and seg_compat["compatible"]

    rf_compat = _ds_compat("rf_verification")
    rf_ready = bool(rf_ckpts) and rf_compat["compatible"]

    # Temporal readiness depends on T1/T2 alignment + at least one ready segmentation/verification model
    ready_submodels = []
    if unet_ckpts:
        ready_submodels.append("unet_mineseg")
    if segformer_ckpts:
        ready_submodels.append("segformer_minesegsat")
    if rf_ckpts:
        ready_submodels.append("rf_verification")

    alignment = validate_temporal_alignment(t1_id, t2_id) if (t1_id and t2_id) else {
        "aligned": False,
        "reasons": ["Select both T1 and T2 datasets to validate alignment."],
        "warnings": [],
    }
    temporal_ready = bool(alignment["aligned"]) and len(ready_submodels) > 0

    return [
        {
            "id": "unet_mineseg",
            "name": "U-Net Mining Segmentation",
            "architecture": "smp.Unet (ResNet-50 encoder)",
            "repository": "https://github.com/zhu-xlab/mineseg",
            "repository_label": "zhu-xlab/mineseg",
            "checkpoints": unet_ckpts,
            "checkpoint_status": f"{len(unet_ckpts)} checkpoint(s) loaded" if unet_ckpts else "Missing checkpoint (.pth required)",
            "dataset_compatibility": unet_compat,
            "readiness": (
                "Ready"
                if unet_ready
                else ("Missing checkpoint" if not unet_ckpts else "Incompatible dataset")
            ),
            "requires_checkpoint": True,
        },
        {
            "id": "segformer_minesegsat",
            "name": "SegFormer Mining Intelligence",
            "architecture": "Hierarchical MiT + All-MLP Decoder (MIT MineSegSAT)",
            "repository": "https://github.com/macdonaldezra/MineSegSAT",
            "repository_label": "macdonaldezra/MineSegSAT & NVlabs/SegFormer",
            "checkpoints": segformer_ckpts,
            "checkpoint_status": f"{len(segformer_ckpts)} checkpoint(s) loaded" if segformer_ckpts else "Missing checkpoint (.pth required)",
            "dataset_compatibility": seg_compat,
            "readiness": (
                "Ready"
                if seg_ready
                else ("Missing checkpoint" if not segformer_ckpts else "Incompatible dataset")
            ),
            "requires_checkpoint": True,
        },
        {
            "id": "temporal_change",
            "name": "Temporal Change Detection",
            "architecture": "Aligned T1/T2 Segmentation Delta & Polygon Diff Engine",
            "repository": "https://github.com/karnamyaswanth/Satellite-Image-Change-Detection",
            "repository_label": "Satellite-Image-Change-Detection",
            "checkpoints": [],
            "checkpoint_status": (
                f"Uses ready sub-model ({', '.join(ready_submodels)})"
                if ready_submodels
                else "No segmentation checkpoint available"
            ),
            "alignment": alignment,
            "segmentation_models_available": ready_submodels,
            "dataset_compatibility": {
                "compatible": bool(alignment["aligned"]),
                "reason": "T1 & T2 aligned" if alignment["aligned"] else "; ".join(alignment["reasons"]),
            },
            "readiness": (
                "Ready"
                if temporal_ready
                else ("Incompatible dataset" if not alignment["aligned"] else "Missing checkpoint")
            ),
            "requires_checkpoint": False,
        },
        {
            "id": "rf_verification",
            "name": "Random Forest Land-Cover Verification",
            "architecture": "scikit-learn RandomForestClassifier (Spectral + Spatial Texture)",
            "repository": "Built-in scikit-learn verification engine",
            "repository_label": "scikit-learn RandomForestClassifier",
            "checkpoints": rf_ckpts,
            "checkpoint_status": f"{len(rf_ckpts)} checkpoint(s) loaded" if rf_ckpts else "Missing checkpoint (.joblib; train on labeled dataset)",
            "dataset_compatibility": rf_compat,
            "spectral_bands": ds_info["spectral_bands"] if ds_info else None,
            "annotations_available": ds_info["has_annotations"] if ds_info else False,
            "readiness": (
                "Ready"
                if rf_ready
                else ("Missing checkpoint" if not rf_ckpts else "Incompatible dataset")
            ),
            "requires_checkpoint": True,
        },
    ]


def train_rf_checkpoint(
    dataset_id: str,
    checkpoint_filename: str = "rf_mineseg_verifier.joblib",
    n_estimators: int = 80,
) -> dict:
    """Train a real RandomForestClassifier using a spatial 60/40 split on a labeled dataset."""
    raw = get_dataset_raw(dataset_id)
    if not raw:
        raise ValueError(f"Dataset '{dataset_id}' not found.")
    if not raw.get("mask_path") or not Path(raw["mask_path"]).exists():
        raise IncompatibleDatasetError("Random Forest training requires a dataset with ground-truth annotation mask.")

    arr, _ = load_image_array(Path(raw["image_path"]))
    msk = load_mask_array(Path(raw["mask_path"]))
    if msk.shape[0] != arr.shape[0] or msk.shape[1] != arr.shape[1]:
        raise IncompatibleDatasetError(
            f"Mask dimensions {msk.shape} do not match image dimensions {arr.shape[:2]}."
        )

    h, w, _ = arr.shape
    split_row = max(1, int(h * 0.6))
    features, feat_names = extract_rf_features(arr)
    features_2d = features.reshape(h, w, -1)

    x_train = features_2d[:split_row].reshape(-1, len(feat_names))
    y_train = msk[:split_row].reshape(-1)
    x_val = features_2d[split_row:].reshape(-1, len(feat_names))
    y_val = msk[split_row:].reshape(-1)

    if len(np.unique(y_train)) < 2:
        # Fallback to stratified random split if top 60% has only one class
        rng = np.random.default_rng(42)
        idx = rng.permutation(h * w)
        cut = int(0.6 * len(idx))
        x_train, y_train = features[idx[:cut]], msk.reshape(-1)[idx[:cut]]
        x_val, y_val = features[idx[cut:]], msk.reshape(-1)[idx[cut:]]

    # Subsample up to 40,000 training pixels for fast, crisp training
    if len(y_train) > 40000:
        rng = np.random.default_rng(42)
        sel = rng.choice(len(y_train), size=40000, replace=False)
        x_train_fit, y_train_fit = x_train[sel], y_train[sel]
    else:
        x_train_fit, y_train_fit = x_train, y_train

    clf = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=14,
        min_samples_leaf=4,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(x_train_fit, y_train_fit)

    val_pred = clf.predict(x_val)
    tp = int(((val_pred == 1) & (y_val == 1)).sum())
    fp = int(((val_pred == 1) & (y_val == 0)).sum())
    fn = int(((val_pred == 0) & (y_val == 1)).sum())
    tn = int(((val_pred == 0) & (y_val == 0)).sum())
    val_metrics = {
        "split": "60/40 spatial holdout",
        "val_iou": round(tp / max(tp + fp + fn, 1), 4),
        "val_f1": round((2 * tp) / max(2 * tp + fp + fn, 1), 4),
        "val_precision": round(tp / max(tp + fp, 1), 4),
        "val_recall": round(tp / max(tp + fn, 1), 4),
        "val_accuracy": round((tp + tn) / max(len(y_val), 1), 4),
    }

    safe_name = Path(checkpoint_filename).name
    if not safe_name.endswith(".joblib"):
        safe_name += ".joblib"
    ckpt_path = CHECKPOINTS_DIR / safe_name
    joblib.dump({"model": clf, "feature_names": feat_names, "n_features": len(feat_names)}, ckpt_path)

    write_checkpoint_metadata(
        ckpt_path,
        {
            "name": f"RF Mining Verifier ({raw['name']})",
            "model_id": "rf_verification",
            "in_channels": arr.shape[2],
            "num_classes": 2,
            "trained_on": dataset_id,
            "feature_names": feat_names,
            "metrics": val_metrics,
            "description": f"RandomForestClassifier ({n_estimators} trees) trained on {raw['name']}.",
        },
    )
    return get_checkpoint(safe_name)  # type: ignore[return-value]


def _infer_single_model(model_id: str, dataset_raw: dict, checkpoint_id: Optional[str]) -> dict:
    arr, profile = load_image_array(Path(dataset_raw["image_path"]))
    gt_mask = load_mask_array(Path(dataset_raw["mask_path"])) if dataset_raw.get("mask_path") and Path(dataset_raw["mask_path"]).exists() else None
    h, w, c = arr.shape

    if model_id == "rf_verification":
        candidates = [get_checkpoint(checkpoint_id)] if checkpoint_id else list_checkpoints("rf_verification")
        ckpt = next((x for x in candidates if x and x["inspected"].get("loadable")), None)
        if not ckpt:
            raise MissingCheckpointError("No trained Random Forest (.joblib) checkpoint found. Train or upload one first.")

        bundle = joblib.load(ckpt["path"])
        clf = bundle["model"] if isinstance(bundle, dict) and "model" in bundle else bundle
        features, feat_names = extract_rf_features(arr)
        expected_f = getattr(clf, "n_features_in_", features.shape[1])
        if features.shape[1] != expected_f:
            raise IncompatibleDatasetError(
                f"Random Forest checkpoint expects {expected_f} features, extracted {features.shape[1]} from {c}-band image."
            )
        probs_all = clf.predict_proba(features)
        pos_col = 1 if probs_all.shape[1] >= 2 else 0
        prob_map = probs_all[:, pos_col].reshape(h, w).astype(np.float32)
        mask = (prob_map >= 0.5).astype(np.uint8)
        return {
            "arr": arr,
            "profile": profile,
            "mask": mask,
            "prob_map": prob_map,
            "gt_mask": gt_mask,
            "checkpoint": ckpt,
            "device": "cpu (scikit-learn)",
        }

    if model_id in ("unet_mineseg", "segformer_minesegsat"):
        candidates = [get_checkpoint(checkpoint_id)] if checkpoint_id else list_checkpoints(model_id)
        ckpt = next((x for x in candidates if x and x["inspected"].get("loadable")), None)
        if not ckpt:
            label = "U-Net (MineSeg)" if model_id == "unet_mineseg" else "SegFormer (MineSegSAT)"
            raise MissingCheckpointError(f"{label} requires a trained .pth/.pt checkpoint. Upload a checkpoint to execute inference.")

        in_ch = int(ckpt.get("in_channels") or (3 if model_id == "unet_mineseg" else 12))
        num_cls = int(ckpt.get("num_classes") or (2 if model_id == "unet_mineseg" else 1))
        if in_ch > c:
            raise IncompatibleDatasetError(
                f"Checkpoint expects {in_ch} input channels, but dataset '{dataset_raw['name']}' only has {c} channels."
            )

        tensor_np, (orig_h, orig_w) = prepare_torch_tensor(arr, expected_channels=in_ch)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        if model_id == "unet_mineseg":
            model = smp.Unet(encoder_name="resnet50", encoder_weights=None, in_channels=in_ch, classes=num_cls)
        else:
            model = SegFormer(in_channels=in_ch, num_classes=num_cls, return_logits=True)

        payload = torch.load(ckpt["path"], map_location="cpu", weights_only=False)
        state = payload.get("state_dict", payload) if isinstance(payload, dict) else payload
        clean_state = {k.replace("module.", ""): v for k, v in state.items()}
        model.load_state_dict(clean_state, strict=True)
        model.to(device).eval()

        with torch.no_grad():
            x = torch.from_numpy(tensor_np).to(device)
            logits = model(x)
            if num_cls == 1:
                probs = torch.sigmoid(logits)[0, 0, :orig_h, :orig_w].cpu().numpy()
            else:
                probs = torch.softmax(logits, dim=1)[0, 1, :orig_h, :orig_w].cpu().numpy()

        mask = (probs >= 0.5).astype(np.uint8)
        return {
            "arr": arr,
            "profile": profile,
            "mask": mask,
            "prob_map": probs.astype(np.float32),
            "gt_mask": gt_mask,
            "checkpoint": ckpt,
            "device": str(device),
        }

    raise ValueError(f"Unsupported model_id '{model_id}'.")


def _execute_temporal_run(
    run_id: str,
    run_dir: Path,
    t1_id: str,
    t2_id: str,
    sub_model_id: str,
    checkpoint_id: Optional[str],
    t0: float,
) -> None:
    _save_run_state(run_dir, {
        "run_id": run_id,
        "model_id": "temporal_change",
        "status": "Validating",
        "progress_pct": 20,
        "message": "Validating T1/T2 geographic alignment and CRS compatibility...",
    })

    align = validate_temporal_alignment(t1_id, t2_id)
    if not align["aligned"]:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": "temporal_change",
            "status": "Incompatible dataset",
            "progress_pct": 100,
            "error": "; ".join(align["reasons"]),
            "alignment": align,
        })
        return

    raw1 = get_dataset_raw(t1_id)
    raw2 = get_dataset_raw(t2_id)
    if not raw1 or not raw2:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": "temporal_change",
            "status": "Failed",
            "progress_pct": 100,
            "error": "T1 or T2 dataset missing.",
        })
        return

    _save_run_state(run_dir, {
        "run_id": run_id,
        "model_id": "temporal_change",
        "status": "Processing",
        "progress_pct": 50,
        "message": f"Running {sub_model_id} inference across T1 and T2 acquisitions...",
    })

    try:
        res1 = _infer_single_model(sub_model_id, raw1, checkpoint_id)
        res2 = _infer_single_model(sub_model_id, raw2, checkpoint_id)
    except MissingCheckpointError as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": "temporal_change",
            "status": "Missing checkpoint",
            "progress_pct": 100,
            "error": str(exc),
        })
        return
    except IncompatibleDatasetError as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": "temporal_change",
            "status": "Incompatible dataset",
            "progress_pct": 100,
            "error": str(exc),
        })
        return
    except Exception as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": "temporal_change",
            "status": "Failed",
            "progress_pct": 100,
            "error": str(exc),
        })
        return

    m1 = res1["mask"] > 0
    m2 = res2["mask"] > 0
    gained = (m2 & ~m1).astype(np.uint8)
    lost = (m1 & ~m2).astype(np.uint8)
    persistent = (m1 & m2).astype(np.uint8)

    rgb1 = extract_rgb_for_preview(res1["arr"])
    rgb2 = extract_rgb_for_preview(res2["arr"])
    Image.fromarray(rgb1).save(run_dir / "t1_original.png")
    Image.fromarray(rgb2).save(run_dir / "t2_original.png")

    def _mask_png(m: np.ndarray, color: list[int], out: Path) -> None:
        vis = np.full((m.shape[0], m.shape[1], 3), 21, dtype=np.uint8)
        vis[m > 0] = color
        Image.fromarray(vis).save(out)

    _mask_png(m1.astype(np.uint8), [244, 121, 32], run_dir / "t1_mask.png")
    _mask_png(m2.astype(np.uint8), [244, 121, 32], run_dir / "t2_mask.png")

    # Diff overlay on T2 image: orange/red = newly detected, green = removed, amber = persistent
    diff_vis = rgb2.astype(np.float32).copy()
    diff_vis[persistent > 0] = diff_vis[persistent > 0] * 0.55 + np.array([245.0, 180.0, 60.0]) * 0.45
    diff_vis[gained > 0] = diff_vis[gained > 0] * 0.35 + np.array([239.0, 68.0, 68.0]) * 0.65
    diff_vis[lost > 0] = diff_vis[lost > 0] * 0.35 + np.array([34.0, 197.0, 94.0]) * 0.65
    Image.fromarray(np.clip(diff_vis, 0, 255).astype(np.uint8)).save(run_dir / "temporal_diff_overlay.png")

    # Also save standard preview filenames so unified artifact viewer works smoothly
    Image.fromarray(rgb2).save(run_dir / "original.png")
    Image.fromarray(np.clip(diff_vis, 0, 255).astype(np.uint8)).save(run_dir / "overlay.png")
    _mask_png(gained, [239, 68, 68], run_dir / "mask_preview.png")
    write_mask_geotiff(run_dir / "mask.tif", gained, res2["profile"])

    gj_t1 = vectorize_mask_to_geojson(m1.astype(np.uint8), res1["profile"], layer_name="t1_mining")
    gj_t2 = vectorize_mask_to_geojson(m2.astype(np.uint8), res2["profile"], layer_name="t2_mining")
    gj_gain = vectorize_mask_to_geojson(gained, res2["profile"], layer_name="newly_detected_mining")
    gj_lost = vectorize_mask_to_geojson(lost, res1["profile"], layer_name="removed_mining")

    (run_dir / "t1_polygons.geojson").write_text(json.dumps(gj_t1, indent=2), encoding="utf-8")
    (run_dir / "t2_polygons.geojson").write_text(json.dumps(gj_t2, indent=2), encoding="utf-8")
    (run_dir / "gained.geojson").write_text(json.dumps(gj_gain, indent=2), encoding="utf-8")
    (run_dir / "lost.geojson").write_text(json.dumps(gj_lost, indent=2), encoding="utf-8")
    (run_dir / "polygons.geojson").write_text(json.dumps(gj_gain, indent=2), encoding="utf-8")

    georef = gj_t1["metadata"]["georeferenced"]
    t1_area_ha = gj_t1["metadata"]["total_area_ha"] or 0.0
    t2_area_ha = gj_t2["metadata"]["total_area_ha"] or 0.0
    gain_ha = gj_gain["metadata"]["total_area_ha"] or 0.0
    lost_ha = gj_lost["metadata"]["total_area_ha"] or 0.0

    t1_px = int(m1.sum())
    t2_px = int(m2.sum())
    gain_px = int(gained.sum())
    lost_px = int(lost.sum())

    if georef:
        net_ha = round(t2_area_ha - t1_area_ha, 4)
        pct_change = round(((t2_area_ha - t1_area_ha) / t1_area_ha) * 100.0, 2) if t1_area_ha > 0 else 0.0
    else:
        net_ha = None
        pct_change = round(((t2_px - t1_px) / t1_px) * 100.0, 2) if t1_px > 0 else 0.0

    duration = round(time.perf_counter() - t0, 3)
    temporal_summary = {
        "t1_dataset_id": t1_id,
        "t1_name": raw1["name"],
        "t1_date": raw1.get("acquisition_date"),
        "t2_dataset_id": t2_id,
        "t2_name": raw2["name"],
        "t2_date": raw2.get("acquisition_date"),
        "segmentation_model": sub_model_id,
        "checkpoint_id": res1["checkpoint"]["id"],
        "georeferenced": georef,
        "t1_area_ha": t1_area_ha if georef else None,
        "t2_area_ha": t2_area_ha if georef else None,
        "newly_detected_ha": gain_ha if georef else None,
        "removed_ha": lost_ha if georef else None,
        "net_change_ha": net_ha,
        "t1_pixels": t1_px,
        "t2_pixels": t2_px,
        "newly_detected_pixels": gain_px,
        "removed_pixels": lost_px,
        "net_change_pixels": t2_px - t1_px,
        "percentage_change": pct_change,
    }

    meta = {
        "run_id": run_id,
        "model_id": "temporal_change",
        "model_name": "Temporal Change Detection",
        "dataset_id": t2_id,
        "dataset_name": f"{raw1['name']} -> {raw2['name']}",
        "checkpoint_id": res1["checkpoint"]["id"],
        "device": res1["device"],
        "duration_sec": duration,
        "temporal": temporal_summary,
        "geospatial": {
            "georeferenced": georef,
            "source_crs": gj_t2["metadata"]["source_crs"],
            "output_crs": gj_t2["metadata"]["output_crs"],
            "area_calculation_method": gj_t2["metadata"]["area_calculation_method"],
            "polygon_count": gj_gain["metadata"]["polygon_count"] + gj_lost["metadata"]["polygon_count"],
            "predicted_mining_area_ha": t2_area_ha if georef else None,
            "predicted_mining_area_m2": gj_t2["metadata"]["total_area_m2"],
            "predicted_mining_pixels": t2_px,
            "total_pixels": int(m2.size),
            "mining_coverage_pct": round(100.0 * t2_px / max(int(m2.size), 1), 2),
        },
        "artifacts": {
            "t1_original_png": f"/api/intelligence/artifacts/{run_id}/t1_original.png",
            "t1_mask_png": f"/api/intelligence/artifacts/{run_id}/t1_mask.png",
            "t2_original_png": f"/api/intelligence/artifacts/{run_id}/t2_original.png",
            "t2_mask_png": f"/api/intelligence/artifacts/{run_id}/t2_mask.png",
            "temporal_diff_overlay_png": f"/api/intelligence/artifacts/{run_id}/temporal_diff_overlay.png",
            "original_png": f"/api/intelligence/artifacts/{run_id}/original.png",
            "mask_png": f"/api/intelligence/artifacts/{run_id}/mask_preview.png",
            "overlay_png": f"/api/intelligence/artifacts/{run_id}/overlay.png",
            "mask_tif": f"/api/intelligence/artifacts/{run_id}/mask.tif",
            "geojson": f"/api/intelligence/artifacts/{run_id}/gained.geojson",
            "t1_geojson": f"/api/intelligence/artifacts/{run_id}/t1_polygons.geojson",
            "t2_geojson": f"/api/intelligence/artifacts/{run_id}/t2_polygons.geojson",
            "gained_geojson": f"/api/intelligence/artifacts/{run_id}/gained.geojson",
            "lost_geojson": f"/api/intelligence/artifacts/{run_id}/lost.geojson",
            "metadata_json": f"/api/intelligence/artifacts/{run_id}/metadata.json",
            "report_md": f"/api/intelligence/artifacts/{run_id}/report.md",
        },
    }
    (run_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(
        f"# TERRASCAN AI — Temporal Change Report ({run_id})\n\n"
        f"- **T1:** {raw1['name']} ({raw1.get('acquisition_date')})\n"
        f"- **T2:** {raw2['name']} ({raw2.get('acquisition_date')})\n"
        f"- **Segmentation Model:** {sub_model_id} (`{res1['checkpoint']['id']}`)\n"
        f"- **Newly Detected:** {gain_px} px" + (f" ({gain_ha} ha)" if georef else "") + "\n"
        f"- **Removed:** {lost_px} px" + (f" ({lost_ha} ha)" if georef else "") + "\n"
        f"- **Net Change:** {pct_change}%\n",
        encoding="utf-8",
    )

    _save_run_state(run_dir, {
        **meta,
        "status": "Completed",
        "progress_pct": 100,
        "message": "Temporal change detection completed.",
    })


def _execute_run_worker(
    run_id: str,
    model_id: str,
    dataset_id: str,
    checkpoint_id: Optional[str],
    t1_id: Optional[str],
    t2_id: Optional[str],
    temporal_sub_model: str,
) -> None:
    t0 = time.perf_counter()
    run_dir = OUTPUTS_DIR / run_id

    if model_id == "temporal_change":
        _execute_temporal_run(
            run_id=run_id,
            run_dir=run_dir,
            t1_id=t1_id or dataset_id,
            t2_id=t2_id or dataset_id,
            sub_model_id=temporal_sub_model,
            checkpoint_id=checkpoint_id,
            t0=t0,
        )
        return

    _save_run_state(run_dir, {
        "run_id": run_id,
        "model_id": model_id,
        "dataset_id": dataset_id,
        "status": "Validating",
        "progress_pct": 25,
        "message": "Validating dataset compatibility and model checkpoint...",
    })

    raw = get_dataset_raw(dataset_id)
    if not raw:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": model_id,
            "dataset_id": dataset_id,
            "status": "Incompatible dataset",
            "progress_pct": 100,
            "error": f"Dataset '{dataset_id}' not found.",
        })
        return

    _save_run_state(run_dir, {
        "run_id": run_id,
        "model_id": model_id,
        "dataset_id": dataset_id,
        "status": "Processing",
        "progress_pct": 55,
        "message": f"Running {model_id} inference and geospatial post-processing...",
    })

    try:
        res = _infer_single_model(model_id, raw, checkpoint_id)
    except MissingCheckpointError as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": model_id,
            "dataset_id": dataset_id,
            "status": "Missing checkpoint",
            "progress_pct": 100,
            "error": str(exc),
        })
        return
    except IncompatibleDatasetError as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": model_id,
            "dataset_id": dataset_id,
            "status": "Incompatible dataset",
            "progress_pct": 100,
            "error": str(exc),
        })
        return
    except Exception as exc:
        _save_run_state(run_dir, {
            "run_id": run_id,
            "model_id": model_id,
            "dataset_id": dataset_id,
            "status": "Failed",
            "progress_pct": 100,
            "error": str(exc),
        })
        return

    duration = round(time.perf_counter() - t0, 3)
    model_names = {
        "unet_mineseg": "U-Net Mining Segmentation",
        "segformer_minesegsat": "SegFormer Mining Intelligence",
        "rf_verification": "Random Forest Land-Cover Verification",
    }

    artifacts = {
        "original_png": f"/api/intelligence/artifacts/{run_id}/original.png",
        "mask_png": f"/api/intelligence/artifacts/{run_id}/mask_preview.png",
        "overlay_png": f"/api/intelligence/artifacts/{run_id}/overlay.png",
        "confidence_png": f"/api/intelligence/artifacts/{run_id}/confidence.png" if res["prob_map"] is not None else None,
        "ground_truth_overlay_png": f"/api/intelligence/artifacts/{run_id}/ground_truth_overlay.png" if res["gt_mask"] is not None else None,
        "mask_tif": f"/api/intelligence/artifacts/{run_id}/mask.tif",
        "geojson": f"/api/intelligence/artifacts/{run_id}/polygons.geojson",
        "metadata_json": f"/api/intelligence/artifacts/{run_id}/metadata.json",
        "report_md": f"/api/intelligence/artifacts/{run_id}/report.md",
    }

    meta = generate_run_artifacts(
        run_dir=run_dir,
        image_arr=res["arr"],
        profile=res["profile"],
        mask=res["mask"],
        prob_map=res["prob_map"],
        gt_mask=res["gt_mask"],
        metadata={
            "run_id": run_id,
            "model_id": model_id,
            "model_name": model_names.get(model_id, model_id),
            "dataset_id": dataset_id,
            "dataset_name": raw["name"],
            "acquisition_date": raw.get("acquisition_date"),
            "checkpoint_id": res["checkpoint"]["id"],
            "checkpoint_metadata": {
                "filename": res["checkpoint"]["filename"],
                "size_bytes": res["checkpoint"]["size_bytes"],
                "trained_on": res["checkpoint"].get("trained_on"),
                "metrics": res["checkpoint"].get("metrics"),
            },
            "device": res["device"],
            "duration_sec": duration,
            "artifacts": artifacts,
        },
    )

    _save_run_state(run_dir, {
        **meta,
        "status": "Completed",
        "progress_pct": 100,
        "message": "Intelligence execution completed.",
    })


def start_intelligence_run(
    model_id: str,
    dataset_id: str,
    checkpoint_id: Optional[str] = None,
    t1_id: Optional[str] = None,
    t2_id: Optional[str] = None,
    temporal_sub_model: str = "rf_verification",
    sync: bool = False,
) -> dict:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    run_dir = OUTPUTS_DIR / run_id
    initial = {
        "run_id": run_id,
        "model_id": model_id,
        "dataset_id": dataset_id,
        "status": "Validating",
        "progress_pct": 10,
        "message": "Queued for execution...",
    }
    _save_run_state(run_dir, initial)

    if sync:
        _execute_run_worker(run_id, model_id, dataset_id, checkpoint_id, t1_id, t2_id, temporal_sub_model)
        return load_run_state(run_id) or initial

    EXECUTOR.submit(
        _execute_run_worker,
        run_id,
        model_id,
        dataset_id,
        checkpoint_id,
        t1_id,
        t2_id,
        temporal_sub_model,
    )
    return initial
