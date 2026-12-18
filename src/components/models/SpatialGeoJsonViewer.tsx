import React, { useEffect, useMemo, useState } from "react";
import { intelligenceApi, IntelligenceRun } from "../../services/intelligenceApi";

interface GeoFeature {
  type: string;
  id?: number | string;
  properties: Record<string, unknown>;
  geometry: {
    type: string;
    coordinates: unknown;
  };
}

interface LayerState {
  id: string;
  label: string;
  color: string;
  url: string;
  enabled: boolean;
  features: GeoFeature[];
  metadata?: Record<string, unknown>;
}

function extractRings(geometry: GeoFeature["geometry"]): number[][][] {
  if (!geometry) return [];
  if (geometry.type === "Polygon") {
    return geometry.coordinates as number[][][];
  }
  if (geometry.type === "MultiPolygon") {
    const polys = geometry.coordinates as number[][][][];
    return polys.flat();
  }
  return [];
}

export const SpatialGeoJsonViewer: React.FC<{
  run: IntelligenceRun | null;
  cesiumNote: string;
}> = ({ run, cesiumNote }) => {
  const [layers, setLayers] = useState<LayerState[]>([]);
  const [selectedFeature, setSelectedFeature] = useState<{
    layer: string;
    props: Record<string, unknown>;
  } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedFeature(null);
    setLoadError(null);
    if (!run || run.status !== "Completed" || !run.artifacts) {
      setLayers([]);
      return;
    }

    const candidates: Array<{ id: string; label: string; color: string; url: string }> = [];
    if (run.model_id === "temporal_change") {
      if (run.artifacts.t1_geojson) {
        candidates.push({ id: "t1", label: "T1 Mining Boundaries", color: "#94a3b8", url: run.artifacts.t1_geojson });
      }
      if (run.artifacts.t2_geojson) {
        candidates.push({ id: "t2", label: "T2 Mining Boundaries", color: "#f47920", url: run.artifacts.t2_geojson });
      }
      if (run.artifacts.gained_geojson) {
        candidates.push({ id: "gained", label: "Newly Detected Mining", color: "#ef4444", url: run.artifacts.gained_geojson });
      }
      if (run.artifacts.lost_geojson) {
        candidates.push({ id: "lost", label: "Removed Mining", color: "#22c55e", url: run.artifacts.lost_geojson });
      }
    } else if (run.artifacts.geojson) {
      const label =
        run.model_id === "unet_mineseg"
          ? "U-Net Prediction Polygons"
          : run.model_id === "segformer_minesegsat"
          ? "SegFormer Prediction Polygons"
          : "RF Verification Polygons";
      candidates.push({ id: "pred", label, color: "#f47920", url: run.artifacts.geojson });
    }

    let cancelled = false;
    Promise.all(
      candidates.map(async (c) => {
        const gj = await intelligenceApi.fetchGeoJson(c.url);
        return {
          ...c,
          enabled: true,
          features: gj.features || [],
          metadata: gj.metadata,
        };
      })
    )
      .then((loaded) => {
        if (!cancelled) setLayers(loaded);
      })
      .catch((err: unknown) => {
        if (!cancelled) setLoadError(err instanceof Error ? err.message : "Failed to load GeoJSON layers.");
      });

    return () => {
      cancelled = true;
    };
  }, [run]);

  const { viewBox, pathItems } = useMemo(() => {
    const visible = layers.filter((l) => l.enabled);
    const pts: Array<[number, number]> = [];
    for (const l of visible) {
      for (const f of l.features) {
        for (const ring of extractRings(f.geometry)) {
          for (const coord of ring) {
            if (coord.length >= 2) pts.push([coord[0], coord[1]]);
          }
        }
      }
    }
    if (pts.length === 0) {
      return { viewBox: "0 0 100 100", pathItems: [] };
    }
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const [x, y] of pts) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    const spanX = Math.max(maxX - minX, 1e-6);
    const spanY = Math.max(maxY - minY, 1e-6);
    const W = 800;
    const H = 500;
    const pad = 28;
    const scale = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY);
    const offsetX = (W - spanX * scale) / 2;
    const offsetY = (H - spanY * scale) / 2;

    const project = (x: number, y: number): [number, number] => [
      offsetX + (x - minX) * scale,
      H - (offsetY + (y - minY) * scale),
    ];

    const items: Array<{
      key: string;
      d: string;
      color: string;
      layerLabel: string;
      props: Record<string, unknown>;
    }> = [];

    visible.forEach((l) => {
      l.features.forEach((f, idx) => {
        const rings = extractRings(f.geometry);
        const d = rings
          .map((ring) =>
            ring
              .map(([x, y], i) => {
                const [px, py] = project(x, y);
                return `${i === 0 ? "M" : "L"}${px.toFixed(2)},${py.toFixed(2)}`;
              })
              .join(" ") + " Z"
          )
          .join(" ");
        if (d) {
          items.push({
            key: `${l.id}-${idx}`,
            d,
            color: l.color,
            layerLabel: l.label,
            props: f.properties || {},
          });
        }
      });
    });

    return { viewBox: `0 0 ${W} ${H}`, pathItems: items };
  }, [layers]);

  const toggleLayer = (id: string) => {
    setLayers((prev) => prev.map((l) => (l.id === id ? { ...l, enabled: !l.enabled } : l)));
  };

  if (!run || run.status !== "Completed") {
    return (
      <div className="mcc-panel">
        <span className="eyebrow-s">Geospatial & Boundary Vector Inspector</span>
        <p className="body-s" style={{ opacity: 0.72 }}>
          Execute a model run to load generated GeoJSON mining polygons, projected geodesic area calculations, and layer controls.
        </p>
      </div>
    );
  }

  return (
    <div className="mcc-panel">
      <div className="mcc-status-bar" style={{ borderTop: "none", paddingTop: 0 }}>
        <div>
          <span className="eyebrow-s">Geospatial Vector & Boundary Output</span>
          <h3 className="body-l" style={{ fontSize: "1.35em", marginTop: "0.25em" }}>
            Generated GeoJSON Polygons ({run.geospatial?.output_crs || "EPSG:4326"})
          </h3>
        </div>
        <div className="mcc-badges">
          <span className="mcc-badge">
            {run.geospatial?.georeferenced ? `CRS: ${run.geospatial.source_crs}` : "Unprojected Pixel Space"}
          </span>
          <span className="mcc-badge is-accent">
            {run.geospatial?.polygon_count ?? 0} Polygons
          </span>
          <a href="/Map" className="mcc-btn" style={{ padding: "0.4em 0.8em" }}>
            Open in Cesium 3D (/Map)
          </a>
        </div>
      </div>

      <p className="body-s" style={{ opacity: 0.72, fontWeight: 500 }}>
        {cesiumNote}
      </p>

      {loadError && <p className="body-s" style={{ color: "#b91c1c" }}>{loadError}</p>}

      <div className="mcc-spatial-box">
        <div>
          <svg viewBox={viewBox} className="mcc-svg-canvas" role="img" aria-label="GeoJSON mining boundaries">
            {pathItems.map((item) => (
              <path
                key={item.key}
                d={item.d}
                fill={item.color}
                fillOpacity={0.35}
                stroke={item.color}
                strokeWidth={1.6}
                style={{ cursor: "pointer" }}
                onClick={() => setSelectedFeature({ layer: item.layerLabel, props: item.props })}
              />
            ))}
          </svg>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "1em" }}>
          <div className="mcc-field">
            <span className="mcc-label">Layer Controls</span>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.45em" }}>
              {layers.map((l) => (
                <label
                  key={l.id}
                  style={{ display: "flex", alignItems: "center", gap: "0.55em", cursor: "pointer" }}
                >
                  <input
                    type="checkbox"
                    checked={l.enabled}
                    onChange={() => toggleLayer(l.id)}
                  />
                  <span
                    style={{
                      width: "0.85em",
                      height: "0.85em",
                      borderRadius: "2px",
                      backgroundColor: l.color,
                      display: "inline-block",
                    }}
                  />
                  <span className="body-s" style={{ fontSize: "0.85em", fontWeight: 500 }}>
                    {l.label} ({l.features.length})
                  </span>
                </label>
              ))}
            </div>
          </div>

          <div className="mcc-kv-list">
            <div className="mcc-kv">
              <span className="mcc-label">Area Method</span>
              <span className="body-s" style={{ fontSize: "0.82em", fontWeight: 500 }}>
                {run.geospatial?.area_calculation_method}
              </span>
            </div>
            <div className="mcc-kv">
              <span className="mcc-label">Predicted Area</span>
              <span className="body-s" style={{ fontSize: "0.85em" }}>
                {run.geospatial?.georeferenced
                  ? `${run.geospatial.predicted_mining_area_ha} ha (${run.geospatial.predicted_mining_area_m2} m²)`
                  : `${run.geospatial?.predicted_mining_pixels ?? 0} px (unprojected)`}
              </span>
            </div>
          </div>

          {selectedFeature && (
            <div className="mcc-kv" style={{ borderTopColor: "var(--accent)" }}>
              <span className="mcc-label">Selected Site Polygon — {selectedFeature.layer}</span>
              <span className="body-s" style={{ fontSize: "0.82em", fontWeight: 500 }}>
                {selectedFeature.props.area_ha !== undefined
                  ? `Area: ${selectedFeature.props.area_ha} ha (${selectedFeature.props.area_m2} m²)`
                  : `Pixel Area: ${selectedFeature.props.area_px ?? "n/a"} px`}
                {selectedFeature.props.mean_confidence !== undefined && selectedFeature.props.mean_confidence !== null
                  ? ` · Mean confidence: ${selectedFeature.props.mean_confidence}`
                  : ""}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
