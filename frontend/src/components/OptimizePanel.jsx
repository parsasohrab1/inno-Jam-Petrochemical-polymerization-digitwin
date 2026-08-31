import { useState } from "react";
import { api } from "../api.js";

export default function OptimizePanel({ unit, meta, onApplied }) {
  const grades = meta?.grades ?? [];
  const [grade, setGrade] = useState(meta?.active_grade ?? grades[0]?.key);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  async function run(apply) {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.optimize(unit, grade, apply);
      setRes(r);
      if (apply && r.applied) onApplied?.();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card col-6">
      <h2>Real-time optimization · SLSQP (FR-6)</h2>
      <div className="row">
        <select value={grade} onChange={(e) => setGrade(e.target.value)}>
          {grades.map((g) => (
            <option key={g.key} value={g.key}>
              {g.label} — MI {g.target_mi}, ρ {g.target_density}
            </option>
          ))}
        </select>
        <button onClick={() => run(false)} disabled={busy}>Optimize</button>
        <button
          className="primary"
          onClick={() => run(true)}
          disabled={busy || !res?.within_spec}
          title={res?.within_spec ? "" : "only dispatchable when target reachable"}
        >
          Apply → APC
        </button>
      </div>
      {err && <div className="err" style={{ marginTop: 8 }}>{err}</div>}
      {res && (
        <div style={{ marginTop: 12 }}>
          <div className="small row between">
            <span className={res.within_spec ? "ok" : "muted"}>
              {res.within_spec ? "within spec" : "best achievable"} · {res.method} ({res.iterations} it)
            </span>
            <span className="muted">Δmargin {res.economic_margin_delta_usd_h.toFixed(0)} $/h</span>
          </div>
          <table style={{ marginTop: 8 }}>
            <thead>
              <tr><th>MV</th><th className="num">baseline</th><th className="num">optimized</th></tr>
            </thead>
            <tbody>
              {Object.keys(res.setpoints).map((k) => (
                <tr key={k}>
                  <td>{k}</td>
                  <td className="num">{res.baseline_setpoints[k].toFixed(4)}</td>
                  <td className="num">{res.setpoints[k].toFixed(4)}</td>
                </tr>
              ))}
              <tr>
                <td>MI</td>
                <td className="num">{res.baseline_quality.mi.toFixed(2)}</td>
                <td className="num"><b>{res.predicted_quality.mi.toFixed(2)}</b></td>
              </tr>
              <tr>
                <td>density</td>
                <td className="num">{res.baseline_quality.density.toFixed(1)}</td>
                <td className="num"><b>{res.predicted_quality.density.toFixed(1)}</b></td>
              </tr>
            </tbody>
          </table>
          {res.applied && <div className="ok small" style={{ marginTop: 6 }}>Applied to twin setpoints.</div>}
        </div>
      )}
    </div>
  );
}
