from pathlib import Path
from typing import Tuple
import numpy as np
from PIL import Image
import rasterio
from scipy.ndimage import sobel, uniform_filter


def load_image_array(image_path: Path) -> Tuple[np.ndarray, dict]:
    """Load an image (GeoTIFF or PNG/JPG) as (H, W, C) uint8/float32 array plus raster profile."""
    suffix = image_path.suffix.lower()
    if suffix in (".tif", ".tiff"):
        with rasterio.open(image_path) as src:
            data = src.read()  # (C, H, W)
            profile = dict(src.profile)
            # Drop alpha band if RGBA 4-band TCI image where band 4 is alpha
            arr = np.transpose(data, (1, 2, 0))
            return arr, profile
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img)
    profile = {
        "driver": "PNG",
        "width": arr.shape[1],
        "height": arr.shape[0],
        "count": arr.shape[2],
        "dtype": str(arr.dtype),
        "crs": None,
        "transform": None,
    }
    return arr, profile


def load_mask_array(mask_path: Path) -> np.ndarray:
    """Load a binary/label mask as 2D integer array (H, W)."""
    suffix = mask_path.suffix.lower()
    if suffix in (".tif", ".tiff"):
        with rasterio.open(mask_path) as src:
            data = src.read(1)
            return (data > 0).astype(np.uint8)
    img = Image.open(mask_path).convert("L")
    arr = np.asarray(img)
    return (arr > 127).astype(np.uint8) if arr.max() > 1 else (arr > 0).astype(np.uint8)


def extract_rgb_for_preview(arr: np.ndarray) -> np.ndarray:
    """Convert (H, W, C) imagery into displayable uint8 RGB (H, W, 3)."""
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    if arr.shape[2] >= 3:
        rgb = arr[:, :, :3].astype(np.float32)
    else:
        rgb = np.repeat(arr[:, :, :1].astype(np.float32), 3, axis=2)

    if arr.dtype != np.uint8 or rgb.max() > 255.0:
        hi = float(np.percentile(rgb, 99.0)) if rgb.size else 1.0
        lo = float(np.percentile(rgb, 1.0)) if rgb.size else 0.0
        denom = max(hi - lo, 1e-6)
        rgb = np.clip((rgb - lo) / denom, 0.0, 1.0) * 255.0
    return np.clip(rgb, 0, 255).astype(np.uint8)


def prepare_torch_tensor(arr: np.ndarray, expected_channels: int) -> Tuple[np.ndarray, Tuple[int, int]]:
    """Prepare normalized (1, C, H_pad, W_pad) float32 tensor array padded to multiple of 32."""
    h, w, c = arr.shape
    if expected_channels == 3 and c >= 3:
        selected = arr[:, :, :3].astype(np.float32)
    elif c == expected_channels:
        selected = arr.astype(np.float32)
    elif expected_channels == 4 and c == 4:
        selected = arr.astype(np.float32)
    else:
        raise ValueError(
            f"Incompatible channel count: model expects {expected_channels} channels, dataset has {c}."
        )

    if selected.max() > 1.0:
        scale = 255.0 if arr.dtype == np.uint8 else max(float(selected.max()), 1.0)
        selected = selected / scale

    pad_h = (32 - h % 32) % 32
    pad_w = (32 - w % 32) % 32
    if pad_h or pad_w:
        selected = np.pad(selected, ((0, pad_h), (0, pad_w), (0, 0)), mode="reflect")

    chw = np.transpose(selected, (2, 0, 1))[None, ...]
    return chw.astype(np.float32), (h, w)


RF_FEATURE_NAMES = [
    "Red",
    "Green",
    "Blue",
    "Brightness",
    "ExG (Excess Green)",
    "VARI",
    "NGRDI",
    "Red/Green Ratio",
    "Red/Blue Ratio",
    "Local Mean 5x5",
    "Local Std 5x5",
    "Edge Magnitude",
]


def extract_rf_features(arr: np.ndarray) -> Tuple[np.ndarray, list[str]]:
    """
    Extract spectral, vegetation-proxy, and texture features per pixel for Random Forest.
    Supports 3+ channel RGB/TCI imagery (and includes NIR/SWIR indices if >= 6 bands).
    """
    rgb = extract_rgb_for_preview(arr).astype(np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    eps = 1e-5

    brightness = (r + g + b) / 3.0
    exg = 2.0 * g - r - b
    vari = (g - r) / (g + r - b + eps)
    vari = np.clip(vari, -5.0, 5.0)
    ngrdi = (g - r) / (g + r + eps)
    rg_ratio = np.clip(r / (g + eps), 0.0, 10.0)
    rb_ratio = np.clip(r / (b + eps), 0.0, 10.0)

    local_mean = uniform_filter(brightness, size=5)
    local_sq_mean = uniform_filter(brightness**2, size=5)
    local_std = np.sqrt(np.maximum(local_sq_mean - local_mean**2, 0.0))

    gx = sobel(brightness, axis=0)
    gy = sobel(brightness, axis=1)
    edge_mag = np.hypot(gx, gy)

    feats = [
        r,
        g,
        b,
        brightness,
        exg,
        vari,
        ngrdi,
        rg_ratio,
        rb_ratio,
        local_mean,
        local_std,
        edge_mag,
    ]
    names = list(RF_FEATURE_NAMES)

    # Note: 4-band TCI GeoTIFFs have an alpha band at index 3 (all 255), not NIR.
    # Only compute true NIR indices when >= 6 spectral bands are present.
    if arr.shape[2] >= 6:
        nir = arr[:, :, 3].astype(np.float32)
        if nir.max() > 1.0:
            nir = nir / max(float(nir.max()), 1.0)
        ndvi = (nir - r) / (nir + r + eps)
        ndwi = (g - nir) / (g + nir + eps)
        feats.extend([nir, ndvi, ndwi])
        names.extend(["NIR", "NDVI", "NDWI"])

    stacked = np.stack(feats, axis=-1)
    h, w, f = stacked.shape
    return stacked.reshape(h * w, f).astype(np.float32), names
