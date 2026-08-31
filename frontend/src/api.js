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

export const api = {
  health: () => j("/health"),
  units: () => j("/units"),
  unit: (u) => j(`/units/${u}`),
  snapshot: (u) => j(`/units/${u}/snapshot`),
  predict: (u, horizon) => j(`/predict/${u}/quality?horizon=${horizon}`),
  whatif: (unit, changes, horizon_min) =>
    j("/whatif", { method: "POST", body: JSON.stringify({ unit, changes, horizon_min }) }),
  setpoints: (u, setpoints, actor = "operator", reason = "dashboard") =>
    j(`/units/${u}/setpoints`, {
      method: "PUT",
      body: JSON.stringify({ setpoints, actor, reason }),
    }),
  setGrade: (u, g) => j(`/units/${u}/grade/${g}`, { method: "PUT" }),
  optimize: (unit, grade, apply = false) =>
    j("/optimize", { method: "POST", body: JSON.stringify({ unit, grade, apply }) }),
  scenarioBatch: (unit, scenarios, horizon_min) =>
    j("/scenarios/batch", {
      method: "POST",
      body: JSON.stringify({ unit, scenarios, horizon_min }),
    }),
  history: (u, tag, minutes) => j(`/data/${u}/history?tag=${encodeURIComponent(tag)}&minutes=${minutes}`),
  predictions: (u) => j(`/data/${u}/predictions`),
  softSensor: (u) => j(`/models/${u}/soft-sensor`),
  report: (u, period) => j(`/reports/${u}/quality?period=${period}`),
  anomalyEvents: (u) => j(`/anomaly/events?unit=${u}`),
  ackEvent: (id) => j(`/anomaly/events/${id}/ack`, { method: "POST" }),
  lab: (unit, mi, density) =>
    j("/data/lab", { method: "POST", body: JSON.stringify({ unit, mi, density }) }),
  disturbance: (u, payload) =>
    j(`/units/${u}/disturbance`, { method: "POST", body: JSON.stringify(payload) }),
  clearDisturbance: (u) => j(`/units/${u}/disturbance`, { method: "DELETE" }),
  transitionStatus: () => j("/transition/status"),
  transitionOptimize: (unit, to_grade, from_grade, window_min, apply = false) =>
    j("/transition/optimize", {
      method: "POST",
      body: JSON.stringify({ unit, to_grade, from_grade, window_min, apply }),
    }),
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
