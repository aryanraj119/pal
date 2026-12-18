import React from "react";

export interface RouteMeta {
  path: string;
  label: string;
  namespace: string;
  eyebrow: string;
  title: string;
  lead: string;
  items: Array<{
    title: string;
    description: string;
  }>;
  nextLabel: string;
  nextPath: string;
}

export const ROUTES: Record<string, RouteMeta> = {
  "/solution": {
    path: "/solution",
    label: "Solution",
    namespace: "Solution",
    eyebrow: "PS07 Pipeline",
    title: "Five-Stage Earth Observation Solution",
    lead: "End-to-end Sentinel-2 processing pipeline built for PS07 — from raw satellite ingestion to interactive spatial insights.",
    items: [
      {
        title: "01. Satellite Ingestion & Cloud Masking",
        description: "Automated multi-temporal Sentinel-2 imagery acquisition with QA/cloud-probability masking and composite generation.",
      },
      {
        title: "02. Spectral Feature Engineering",
        description: "Computation of NDVI, NDWI, NDBI, and normalized band stacks calibrated for multi-class land cover separation.",
      },
      {
        title: "03. Semantic Segmentation Inference",
        description: "Tiled inference engine running U-Net and SegFormer models with overlap blending and confidence calibration.",
      },
      {
        title: "04. Confidence & Quality Gating",
        description: "Pixel-level entropy and agreement checks that flag low-confidence predictions and label ambiguity.",
      },
      {
        title: "05. Interactive Exploration & Export",
        description: "Web-ready spatial layers, class-area breakdowns, and reproducible summary metrics for decision makers.",
      },
    ],
    nextLabel: "Models",
    nextPath: "/models",
  },
  "/models": {
    path: "/models",
    label: "Models",
    namespace: "Models",
    eyebrow: "Model Architecture",
    title: "U-Net, SegFormer & Quantitative Benchmarks",
    lead: "Comparing classical baselines against convolutional and transformer-based segmentation architectures across validation splits.",
    items: [
      {
        title: "Baseline Benchmark",
        description: "Thresholded spectral indices and Random Forest pixel classifier establishing a fast, interpretable reference floor.",
      },
      {
        title: "U-Net (CNN)",
        description: "Encoder-decoder architecture with skip connections preserving fine spatial boundaries on heterogeneous terrain.",
      },
      {
        title: "SegFormer (Transformer)",
        description: "Hierarchical Mix-Transformer backbone capturing multi-scale global context across large contiguous land parcels.",
      },
      {
        title: "Evaluation Metrics",
        description: "Tracked via mIoU, macro F1, per-class precision/recall, and boundary F-score on held-out geographic tiles.",
      },
      {
        title: "Calibration & Ensembling",
        description: "Temperature scaling and probability averaging to align predicted class confidence with empirical accuracy.",
      },
    ],
    nextLabel: "Data Quality",
    nextPath: "/data-quality",
  },
  "/data-quality": {
    path: "/data-quality",
    label: "Data Quality",
    namespace: "Data Quality",
    eyebrow: "Reliability & Limits",
    title: "Limitations, Label Quality & Confidence Layer",
    lead: "Transparent accounting of dataset noise, seasonal cloud artifacts, and how the confidence layer prevents silent failures.",
    items: [
      {
        title: "Label Quality Audit",
        description: "Cross-checking reference masks against high-resolution imagery to quantify class boundary noise and mixed pixels.",
      },
      {
        title: "Known Limitations",
        description: "10m Sentinel-2 spatial resolution limits sub-pixel structures; persistent cloud cover reduces temporal density.",
      },
      {
        title: "Confidence Layer",
        description: "Per-pixel predictive entropy and margin maps surface uncertain regions instead of forcing hard class assignments.",
      },
      {
        title: "Domain Shift Checks",
        description: "Monitoring spectral drift across seasons and unseen tiles before surfacing outputs to downstream users.",
      },
    ],
    nextLabel: "About",
    nextPath: "/about",
  },
  "/about": {
    path: "/about",
    label: "About",
    namespace: "About",
    eyebrow: "Team ROXXON",
    title: "Built by ROXXON for Real-World Land Intelligence",
    lead: "Who we are, the ground-truth gap we are solving, and the researchers, planners, and analysts this platform serves.",
    items: [
      {
        title: "Team ROXXON",
        description: "A multidisciplinary engineering and ML team focused on making satellite-scale segmentation trustworthy and accessible.",
      },
      {
        title: "The Problem",
        description: "Manual land-cover mapping cannot keep pace with rapid urban, agricultural, and ecological change.",
      },
      {
        title: "Target Users",
        description: "Urban planners, environmental researchers, and local decision-makers needing clear, auditable spatial change metrics.",
      },
    ],
    nextLabel: "Rounds",
    nextPath: "/rounds",
  },
  "/rounds": {
    path: "/rounds",
    label: "Rounds",
    namespace: "Rounds",
    eyebrow: "Datathon Progress",
    title: "One Write-Up Per Datathon Round",
    lead: "Iterative engineering log documenting hypotheses, experiments, validation gains, and trade-offs across each round.",
    items: [
      {
        title: "Round 1 — Baseline & Data Audit",
        description: "Established clean train/validation splits, spectral index baselines, and initial label-noise diagnostics.",
      },
      {
        title: "Round 2 — U-Net & SegFormer Training",
        description: "Trained segmentation backbones, tuned class-balanced loss functions, and improved rare-class recall.",
      },
      {
        title: "Round 3 — Confidence Layer & Interface",
        description: "Added uncertainty overlays, interactive exploration views, and end-to-end packaging for evaluation.",
      },
    ],
    nextLabel: "Contact",
    nextPath: "/contact",
  },
  "/contact": {
    path: "/contact",
    label: "Contact",
    namespace: "Contact",
    eyebrow: "Demo & Repository",
    title: "Connect With Team ROXXON",
    lead: "Access the live interactive demo, inspect source repositories, or reach out to the team directly.",
    items: [
      {
        title: "Live Demo",
        description: "Explore the interactive pipeline outputs and model comparison layers directly from this web application.",
      },
      {
        title: "Source Repository",
        description: "Full codebase, training scripts, and reproducible configuration available on GitHub (aryanraj119/pal).",
      },
      {
        title: "Team Contact",
        description: "Reach Team ROXXON for datathon review, technical walkthroughs, or collaboration inquiries.",
      },
    ],
    nextLabel: "Roadmap",
    nextPath: "/roadmap",
  },
  "/roadmap": {
    path: "/roadmap",
    label: "Roadmap",
    namespace: "Roadmap",
    eyebrow: "Future Work",
    title: "Scaling Beyond the Datathon",
    lead: "Planned technical milestones for higher temporal cadence, multi-sensor fusion, and regional scaling.",
    items: [
      {
        title: "Multi-Sensor Fusion",
        description: "Integrating Sentinel-1 SAR alongside optical Sentinel-2 imagery to maintain coverage under persistent cloud cover.",
      },
      {
        title: "Temporal Change Alerts",
        description: "Automated quarter-over-quarter change detection with calibrated confidence thresholds and area deltas.",
      },
      {
        title: "Regional Scaling",
        description: "Expanding tile pipelines and COG serving infrastructure to support multi-city and national monitoring.",
      },
    ],
    nextLabel: "Home",
    nextPath: "/",
  },
};

