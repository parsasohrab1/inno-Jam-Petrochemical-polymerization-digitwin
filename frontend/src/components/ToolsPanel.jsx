import { useState } from "react";
import { api } from "../api.js";

// Operator/engineer utilities: inject a LIMS lab result (feeds the hybrid
// corrector) and inject/clear a process disturbance (test scenarios T-1/T-2).
export default function ToolsPanel({ unit, snapshot }) {
  const [mi, setMi] = useState("");
  const [density, setDensity] = useState("");
  const [msg, setMsg] = useState(null);

  const q = snapshot?.hybrid || {};

  async function sendLab() {
    setMsg(null);
    try {
      const r = await api.lab(
        unit,
        mi === "" ? null : Number(mi),
        density === "" ? null : Number(density)
      );
      setMsg(`lab accepted · corrector: ${r.hybrid_corrector.mi?.mode ?? "-"}`);
      setMi("");
      setDensity("");
    } catch (e) {
      setMsg(e.message);
    }
  }

  return (
    <div className="card col-4">
      <h2>LIMS & test hooks</h2>
      <div className="small muted">
        model now: MI {q.mi?.toFixed?.(2)} · ρ {q.density?.toFixed?.(1)}
      </div>
      <div className="row" style={{ marginTop: 8 }}>
        <input placeholder="lab MI" value={mi} style={{ width: 90 }} onChange={(e) => setMi(e.target.value)} />
        <input placeholder="lab ρ" value={density} style={{ width: 90 }} onChange={(e) => setDensity(e.target.value)} />
        <button onClick={sendLab}>Submit LIMS</button>
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <button onClick={() => api.disturbance(unit, { ua_factor: 0.4 }).then(() => setMsg("cooling loss injected"))}>
          Inject cooling loss
        </button>
        <button onClick={() => api.disturbance(unit, { catalyst_activity_factor: 1.15 }).then(() => setMsg("catalyst surge injected"))}>
          Catalyst surge
        </button>
        <button onClick={() => api.clearDisturbance(unit).then(() => setMsg("disturbances cleared"))}>
          Clear
        </button>
      </div>
      {msg && <div className="small" style={{ marginTop: 8 }}>{msg}</div>}
    </div>
  );
}
