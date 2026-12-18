from pathlib import Path
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.config import OUTPUTS_DIR
from app.services.checkpoints import list_checkpoints, save_uploaded_checkpoint
from app.services.datasets import (
    get_dataset_inspection,
    list_datasets,
    render_dataset_preview_png,
    save_uploaded_dataset,
    validate_temporal_alignment,
)
from app.services.environment import get_environment_status
from app.services.map_registry import get_layer_geojson, get_map_overview, search_map_sites
from app.services.inference import (
    IncompatibleDatasetError,
    get_models_catalog,
    list_runs,
    load_run_state,
    start_intelligence_run,
    train_rf_checkpoint,
)

app = FastAPI(
    title="TERRASCAN AI — Mining Intelligence Engine",
    version="0.1.0",
    description="Shared geospatial segmentation, temporal change detection, and verification backend.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunIntelligenceRequest(BaseModel):
    model_id: str
    dataset_id: str
    checkpoint_id: Optional[str] = None
    t1_id: Optional[str] = None
    t2_id: Optional[str] = None
    temporal_sub_model: str = "rf_verification"


class TrainRFRequest(BaseModel):
    dataset_id: str
    checkpoint_filename: str = "rf_mineseg_verifier.joblib"
    n_estimators: int = 80


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "terrascan-mining-intelligence"}


@app.get("/api/environment")
def environment():
    return get_environment_status()


@app.get("/api/datasets")
def datasets():
    return {"datasets": list_datasets()}


@app.get("/api/datasets/{dataset_id}")
def dataset_detail(dataset_id: str):
    info = get_dataset_inspection(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return info


@app.get("/api/datasets/{dataset_id}/preview")
def dataset_preview(dataset_id: str):
    png = render_dataset_preview_png(dataset_id)
    if png is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return Response(content=png, media_type="image/png")


@app.post("/api/datasets/upload")
async def upload_dataset(
    image: UploadFile = File(...),
    mask: Optional[UploadFile] = File(None),
    name: str = Form(""),
    acquisition_date: str = Form(""),
    sensor: str = Form("Optical Satellite"),
):
    img_bytes = await image.read()
    msk_bytes = await mask.read() if mask is not None else None
    try:
        rec = save_uploaded_dataset(
            image_filename=image.filename or "upload.tif",
            image_bytes=img_bytes,
            name=name,
            acquisition_date=acquisition_date,
            sensor=sensor,
            mask_filename=mask.filename if mask is not None else None,
            mask_bytes=msk_bytes,
        )
        return {"dataset": rec}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/datasets/temporal/check")
def temporal_check(t1_id: str, t2_id: str):
    return validate_temporal_alignment(t1_id, t2_id)


@app.get("/api/checkpoints")
def checkpoints(model_id: Optional[str] = None):
    return {"checkpoints": list_checkpoints(model_id=model_id)}


@app.post("/api/checkpoints/upload")
async def upload_checkpoint(
    file: UploadFile = File(...),
    model_id: str = Form(...),
    name: str = Form(""),
    in_channels: Optional[int] = Form(None),
    num_classes: Optional[int] = Form(None),
    description: str = Form(""),
):
    content = await file.read()
    try:
        rec = save_uploaded_checkpoint(
            filename=file.filename or "checkpoint.pth",
            content=content,
            model_id=model_id,
            name=name,
            in_channels=in_channels,
            num_classes=num_classes,
            description=description,
        )
        return {"checkpoint": rec}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/models")
def models(
    dataset_id: Optional[str] = None,
    t1_id: Optional[str] = None,
    t2_id: Optional[str] = None,
):
    return {"models": get_models_catalog(dataset_id=dataset_id, t1_id=t1_id, t2_id=t2_id)}


@app.post("/api/models/rf/train")
def train_rf(req: TrainRFRequest):
    try:
        ckpt = train_rf_checkpoint(
            dataset_id=req.dataset_id,
            checkpoint_filename=req.checkpoint_filename,
            n_estimators=req.n_estimators,
        )
        return {"checkpoint": ckpt}
    except (ValueError, IncompatibleDatasetError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/intelligence/run")
def run_intelligence(req: RunIntelligenceRequest):
    state = start_intelligence_run(
        model_id=req.model_id,
        dataset_id=req.dataset_id,
        checkpoint_id=req.checkpoint_id,
        t1_id=req.t1_id,
        t2_id=req.t2_id,
        temporal_sub_model=req.temporal_sub_model,
    )
    return state


@app.get("/api/intelligence/runs")
def get_runs():
    return {"runs": list_runs()}


@app.get("/api/intelligence/runs/{run_id}")
def get_run(run_id: str):
    state = load_run_state(run_id)
    if not state:
        raise HTTPException(status_code=404, detail="Run not found.")
    return state


@app.get("/api/intelligence/artifacts/{run_id}/{filename}")
def get_artifact(run_id: str, filename: str):
    safe_run = Path(run_id).name
    safe_file = Path(filename).name
    target = OUTPUTS_DIR / safe_run / safe_file
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found.")

    media_types = {
        ".png": "image/png",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
        ".geojson": "application/geo+json",
        ".json": "application/json",
        ".md": "text/markdown",
    }
    media = media_types.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(target, media_type=media, filename=safe_file)


@app.get("/api/map/overview")
def map_overview():
    return get_map_overview()


@app.get("/api/map/layers/{layer_id}")
def map_layer(layer_id: str):
    gj = get_layer_geojson(layer_id)
    if gj is None:
        raise HTTPException(status_code=404, detail="Map layer not found or unavailable.")
    return gj


@app.get("/api/map/sites")
def map_sites(q: str = "", limit: int = 30):
    return {"sites": search_map_sites(query=q, limit=min(max(limit, 1), 100))}