export const RoutePage: React.FC<{ route: RouteMeta }> = ({ route }) => {
  return (
    <>
      <section
        style={{
          backgroundColor: "var(--primary)",
          color: "var(--white)",
          padding: "10em var(--_spacings---site-margin) 6em",
          minHeight: "55vh",
          display: "flex",
          flexDirection: "column",
          justifyContent: "flex-end",
          gap: "2em",
        }}
      >
        <div className="eyebrows" style={{ float: "none", marginRight: 0 }}>
          <div className="is-eyebrow" style={{ borderColor: "var(--white)" }}>
            <span className="eyebrow-s">{route.eyebrow}</span>
          </div>
          <div className="is-eyebrow" style={{ backgroundColor: "var(--white)", color: "var(--primary)", borderColor: "var(--white)" }}>
            <span className="eyebrow-s">{route.label}</span>
          </div>
        </div>
        <h1 className="h1" style={{ color: "var(--white)", fontSize: "3.5em", lineHeight: 1.05, maxWidth: "18ch" }}>
          {route.title}
        </h1>
        <p className="body-m" style={{ color: "rgba(255,255,255,0.78)", maxWidth: "56ch", lineHeight: 1.35 }}>
          {route.lead}
        </p>
      </section>

      <section
        style={{
          backgroundColor: "var(--light-green)",
          color: "var(--primary)",
          padding: "6em var(--_spacings---site-margin)",
          display: "flex",
          flexDirection: "column",
          gap: "3em",
        }}
      >
        <div className="is-grid-3">
          {route.items.map((item) => (
            <div
              key={item.title}
              className="service-card"
              style={{
                backgroundColor: "var(--white)",
                aspectRatio: "auto",
                minHeight: "16em",
                gap: "1.5em",
              }}
            >
              <span className="eyebrow-s" style={{ opacity: 0.55 }}>
                {route.label}
              </span>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75em" }}>
                <h2 className="body-l" style={{ fontSize: "1.5em", position: "static" }}>
                  {item.title}
                </h2>
                <p className="body-s" style={{ fontWeight: 500, opacity: 0.8, lineHeight: 1.4 }}>
                  {item.description}
                </p>
              </div>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", gap: "1em", flexWrap: "wrap", alignItems: "center" }}>
          <a href={route.nextPath} className="button w-inline-block" data-wf--button--variant="base">
            <div className="button_inner">
              <div className="w-layout-hflex button-inner_content">
                <div className="label-wrap" style={{ paddingLeft: "1em", paddingRight: "1em" }}>
                  <span className="button_label-small">Next: {route.nextLabel}</span>
                </div>
                <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 32 32" fill="none" className="button-arrow">
                  <rect width="32" height="32" rx="4" fill="currentColor" className="arrow-bg" />
                  <path d="M14 10.9388C14 10.5487 14.4767 10.3533 14.7556 10.6292L19.8704 15.6903C20.0432 15.8614 20.0432 16.1386 19.8704 16.3097L14.7556 21.3708C14.4767 21.6467 14 21.4513 14 21.0612V10.9388Z" fill="currentColor" className="arrow-arrow" />
                </svg>
              </div>
            </div>
          </a>
          <a href="/" className="button w-inline-block" data-wf--button--variant="base" style={{ opacity: 0.8 }}>
            <div className="button_inner">
              <div className="w-layout-hflex button-inner_content">
                <div className="label-wrap" style={{ paddingLeft: "1em", paddingRight: "1em" }}>
                  <span className="button_label-small">Back to Home</span>
                </div>
              </div>
            </div>
          </a>
        </div>
      </section>
    </>
  );
};
