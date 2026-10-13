import { useEffect, useMemo, useRef, useState } from "react";
import { api, openStream } from "./api.js";
import AnomalyFeed from "./components/AnomalyFeed.jsx";
import OptimizePanel from "./components/OptimizePanel.jsx";
import SetpointPanel from "./components/SetpointPanel.jsx";
import TransitionPanel from "./components/TransitionPanel.jsx";
import { Card } from "./components/ui.jsx";
import { Advisor, MultiObjective, RealtimeOptimization, Simulator } from "./views/intelligence.jsx";
import {
  Commercial, Energy, Market, Notifications, Sales,
} from "./views/business.jsx";
import {
  Dashboard, Machinery, Monitoring, ProcessData, QualityPrediction, Sensors,
} from "./views/monitoring.jsx";
import { Benchmark, DataCatalog, Integrations } from "./views/system.jsx";
import { GradeCatalog, QualityOptimization } from "./views/quality.jsx";
import { ImprovementView, LotsView, NcrView, QualityCockpit, SpcView } from "./views/qc.jsx";
import { TrlView } from "./views/trl.jsx";

const TREND_LEN = 120;

const NAV = [
  {
    group: "کنترل کیفیت محصول", items: [
      ["qc", "کاکپیت کیفیت", "◆"],
      ["spc", "کارت‌های کنترل (SPC)", "∿"],
      ["lots", "لات‌ها و ترخیص کیفی", "▣"],
      ["ncr", "عدم انطباق و CAPA", "⚑"],
    ],
  },
  {
    group: "بهبود کیفیت محصول", items: [
      ["improve", "برنامه بهبود کیفیت", "↗"],
      ["qualityopt", "بهینه‌سازی کیفیت گرید", "◎"],
      ["moo", "بهینه‌ساز چندهدفه", "✦"],
      ["rto", "بهینه‌سازی بلادرنگ", "⚙"],
      ["quality", "پیش‌بینی کیفیت", "◈"],
      ["gradecatalog", "کاتالوگ گریدها", "≡"],
      ["advisor", "تصمیم‌یار عملیاتی", "☑"],
    ],
  },
  {
    group: "پایش فرایند", items: [
      ["dashboard", "داشبورد فرایند", "▤"],
      ["monitoring", "پایش بلادرنگ", "◉"],
      ["process", "داده‌های فرایندی", "≣"],
      ["sensors", "سنسورها", "⏲"],
      ["machinery", "ماشین‌آلات سه‌بعدی", "⬢"],
      ["simulator", "شبیه‌ساز / دوقلوی دیجیتال", "⟳"],
      ["control", "کنترل واحد", "⎉"],
    ],
  },
  {
    group: "پایداری و کسب‌وکار", items: [
      ["energy", "انرژی و صرفه‌جویی", "⚡"],
      ["notifications", "اعلان‌ها", "🔔"],
      ["market", "بازار و بورس", "₪"],
      ["commercial", "بازرگانی و انبار", "▦"],
      ["sales", "فروش و مشتریان", "♛"],
    ],
  },
  {
    group: "سامانه", items: [
      ["integrations", "یکپارچه‌سازی ERP/BPMS", "🔗"],
      ["data", "داده و مدل‌ها", "❒"],
      ["benchmark", "بنچمارک بین‌المللی", "◱"],
      ["trl", "سطح آمادگی فناوری (TRL)", "▲"],
    ],
  },
];

