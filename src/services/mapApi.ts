import { intelligenceApi } from "./intelligenceApi";

export interface MapLayerMeta {
  id: string;
  name: string;
  repository: string;
  category: "annotation" | "prediction" | "footprint" | "change" | "historical";
  available: boolean;
  default_visible: boolean;
  feature_count: number;
  area_ha: number;
  color: string;
  stroke: string;
  url: string | null;
  status_reason: string;
}

export interface MapAnalytics {
  annotated_mining_sites_total: number;
  annotated_sector_regions_total: number;
  annotated_total_area_ha: number;
  historical_mining_sites: number;
  historical_mining_area_ha: number;
  completed_model_predictions: number;
  predicted_mining_polygons: number;
  predicted_mining_area_ha: number;
  environmentally_impacted_area_ha: number | null;
  temporal_change_features: number;
  newly_detected_mining_area_ha: number | null;
  satellite_footprint_datasets: number;
  model_execution_history_count: number;
}

export interface RegistryEntry {
  repository: string;
  dataset: string;
  model: string;
  architecture: string;
  version: string;
  run_id: string;
  source_imagery: string;
  prediction_output: string;
  annotation_source: string;
  acquisition_date: string;
  crs: string;
  confidence: number | string;
  processing_status: string;
  geographic_validation_status: string;
}

export interface MapSiteResult {
  site_name: string;
  site_id: string;
  source_repository: string;
  classification: string;
  area_ha: number;
  bbox: [number, number, number, number];
  center: [number, number];
}

export interface MapOverviewResponse {
  layers: MapLayerMeta[];
  analytics: MapAnalytics;
  registry: RegistryEntry[];
}

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const mapApi = {
  getOverview: () => fetchJson<MapOverviewResponse>("/api/map/overview"),
  getLayerGeoJson: (url: string) => intelligenceApi.fetchGeoJson(url),
  searchSites: (q: string, limit = 25) =>
    fetchJson<{ sites: MapSiteResult[] }>(
      `/api/map/sites?q=${encodeURIComponent(q)}&limit=${limit}`
    ),
};
