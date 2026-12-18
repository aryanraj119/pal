from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_ROOT / "data"
SAMPLES_DIR = DATA_DIR / "samples"
UPLOADS_DIR = DATA_DIR / "uploads"
CHECKPOINTS_DIR = BACKEND_ROOT / "checkpoints"
OUTPUTS_DIR = BACKEND_ROOT / "outputs"

for _d in (DATA_DIR, SAMPLES_DIR, UPLOADS_DIR, CHECKPOINTS_DIR, OUTPUTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXTENSIONS = {".tif", ".tiff", ".png", ".jpg", ".jpeg"}
ALLOWED_CHECKPOINT_EXTENSIONS = {".pth", ".pt", ".safetensors", ".joblib"}

REPOSITORY_AUDIT = [
    {
        "name": "zhu-xlab/mineseg",
        "url": "https://github.com/zhu-xlab/mineseg",
        "role": "U-Net Mining Segmentation (LAMES)",
        "architecture": "smp.Unet (ResNet-50 encoder)",
        "license": "Not specified in GitHub metadata (academic research repository)",
        "expected_channels": 3,
        "checkpoint_bundled": False,
        "integration_status": "Architecture & sample Sentinel-2/Hi-Res patches integrated; trained .pth checkpoint required for U-Net inference.",
    },
    {
        "name": "macdonaldezra/MineSegSAT",
        "url": "https://github.com/macdonaldezra/MineSegSAT",
        "role": "SegFormer Mining Intelligence",
        "architecture": "Hierarchical SegFormer (MiT encoder + MLP decoder)",
        "license": "MIT License",
        "expected_channels": 12,
        "checkpoint_bundled": False,
        "integration_status": "MIT-licensed pure-PyTorch SegFormer module integrated; trained .pth checkpoint required for SegFormer inference.",
    },
    {
        "name": "NVlabs/SegFormer",
        "url": "https://github.com/NVlabs/SegFormer",
        "role": "Official SegFormer Reference",
        "architecture": "SegFormer B0-B5 (MMSegmentation v0.13.0)",
        "license": "NVIDIA Source Code License (Non-commercial research/evaluation only)",
        "expected_channels": 3,
        "checkpoint_bundled": False,
        "integration_status": "Audited only; excluded from direct code copy due to non-commercial license and legacy mmseg/PyTorch 1.7 requirements.",
    },
    {
        "name": "torchgeo/torchgeo",
        "url": "https://github.com/torchgeo/torchgeo",
        "role": "Geospatial Dataset & Backbone Reference",
        "architecture": "Geospatial datasets, samplers, and pre-trained EO backbones",
        "license": "MIT License (third-party weights carry upstream licenses)",
        "expected_channels": None,
        "checkpoint_bundled": False,
        "integration_status": "Audited; rasterio + pyproj + shapely geospatial stack implemented directly without extra TorchGeo overhead.",
    },
    {
        "name": "karnamyaswanth/Satellite-Image-Change-Detection",
        "url": "https://github.com/karnamyaswanth/Satellite-Image-Change-Detection",
        "role": "Bi-Temporal Satellite Change Detection",
        "architecture": "Siamese U-Net (TensorFlow/Keras, RGB T1/T2)",
        "license": "Not specified in GitHub metadata",
        "expected_channels": 3,
        "checkpoint_bundled": False,
        "integration_status": "Audited; temporal comparison implemented in shared PyTorch/geospatial pipeline with strict CRS & bounds alignment gating.",
    },
]
