import os
from importlib import metadata
import torch
from app.config import REPOSITORY_AUDIT


def _pkg_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def get_environment_status() -> dict:
    cuda_available = bool(torch.cuda.is_available())
    device_name = "CPU"
    if cuda_available:
        try:
            device_name = torch.cuda.get_device_name(0)
        except Exception:
            device_name = "CUDA GPU"

    return {
        "compute": {
            "device": "cuda" if cuda_available else "cpu",
            "cuda_available": cuda_available,
            "gpu_name": device_name if cuda_available else None,
            "label": f"GPU ({device_name})" if cuda_available else f"CPU ({os.cpu_count() or 1} cores, PyTorch {torch.__version__})",
            "cpu_count": os.cpu_count() or 1,
        },
        "packages": {
            "torch": torch.__version__,
            "timm": _pkg_version("timm"),
            "segmentation_models_pytorch": _pkg_version("segmentation-models-pytorch"),
            "rasterio": _pkg_version("rasterio"),
            "scikit_learn": _pkg_version("scikit-learn"),
            "shapely": _pkg_version("shapely"),
            "pyproj": _pkg_version("pyproj"),
            "fastapi": _pkg_version("fastapi"),
        },
        "cesium_present": False,
        "cesium_note": "No CesiumJS globe is installed in this repository; GeoJSON polygons are generated in EPSG:4326 and rendered in the built-in spatial viewer.",
        "repositories": REPOSITORY_AUDIT,
    }
