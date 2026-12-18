import React, { useCallback, useEffect, useMemo, useState } from "react";
import "../../styles/models-control-center.css";
import {
  CheckpointInfo,
  DatasetInfo,
  EnvironmentStatus,
  intelligenceApi,
  IntelligenceRun,
  ModelCatalogItem,
} from "../../services/intelligenceApi";
import { SpatialGeoJsonViewer } from "./SpatialGeoJsonViewer";

function readinessBadgeClass(status: string): string {
  const s = status.toLowerCase();
  if (s === "ready" || s === "completed") return "mcc-badge is-ready";
  if (s === "validating" || s === "processing") return "mcc-badge is-accent";
  if (s.includes("missing")) return "mcc-badge is-warn";
  if (s.includes("incompatible") || s.includes("failed")) return "mcc-badge is-error";
  return "mcc-badge";
}

export const ModelsControlCenter: React.FC = () => {
  const [env, setEnv] = useState<EnvironmentStatus | null>(null);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [checkpoints, setCheckpoints] = useState<CheckpointInfo[]>([]);
  const [models, setModels] = useState<ModelCatalogItem[]>([]);
  const [runs, setRuns] = useState<IntelligenceRun[]>([]);

  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [t1Id, setT1Id] = useState<string>("");
  const [t2Id, setT2Id] = useState<string>("");
  const [selectedModelId, setSelectedModelId] = useState<string>("rf_verification");
  const [selectedCheckpointId, setSelectedCheckpointId] = useState<string>("");
  const [temporalSubModel, setTemporalSubModel] = useState<string>("rf_verification");

  const [activeRun, setActiveRun] = useState<IntelligenceRun | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Dataset upload form state
  const [uploadName, setUploadName] = useState("");
  const [uploadDate, setUploadDate] = useState("2024-05-10");
  const [uploadSensor, setUploadSensor] = useState("Sentinel-2 GeoTIFF");
  const [uploadImageFile, setUploadImageFile] = useState<File | null>(null);
  const [uploadMaskFile, setUploadMaskFile] = useState<File | null>(null);

  // Checkpoint upload form state
  const [ckptModelId, setCkptModelId] = useState("unet_mineseg");
  const [ckptName, setCkptName] = useState("");
  const [ckptChannels, setCkptChannels] = useState("3");
  const [ckptClasses, setCkptClasses] = useState("2");
  const [ckptFile, setCkptFile] = useState<File | null>(null);

  const refreshAll = useCallback(async (dsOverride?: string, t1Override?: string, t2Override?: string) => {
    try {
      setBackendError(null);
      const [envRes, dsRes, ckRes, runsRes] = await Promise.all([
        intelligenceApi.getEnvironment(),
        intelligenceApi.getDatasets(),
        intelligenceApi.getCheckpoints(),
        intelligenceApi.getRuns(),
      ]);
      setEnv(envRes);
      setDatasets(dsRes.datasets);
      setCheckpoints(ckRes.checkpoints);
      setRuns(runsRes.runs);

      const firstDs = dsOverride || selectedDatasetId || dsRes.datasets[0]?.id || "";
      const firstT1 = t1Override || t1Id || dsRes.datasets[0]?.id || "";
      const firstT2 = t2Override || t2Id || dsRes.datasets[1]?.id || dsRes.datasets[0]?.id || "";
      if (!selectedDatasetId && firstDs) setSelectedDatasetId(firstDs);
      if (!t1Id && firstT1) setT1Id(firstT1);
      if (!t2Id && firstT2) setT2Id(firstT2);

      if (firstDs) {
        const modRes = await intelligenceApi.getModels(firstDs, firstT1, firstT2);
        setModels(modRes.models);
      }
    } catch (err: unknown) {
      setBackendError(
        err instanceof Error
          ? `Backend unavailable (${err.message}). Ensure FastAPI is running on port 8010.`
          : "Backend unavailable."
      );
    }
  }, [selectedDatasetId, t1Id, t2Id]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (!selectedDatasetId) return;
    intelligenceApi
      .getModels(selectedDatasetId, t1Id || selectedDatasetId, t2Id || selectedDatasetId)
      .then((res) => setModels(res.models))
      .catch(() => {});
  }, [selectedDatasetId, t1Id, t2Id, checkpoints.length]);

  // Keep checkpoint dropdown synced to selected model
  const modelCheckpoints = useMemo(() => {
    const targetModel = selectedModelId === "temporal_change" ? temporalSubModel : selectedModelId;
    return checkpoints.filter((c) => c.model_id === targetModel);
  }, [checkpoints, selectedModelId, temporalSubModel]);

  useEffect(() => {
    if (modelCheckpoints.length > 0) {
      if (!modelCheckpoints.some((c) => c.id === selectedCheckpointId)) {
        setSelectedCheckpointId(modelCheckpoints[0].id);
      }
    } else {
      setSelectedCheckpointId("");
    }
  }, [modelCheckpoints, selectedCheckpointId]);

  // Poll active run while Validating or Processing
  useEffect(() => {
    if (!activeRun) return;
    if (activeRun.status !== "Validating" && activeRun.status !== "Processing") return;

    const timer = window.setInterval(async () => {
      try {
        const updated = await intelligenceApi.getRun(activeRun.run_id);
        setActiveRun(updated);
        if (updated.status !== "Validating" && updated.status !== "Processing") {
          window.clearInterval(timer);
          intelligenceApi.getRuns().then((r) => setRuns(r.runs)).catch(() => {});
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 650);

    return () => window.clearInterval(timer);
  }, [activeRun]);

  const selectedDataset = useMemo(
    () => datasets.find((d) => d.id === selectedDatasetId) || null,
    [datasets, selectedDatasetId]
  );

  const selectedModel = useMemo(
    () => models.find((m) => m.id === selectedModelId) || null,
    [models, selectedModelId]
  );

  const handleRunIntelligence = async () => {
    if (!selectedDatasetId) return;
    setBackendError(null);
    try {
      const started = await intelligenceApi.runIntelligence({
        model_id: selectedModelId,
        dataset_id: selectedDatasetId,
        checkpoint_id: selectedCheckpointId || null,
        t1_id: t1Id || selectedDatasetId,
        t2_id: t2Id || selectedDatasetId,
        temporal_sub_model: temporalSubModel,
      });
      setActiveRun(started);
    } catch (err: unknown) {
      setBackendError(err instanceof Error ? err.message : "Failed to launch intelligence run.");
    }
  };

  const handleDatasetUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadImageFile) return;
    setBusyAction("Uploading & inspecting dataset...");
    setBackendError(null);
    try {
      const fd = new FormData();
      fd.append("image", uploadImageFile);
      if (uploadMaskFile) fd.append("mask", uploadMaskFile);
      fd.append("name", uploadName || uploadImageFile.name);
      fd.append("acquisition_date", uploadDate);
      fd.append("sensor", uploadSensor);
      const res = await intelligenceApi.uploadDataset(fd);
      setUploadImageFile(null);
      setUploadMaskFile(null);
      setUploadName("");
      setSelectedDatasetId(res.dataset.id);
      await refreshAll(res.dataset.id, t1Id || res.dataset.id, res.dataset.id);
    } catch (err: unknown) {
      setBackendError(err instanceof Error ? err.message : "Dataset upload failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleCheckpointUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ckptFile) return;
    setBusyAction("Validating & registering checkpoint...");
    setBackendError(null);
    try {
      const fd = new FormData();
      fd.append("file", ckptFile);
      fd.append("model_id", ckptModelId);
      fd.append("name", ckptName || ckptFile.name);
      if (ckptChannels) fd.append("in_channels", ckptChannels);
      if (ckptClasses) fd.append("num_classes", ckptClasses);
      const res = await intelligenceApi.uploadCheckpoint(fd);
      setCkptFile(null);
      setCkptName("");
      setSelectedModelId(ckptModelId);
      setSelectedCheckpointId(res.checkpoint.id);
      await refreshAll();
    } catch (err: unknown) {
      setBackendError(err instanceof Error ? err.message : "Checkpoint validation failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleTrainRF = async () => {
    if (!selectedDatasetId) return;
    setBusyAction("Training Random Forest on annotated dataset...");
    setBackendError(null);
    try {
      const res = await intelligenceApi.trainRandomForest(selectedDatasetId);
      setSelectedModelId("rf_verification");
      setSelectedCheckpointId(res.checkpoint.id);
      await refreshAll();
    } catch (err: unknown) {
      setBackendError(err instanceof Error ? err.message : "Random Forest training failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const completedSingleRuns = useMemo(() => {
    const byModel = new Map<string, IntelligenceRun>();
    for (const r of runs) {
      if (r.status === "Completed" && !byModel.has(r.model_id)) {
        byModel.set(r.model_id, r);
      }
    }
    return Array.from(byModel.values());
  }, [runs]);

  const latestTemporalRun = useMemo(() => {
    if (activeRun?.model_id === "temporal_change" && activeRun.status === "Completed") {
      return activeRun;
    }
    return runs.find((r) => r.model_id === "temporal_change" && r.status === "Completed") || null;
  }, [activeRun, runs]);

  const temporalModelMeta = models.find((m) => m.id === "temporal_change") || null;

  return (
    <div className="models-control-center">
      {/* A. HERO SECTION */}
      <section className="mcc-hero">
        <div className="eyebrows" style={{ float: "none", marginRight: 0 }}>
          <div className="is-eyebrow" style={{ borderColor: "var(--white)" }}>
            <span className="eyebrow-s">TERRASCAN AI — MODEL &amp; INTELLIGENCE CONTROL CENTER</span>
          </div>
          <div className="is-eyebrow" style={{ backgroundColor: "var(--white)", color: "var(--primary)", borderColor: "var(--white)" }}>
            <span className="eyebrow-s">/models</span>
          </div>
        </div>

        <div className="mcc-hero-grid">
          <div style={{ display: "flex", flexDirection: "column", gap: "1.25em" }}>
            <h1 className="h1" style={{ color: "var(--white)", fontSize: "3.3em", lineHeight: 1.05 }}>
              Mining Intelligence &amp; Model Execution
            </h1>
            <p className="body-m" style={{ color: "rgba(255,255,255,0.8)", maxWidth: "56ch", lineHeight: 1.35 }}>
              Execute satellite-based mining segmentation, compare temporal imagery, and generate geospatial intelligence using advanced computer vision models.
            </p>
          </div>

          <div className="mcc-hero-meta">
            <div className="mcc-stat-box">
              <span className="eyebrow-s" style={{ opacity: 0.65 }}>Compute Hardware</span>
              <span className="body-m" style={{ fontSize: "1.05em" }}>
                {env ? env.compute.label : "Inspecting backend..."}
              </span>
            </div>
            <div className="mcc-stat-box">
              <span className="eyebrow-s" style={{ opacity: 0.65 }}>Registered Datasets</span>
              <span className="body-m" style={{ fontSize: "1.05em" }}>
                {datasets.length} Satellite Acquisitions
              </span>
            </div>
            <div className="mcc-stat-box">
              <span className="eyebrow-s" style={{ opacity: 0.65 }}>Checkpoints Loaded</span>
              <span className="body-m" style={{ fontSize: "1.05em" }}>
                {checkpoints.length} Verified Weights
              </span>
            </div>
            <div className="mcc-stat-box">
              <span className="eyebrow-s" style={{ opacity: 0.65 }}>Completed Runs</span>
              <span className="body-m" style={{ fontSize: "1.05em" }}>
                {runs.filter((r) => r.status === "Completed").length} Intelligence Jobs
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* B. MODEL CONTROL CENTER */}
      <section className="mcc-section">
        <div className="mcc-section-header">
          <div>
            <span className="eyebrow-s">B. Execution Control Plane</span>
            <h2 className="body-xl is-black" style={{ marginTop: "0.2em" }}>Model Control Center</h2>
          </div>
          <div className="mcc-badges">
            <span className="mcc-badge">{env ? env.compute.label : "Checking CPU/GPU"}</span>
            {selectedModel && (
              <>
                <span className={selectedModel.dataset_compatibility.compatible ? "mcc-badge is-ready" : "mcc-badge is-error"}>
                  Dataset: {selectedModel.dataset_compatibility.compatible ? "Compatible" : "Incompatible"}
                </span>
                <span className={readinessBadgeClass(selectedModel.readiness)}>
                  Model: {selectedModel.readiness}
                </span>
              </>
            )}
          </div>
        </div>

        {backendError && (
          <div className="mcc-panel" style={{ borderColor: "#b91c1c", backgroundColor: "#fef2f2" }}>
            <span className="eyebrow-s" style={{ color: "#991b1b" }}>Backend Error</span>
            <p className="body-s" style={{ color: "#991b1b" }}>{backendError}</p>
          </div>
        )}

        <div className="mcc-panel">
          <div className="mcc-controls-grid">
            <div className="mcc-field">
              <label className="mcc-label" htmlFor="mcc-dataset-select">Satellite Dataset &amp; Acquisition Date</label>
              <select
                id="mcc-dataset-select"
                className="mcc-select"
                value={selectedDatasetId}
                onChange={(e) => setSelectedDatasetId(e.target.value)}
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.acquisition_date}) — {d.width}x{d.height}px, {d.bands}ch
                  </option>
                ))}
              </select>
            </div>

            <div className="mcc-field">
              <label className="mcc-label" htmlFor="mcc-model-select">Target Model Pipeline</label>
              <select
                id="mcc-model-select"
                className="mcc-select"
                value={selectedModelId}
                onChange={(e) => setSelectedModelId(e.target.value)}
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} [{m.readiness}]
                  </option>
                ))}
              </select>
            </div>

            <div className="mcc-field">
              <label className="mcc-label" htmlFor="mcc-ckpt-select">
                {selectedModelId === "temporal_change" ? "Temporal Segmentation Sub-Model" : "Model Checkpoint"}
              </label>
              {selectedModelId === "temporal_change" ? (
                <select
                  id="mcc-ckpt-select"
                  className="mcc-select"
                  value={temporalSubModel}
                  onChange={(e) => setTemporalSubModel(e.target.value)}
                >
                  <option value="rf_verification">Random Forest Verification</option>
                  <option value="unet_mineseg">U-Net Mining Segmentation</option>
                  <option value="segformer_minesegsat">SegFormer Mining Intelligence</option>
                </select>
              ) : (
                <select
                  id="mcc-ckpt-select"
                  className="mcc-select"
                  value={selectedCheckpointId}
                  onChange={(e) => setSelectedCheckpointId(e.target.value)}
                  disabled={modelCheckpoints.length === 0}
                >
                  {modelCheckpoints.length === 0 ? (
                    <option value="">Missing checkpoint — upload or train below</option>
                  ) : (
                    modelCheckpoints.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.filename})
                      </option>
                    ))
                  )}
                </select>
              )}
            </div>

            <div className="mcc-field">
              <label className="mcc-label" htmlFor="mcc-t1-select">Temporal T1 Acquisition (Before)</label>
              <select
                id="mcc-t1-select"
                className="mcc-select"
                value={t1Id}
                onChange={(e) => setT1Id(e.target.value)}
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.acquisition_date})
                  </option>
                ))}
              </select>
            </div>

            <div className="mcc-field">
              <label className="mcc-label" htmlFor="mcc-t2-select">Temporal T2 Acquisition (After)</label>
              <select
                id="mcc-t2-select"
                className="mcc-select"
                value={t2Id}
                onChange={(e) => setT2Id(e.target.value)}
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.acquisition_date})
                  </option>
                ))}
              </select>
            </div>

            <div className="mcc-field" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="mcc-btn"
                onClick={handleRunIntelligence}
                disabled={!selectedDatasetId || activeRun?.status === "Validating" || activeRun?.status === "Processing"}
              >
                {activeRun?.status === "Validating" || activeRun?.status === "Processing"
                  ? `${activeRun.status} (${activeRun.progress_pct}%)`
                  : "Run Intelligence"}
              </button>
            </div>
          </div>

          {/* Dataset Inspection Strip */}
          {selectedDataset && (
            <div className="mcc-kv-list" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              <div className="mcc-kv">
                <span className="mcc-label">Satellite Preview</span>
                <div style={{ display: "flex", alignItems: "center", gap: "0.75em", marginTop: "0.25em" }}>
                  <img
                    src={selectedDataset.preview_url}
                    alt={selectedDataset.name}
                    style={{ width: "3.2em", height: "3.2em", borderRadius: "0.3em", objectFit: "cover" }}
                  />
                  <span className="body-s" style={{ fontSize: "0.85em" }}>
                    {selectedDataset.sensor}
                  </span>
                </div>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Dimensions &amp; Bands</span>
                <span className="body-s" style={{ fontSize: "0.88em" }}>
                  {selectedDataset.width} × {selectedDataset.height} px · {selectedDataset.bands} bands ({selectedDataset.dtype})
                </span>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Spatial Reference</span>
                <span className="body-s" style={{ fontSize: "0.88em" }}>
                  {selectedDataset.georeferenced
                    ? `${selectedDataset.crs} (${selectedDataset.pixel_size_m?.join("m × ")}m)`
                    : "Unprojected pixel coordinates"}
                </span>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Annotations</span>
                <span className="body-s" style={{ fontSize: "0.88em" }}>
                  {selectedDataset.has_annotations && selectedDataset.annotation_stats
                    ? `Present (${selectedDataset.annotation_stats.mining_ratio_pct}% mining)`
                    : "None attached"}
                </span>
              </div>
            </div>
          )}

          {/* Execution Progress & Real States */}
          {activeRun && (
            <div className="mcc-status-bar">
              <div style={{ flex: "1 1 320px", display: "flex", flexDirection: "column", gap: "0.5em" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.75em", flexWrap: "wrap" }}>
                  <span className={readinessBadgeClass(activeRun.status)}>{activeRun.status}</span>
                  <span className="body-s" style={{ fontSize: "0.88em", fontWeight: 500 }}>
                    {activeRun.error || activeRun.message || `Run ${activeRun.run_id}`}
                  </span>
                </div>
                <div className="mcc-progress-track">
                  <div className="mcc-progress-fill" style={{ width: `${activeRun.progress_pct}%` }} />
                </div>
              </div>
              <span className="eyebrow-s">
                {activeRun.duration_sec !== undefined ? `Duration: ${activeRun.duration_sec}s` : `Run ID: ${activeRun.run_id}`}
              </span>
            </div>
          )}
        </div>

        {/* Upload Dataset & Upload Checkpoint / Train RF */}
        <div className="mcc-cards-4">
          <form className="mcc-panel" onSubmit={handleDatasetUpload}>
            <span className="eyebrow-s">Dataset Upload &amp; Inspection</span>
            <div className="mcc-kv-list">
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ds-name">Dataset Name</label>
                <input
                  id="ds-name"
                  className="mcc-input"
                  placeholder="e.g. Atacama Pit T2"
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                />
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ds-date">Acquisition Date</label>
                <input
                  id="ds-date"
                  type="date"
                  className="mcc-input"
                  value={uploadDate}
                  onChange={(e) => setUploadDate(e.target.value)}
                />
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ds-img">Satellite Image (.tif / .png)</label>
                <input
                  id="ds-img"
                  type="file"
                  accept=".tif,.tiff,.png,.jpg,.jpeg"
                  className="mcc-input"
                  onChange={(e) => setUploadImageFile(e.target.files?.[0] || null)}
                />
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ds-msk">Annotation Mask (Optional)</label>
                <input
                  id="ds-msk"
                  type="file"
                  accept=".tif,.tiff,.png,.jpg,.jpeg"
                  className="mcc-input"
                  onChange={(e) => setUploadMaskFile(e.target.files?.[0] || null)}
                />
              </div>
            </div>
            <div style={{ display: "flex", gap: "0.75em", alignItems: "center" }}>
              <button type="submit" className="mcc-btn" disabled={!uploadImageFile || !!busyAction}>
                Upload &amp; Inspect Dataset
              </button>
              <input
                className="mcc-input"
                style={{ maxWidth: "14em" }}
                value={uploadSensor}
                onChange={(e) => setUploadSensor(e.target.value)}
                aria-label="Sensor name"
              />
            </div>
          </form>

          <form className="mcc-panel" onSubmit={handleCheckpointUpload}>
            <span className="eyebrow-s">Checkpoint Registration &amp; RF Training</span>
            <div className="mcc-kv-list">
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ckpt-model">Target Model</label>
                <select
                  id="ckpt-model"
                  className="mcc-select"
                  value={ckptModelId}
                  onChange={(e) => setCkptModelId(e.target.value)}
                >
                  <option value="unet_mineseg">U-Net (MineSeg)</option>
                  <option value="segformer_minesegsat">SegFormer (MineSegSAT)</option>
                  <option value="rf_verification">Random Forest (.joblib)</option>
                </select>
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ckpt-file">Checkpoint File (.pth / .pt / .joblib)</label>
                <input
                  id="ckpt-file"
                  type="file"
                  accept=".pth,.pt,.safetensors,.joblib"
                  className="mcc-input"
                  onChange={(e) => setCkptFile(e.target.files?.[0] || null)}
                />
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ckpt-name">Checkpoint Label</label>
                <input
                  id="ckpt-name"
                  className="mcc-input"
                  placeholder="e.g. MineSeg ResNet50 Best"
                  value={ckptName}
                  onChange={(e) => setCkptName(e.target.value)}
                />
              </div>
              <div className="mcc-field">
                <label className="mcc-label" htmlFor="ckpt-ch">In Channels / Classes</label>
                <div style={{ display: "flex", gap: "0.5em" }}>
                  <input
                    id="ckpt-ch"
                    className="mcc-input"
                    value={ckptChannels}
                    onChange={(e) => setCkptChannels(e.target.value)}
                    placeholder="3"
                  />
                  <input
                    className="mcc-input"
                    value={ckptClasses}
                    onChange={(e) => setCkptClasses(e.target.value)}
                    placeholder="2"
                    aria-label="Number of classes"
                  />
                </div>
              </div>
            </div>
            <div style={{ display: "flex", gap: "0.75em", flexWrap: "wrap", alignItems: "center" }}>
              <button type="submit" className="mcc-btn" disabled={!ckptFile || !!busyAction}>
                Upload Checkpoint
              </button>
              <button
                type="button"
                className="mcc-btn is-secondary"
                onClick={handleTrainRF}
                disabled={!selectedDataset?.has_annotations || !!busyAction}
              >
                Train Random Forest on Selected Dataset
              </button>
              {busyAction && <span className="body-s" style={{ fontSize: "0.85em" }}>{busyAction}</span>}
            </div>
          </form>
        </div>
      </section>

      {/* C. FOUR MODEL EXECUTION CARDS */}
      <section className="mcc-section is-white">
        <div className="mcc-section-header">
          <div>
            <span className="eyebrow-s">C. Model Execution Fleet</span>
            <h2 className="body-xl is-black" style={{ marginTop: "0.2em" }}>Integrated Architectures &amp; Readiness</h2>
          </div>
          <span className="body-s" style={{ opacity: 0.7, maxWidth: "42ch" }}>
            Readiness reflects real backend prerequisites. Models without trained weights display Missing checkpoint rather than fabricating output.
          </span>
        </div>

        <div className="mcc-cards-4">
          {models.map((m) => {
            const lastModelRun = runs.find((r) => r.model_id === m.id);
            const isSelected = selectedModelId === m.id;
            return (
              <div
                key={m.id}
                className={`mcc-model-card${isSelected ? " is-selected" : ""}`}
                style={{ backgroundColor: "var(--light-green)" }}
              >
                <div style={{ display: "flex", flexDirection: "column", gap: "0.75em" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.75em" }}>
                    <div>
                      <span className="eyebrow-s" style={{ opacity: 0.65 }}>{m.repository_label}</span>
                      <h3 className="body-l" style={{ fontSize: "1.45em", marginTop: "0.25em" }}>{m.name}</h3>
                    </div>
                    <span className={readinessBadgeClass(m.readiness)}>{m.readiness}</span>
                  </div>

                  <p className="body-s" style={{ fontWeight: 500, opacity: 0.8 }}>{m.architecture}</p>

                  <div className="mcc-kv-list">
                    <div className="mcc-kv">
                      <span className="mcc-label">Checkpoint Status</span>
                      <span className="body-s" style={{ fontSize: "0.85em" }}>{m.checkpoint_status}</span>
                    </div>
                    <div className="mcc-kv">
                      <span className="mcc-label">Dataset Compatibility</span>
                      <span className="body-s" style={{ fontSize: "0.85em" }}>{m.dataset_compatibility.reason}</span>
                    </div>
                    {m.id === "temporal_change" && (
                      <>
                        <div className="mcc-kv">
                          <span className="mcc-label">T1/T2 Alignment</span>
                          <span className="body-s" style={{ fontSize: "0.85em" }}>
                            {m.alignment?.aligned ? "Aligned (CRS & Grid Match)" : m.alignment?.reasons.join("; ")}
                          </span>
                        </div>
                        <div className="mcc-kv">
                          <span className="mcc-label">Segmentation Models</span>
                          <span className="body-s" style={{ fontSize: "0.85em" }}>
                            {m.segmentation_models_available?.length
                              ? m.segmentation_models_available.join(", ")
                              : "None ready"}
                          </span>
                        </div>
                      </>
                    )}
                    {m.id === "rf_verification" && (
                      <>
                        <div className="mcc-kv">
                          <span className="mcc-label">Spectral Bands &amp; Features</span>
                          <span className="body-s" style={{ fontSize: "0.85em" }}>
                            RGB + Texture {m.spectral_bands?.nir ? "+ NIR/NDVI" : "(12 RGB/Texture features)"}
                          </span>
                        </div>
                        <div className="mcc-kv">
                          <span className="mcc-label">Annotation Status</span>
                          <span className="body-s" style={{ fontSize: "0.85em" }}>
                            {m.annotations_available ? "Ground-truth mask present" : "No mask on selected dataset"}
                          </span>
                        </div>
                      </>
                    )}
                    <div className="mcc-kv">
                      <span className="mcc-label">Last Execution Status</span>
                      <span className="body-s" style={{ fontSize: "0.85em" }}>
                        {lastModelRun ? `${lastModelRun.status} (${lastModelRun.run_id})` : "Not yet executed"}
                      </span>
                    </div>
                  </div>
                </div>

                <div style={{ display: "flex", gap: "0.75em", flexWrap: "wrap", alignItems: "center" }}>
                  <button
                    type="button"
                    className="mcc-btn"
                    onClick={() => setSelectedModelId(m.id)}
                  >
                    {isSelected ? "Selected in Control Center" : "Select Model"}
                  </button>
                  <a
                    href={m.repository}
                    target="_blank"
                    rel="noreferrer"
                    className="mcc-btn is-secondary"
                  >
                    Repo Ref
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* E. MODEL RESULTS & GEOSPATIAL ARTIFACTS */}
      <section className="mcc-section">
        <div className="mcc-section-header">
          <div>
            <span className="eyebrow-s">E. Intelligence Output &amp; Artifacts</span>
            <h2 className="body-xl is-black" style={{ marginTop: "0.2em" }}>Model Results &amp; Spatial Boundaries</h2>
          </div>
          {activeRun && (
            <span className={readinessBadgeClass(activeRun.status)}>{activeRun.status}</span>
          )}
        </div>

        {!activeRun || activeRun.status !== "Completed" ? (
          <div className="mcc-panel">
            <span className="eyebrow-s">No Completed Run Selected</span>
            <p className="body-s" style={{ opacity: 0.78 }}>
              {activeRun?.error
                ? `Run ${activeRun.run_id} ended with status "${activeRun.status}": ${activeRun.error}`
                : "Select a compatible dataset and a ready model in the Control Center above, then click Run Intelligence to inspect predictions, mining boundaries, and downloadable GeoTIFF/GeoJSON artifacts."}
            </p>
          </div>
        ) : (
          <>
            <div className="mcc-panel">
              <div className="mcc-visual-grid">
                {activeRun.artifacts?.original_png && (
                  <div className="mcc-visual-card">
                    <span className="mcc-label">Original Satellite Image</span>
                    <img src={activeRun.artifacts.original_png} alt="Original satellite imagery" />
                  </div>
                )}
                {activeRun.artifacts?.mask_png && (
                  <div className="mcc-visual-card">
                    <span className="mcc-label">Predicted Segmentation Mask</span>
                    <img src={activeRun.artifacts.mask_png} alt="Predicted segmentation mask" />
                  </div>
                )}
                {activeRun.artifacts?.overlay_png && (
                  <div className="mcc-visual-card">
                    <span className="mcc-label">Prediction Overlay &amp; Boundaries</span>
                    <img src={activeRun.artifacts.overlay_png} alt="Prediction overlay with mining boundaries" />
                  </div>
                )}
                {activeRun.artifacts?.confidence_png ? (
                  <div className="mcc-visual-card">
                    <span className="mcc-label">Confidence Map</span>
                    <img src={activeRun.artifacts.confidence_png} alt="Per-pixel model confidence map" />
                  </div>
                ) : activeRun.artifacts?.ground_truth_overlay_png ? (
                  <div className="mcc-visual-card">
                    <span className="mcc-label">Ground-Truth Annotation (Reference)</span>
                    <img src={activeRun.artifacts.ground_truth_overlay_png} alt="Ground-truth annotation overlay" />
                  </div>
                ) : null}
              </div>

              <div className="mcc-kv-list" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
                <div className="mcc-kv">
                  <span className="mcc-label">Predicted Mining Area</span>
                  <span className="body-m" style={{ fontSize: "1.1em" }}>
                    {activeRun.geospatial?.georeferenced
                      ? `${activeRun.geospatial.predicted_mining_area_ha} ha (${activeRun.geospatial.predicted_mining_area_m2} m²)`
                      : `${activeRun.geospatial?.predicted_mining_pixels ?? 0} px (no CRS)`}
                  </span>
                </div>
                <div className="mcc-kv">
                  <span className="mcc-label">Mining Coverage &amp; Polygons</span>
                  <span className="body-s" style={{ fontSize: "0.9em" }}>
                    {activeRun.geospatial?.mining_coverage_pct}% · {activeRun.geospatial?.polygon_count} polygons
                  </span>
                </div>
                <div className="mcc-kv">
                  <span className="mcc-label">Confidence Metrics</span>
                  <span className="body-s" style={{ fontSize: "0.9em" }}>
                    {activeRun.confidence_metrics
                      ? `Mean conf ${activeRun.confidence_metrics.mean_confidence} · Low-conf ${activeRun.confidence_metrics.low_confidence_pct}%`
                      : "Not reported for this run"}
                  </span>
                </div>
                <div className="mcc-kv">
                  <span className="mcc-label">Model &amp; Checkpoint Metadata</span>
                  <span className="body-s" style={{ fontSize: "0.9em" }}>
                    {activeRun.model_name} · {activeRun.checkpoint_id || "none"} · {activeRun.duration_sec}s ({activeRun.device})
                  </span>
                </div>
              </div>

              {activeRun.ground_truth_evaluation && (
                <div className="mcc-kv" style={{ borderTopColor: "var(--accent)" }}>
                  <span className="mcc-label">Ground-Truth Evaluation (Separate from Model Confidence)</span>
                  <span className="body-s" style={{ fontSize: "0.9em" }}>
                    IoU: {activeRun.ground_truth_evaluation.iou} · F1: {activeRun.ground_truth_evaluation.f1} · Precision:{" "}
                    {activeRun.ground_truth_evaluation.precision} · Recall: {activeRun.ground_truth_evaluation.recall} · Pixel Acc:{" "}
                    {activeRun.ground_truth_evaluation.pixel_accuracy}
                  </span>
                </div>
              )}

              {/* Artifact Download Links */}
              <div style={{ display: "flex", gap: "0.75em", flexWrap: "wrap" }}>
                {activeRun.artifacts?.mask_tif && (
                  <a href={activeRun.artifacts.mask_tif} download className="mcc-btn">
                    Download GeoTIFF Mask
                  </a>
                )}
                {activeRun.artifacts?.overlay_png && (
                  <a href={activeRun.artifacts.overlay_png} download className="mcc-btn is-secondary">
                    Download PNG Overlay
                  </a>
                )}
                {activeRun.artifacts?.geojson && (
                  <a href={activeRun.artifacts.geojson} download className="mcc-btn is-secondary">
                    Download GeoJSON Polygons
                  </a>
                )}
                {activeRun.artifacts?.metadata_json && (
                  <a href={activeRun.artifacts.metadata_json} download className="mcc-btn is-secondary">
                    Download JSON Metadata
                  </a>
                )}
                {activeRun.artifacts?.report_md && (
                  <a href={activeRun.artifacts.report_md} download className="mcc-btn is-secondary">
                    Download Report (.md)
                  </a>
                )}
              </div>
            </div>

            <SpatialGeoJsonViewer
              run={activeRun}
              cesiumNote={
                env?.cesium_note ||
                "GeoJSON polygons are exported in EPSG:4326 and rendered in the built-in spatial viewer."
              }
            />
          </>
        )}
      </section>

      {/* F. TEMPORAL INTELLIGENCE */}
      <section className="mcc-section is-white">
        <div className="mcc-section-header">
          <div>
            <span className="eyebrow-s">F. Multi-Temporal Analysis</span>
            <h2 className="body-xl is-black" style={{ marginTop: "0.2em" }}>Temporal Intelligence (T1 vs T2)</h2>
          </div>
          <div className="mcc-badges">
            <span className={temporalModelMeta?.alignment?.aligned ? "mcc-badge is-ready" : "mcc-badge is-error"}>
              {temporalModelMeta?.alignment?.aligned ? "Alignment Validated" : "Alignment Blocked"}
            </span>
          </div>
        </div>

        {!latestTemporalRun || !latestTemporalRun.temporal ? (
          <div className="mcc-panel">
            <span className="eyebrow-s">Temporal Comparison Ready Check</span>
            <p className="body-s" style={{ opacity: 0.78 }}>
              {temporalModelMeta?.alignment && !temporalModelMeta.alignment.aligned
                ? `Cannot compare selected T1/T2 pair: ${temporalModelMeta.alignment.reasons.join(" ")}`
                : "Select Temporal Change Detection in the Control Center with aligned T1 and T2 acquisitions and click Run Intelligence to compute newly detected mining, removed mining, net area delta, and percentage change."}
            </p>
          </div>
        ) : (
          <div className="mcc-panel">
            <div className="mcc-visual-grid">
              {latestTemporalRun.artifacts?.t1_original_png && (
                <div className="mcc-visual-card">
                  <span className="mcc-label">T1 Satellite ({latestTemporalRun.temporal.t1_date})</span>
                  <img src={latestTemporalRun.artifacts.t1_original_png} alt="T1 satellite image" />
                </div>
              )}
              {latestTemporalRun.artifacts?.t1_mask_png && (
                <div className="mcc-visual-card">
                  <span className="mcc-label">T1 Mining Mask</span>
                  <img src={latestTemporalRun.artifacts.t1_mask_png} alt="T1 mining mask" />
                </div>
              )}
              {latestTemporalRun.artifacts?.t2_original_png && (
                <div className="mcc-visual-card">
                  <span className="mcc-label">T2 Satellite ({latestTemporalRun.temporal.t2_date})</span>
                  <img src={latestTemporalRun.artifacts.t2_original_png} alt="T2 satellite image" />
                </div>
              )}
              {latestTemporalRun.artifacts?.t2_mask_png && (
                <div className="mcc-visual-card">
                  <span className="mcc-label">T2 Mining Mask</span>
                  <img src={latestTemporalRun.artifacts.t2_mask_png} alt="T2 mining mask" />
                </div>
              )}
            </div>

            <div className="mcc-kv-list" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              <div className="mcc-kv">
                <span className="mcc-label">Newly Detected Mining</span>
                <span className="body-m">
                  {latestTemporalRun.temporal.georeferenced
                    ? `${latestTemporalRun.temporal.newly_detected_ha} ha`
                    : `${latestTemporalRun.temporal.newly_detected_pixels} px`}
                </span>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Removed Mining</span>
                <span className="body-m">
                  {latestTemporalRun.temporal.georeferenced
                    ? `${latestTemporalRun.temporal.removed_ha} ha`
                    : `${latestTemporalRun.temporal.removed_pixels} px`}
                </span>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Net Mining Area Change</span>
                <span className="body-m">
                  {latestTemporalRun.temporal.georeferenced
                    ? `${latestTemporalRun.temporal.net_change_ha} ha`
                    : `${latestTemporalRun.temporal.net_change_pixels} px`}
                </span>
              </div>
              <div className="mcc-kv">
                <span className="mcc-label">Percentage Change</span>
                <span className="body-m">{latestTemporalRun.temporal.percentage_change}%</span>
              </div>
            </div>
          </div>
        )}
      </section>

      {/* G. UNIFIED INTELLIGENCE RESULTS & REPO AUDIT */}
      <section className="mcc-section">
        <div className="mcc-section-header">
          <div>
            <span className="eyebrow-s">G. Cross-Model Comparison</span>
            <h2 className="body-xl is-black" style={{ marginTop: "0.2em" }}>Unified Intelligence Results</h2>
          </div>
          <span className="mcc-badge is-warn">
            Model agreement does not prove ground-truth correctness
          </span>
        </div>

        <div className="mcc-panel">
          <p className="body-s" style={{ opacity: 0.78, fontWeight: 500 }}>
            Comparison across executed runs only. Predictions are strictly distinguished from ground-truth dataset annotations, and agreement across multiple models does not guarantee physical accuracy without independent ground truth.
          </p>

          {completedSingleRuns.length === 0 ? (
            <p className="body-s" style={{ opacity: 0.65 }}>
              No completed model runs yet. Execute one or more models to populate the unified comparison table.
            </p>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table className="mcc-table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>Dataset</th>
                    <th>Checkpoint</th>
                    <th>Predicted Area</th>
                    <th>Coverage</th>
                    <th>Mean Confidence</th>
                    <th>GT IoU (if annotated)</th>
                    <th>Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {completedSingleRuns.map((r) => (
                    <tr key={r.run_id}>
                      <td><strong>{r.model_name || r.model_id}</strong></td>
                      <td>{r.dataset_name || r.dataset_id}</td>
                      <td>{r.checkpoint_id || "—"}</td>
                      <td>
                        {r.geospatial?.georeferenced
                          ? `${r.geospatial.predicted_mining_area_ha} ha`
                          : `${r.geospatial?.predicted_mining_pixels ?? 0} px`}
                      </td>
                      <td>{r.geospatial?.mining_coverage_pct ?? 0}%</td>
                      <td>{r.confidence_metrics ? r.confidence_metrics.mean_confidence : "n/a"}</td>
                      <td>{r.ground_truth_evaluation ? r.ground_truth_evaluation.iou : "No GT mask"}</td>
                      <td>{r.duration_sec}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Audited External Repositories */}
        {env && (
          <div className="mcc-panel">
            <span className="eyebrow-s">External Model Repository Audit</span>
            <div style={{ overflowX: "auto" }}>
              <table className="mcc-table">
                <thead>
                  <tr>
                    <th>Repository</th>
                    <th>Architecture</th>
                    <th>License</th>
                    <th>Channels</th>
                    <th>Bundled Weights</th>
                    <th>Integration Status</th>
                  </tr>
                </thead>
                <tbody>
                  {env.repositories.map((repo) => (
                    <tr key={repo.name}>
                      <td>
                        <a href={repo.url} target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>
                          {repo.name}
                        </a>
                      </td>
                      <td>{repo.architecture}</td>
                      <td>{repo.license}</td>
                      <td>{repo.expected_channels ?? "Variable"}</td>
                      <td>{repo.checkpoint_bundled ? "Yes" : "No"}</td>
                      <td>{repo.integration_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
};
