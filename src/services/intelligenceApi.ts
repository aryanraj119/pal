export interface EnvironmentStatus {
  compute: {
    device: string;
    cuda_available: boolean;
    gpu_name: string | null;
    label: string;
    cpu_count: number;
  };
  packages: Record<string, string | null>;
  cesium_present: boolean;
  cesium_note: string;
  repositories: Array<{
    name: string;
    url: string;
    role: string;
    architecture: string;
    license: string;
    expected_channels: number | null;
    checkpoint_bundled: boolean;
    integration_status: string;
  }>;
}

export interface DatasetInfo {
  id: string;
  name: string;
  source: string;
  sensor: string;
  acquisition_date: string;
  uploaded: boolean;
  width: number;
  height: number;
  bands: number;
  dtype: string;
  georeferenced: boolean;
  crs: string | null;
  bounds_native: number[] | null;
  bounds_wgs84: number[] | null;
  pixel_size_m: number[] | null;
  has_annotations: boolean;
  annotation_stats: {
    shape: number[];
    mining_pixels: number;
    background_pixels: number;
    mining_ratio_pct: number;
    dimensions_match: boolean;
  } | null;
  spectral_bands: {
    rgb: boolean;
    nir: boolean;
    swir: boolean;
    multispectral_12band: boolean;
  };
  compatibility: Record<string, { compatible: boolean; reason: string; multispectral_12band?: boolean }>;
  preview_url: string;
}

export interface CheckpointInfo {
  id: string;
  filename: string;
  name: string;
  model_id: string;
  path: string;
  size_bytes: number;
  in_channels: number | null;
  num_classes: number | null;
  trained_on: string | null;
  metrics: Record<string, unknown> | null;
  description: string;
  inspected: {
    format: string;
    loadable: boolean;
    error: string | null;
    [key: string]: unknown;
  };
}

export interface ModelCatalogItem {
  id: string;
  name: string;
  architecture: string;
  repository: string;
  repository_label: string;
  checkpoints: CheckpointInfo[];
  checkpoint_status: string;
  dataset_compatibility: { compatible: boolean; reason: string };
  readiness: string;
  requires_checkpoint: boolean;
  alignment?: { aligned: boolean; reasons: string[]; warnings?: string[] };
  segmentation_models_available?: string[];
  spectral_bands?: DatasetInfo["spectral_bands"] | null;
  annotations_available?: boolean;
}

export interface IntelligenceRun {
  run_id: string;
  model_id: string;
  model_name?: string;
  dataset_id?: string;
  dataset_name?: string;
  acquisition_date?: string;
  checkpoint_id?: string | null;
  checkpoint_metadata?: {
    filename: string;
    size_bytes: number;
    trained_on?: string | null;
    metrics?: Record<string, unknown> | null;
  };
  device?: string;
  duration_sec?: number;
  status: string;
  progress_pct: number;
  message?: string;
  error?: string;
  geospatial?: {
    georeferenced: boolean;
    source_crs: string | null;
    output_crs: string;
    area_calculation_method: string;
    polygon_count: number;
    predicted_mining_area_m2: number | null;
    predicted_mining_area_ha: number | null;
    predicted_mining_pixels: number;
    total_pixels: number;
    mining_coverage_pct: number;
  };
  confidence_metrics?: {
    mean_confidence: number;
    mean_mining_probability: number;
    low_confidence_pct: number;
  } | null;
  ground_truth_evaluation?: {
    note: string;
    iou: number;
    f1: number;
    precision: number;
    recall: number;
    pixel_accuracy: number;
  } | null;
  temporal?: {
    t1_dataset_id: string;
    t1_name: string;
    t1_date: string;
    t2_dataset_id: string;
    t2_name: string;
    t2_date: string;
    segmentation_model: string;
    checkpoint_id: string;
    georeferenced: boolean;
    t1_area_ha: number | null;
    t2_area_ha: number | null;
    newly_detected_ha: number | null;
    removed_ha: number | null;
    net_change_ha: number | null;
    t1_pixels: number;
    t2_pixels: number;
    newly_detected_pixels: number;
    removed_pixels: number;
    net_change_pixels: number;
    percentage_change: number;
  };
  artifacts?: Record<string, string | null>;
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const intelligenceApi = {
  getEnvironment: () => apiJson<EnvironmentStatus>("/api/environment"),
  getDatasets: () => apiJson<{ datasets: DatasetInfo[] }>("/api/datasets"),
  uploadDataset: (form: FormData) =>
    apiJson<{ dataset: DatasetInfo }>("/api/datasets/upload", { method: "POST", body: form }),
  checkTemporalAlignment: (t1Id: string, t2Id: string) =>
    apiJson<{ aligned: boolean; reasons: string[]; warnings: string[] }>(
      `/api/datasets/temporal/check?t1_id=${encodeURIComponent(t1Id)}&t2_id=${encodeURIComponent(t2Id)}`
    ),
  getCheckpoints: () => apiJson<{ checkpoints: CheckpointInfo[] }>("/api/checkpoints"),
  uploadCheckpoint: (form: FormData) =>
    apiJson<{ checkpoint: CheckpointInfo }>("/api/checkpoints/upload", { method: "POST", body: form }),
  getModels: (datasetId: string, t1Id: string, t2Id: string) =>
    apiJson<{ models: ModelCatalogItem[] }>(
      `/api/models?dataset_id=${encodeURIComponent(datasetId)}&t1_id=${encodeURIComponent(t1Id)}&t2_id=${encodeURIComponent(t2Id)}`
    ),
  trainRandomForest: (datasetId: string) =>
    apiJson<{ checkpoint: CheckpointInfo }>("/api/models/rf/train", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset_id: datasetId }),
    }),
  runIntelligence: (payload: {
    model_id: string;
    dataset_id: string;
    checkpoint_id?: string | null;
    t1_id?: string | null;
    t2_id?: string | null;
    temporal_sub_model?: string;
  }) =>
    apiJson<IntelligenceRun>("/api/intelligence/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getRun: (runId: string) => apiJson<IntelligenceRun>(`/api/intelligence/runs/${encodeURIComponent(runId)}`),
  getRuns: () => apiJson<{ runs: IntelligenceRun[] }>("/api/intelligence/runs"),
  fetchGeoJson: (url: string) =>
    apiJson<{
      type: string;
      metadata?: Record<string, unknown>;
      features: Array<{
        type: string;
        id?: number | string;
        properties: Record<string, unknown>;
        geometry: { type: string; coordinates: unknown };
      }>;
    }>(url),
};
