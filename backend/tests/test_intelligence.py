import json
from pathlib import Path
from fastapi.testclient import TestClient
import numpy as np
import pytest
import segmentation_models_pytorch as smp
import torch

from app.main import app
from app.models_arch.segformer import SegFormer
from app.services.checkpoints import save_uploaded_checkpoint
from app.services.inference import start_intelligence_run, train_rf_checkpoint

client = TestClient(app)


def test_health_and_environment():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    env = client.get("/api/environment").json()
    assert "compute" in env
    assert "packages" in env
    assert env["packages"]["rasterio"] is not None
    assert env["packages"]["segmentation_models_pytorch"] is not None
    assert len(env["repositories"]) == 5


def test_dataset_inspection_and_temporal_alignment():
    r = client.get("/api/datasets")
    assert r.status_code == 200
    ds_list = r.json()["datasets"]
    ids = {d["id"] for d in ds_list}
    assert "mineseg_s2_patch" in ids
    assert "mineseg_hires_patch" in ids

    s2 = client.get("/api/datasets/mineseg_s2_patch").json()
    assert s2["georeferenced"] is True
    assert s2["width"] == 256 and s2["height"] == 256
    assert s2["has_annotations"] is True

    # Misaligned pair: EPSG:3857 256x256 vs unprojected 255x255
    mis = client.get("/api/datasets/temporal/check?t1_id=mineseg_s2_patch&t2_id=mineseg_hires_patch").json()
    assert mis["aligned"] is False
    assert len(mis["reasons"]) >= 2

    # Aligned pair
    ok = client.get("/api/datasets/temporal/check?t1_id=mineseg_s2_patch&t2_id=mineseg_s2_patch").json()
    assert ok["aligned"] is True


def test_missing_checkpoint_gating_for_unet_and_segformer():
    res_unet = start_intelligence_run("unet_mineseg", "mineseg_s2_patch", sync=True)
    assert res_unet["status"] == "Missing checkpoint"

    res_seg = start_intelligence_run("segformer_minesegsat", "mineseg_s2_patch", sync=True)
    assert res_seg["status"] == "Missing checkpoint"


def test_rf_training_inference_and_geospatial_outputs():
    ckpt = train_rf_checkpoint("mineseg_s2_patch", "rf_mineseg_verifier.joblib", n_estimators=40)
    assert ckpt["inspected"]["loadable"] is True

    res = start_intelligence_run("rf_verification", "mineseg_s2_patch", checkpoint_id=ckpt["id"], sync=True)
    assert res["status"] == "Completed", res
    geo = res["geospatial"]
    assert geo["georeferenced"] is True
    assert geo["output_crs"] == "EPSG:4326"
    assert "Geodesic" in geo["area_calculation_method"]
    assert geo["predicted_mining_area_ha"] is not None
    assert geo["predicted_mining_area_ha"] > 0
    assert res["confidence_metrics"] is not None
    assert res["ground_truth_evaluation"] is not None

    gj = client.get(res["artifacts"]["geojson"]).json()
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) == geo["polygon_count"]

    tif = client.get(res["artifacts"]["mask_tif"])
    assert tif.status_code == 200
    assert len(tif.content) > 100


def test_temporal_change_aligned_and_incompatible():
    bad = start_intelligence_run(
        "temporal_change",
        "mineseg_s2_patch",
        t1_id="mineseg_s2_patch",
        t2_id="mineseg_hires_patch",
        sync=True,
    )
    assert bad["status"] == "Incompatible dataset"

    try:
        good = start_intelligence_run(
            "temporal_change",
            "mineseg_s2_patch",
            t1_id="mineseg_s2_patch",
            t2_id="mineseg_s2_patch",
            temporal_sub_model="rf_verification",
            sync=True,
        )
        assert good["status"] == "Completed", good
        assert good["temporal"]["percentage_change"] == 0.0
        assert good["temporal"]["net_change_ha"] == 0.0
    finally:
        import shutil
        if "good" in locals() and good.get("run_id"):
            shutil.rmtree(Path("pal/backend/outputs") / good["run_id"], ignore_errors=True)
            shutil.rmtree(Path("outputs") / good["run_id"], ignore_errors=True)


