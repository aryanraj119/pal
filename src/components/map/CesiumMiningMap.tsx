import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as Cesium from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import "../../styles/map-cesium.css";
import {
  DatasetInfo,
  intelligenceApi,
  IntelligenceRun,
  ModelCatalogItem,
} from "../../services/intelligenceApi";
import {
  mapApi,
  MapAnalytics,
  MapLayerMeta,
  MapSiteResult,
  RegistryEntry,
} from "../../services/mapApi";

interface InspectedFeature {
  site_name: string;
  site_id: string;
  source_repository: string;
  dataset_name: string;
  model_name: string;
  record_type: string;
  classification: string;
  confidence: string;
  area: string;
  source_imagery: string;
  acquisition_date: string;
  execution_date: string;
  original_crs: string;
  geometry_type: string;
  validation_status: string;
}

function formatVal(val: unknown): string {
  if (val === null || val === undefined || val === "") return "N/A";
  return String(val);
}

export const CesiumMiningMap: React.FC = () => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewerRef = useRef<Cesium.Viewer | null>(null);
  const dataSourcesRef = useRef<Map<string, Cesium.GeoJsonDataSource>>(new Map());
  const layerMetaRef = useRef<Map<string, MapLayerMeta>>(new Map());

  const [layers, setLayers] = useState<MapLayerMeta[]>([]);
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>({});
  const [loadingLayerId, setLoadingLayerId] = useState<string | null>(null);
  const [analytics, setAnalytics] = useState<MapAnalytics | null>(null);
  const [registry, setRegistry] = useState<RegistryEntry[]>([]);

  const [inspected, setInspected] = useState<InspectedFeature | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [siteResults, setSiteResults] = useState<MapSiteResult[]>([]);
  const [cesiumError, setCesiumError] = useState<string | null>(null);

  // Connected /models execution controls
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [models, setModels] = useState<ModelCatalogItem[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("mineseg_s2_patch");
  const [selectedModelId, setSelectedModelId] = useState("rf_verification");
  const [activeRun, setActiveRun] = useState<IntelligenceRun | null>(null);

  const loadLayerIntoCesium = useCallback(
    async (layer: MapLayerMeta, show: boolean) => {
      const viewer = viewerRef.current;
      if (!viewer || !layer.available || !layer.url) return;

      const existing = dataSourcesRef.current.get(layer.id);
      if (existing) {
        existing.show = show;
        return;
      }
      if (!show) return;

      setLoadingLayerId(layer.id);
      try {
        const gj = await mapApi.getLayerGeoJson(layer.url);
        const fill = Cesium.Color.fromCssColorString(layer.color).withAlpha(
          layer.category === "footprint" ? 0.14 : layer.category === "annotation" ? 0.32 : 0.45
        );
        const stroke = Cesium.Color.fromCssColorString(layer.stroke);
        const ds = await Cesium.GeoJsonDataSource.load(gj, {
          fill,
          stroke,
          strokeWidth: layer.category === "prediction" ? 3 : 2,
          clampToGround: false,
        });
        ds.name = layer.id;
        ds.show = show;
        // Tag entities with layer id for inspector fallback
        for (const entity of ds.entities.values) {
          if (entity.polygon) {
            entity.polygon.outline = new Cesium.ConstantProperty(true);
            entity.polygon.outlineColor = new Cesium.ConstantProperty(stroke);
            entity.polygon.material = new Cesium.ColorMaterialProperty(fill);
          }
        }
        await viewer.dataSources.add(ds);
        dataSourcesRef.current.set(layer.id, ds);
      } catch (err) {
        console.error(`Failed loading Cesium layer ${layer.id}:`, err);
      } finally {
        setLoadingLayerId((curr) => (curr === layer.id ? null : curr));
      }
    },
    []
  );

  const refreshOverviewAndVisibleLayers = useCallback(async () => {
    try {
      const [ov, dsRes, modRes] = await Promise.all([
        mapApi.getOverview(),
        intelligenceApi.getDatasets(),
        intelligenceApi.getModels(selectedDatasetId, selectedDatasetId, selectedDatasetId),
      ]);
      setLayers(ov.layers);
      setAnalytics(ov.analytics);
      setRegistry(ov.registry);
      setDatasets(dsRes.datasets);
      setModels(modRes.models);

      ov.layers.forEach((l) => layerMetaRef.current.set(l.id, l));

      setVisibleLayers((prev) => {
        const next: Record<string, boolean> = { ...prev };
        for (const l of ov.layers) {
          if (next[l.id] === undefined) {
            next[l.id] = l.available && l.default_visible;
          } else if (!l.available) {
            next[l.id] = false;
          }
        }
        return next;
      });
    } catch (err) {
      setCesiumError(
        err instanceof Error
          ? `Map backend unavailable (${err.message}). Ensure FastAPI is running on port 8010.`
          : "Map backend unavailable."
      );
    }
  }, [selectedDatasetId]);

  // Initialize CesiumJS Viewer once
  useEffect(() => {
    if (!containerRef.current || viewerRef.current) return;

    (window as unknown as { CESIUM_BASE_URL?: string }).CESIUM_BASE_URL = "/cesium/";

    let viewer: Cesium.Viewer;
    try {
      const imageryViewModels = [
        new Cesium.ProviderViewModel({
          name: "Esri World Satellite Imagery",
          iconUrl: Cesium.buildModuleUrl("Widgets/Images/ImageryProviders/ArcGisMapServiceWorldImagery.png"),
          tooltip: "Esri World Imagery (Satellite)",
          creationFunction: () =>
            Cesium.ArcGisMapServerImageryProvider.fromUrl(
              "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
            ),
        }),
        new Cesium.ProviderViewModel({
          name: "OpenStreetMap",
          iconUrl: Cesium.buildModuleUrl("Widgets/Images/ImageryProviders/openStreetMap.png"),
          tooltip: "OpenStreetMap Global Basemap",
          creationFunction: () =>
            new Cesium.OpenStreetMapImageryProvider({
              url: "https://tile.openstreetmap.org/",
            }),
        }),
      ];

      viewer = new Cesium.Viewer(containerRef.current, {
        imageryProviderViewModels: imageryViewModels,
        selectedImageryProviderViewModel: imageryViewModels[0],
        terrainProvider: new Cesium.EllipsoidTerrainProvider(),
        baseLayerPicker: true,
        sceneModePicker: true,
        fullscreenButton: true,
        homeButton: true,
        navigationHelpButton: true,
        navigationInstructionsInitiallyVisible: false,
        geocoder: false,
        animation: false,
        timeline: false,
        infoBox: false,
        selectionIndicator: true,
      });

      // Focus initially over Chile / South America mining belt
      viewer.camera.setView({
        destination: Cesium.Cartesian3.fromDegrees(-70.8, -32.0, 4_200_000),
      });

      // Feature click inspector
      const handler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
      handler.setInputAction((movement: { position: Cesium.Cartesian2 }) => {
        const picked = viewer.scene.pick(movement.position);
        if (!Cesium.defined(picked) || !picked.id) {
          return;
        }
        const entity = picked.id as Cesium.Entity;
        const bag = entity.properties;
        const raw = bag ? bag.getValue(Cesium.JulianDate.now()) : {};
        const areaHa = raw?.area_ha !== undefined && raw?.area_ha !== null ? `${raw.area_ha} ha (${raw.area_m2 ?? "N/A"} m²)` : "N/A";
        const confVal =
          raw?.confidence !== undefined && raw?.confidence !== null
            ? String(raw.confidence)
            : "N/A";

        setInspected({
          site_name: formatVal(raw?.site_name || entity.name),
          site_id: formatVal(raw?.site_id),
          source_repository: formatVal(raw?.source_repository),
          dataset_name: formatVal(raw?.dataset_name),
          model_name: formatVal(raw?.model_name),
          record_type: formatVal(raw?.record_type),
          classification: formatVal(raw?.classification),
          confidence: confVal,
          area: areaHa,
          source_imagery: formatVal(raw?.source_imagery),
          acquisition_date: formatVal(raw?.acquisition_date),
          execution_date: formatVal(raw?.execution_date),
          original_crs: formatVal(raw?.original_crs),
          geometry_type: formatVal(raw?.geometry_type),
          validation_status: formatVal(raw?.validation_status),
        });
      }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

      viewerRef.current = viewer;
    } catch (err) {
      setCesiumError(err instanceof Error ? err.message : "Failed to initialize CesiumJS WebGL viewer.");
      return;
    }

    return () => {
      dataSourcesRef.current.clear();
      if (viewerRef.current && !viewerRef.current.isDestroyed()) {
        viewerRef.current.destroy();
      }
      viewerRef.current = null;
    };
  }, []);

  useEffect(() => {
    refreshOverviewAndVisibleLayers();
  }, [refreshOverviewAndVisibleLayers]);

  // Sync visible layers into Cesium DataSources
  useEffect(() => {
    if (!viewerRef.current || layers.length === 0) return;
    for (const layer of layers) {
      const show = Boolean(visibleLayers[layer.id]);
      loadLayerIntoCesium(layer, show);
    }
  }, [layers, visibleLayers, loadLayerIntoCesium]);

  // Mining site search
  useEffect(() => {
    let cancelled = false;
    mapApi
      .searchSites(searchQuery, 20)
      .then((res) => {
        if (!cancelled) setSiteResults(res.sites);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [searchQuery]);

  const flyToBbox = (bbox: [number, number, number, number]) => {
    const viewer = viewerRef.current;
    if (!viewer) return;
    const [west, south, east, north] = bbox;
    const padLon = Math.max((east - west) * 0.4, 0.03);
    const padLat = Math.max((north - south) * 0.4, 0.03);
    viewer.camera.flyTo({
      destination: Cesium.Rectangle.fromDegrees(
        west - padLon,
        south - padLat,
        east + padLon,
        north + padLat
      ),
      duration: 1.4,
    });
  };

  const flyToCoords = (lon: number, lat: number, height: number) => {
    viewerRef.current?.camera.flyTo({
      destination: Cesium.Cartesian3.fromDegrees(lon, lat, height),
      duration: 1.4,
    });
  };

  const zoomCamera = (factor: number) => {
    const viewer = viewerRef.current;
    if (!viewer) return;
    const camHeight = viewer.camera.positionCartographic.height;
    const step = Math.max(camHeight * 0.35, 500);
    if (factor > 0) {
      viewer.camera.zoomIn(step);
    } else {
      viewer.camera.zoomOut(step);
    }
  };

  const handleToggleLayer = (layer: MapLayerMeta) => {
    if (!layer.available) return;
    setVisibleLayers((prev) => ({ ...prev, [layer.id]: !prev[layer.id] }));
  };

  const handleRunOnMap = async () => {
    try {
      setCesiumError(null);
      const started = await intelligenceApi.runIntelligence({
        model_id: selectedModelId,
        dataset_id: selectedDatasetId,
        t1_id: selectedDatasetId,
        t2_id: selectedDatasetId,
      });
      setActiveRun(started);
    } catch (err) {
      setCesiumError(err instanceof Error ? err.message : "Failed to run intelligence.");
    }
  };

  useEffect(() => {
    if (!activeRun) return;
    if (activeRun.status !== "Validating" && activeRun.status !== "Processing") return;

    const id = window.setInterval(async () => {
      try {
        const updated = await intelligenceApi.getRun(activeRun.run_id);
        setActiveRun(updated);
        if (updated.status !== "Validating" && updated.status !== "Processing") {
          window.clearInterval(id);
          if (updated.status === "Completed") {
            // Invalidate prediction datasources so Cesium reloads updated GeoJSON
            const viewer = viewerRef.current;
            for (const lid of ["mineseg_predictions", "minesegsat_predictions", "segformer_predictions", "validated_mining_expansion"]) {
              const ds = dataSourcesRef.current.get(lid);
              if (ds && viewer) {
                viewer.dataSources.remove(ds, true);
                dataSourcesRef.current.delete(lid);
              }
            }
            await refreshOverviewAndVisibleLayers();
          }
        }
      } catch {
        window.clearInterval(id);
      }
    }, 650);

    return () => window.clearInterval(id);
  }, [activeRun, refreshOverviewAndVisibleLayers]);

  const selectedModelMeta = useMemo(
    () => models.find((m) => m.id === selectedModelId) || null,
    [models, selectedModelId]
  );

  return (
    <div className="terrascan-map-page">
      {/* HERO */}
      <section className="tm-hero">
        <div className="eyebrows" style={{ float: "none", marginRight: 0 }}>
          <div className="is-eyebrow" style={{ borderColor: "var(--white)" }}>
            <span className="eyebrow-s">TERRASCAN AI — CESIUMJS 3D GEOSPATIAL INTELLIGENCE</span>
          </div>
          <div className="is-eyebrow" style={{ backgroundColor: "var(--white)", color: "var(--primary)", borderColor: "var(--white)" }}>
            <span className="eyebrow-s">/Map</span>
          </div>
        </div>
        <div className="tm-hero-row">
          <div style={{ display: "flex", flexDirection: "column", gap: "0.75em" }}>
            <h1 className="h1" style={{ color: "var(--white)", fontSize: "3em", lineHeight: 1.05 }}>
              Repository-Derived Mining Intelligence Globe
            </h1>
            <p className="body-m" style={{ color: "rgba(255,255,255,0.8)", maxWidth: "66ch", lineHeight: 1.35 }}>
              Interactive CesiumJS 3D globe rendering standardized WGS84 (EPSG:4326) annotations, site boundaries, satellite footprints, and model predictions extracted from MineSeg, MineSegSAT, TorchGeo, SegFormer, and Temporal Change Detection.
            </p>
          </div>
          <a href="/models" className="tm-btn" style={{ backgroundColor: "var(--white)", color: "var(--primary)", borderColor: "var(--white)" }}>
            Open /models Control Center
          </a>
        </div>
      </section>

      <div className="tm-workspace">
        {cesiumError && (
          <div className="tm-panel" style={{ borderColor: "#b91c1c", backgroundColor: "#fef2f2" }}>
            <span className="tm-label" style={{ color: "#991b1b" }}>Status Alert</span>
            <p className="body-s" style={{ color: "#991b1b" }}>{cesiumError}</p>
          </div>
        )}

        {/* 3-COLUMN INTERACTIVE WORKSPACE: LEFT LAYERS/SEARCH | CENTER CESIUM GLOBE | RIGHT INSPECTOR */}
        <div className="tm-globe-grid">
          {/* LEFT SIDEBAR: LAYERS + SITE SEARCH + MODEL EXECUTION */}
          <div className="tm-panel">
            <div>
              <span className="tm-label">Independent Map Layers ({layers.length})</span>
              <p className="body-s" style={{ fontSize: "0.78em", opacity: 0.7, marginTop: "0.25em", fontWeight: 500 }}>
                Unavailable checkpoints or unprojected pixel datasets are disabled rather than fabricated.
              </p>
            </div>

            <div className="tm-layer-list">
              {layers.map((layer) => (
                <div
                  key={layer.id}
                  className={`tm-layer-item${layer.available ? "" : " is-unavailable"}`}
                >
                  <label style={{ display: "flex", alignItems: "center", gap: "0.5em", cursor: layer.available ? "pointer" : "not-allowed" }}>
                    <input
                      type="checkbox"
                      checked={Boolean(visibleLayers[layer.id])}
                      disabled={!layer.available}
                      onChange={() => handleToggleLayer(layer)}
                    />
                    <span
                      style={{
                        width: "0.8em",
                        height: "0.8em",
                        borderRadius: "2px",
                        backgroundColor: layer.color,
                        border: `1px solid ${layer.stroke}`,
                        flexShrink: 0,
                      }}
                    />
                    <span className="body-s" style={{ fontSize: "0.82em", flex: 1 }}>
                      {layer.name}
                    </span>
                  </label>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.72em", opacity: 0.75 }}>
                    <span>{layer.available ? `${layer.feature_count} features` : "Unavailable"}</span>
                    <span>{layer.available ? `${layer.area_ha} ha` : ""}</span>
                  </div>
                  <span style={{ fontSize: "0.72em", opacity: 0.7, lineHeight: 1.25 }}>
                    {loadingLayerId === layer.id ? "Loading GeoJSON into Cesium..." : layer.status_reason}
                  </span>
                </div>
              ))}
            </div>

            {/* SEARCH MINING SITES */}
            <div style={{ borderTop: "1px solid rgba(21,21,21,0.12)", paddingTop: "0.85em", display: "flex", flexDirection: "column", gap: "0.5em" }}>
              <label className="tm-label" htmlFor="tm-site-search">Search &amp; Zoom to Mining Site</label>
              <input
                id="tm-site-search"
                className="tm-input"
                placeholder="Search Chile, Ghana, Mina Invierno..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <div className="tm-site-results">
                {siteResults.map((site) => (
                  <button
                    key={`${site.site_id}-${site.site_name}`}
                    type="button"
                    className="tm-site-btn"
                    onClick={() => flyToBbox(site.bbox)}
                  >
                    <span className="body-s" style={{ fontSize: "0.8em" }}>{site.site_name}</span>
                    <span style={{ fontSize: "0.7em", opacity: 0.7 }}>
                      {site.classification} · {site.area_ha} ha
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* MODEL & DATASET EXECUTION */}
            <div style={{ borderTop: "1px solid rgba(21,21,21,0.12)", paddingTop: "0.85em", display: "flex", flexDirection: "column", gap: "0.55em" }}>
              <span className="tm-label">Run Model onto Globe</span>
              <select
                className="tm-select"
                aria-label="Select dataset"
                value={selectedDatasetId}
                onChange={(e) => setSelectedDatasetId(e.target.value)}
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
              <select
                className="tm-select"
                aria-label="Select model"
                value={selectedModelId}
                onChange={(e) => setSelectedModelId(e.target.value)}
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id}>{m.name} [{m.readiness}]</option>
                ))}
              </select>
              <button
                type="button"
                className="tm-btn"
                onClick={handleRunOnMap}
                disabled={activeRun?.status === "Validating" || activeRun?.status === "Processing"}
              >
                {activeRun?.status === "Validating" || activeRun?.status === "Processing"
                  ? `${activeRun.status} (${activeRun.progress_pct}%)`
                  : "Execute & Refresh Globe"}
              </button>
              {selectedModelMeta && (
                <span style={{ fontSize: "0.72em", opacity: 0.75 }}>
                  Status: {selectedModelMeta.readiness} — {selectedModelMeta.checkpoint_status}
                </span>
              )}
              {activeRun?.error && (
                <span style={{ fontSize: "0.74em", color: "#b91c1c" }}>
                  {activeRun.status}: {activeRun.error}
                </span>
              )}
            </div>
          </div>

          {/* CENTER: CESIUMJS 3D GLOBE */}
          <div className="tm-globe-wrap">
            <div ref={containerRef} className="tm-cesium-container" aria-label="CesiumJS 3D Mining Globe" />
            <div className="tm-quick-nav">
              <button type="button" className="tm-pill-btn" onClick={() => zoomCamera(1)}>Zoom +</button>
              <button type="button" className="tm-pill-btn" onClick={() => zoomCamera(-1)}>Zoom -</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(79.46, 20.5, 2_200_000)}>India Mines</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(79.465, 11.505, 24_000)}>Neyveli 2018→2024</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(-70.5, -24.5, 2_800_000)}>Chile LSM</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(-1.8, 6.1, 450_000)}>Ghana ASM</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(-71.16, -52.91, 18_000)}>MineSeg S2 Patch</button>
              <button type="button" className="tm-pill-btn" onClick={() => flyToCoords(-88.17, 40.64, 25_000)}>TorchGeo S2</button>
            </div>
          </div>

          {/* RIGHT SIDEBAR: MINING FEATURE INSPECTOR */}
          <div className="tm-panel">
            <div>
              <span className="tm-label">Mining Feature Inspector</span>
              <h2 className="body-l" style={{ fontSize: "1.25em", marginTop: "0.2em" }}>
                {inspected ? inspected.site_name : "Click any polygon on the globe"}
              </h2>
            </div>

            {!inspected ? (
              <p className="body-s" style={{ opacity: 0.72, fontWeight: 500 }}>
                Select any mining site boundary, sector annotation, satellite footprint, or model prediction polygon in Cesium to inspect its repository provenance, CRS, acquisition date, classification, and geodesic area.
              </p>
            ) : (
              <div className="tm-inspector-grid">
                <div className="tm-kv">
                  <span className="tm-label">Site Name / ID</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.site_name} ({inspected.site_id})</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Source Repository</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.source_repository}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Dataset Name</span>
                  <span className="body-s" style={{ fontSize: "0.84em", wordBreak: "break-word" }}>{inspected.dataset_name}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Model Name</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.model_name}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Type (Annotation vs Prediction)</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.record_type}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Classification</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.classification}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Confidence</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.confidence}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Geographic Area (WGS84 Geodesic)</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.area}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Source Imagery</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.source_imagery}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Acquisition Date</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.acquisition_date}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Model Execution Date</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.execution_date}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Original CRS</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.original_crs}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Geometry Type</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.geometry_type}</span>
                </div>
                <div className="tm-kv">
                  <span className="tm-label">Validation Status</span>
                  <span className="body-s" style={{ fontSize: "0.86em" }}>{inspected.validation_status}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* REAL REPOSITORY ANALYTICS */}
        {analytics && (
          <div style={{ display: "flex", flexDirection: "column", gap: "1em" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: "1em" }}>
              <div>
                <span className="tm-label">12. Map Analytics (Real Extracted &amp; Executed Data Only)</span>
                <h2 className="body-xl is-black" style={{ fontSize: "2.1em", marginTop: "0.15em" }}>
                  Geospatial Intelligence Summary
                </h2>
              </div>
            </div>
            <div className="tm-analytics-grid">
              <div className="tm-metric-card">
                <span className="tm-badge is-annotation">Annotation</span>
                <span className="stat_number">{analytics.annotated_mining_sites_total.toLocaleString()}</span>
                <span className="tm-label">Total Annotated Mining Sites (Chile + Ghana + India V2)</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge is-annotation">Annotation</span>
                <span className="stat_number">{analytics.annotated_sector_regions_total.toLocaleString()}</span>
                <span className="tm-label">Mapped Sector &amp; Mask Regions</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge is-annotation">Annotation</span>
                <span className="stat_number">{analytics.annotated_total_area_ha.toLocaleString()} ha</span>
                <span className="tm-label">Annotated Site Boundary Area (Geodesic)</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge is-prediction">Model Prediction</span>
                <span className="stat_number">{analytics.completed_model_predictions}</span>
                <span className="tm-label">Available Model Prediction Runs ({analytics.predicted_mining_area_ha} ha)</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge is-prediction">MineSegSAT</span>
                <span className="stat_number">
                  {analytics.environmentally_impacted_area_ha !== null ? `${analytics.environmentally_impacted_area_ha} ha` : "N/A"}
                </span>
                <span className="tm-label">Environmentally Impacted Area (Requires Checkpoint)</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge is-change">Validated Change</span>
                <span className="stat_number">
                  {analytics.newly_detected_mining_area_ha !== null ? `${analytics.newly_detected_mining_area_ha} ha` : `${analytics.temporal_change_features} features`}
                </span>
                <span className="tm-label">Validated Newly Detected Mining Area</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge">Satellite Data</span>
                <span className="stat_number">{analytics.satellite_footprint_datasets}</span>
                <span className="tm-label">Georeferenced Satellite Footprints (TorchGeo + MineSeg)</span>
              </div>
              <div className="tm-metric-card">
                <span className="tm-badge">History</span>
                <span className="stat_number">{analytics.model_execution_history_count}</span>
                <span className="tm-label">Recorded Model Execution Runs</span>
              </div>
            </div>
          </div>
        )}

        {/* CENTRAL OUTPUT REGISTRY */}
        <div className="tm-panel">
          <div>
            <span className="tm-label">7. Central Output Registry</span>
            <h2 className="body-l" style={{ fontSize: "1.45em", marginTop: "0.2em" }}>
              Repository Datasets, Annotations, Predictions &amp; Validation Status
            </h2>
          </div>
          <div style={{ overflowX: "auto" }}>
            <table className="tm-table">
              <thead>
                <tr>
                  <th>Repository</th>
                  <th>Dataset</th>
                  <th>Model / Architecture</th>
                  <th>Run / Version</th>
                  <th>Acquisition</th>
                  <th>Original CRS</th>
                  <th>Confidence</th>
                  <th>Processing Status</th>
                  <th>Geographic Validation</th>
                </tr>
              </thead>
              <tbody>
                {registry.map((row, idx) => (
                  <tr key={`${row.run_id}-${idx}`}>
                    <td><strong>{row.repository}</strong></td>
                    <td>{row.dataset}</td>
                    <td>{row.model} ({row.architecture})</td>
                    <td>{row.run_id} / {row.version}</td>
                    <td>{row.acquisition_date}</td>
                    <td>{row.crs}</td>
                    <td>{String(row.confidence)}</td>
                    <td>{row.processing_status}</td>
                    <td>{row.geographic_validation_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