export default function App() {
  const [units, setUnits] = useState([]);
  const [unit, setUnit] = useState(null);
  const [meta, setMeta] = useState(null);
  const [view, setView] = useState("qc");
  const [focus, setFocus] = useState(null);
  const [health, setHealth] = useState(null);
  const [notifCount, setNotifCount] = useState(0);
  const [trlLevel, setTrlLevel] = useState(null);
  const [alertBump, setAlertBump] = useState(0);

  const snaps = useRef({});
  const trends = useRef({});
  const [, force] = useState(0);

  useEffect(() => {
    api.health().then(setHealth).catch(() => {});
    api.units().then((u) => { setUnits(u); setUnit((c) => c ?? u[0]?.key); });
    api.notifications().then((n) => setNotifCount(n.summary?.total_active || 0)).catch(() => {});
    api.trl().then((t) => setTrlLevel(t.current_trl)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!unit) return;
    api.unit(unit).then(setMeta).catch(() => {});
    api.snapshot(unit).then((s) => { snaps.current[unit] = s; force((n) => n + 1); }).catch(() => {});
  }, [unit]);

  useEffect(() => {
    const ws = openStream((m) => {
      if (m.type === "snapshot") {
        snaps.current[m.unit] = m.data;
        const buf = (trends.current[m.unit] = trends.current[m.unit] || []);
        const t = m.data.tags || {};
        buf.push({
          t: new Date(m.data.ts).toLocaleTimeString("fa-IR"),
          MI: m.data.hybrid?.mi,
          density: m.data.hybrid?.density,
          reactorT: t.reactor_temp_c,
          prod: t.production_rate_tph,
        });
        if (buf.length > TREND_LEN) buf.shift();
        if (m.unit === unit) force((n) => n + 1);
      } else if (m.type === "alert") {
        setAlertBump((n) => n + 1);
      } else if (m.type === "notifications") {
        setNotifCount(m.summary?.total_active || 0);
      }
    });
    return () => ws.close();
  }, [unit]);

  const go = (v, f = null) => {
    if (f?.unit && f.unit !== unit) setUnit(f.unit);
    setFocus(f);
    setView(v);
  };

  const snap = unit ? snaps.current[unit] : null;
  const trend = useMemo(() => [...(trends.current[unit] || [])], [unit, snap]);
  const sev = snap?.anomaly?.severity || "ok";

  if (!unit) return <div style={{ padding: 40 }}>در حال بارگذاری…</div>;

  const props = { unit, snap, meta, trend, go, focus };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="t">پتروشیمی جم</div>
          <div className="s">کنترل و بهبود کیفیت محصولات پلیمری · دوقلوی دیجیتال فرآیند · نسخه {health?.version ?? "—"}</div>
        </div>
        {NAV.map((g) => (
          <div className="nav-group" key={g.group}>
            <div className="h">{g.group}</div>
            {g.items.map(([id, label, ico]) => (
              <button key={id} className={`nav-item ${view === id ? "active" : ""}`} onClick={() => go(id)}>
                <span className="ico">{ico}</span>
                <span>{label}</span>
                {id === "notifications" && notifCount > 0 && <span className="badge">{notifCount}</span>}
              </button>
            ))}
          </div>
        ))}
      </aside>

      <main className="main">
        <div className="topbar">
          <h1>{NAV.flatMap((g) => g.items).find(([id]) => id === view)?.[1]}</h1>
          <div className="spacer" />
          <span className={`pill ${sev === "ok" ? "good" : sev === "info" ? "warn" : "crit"}`}>
            {sev === "ok" ? "فرآیند نرمال" : `ناهنجاری: ${sev}`}
          </span>
          {trlLevel != null && (
            <span className={`pill ${trlLevel >= 5 ? "good" : "warn"}`} style={{ cursor: "pointer" }}
              title="سطح آمادگی فناوری" onClick={() => go("trl")}>TRL {trlLevel}</span>
          )}
          <span className={`pill ${health?.simulator_running ? "good" : "warn"}`}>
            {health?.simulator_running ? "داده زنده" : "بدون داده"}
          </span>
          <select value={unit} onChange={(e) => setUnit(e.target.value)}>
            {units.map((u) => (
              <option key={u.key} value={u.key}>{u.key} — {u.process}</option>
            ))}
          </select>
        </div>

        {view === "qc" && <QualityCockpit {...props} />}
        {view === "spc" && <SpcView {...props} />}
        {view === "lots" && <LotsView {...props} />}
        {view === "ncr" && <NcrView {...props} />}
        {view === "improve" && <ImprovementView {...props} />}
        {view === "qualityopt" && <QualityOptimization {...props} />}
        {view === "gradecatalog" && <GradeCatalog {...props} />}
        {view === "dashboard" && <Dashboard {...props} />}
        {view === "monitoring" && <Monitoring {...props} />}
        {view === "process" && <ProcessData {...props} />}
        {view === "sensors" && <Sensors {...props} />}
        {view === "machinery" && <Machinery {...props} />}
        {view === "quality" && <QualityPrediction {...props} />}
        {view === "rto" && <RealtimeOptimization {...props} />}
        {view === "moo" && <MultiObjective {...props} />}
        {view === "simulator" && <Simulator {...props} />}
        {view === "advisor" && <Advisor {...props} />}
        {view === "control" && (
          <div className="grid">
            <SetpointPanel unit={unit} meta={meta} snapshot={snap} />
            <OptimizePanel unit={unit} meta={meta} onApplied={() => api.unit(unit).then(setMeta)} />
            <TransitionPanel unit={unit} meta={meta} onApplied={() => api.unit(unit).then(setMeta)} />
            <AnomalyFeed unit={unit} alertBump={alertBump} />
          </div>
        )}
        {view === "energy" && <Energy {...props} />}
        {view === "notifications" && <Notifications {...props} />}
        {view === "market" && <Market {...props} />}
        {view === "commercial" && <Commercial {...props} />}
        {view === "sales" && <Sales {...props} />}
        {view === "integrations" && <Integrations {...props} />}
        {view === "data" && <DataCatalog {...props} />}
        {view === "benchmark" && <Benchmark {...props} />}
        {view === "trl" && <TrlView {...props} />}

        <footer className="small muted" style={{ marginTop: 24, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
          پلتفرم دوقلوی دیجیتال پتروشیمی جم · همه قابلیت‌ها از طریق داشبورد و
          مستندات باز <a href="/docs" target="_blank" rel="noreferrer">OpenAPI /docs</a> در دسترس‌اند.
          تنها ماژول بهینه‌ساز گذار گرید (JAM-DT-001) به‌صورت اختیاری و جداگانه ارائه می‌شود.
        </footer>
      </main>
    </div>
  );
}
