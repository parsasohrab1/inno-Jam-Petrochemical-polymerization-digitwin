import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, openStream } from "./api.js";
import AnomalyFeed from "./components/AnomalyFeed.jsx";
import MwdChart from "./components/MwdChart.jsx";
import OptimizePanel from "./components/OptimizePanel.jsx";
import SetpointPanel from "./components/SetpointPanel.jsx";
import ToolsPanel from "./components/ToolsPanel.jsx";
import TransitionPanel from "./components/TransitionPanel.jsx";
import TrendChart from "./components/TrendChart.jsx";

const TREND_LEN = 120;

function specBadge(value, target, tol) {
  if (value == null || target == null) return null;
  const ok = Math.abs(value - target) <= tol;
  return <div className={`spec ${ok ? "in" : "out"}`}>target {target} ± {tol}</div>;
}

export default function App() {
  const [units, setUnits] = useState([]);
  const [unit, setUnit] = useState(null);
  const [meta, setMeta] = useState(null);
  const [snap, setSnap] = useState(null);
  const [health, setHealth] = useState(null);
  const [alertBump, setAlertBump] = useState(0);
  const trends = useRef({});
  const [, force] = useState(0);

  // bootstrap
  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
    api.units().then((u) => {
      setUnits(u);
      setUnit((cur) => cur ?? u[0]?.key);
    });
  }, []);

  const reloadMeta = useCallback(() => {
    if (unit) api.unit(unit).then(setMeta);
  }, [unit]);

  useEffect(() => {
    if (!unit) return;
    reloadMeta();
    trends.current[unit] = trends.current[unit] || [];
    api.snapshot(unit).then(setSnap).catch(() => {});
  }, [unit, reloadMeta]);

  // websocket stream
  useEffect(() => {
    const ws = openStream((m) => {
      if (m.type === "snapshot") {
        const buf = (trends.current[m.unit] = trends.current[m.unit] || []);
        const t = m.data.tags || {};
        buf.push({
          t: new Date(m.data.ts).toLocaleTimeString(),
          "Reactor T (°C)": t.reactor_temp_c,
          "Pressure (bar)": t.reactor_pressure_bar,
          MI: m.data.hybrid?.mi,
          Density: m.data.hybrid?.density,
          "Prod (t/h)": t.production_rate_tph,
        });
        if (buf.length > TREND_LEN) buf.shift();
        if (m.unit === unit) {
          setSnap(m.data);
          force((n) => n + 1);
        }
      } else if (m.type === "alert") {
        setAlertBump((n) => n + 1);
      }
    });
    return () => ws.close();
  }, [unit]);

  const grade = useMemo(
    () => meta?.grades?.find((g) => g.key === meta.active_grade),
    [meta]
  );
  // fresh array reference each render so Recharts (which memoises on `data`
  // identity) picks up points appended in place to the ref buffer
  const buf = [...(trends.current[unit] || [])];
  const sev = snap?.anomaly?.severity || "ok";

  if (!unit) return <div className="app">Loading…</div>;

  const q = snap?.hybrid || {};
  const tags = snap?.tags || {};

  return (
    <div className="app">
      <header className="top">
        <div>
          <h1>Jam Petrochemical · Process Digital Twin</h1>
          <div className="sub">
            HDPE / LLDPE / PP polymerization · mechanistic + hybrid models · v{health?.version ?? "—"}
          </div>
        </div>
        <div className="spacer" />
        <span className={`pill ${sev === "ok" ? "good" : sev === "info" ? "warn" : "crit"}`}>
          {sev === "ok" ? "nominal" : sev}
        </span>
        <span className={`pill ${health?.simulator_running ? "good" : "warn"}`}>
          {health?.simulator_running ? "live feed" : "feed off"}
        </span>
        <select value={unit} onChange={(e) => setUnit(e.target.value)}>
          {units.map((u) => (
            <option key={u.key} value={u.key}>{u.key} — {u.process}</option>
          ))}
        </select>
      </header>

      <div className="grid">
        <div className="card col-12">
          <h2>{meta?.label}</h2>
          <div className="row between">
            <div className="row">
              <span className="small muted">grade</span>
              <select
                value={meta?.active_grade ?? ""}
                onChange={(e) => api.setGrade(unit, e.target.value).then(setMeta)}
              >
                {(meta?.grades ?? []).map((g) => (
                  <option key={g.key} value={g.key}>{g.label}</option>
                ))}
              </select>
              <span className="small muted">
                {meta?.catalyst} catalyst · {Object.keys(tags).length} live tags
              </span>
            </div>
            <div className="small muted">
              {snap?.model_version} · updated {snap?.ts ? new Date(snap.ts).toLocaleTimeString() : "—"}
            </div>
          </div>

          <div className="kpis" style={{ marginTop: 12 }}>
            <div className="kpi">
              <div className="label">Melt index (hybrid)</div>
              <div className="value">{q.mi?.toFixed?.(2) ?? "—"}<span className="unit"> g/10min</span></div>
              {grade && specBadge(q.mi, grade.target_mi, grade.mi_tol)}
            </div>
            <div className="kpi">
              <div className="label">Density (hybrid)</div>
              <div className="value">{q.density?.toFixed?.(1) ?? "—"}<span className="unit"> kg/m³</span></div>
              {grade && specBadge(q.density, grade.target_density, grade.density_tol)}
            </div>
            <div className="kpi">
              <div className="label">Reactor temperature</div>
              <div className="value">{tags.reactor_temp_c?.toFixed?.(1) ?? "—"}<span className="unit"> °C</span></div>
            </div>
            <div className="kpi">
              <div className="label">Reactor pressure</div>
              <div className="value">{tags.reactor_pressure_bar?.toFixed?.(1) ?? "—"}<span className="unit"> bar</span></div>
            </div>
            <div className="kpi">
              <div className="label">Production rate</div>
              <div className="value">{tags.production_rate_tph?.toFixed?.(2) ?? "—"}<span className="unit"> t/h</span></div>
            </div>
            <div className="kpi">
              <div className="label">Conversion</div>
              <div className="value">{tags.conversion != null ? (tags.conversion * 100).toFixed(1) : "—"}<span className="unit"> %</span></div>
            </div>
            <div className="kpi">
              <div className="label">Mw / PDI</div>
              <div className="value">
                {snap?.quality_now?.mw ? (snap.quality_now.mw / 1000).toFixed(0) : "—"}k
                <span className="unit"> / {snap?.quality_now?.pdi?.toFixed?.(1) ?? "—"}</span>
              </div>
            </div>
            <div className="kpi">
              <div className="label">Soft sensor MI</div>
              <div className="value">{snap?.soft_sensor?.mi?.toFixed?.(2) ?? "—"}</div>
            </div>
          </div>
        </div>

        <div className="card col-8">
          <h2>Real-time trends</h2>
          <TrendChart
            data={buf}
            legend
            series={[
              { key: "MI", label: "MI (g/10min)", axis: "left" },
              { key: "Reactor T (°C)", label: "Reactor T (°C)", axis: "right" },
            ]}
          />
        </div>

        <div className="card col-4">
          <h2>Molecular-weight distribution (FR-9.2)</h2>
          <MwdChart mwd={snap?.mwd} />
          <div className="small muted">
            Mn {snap?.quality_now?.mn ? (snap.quality_now.mn / 1000).toFixed(1) : "—"}k ·
            Mw {snap?.quality_now?.mw ? (snap.quality_now.mw / 1000).toFixed(0) : "—"}k ·
            PDI {snap?.quality_now?.pdi?.toFixed?.(2) ?? "—"}
          </div>
        </div>

        <SetpointPanel unit={unit} meta={meta} snapshot={snap} />
        <OptimizePanel unit={unit} meta={meta} onApplied={reloadMeta} />
        <TransitionPanel unit={unit} meta={meta} onApplied={reloadMeta} />
        <AnomalyFeed unit={unit} alertBump={alertBump} />
        <ToolsPanel unit={unit} snapshot={snap} />
      </div>

      <footer className="small muted" style={{ marginTop: 20, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
        SRS platform · OpenAPI at <a href="/docs" target="_blank" rel="noreferrer">/docs</a> ·
        grade-transition optimizer JAM-DT-001 is a sealed trade-secret module.
      </footer>
    </div>
  );
}
