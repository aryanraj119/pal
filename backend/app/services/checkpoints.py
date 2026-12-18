import json
from pathlib import Path
from typing import Optional
import joblib
import torch

from app.config import ALLOWED_CHECKPOINT_EXTENSIONS, CHECKPOINTS_DIR


def _meta_path(ckpt_path: Path) -> Path:
    return ckpt_path.with_suffix(ckpt_path.suffix + ".meta.json")


def _inspect_torch_checkpoint(ckpt_path: Path) -> dict:
    info = {
        "format": ckpt_path.suffix.lower(),
        "loadable": False,
        "in_channels": None,
        "num_classes": None,
        "keys_count": 0,
        "error": None,
    }
    try:
        payload = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        state = payload.get("state_dict", payload) if isinstance(payload, dict) else None
        if not isinstance(state, dict):
            info["error"] = "Checkpoint does not contain a PyTorch state_dict dictionary."
            return info
        # Strip DataParallel 'module.' prefix if present
        clean = {k.replace("module.", ""): v for k, v in state.items() if hasattr(v, "shape")}
        info["keys_count"] = len(clean)
        info["loadable"] = len(clean) > 0

        for k, tensor in clean.items():
            if "conv1.weight" in k or "patch_embed1.proj.weight" in k or "encoder.block1" in k:
                if tensor.ndim == 4:
                    info["in_channels"] = int(tensor.shape[1])
                    break
        for k in reversed(list(clean.keys())):
            if "segmentation_head" in k and k.endswith(".weight") and clean[k].ndim == 4:
                info["num_classes"] = int(clean[k].shape[0])
                break
            if "classifier.weight" in k and clean[k].ndim == 4:
                info["num_classes"] = int(clean[k].shape[0])
                break
    except Exception as exc:
        info["error"] = str(exc)
    return info


def _inspect_joblib_checkpoint(ckpt_path: Path) -> dict:
    info = {
        "format": ".joblib",
        "loadable": False,
        "n_features": None,
        "n_estimators": None,
        "classes": None,
        "error": None,
    }
    try:
        bundle = joblib.load(ckpt_path)
        model = bundle["model"] if isinstance(bundle, dict) and "model" in bundle else bundle
        info["loadable"] = hasattr(model, "predict") and hasattr(model, "predict_proba")
        info["n_features"] = getattr(model, "n_features_in_", None)
        info["n_estimators"] = getattr(model, "n_estimators", None)
        classes = getattr(model, "classes_", None)
        if classes is not None:
            info["classes"] = [int(c) for c in classes]
    except Exception as exc:
        info["error"] = str(exc)
    return info


def inspect_checkpoint(ckpt_path: Path) -> dict:
    meta_file = _meta_path(ckpt_path)
    meta = {}
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    suffix = ckpt_path.suffix.lower()
    if suffix == ".joblib":
        inspected = _inspect_joblib_checkpoint(ckpt_path)
    else:
        inspected = _inspect_torch_checkpoint(ckpt_path)

    model_id = meta.get("model_id")
    if not model_id:
        low = ckpt_path.name.lower()
        if "segformer" in low:
            model_id = "segformer_minesegsat"
        elif "unet" in low or "mineseg" in low:
            model_id = "unet_mineseg"
        elif suffix == ".joblib" or "rf" in low:
            model_id = "rf_verification"
        else:
            model_id = "unassigned"

    return {
        "id": ckpt_path.name,
        "filename": ckpt_path.name,
        "name": meta.get("name", ckpt_path.stem),
        "model_id": model_id,
        "path": str(ckpt_path),
        "size_bytes": ckpt_path.stat().st_size,
        "in_channels": meta.get("in_channels") or inspected.get("in_channels"),
        "num_classes": meta.get("num_classes") or inspected.get("num_classes"),
        "trained_on": meta.get("trained_on"),
        "metrics": meta.get("metrics"),
        "description": meta.get("description", ""),
        "inspected": inspected,
    }


def list_checkpoints(model_id: Optional[str] = None) -> list[dict]:
    items = []
    for p in sorted(CHECKPOINTS_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in ALLOWED_CHECKPOINT_EXTENSIONS:
            rec = inspect_checkpoint(p)
            if model_id is None or rec["model_id"] == model_id:
                items.append(rec)
    return items


def get_checkpoint(checkpoint_id: str) -> Optional[dict]:
    if not checkpoint_id:
        return None
    target = CHECKPOINTS_DIR / Path(checkpoint_id).name
    if not target.exists() or not target.is_file():
        return None
    return inspect_checkpoint(target)


def save_uploaded_checkpoint(
    filename: str,
    content: bytes,
    model_id: str,
    name: Optional[str] = None,
    in_channels: Optional[int] = None,
    num_classes: Optional[int] = None,
    description: str = "",
) -> dict:
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_CHECKPOINT_EXTENSIONS:
        raise ValueError(f"Unsupported checkpoint extension '{ext}'. Allowed: {sorted(ALLOWED_CHECKPOINT_EXTENSIONS)}")

    dest = CHECKPOINTS_DIR / safe_name
    dest.write_bytes(content)

    inspected = _inspect_joblib_checkpoint(dest) if ext == ".joblib" else _inspect_torch_checkpoint(dest)
    if not inspected.get("loadable"):
        dest.unlink(missing_ok=True)
        raise ValueError(f"Uploaded checkpoint could not be loaded: {inspected.get('error')}")

    meta = {
        "name": (name or "").strip() or Path(safe_name).stem,
        "model_id": model_id,
        "in_channels": in_channels or inspected.get("in_channels"),
        "num_classes": num_classes or inspected.get("num_classes"),
        "description": description.strip(),
    }
    _meta_path(dest).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return inspect_checkpoint(dest)


def write_checkpoint_metadata(ckpt_path: Path, meta: dict) -> None:
    _meta_path(ckpt_path).write_text(json.dumps(meta, indent=2), encoding="utf-8")