def test_torch_unet_and_segformer_execution_with_valid_checkpoint(tmp_path: Path):
    # Verify real PyTorch execution path when a valid checkpoint is provided, then clean up
    unet = smp.Unet(encoder_name="resnet50", encoder_weights=None, in_channels=3, classes=2)
    unet_file = tmp_path / "test_unet.pth"
    torch.save(unet.state_dict(), unet_file)
    saved_u = save_uploaded_checkpoint(
        "test_unet.pth",
        unet_file.read_bytes(),
        model_id="unet_mineseg",
        name="Test U-Net",
        in_channels=3,
        num_classes=2,
    )
    try:
        res_u = start_intelligence_run("unet_mineseg", "mineseg_s2_patch", checkpoint_id=saved_u["id"], sync=True)
        assert res_u["status"] == "Completed", res_u
        assert res_u["geospatial"]["georeferenced"] is True
    finally:
        import shutil
        Path(saved_u["path"]).unlink(missing_ok=True)
        Path(saved_u["path"] + ".meta.json").unlink(missing_ok=True)
        if "res_u" in locals() and res_u.get("run_id"):
            shutil.rmtree(Path("pal/backend/outputs") / res_u["run_id"], ignore_errors=True)
            shutil.rmtree(Path("outputs") / res_u["run_id"], ignore_errors=True)

    seg_std = SegFormer(in_channels=3, num_classes=1)
    seg_file = tmp_path / "test_segformer.pth"
    torch.save(seg_std.state_dict(), seg_file)
    saved_s = save_uploaded_checkpoint(
        "test_segformer.pth",
        seg_file.read_bytes(),
        model_id="segformer_minesegsat",
        name="Test SegFormer",
        in_channels=3,
        num_classes=1,
    )
    try:
        res_s = start_intelligence_run("segformer_minesegsat", "mineseg_s2_patch", checkpoint_id=saved_s["id"], sync=True)
        assert res_s["status"] == "Completed", res_s
        assert res_s["geospatial"]["output_crs"] == "EPSG:4326"
    finally:
        import shutil
        Path(saved_s["path"]).unlink(missing_ok=True)
        Path(saved_s["path"] + ".meta.json").unlink(missing_ok=True)
        if "res_s" in locals() and res_s.get("run_id"):
            shutil.rmtree(Path("pal/backend/outputs") / res_s["run_id"], ignore_errors=True)
            shutil.rmtree(Path("outputs") / res_s["run_id"], ignore_errors=True)


def test_map_overview_layers_and_sites():
    ov = client.get("/api/map/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert len(data["layers"]) == 13
    by_id = {l["id"]: l for l in data["layers"]}
    assert by_id["mineseg_boundaries"]["available"] is True
    assert by_id["mineseg_boundaries"]["feature_count"] == 1515
    assert by_id["mineseg_annotations"]["available"] is True
    assert by_id["torchgeo_footprints"]["available"] is True
    assert by_id["historical_mining_regions"]["available"] is True
    assert by_id["india_maus_v2_boundaries"]["available"] is True
    assert by_id["india_maus_v2_boundaries"]["feature_count"] == 1204
    assert by_id["india_maus_v1_boundaries"]["available"] is True
    assert by_id["india_sentinel2_footprints"]["available"] is True
    assert by_id["validated_mining_expansion"]["available"] is True
    # Honest unavailability for missing checkpoints / unprojected LEVIR-CD
    assert by_id["minesegsat_annotations"]["available"] is False
    assert by_id["siamese_change_masks"]["available"] is False

    # Verify GeoJSON layer endpoints
    b_gj = client.get("/api/map/layers/mineseg_boundaries").json()
    assert b_gj["type"] == "FeatureCollection"
    assert len(b_gj["features"]) == 1515
    assert "area_ha" in b_gj["features"][0]["properties"]

    tg_gj = client.get("/api/map/layers/torchgeo_footprints").json()
    assert len(tg_gj["features"]) == 4

    # Verify mining site search
    sites = client.get("/api/map/sites?q=Invierno").json()["sites"]
    assert len(sites) >= 1
    assert "Invierno" in sites[0]["site_name"]
