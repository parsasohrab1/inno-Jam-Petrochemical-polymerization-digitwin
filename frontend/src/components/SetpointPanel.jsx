import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import TrendChart from "./TrendChart.jsx";

export default function SetpointPanel({ unit, meta, snapshot }) {
  const mvs = meta?.manipulated ?? [];
  const [vals, setVals] = useState({});
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  useEffect(() => {
    if (meta) setVals({ ...meta.current_setpoints });
  }, [meta?.key]);

  const dirty = useMemo(
    () => mvs.some((m) => Math.abs((vals[m.key] ?? 0) - (meta?.current_setpoints?.[m.key] ?? 0)) > 1e-9),
    [vals, meta]
  );

  async function runWhatIf() {
    setBusy(true);
    setMsg(null);
    try {
      const changes = {};
      mvs.forEach((m) => (changes[m.key] = vals[m.key]));
      const r = await api.whatif(unit, changes, 120);
      const traj = r.trajectory.map((p) => ({
        t: p.t_min,
        MI: p.mi_hybrid ?? p.mi,
        Density: p.density_hybrid ?? p.density,
      }));
      setPreview({ r, traj });
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    setBusy(true);
    setMsg(null);
    try {
      const sp = {};
      mvs.forEach((m) => (sp[m.key] = vals[m.key]));
      await api.setpoints(unit, sp);
      setMsg("Setpoints written to the twin (audit-logged).");
      setPreview(null);
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card col-6">
      <h2>What-if · setpoint sliders (FR-7)</h2>
      {mvs.map((m) => (
        <div className="slider-row" key={m.key}>
          <span className="name" title={m.key}>{m.label}</span>
          <input
            type="range"
            min={m.lo}
            max={m.hi}
            step={(m.hi - m.lo) / 200}
            value={vals[m.key] ?? m.default}
            onChange={(e) => setVals({ ...vals, [m.key]: Number(e.target.value) })}
          />
          <output>{(vals[m.key] ?? m.default).toFixed(3)}<span className="muted"> {m.unit}</span></output>
        </div>
      ))}
      <div className="row" style={{ marginTop: 10 }}>
        <button onClick={runWhatIf} disabled={busy}>Simulate 120 min</button>
        <button className="primary" onClick={apply} disabled={busy || !dirty}>Apply to twin</button>
        <button
          onClick={() => setVals({ ...meta.current_setpoints })}
          disabled={busy || !dirty}
        >
          Reset
        </button>
      </div>
      {msg && <div className="small" style={{ marginTop: 8 }}>{msg}</div>}

      {preview && (
        <div style={{ marginTop: 12 }}>
          <div className="row between small">
            <span>
              MI {preview.r.base_quality.mi.toFixed(2)} → <b>{preview.r.new_quality.mi.toFixed(2)}</b>{" "}
              &nbsp; ρ {preview.r.base_quality.density.toFixed(1)} → <b>{preview.r.new_quality.density.toFixed(1)}</b>
            </span>
            <span className="muted">Mw {(preview.r.new_quality.mw / 1000).toFixed(0)}k</span>
          </div>
          <TrendChart
            data={preview.traj}
            series={[{ key: "MI", label: "MI (g/10min)" }]}
            height={160}
          />
        </div>
      )}
      {snapshot?.anomaly?.severity && snapshot.anomaly.severity !== "ok" && (
        <div className="err" style={{ marginTop: 8 }}>
          anomaly: {snapshot.anomaly.severity} (score {snapshot.anomaly.score})
        </div>
      )}
    </div>
  );
}
