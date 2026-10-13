// Thin API client for the Digital Twin backend (same-origin via Vite proxy).
const BASE = "/api/v1";

async function j(path, opts) {
  const r = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!r.ok) {
    let body;
    try {
      body = await r.json();
    } catch {
      body = { detail: r.statusText };
    }
    const err = new Error(body.detail?.message || body.detail || `HTTP ${r.status}`);
    err.status = r.status;
    err.body = body;
    throw err;
  }
  return r.json();
}
const post = (p, b) => j(p, { method: "POST", body: JSON.stringify(b || {}) });

export const api = {
  // --- core / meta -------------------------------------------------
  health: () => j("/health"),
  stats: () => j("/stats"),
  units: () => j("/units"),
  unit: (u) => j(`/units/${u}`),
  snapshot: (u) => j(`/units/${u}/snapshot`),
  setpoints: (u, setpoints, actor = "operator", reason = "dashboard") =>
    j(`/units/${u}/setpoints`, { method: "PUT", body: JSON.stringify({ setpoints, actor, reason }) }),
  setGrade: (u, g) => j(`/units/${u}/grade/${g}`, { method: "PUT" }),
  disturbance: (u, payload) => post(`/units/${u}/disturbance`, payload),
  clearDisturbance: (u) => j(`/units/${u}/disturbance`, { method: "DELETE" }),

  // --- prediction / what-if / optimisation ------------------------
  predict: (u, horizon) => j(`/predict/${u}/quality?horizon=${horizon}`),
  whatif: (unit, changes, horizon_min) => post("/whatif", { unit, changes, horizon_min }),
  optimize: (unit, grade, apply = false) => post("/optimize", { unit, grade, apply }),
  multiObjective: (unit, weights, n_samples = 600, apply = false) =>
    post("/optimize/multiobjective", { unit, weights, n_samples, apply }),
  scenarioGuard: (unit, changes, horizon_min = 120) =>
    post(`/units/${unit}/scenario-guard`, { changes, horizon_min }),
  transitionStatus: () => j("/transition/status"),
  transitionOptimize: (unit, to_grade, from_grade, window_min, apply = false) =>
    post("/transition/optimize", { unit, to_grade, from_grade, window_min, apply }),

  // --- TRL / validation / ingestion --------------------------
  trl: () => j("/trl"),
  trlValidate: (quick = true) => post(`/trl/validate?quick=${quick}`),
  trlValidateStatus: () => j("/trl/validate/status"),
  ingestionStatus: () => j("/ingestion/status"),

  // --- quality control & improvement ---------------------------
  qcOverview: (u) => j(`/qc/overview${u ? `?unit=${u}` : ""}`),
  qcControlChart: (u, grade, metric = "mfr", n = 40) =>
    j(`/qc/control-chart?unit=${u}&grade=${encodeURIComponent(grade)}&metric=${metric}&n=${n}`),
  qcLots: (q = "") => j(`/qc/lots${q}`),
  qcSetDisposition: (id, disposition, note) =>
    j(`/qc/lots/${id}/disposition`, { method: "PUT", body: JSON.stringify({ disposition, note, by: "quality_manager" }) }),
  qcPareto: (u) => j(`/qc/pareto${u ? `?unit=${u}` : ""}`),
  qcImprovement: (u) => j(`/qc/improvement${u ? `?unit=${u}` : ""}`),
  qcLabCorrelation: (u) => j(`/qc/lab-correlation${u ? `?unit=${u}` : ""}`),
  qcNcr: (q = "") => j(`/qc/ncr${q}`),
  qcNcrUpdate: (id, status, note) =>
    j(`/qc/ncr/${id}`, { method: "PATCH", body: JSON.stringify({ status, note }) }),
  qcNcrCreate: (payload) => post("/qc/ncr", payload),
  qcScan: () => post("/qc/scan"),

  // --- quality optimisation ------------------------------------
  grades: (q = "") => j(`/grades${q}`),
  gradeSheet: (k) => j(`/grades/${encodeURIComponent(k)}`),
  qualityWorkspace: (u, grade) => j(`/units/${u}/quality/workspace${grade ? `?grade=${grade}` : ""}`),
  qualityCompliance: (u, grade) => j(`/units/${u}/quality/compliance${grade ? `?grade=${grade}` : ""}`),
  qualityCapability: (u, grade) => j(`/units/${u}/quality/capability${grade ? `?grade=${grade}` : ""}`),
  qualityGiveaway: (u, grade) => j(`/units/${u}/quality/giveaway${grade ? `?grade=${grade}` : ""}`),
  qualityOptimize: (u, grade, apply = false) => post(`/units/${u}/quality/optimize`, { grade, apply }),
  setQualityGrade: (u, grade) => j(`/units/${u}/quality/grade/${grade}`, { method: "PUT" }),

  // --- monitoring: sensors / equipment / energy / quality --------
  sensors: (u) => j(`/units/${u}/sensors`),
  allSensors: () => j("/sensors"),
  equipment: (u) => j(`/units/${u}/equipment`),
  energy: (u) => j(`/units/${u}/energy`),
  plantEnergy: () => j("/energy"),
  qualityIndex: (u) => j(`/units/${u}/quality-index`),
  qualityForecast: (u, horizon = 60) => j(`/units/${u}/quality-forecast?horizon=${horizon}`),
  processData: (u) => j(`/units/${u}/process-data`),
  processTimeseries: (u, minutes = 60) => j(`/units/${u}/process-timeseries?minutes=${minutes}`),
  benchmark: () => j("/benchmark"),
  dataCatalog: (u, minutes = 60) => j(`/units/${u}/data-catalog?minutes=${minutes}`),
  monitoring: (u) => j(`/units/${u}/monitoring`),
  rto: (u) => j(`/units/${u}/rto`),
  advisor: (u) => j(`/units/${u}/advisor`),
  applyRecommendation: (u, action, actor = "operator") =>
    post(`/units/${u}/apply-recommendation`, { action, actor }),

  // --- data / history / reports ----------------------------------
  history: (u, tag, minutes) => j(`/data/${u}/history?tag=${encodeURIComponent(tag)}&minutes=${minutes}`),
  predictions: (u) => j(`/data/${u}/predictions`),
  softSensor: (u) => j(`/models/${u}/soft-sensor`),
  report: (u, period) => j(`/reports/${u}/quality?period=${period}`),
  lab: (unit, mi, density) => post("/data/lab", { unit, mi, density }),
  audit: (limit = 100) => j(`/audit?limit=${limit}`),
  anomalyEvents: (u) => j(`/anomaly/events?unit=${u}`),
  ackEvent: (id) => post(`/anomaly/events/${id}/ack`),

  // --- business: notifications / commercial / sales / market ----
  notifications: (q = "") => j(`/notifications${q}`),
  scanNotifications: () => post("/notifications/scan"),
  dispatchNotification: (id) => post(`/notifications/${id}/dispatch`),
  ackNotification: (id) => post(`/notifications/${id}/ack`),
  inventory: () => j("/commercial/inventory"),
  commercialRecs: () => j("/commercial/recommendations"),
  adjustStock: (unit, delta_t) => post("/commercial/adjust-stock", { unit, delta_t }),
  customers: (q = "") => j(`/sales/customers${q}`),
  orders: () => j("/sales/orders"),
  evaluateCustomer: (payload) => post("/sales/customers/evaluate", payload),
  addCustomer: (payload) => post("/sales/customers", payload),
  createOrder: (payload) => post("/sales/orders", payload),
  market: () => j("/market"),
  marketHistory: (grade) => j(`/market/history/${encodeURIComponent(grade)}`),

  // --- integrations --------------------------------------------
  integrations: () => j("/integrations"),
  integrationEvents: (limit = 50) => j(`/integrations/events?limit=${limit}`),
  testIntegration: (sys) => post(`/integrations/${sys}/test`),
};

export function openStream(onMessage) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}${BASE}/ws/stream`);
  ws.onmessage = (e) => {
    try {
      onMessage(JSON.parse(e.data));
    } catch {
      /* ignore */
    }
  };
  return ws;
}
