import { useEffect, useState } from "react";
import { api } from "../api.js";
import TrendChart from "./TrendChart.jsx";

// Protected capability (invention disclosure JAM-DT-001). The panel renders a
// "locked" state when the backend has no DT_IPVAULT_KEY.
export default function TransitionPanel({ unit, meta, onApplied }) {
  const grades = meta?.grades ?? [];
  const [status, setStatus] = useState(null);
  const [toGrade, setToGrade] = useState(grades[1]?.key ?? grades[0]?.key);
  const [windowMin, setWindowMin] = useState(150);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  useEffect(() => {
    api.transitionStatus().then(setStatus).catch(() => setStatus({ available: false }));
  }, []);

  useEffect(() => {
    setToGrade(grades[1]?.key ?? grades[0]?.key);
    setRes(null);
  }, [meta?.key]);

  async function run(apply) {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.transitionOptimize(unit, toGrade, meta.active_grade, windowMin, apply);
      setRes(r);
      if (apply && r.applied) onApplied?.();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (status && !status.available) {
    return (
      <div className="card col-6">
        <h2>Grade-transition optimizer · JAM-DT-001 <span className="pill locked">protected</span></h2>
        <div className="locked-box">
          <div className="lock">🔒</div>
          <p>
            This capability is a sealed trade-secret module. It is disabled because the
            server was started without <span className="mono">DT_IPVAULT_KEY</span>.
          </p>
          <p className="small">{status.load_error}</p>
          <p className="small muted">
            Authorised personnel: set the passphrase and restart the backend, or run{" "}
            <span className="mono">python -m tools.ipvault unseal</span>.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="card col-6">
      <h2>
        Grade-transition optimizer · JAM-DT-001{" "}
        <span className="pill good">unlocked</span>
      </h2>
      <p className="small muted" style={{ marginTop: -4 }}>
        Minimum-off-spec dynamic setpoint trajectory with prediction-interval-gated APC dispatch.
      </p>
      <div className="row">
        <span className="small muted">{meta?.active_grade} →</span>
        <select value={toGrade} onChange={(e) => setToGrade(e.target.value)}>
          {grades.map((g) => (
            <option key={g.key} value={g.key}>{g.label}</option>
          ))}
        </select>
        <label className="small">
          window{" "}
          <input
            type="number"
            min={30}
            max={480}
            step={30}
            value={windowMin}
            style={{ width: 70 }}
            onChange={(e) => setWindowMin(Number(e.target.value))}
          />{" "}
          min
        </label>
        <button onClick={() => run(false)} disabled={busy}>Plan transition</button>
        <button
          className="primary"
          onClick={() => run(true)}
          disabled={busy || !res?.dispatch?.auto_dispatchable}
        >
          Dispatch
        </button>
      </div>
      {err && <div className="err" style={{ marginTop: 8 }}>{err}</div>}
      {busy && <div className="small muted" style={{ marginTop: 8 }}>optimizing trajectory…</div>}

      {res && (
        <div style={{ marginTop: 12 }}>
          <div className="kpis">
            <div className="kpi">
              <div className="label">off-spec (step)</div>
              <div className="value">{res.baseline_offspec_tonnes}<span className="unit"> t</span></div>
            </div>
            <div className="kpi">
              <div className="label">off-spec (optimized)</div>
              <div className="value">{res.optimized_offspec_tonnes}<span className="unit"> t</span></div>
            </div>
            <div className="kpi">
              <div className="label">reduction</div>
              <div className="value">{res.reduction_pct}<span className="unit"> %</span></div>
            </div>
            <div className="kpi">
              <div className="label">settling</div>
              <div className="value">{res.settle_time_min}<span className="unit"> min</span></div>
            </div>
          </div>
          <div className="small" style={{ margin: "8px 0" }}>
            dispatch:{" "}
            <b className={res.dispatch.auto_dispatchable ? "ok" : "warn"}>
              {res.dispatch.mode}
            </b>{" "}
            <span className="muted">— {res.dispatch.reason}</span>
          </div>
          <TrendChart
            data={res.trajectory.map((p) => ({ t: p.t_min, MI: p.mi, Density: p.density }))}
            series={[{ key: "MI", label: "MI" }, { key: "Density", label: "density" }]}
            height={170}
          />
          <table style={{ marginTop: 8 }}>
            <thead>
              <tr><th>MV</th><th className="num">from</th><th className="num">to</th><th className="num">start</th><th className="num">ramp</th></tr>
            </thead>
            <tbody>
              {res.schedule.map((s) => (
                <tr key={s.mv}>
                  <td>{s.mv}</td>
                  <td className="num">{s.from}</td>
                  <td className="num">{s.to}</td>
                  <td className="num">{s.start_min}m</td>
                  <td className="num">{s.ramp_min}m</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
