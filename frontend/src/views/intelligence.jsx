import { useState } from "react";
import { api } from "../api.js";
import TrendChart from "../components/TrendChart.jsx";
import { Bar, Card, Kpi, Tag, nf, pct, usd, irr } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

/* ------------------------------------------------------------------ RTO */
export function RealtimeOptimization({ unit }) {
  const { data, reload } = usePoll(() => api.rto(unit), [unit], 25000);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const apply = async () => {
    setBusy(true);
    try {
      await api.applyRecommendation(unit, data.apply_action);
      setMsg("نقاط تنظیم پیشنهادی اعمال شد.");
      reload();
    } catch (e) { setMsg(`خطا: ${e.message}`); }
    setBusy(false);
  };

  return (
    <div className="grid">
      <Card span={12} title="بهینه‌سازی بلادرنگ فرآیند (RTO)">
        <div className="kpis">
          <Kpi label="حالت" value={data.status === "advisory" ? "مشاوره‌ای" : "حلقه‌بسته"} />
          <Kpi label="چرخه بهینه‌سازی" value={`${data.cycle_seconds}`} unit="ثانیه" />
          <Kpi label="در محدوده مشخصات" value={data.within_spec ? "بله" : "خیر"} status={data.within_spec ? "green" : "orange"} />
          <Kpi label="اثر اقتصادی" value={usd(data.economic_margin_delta_usd_h, 0)} unit="$/h"
            status={data.economic_margin_delta_usd_h >= 0 ? "green" : "orange"} />
          <Kpi label="صرفه‌جویی انرژی" value={pct(data.energy_saving?.pct)} />
        </div>
        <p className="hint" style={{ marginTop: 10 }}>هدف: {data.objective_fa}</p>
      </Card>

      <Card span={7} title="حرکات پیشنهادی نقاط تنظیم">
        <table>
          <thead><tr><th>متغیر</th><th className="num">فعلی</th><th className="num">پیشنهادی</th><th className="num">تغییر</th></tr></thead>
          <tbody>
            {data.moves.map((m) => (
              <tr key={m.key}>
                <td>{m.label}</td>
                <td className="num">{nf(m.current, 4)}</td>
                <td className="num"><b>{nf(m.recommended, 4)}</b></td>
                <td className="num"><Tag s={Math.abs(m.delta) < 1e-6 ? "info" : "orange"}>{m.delta > 0 ? "+" : ""}{nf(m.delta, 4)}</Tag></td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row" style={{ marginTop: 10 }}>
          <button className="primary" onClick={apply} disabled={busy}>اعمال پیشنهاد</button>
          {msg && <span className="small muted">{msg}</span>}
        </div>
      </Card>

      <Card span={5} title="پیشنهادهای پیاده‌سازی RTO">
        <ul className="hint" style={{ paddingInlineStart: 18 }}>
          {data.suggestions_fa.map((s, i) => <li key={i} style={{ marginBottom: 6 }}>{s}</li>)}
        </ul>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Multi-objective */
const OBJ_LABEL = { quality_error: "کیفیت", energy_cost: "هزینه انرژی", throughput: "نرخ تولید", move: "پایداری نقاط تنظیم" };
export function MultiObjective({ unit }) {
  const [w, setW] = useState({ quality_error: 1, energy_cost: 1, throughput: 1, move: 0.3 });
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);

  const run = async (apply = false) => {
    setBusy(true);
    try { setRes(await api.multiObjective(unit, w, 280, apply)); }
    catch (e) { setRes({ error: e.message }); }
    setBusy(false);
  };

  const front = res?.pareto_front?.map((p) => ({
    t: nf(p.quality_error, 2), energy: p.energy_cost, thr: p.throughput,
  })) || [];

  return (
    <div className="grid">
      <Card span={5} title="وزن اهداف بهینه‌سازی چندهدفه">
        {Object.keys(w).map((k) => (
          <div className="slider-row" key={k}>
            <span className="name">{OBJ_LABEL[k]}</span>
            <input type="range" min="0" max="3" step="0.1" value={w[k]}
              onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} />
            <span className="mono">{w[k].toFixed(1)}</span>
          </div>
        ))}
        <div className="row" style={{ marginTop: 8 }}>
          <button className="primary" onClick={() => run(false)} disabled={busy}>اجرای بهینه‌سازی</button>
          <button onClick={() => run(true)} disabled={busy || !res || res.error}>اعمال نقطه زانو</button>
        </div>
        <p className="hint" style={{ marginTop: 8 }}>
          الگوریتم نمونه‌برداری تصادفی + مرتب‌سازی نامغلوب (Pareto). نقطه «زانو» نزدیک‌ترین
          جواب به نقطه آرمانی است.
        </p>
      </Card>

      <Card span={7} title="جبهه پارتو (خطای کیفیت در برابر هزینه انرژی)">
        {res?.error && <div className="err">خطا: {res.error}</div>}
        {front.length > 0 && (
          <TrendChart data={front} legend series={[
            { key: "energy", label: "هزینه انرژی ($/t)", axis: "left" },
            { key: "thr", label: "نرخ تولید (t/h)", axis: "right" },
          ]} />
        )}
        {res?.knee && (
          <div className="kpis" style={{ marginTop: 10 }}>
            <Kpi label="خطای کیفیت (زانو)" value={nf(res.knee.quality_error, 3)} unit="σ" />
            <Kpi label="هزینه انرژی (زانو)" value={usd(res.knee.energy_cost, 1)} unit="$/t" />
            <Kpi label="نرخ تولید (زانو)" value={nf(res.knee.throughput, 2)} unit="t/h" />
            <Kpi label="بهبود هزینه انرژی" value={usd(res.improvement_vs_current?.energy_cost_usd_t, 2)} unit="$/t"
              status={res.improvement_vs_current?.energy_cost_usd_t >= 0 ? "green" : "orange"} />
          </div>
        )}
        {res?.applied && <div className="small" style={{ color: "var(--good)", marginTop: 6 }}>نقطه زانو اعمال شد.</div>}
      </Card>

      {res?.knee && (
        <Card span={12} title="نقاط تنظیم پیشنهادی (نقطه زانو)">
          <table>
            <thead><tr><th>متغیر</th><th className="num">فعلی</th><th className="num">پیشنهادی</th></tr></thead>
            <tbody>
              {Object.entries(res.knee.setpoints).map(([k, v]) => (
                <tr key={k}><td className="mono">{k}</td>
                  <td className="num">{nf(res.current?.setpoints?.[k], 4)}</td>
                  <td className="num"><b>{nf(v, 4)}</b></td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ Simulator / digital twin */
export function Simulator({ unit, meta }) {
  const mvs = meta?.manipulated || [];
  const [changes, setChanges] = useState({});
  const [guard, setGuard] = useState(null);
  const [busy, setBusy] = useState(false);

  const set = (k, v) => setChanges((c) => ({ ...c, [k]: Number(v) }));
  const run = async () => {
    setBusy(true);
    try { setGuard(await api.scenarioGuard(unit, changes, 120)); }
    catch (e) { setGuard({ error: e.message }); }
    setBusy(false);
  };

  const traj = guard?.trajectory?.map((p) => ({
    t: `${p.t_min}′`, MI: p.mi_hybrid ?? p.mi, density: p.density_hybrid ?? p.density,
  })) || [];

  return (
    <div className="grid">
      <Card span={5} title="شبیه‌ساز فرآیند و دوقلوی دیجیتال — سناریو What-if">
        <p className="hint">
          تغییرات عملیاتی را پیش از اجرای واقعی روی دوقلوی دیجیتال شبیه‌سازی کنید. موتور
          «نگهبان سناریو» کیفیت، قابلیت خنک‌کاری و تغییر نرخ تولید را بررسی و حکم GO / CAUTION / NO-GO می‌دهد.
        </p>
        {mvs.map((m) => (
          <div className="slider-row" key={m.key}>
            <span className="name">{m.label}</span>
            <input type="range" min={m.lo} max={m.hi} step={(m.hi - m.lo) / 100}
              value={changes[m.key] ?? m.default}
              onChange={(e) => set(m.key, e.target.value)} />
            <span className="mono">{nf(changes[m.key] ?? m.default, 3)}</span>
          </div>
        ))}
        <button className="primary" onClick={run} disabled={busy} style={{ marginTop: 8 }}>شبیه‌سازی سناریو</button>
      </Card>

      <Card span={7} title="نتیجه شبیه‌سازی">
        {guard?.error && <div className="err">خطا: {guard.error}</div>}
        {guard && !guard.error && (
          <>
            <div className="row between">
              <Tag s={guard.verdict === "GO" ? "green" : guard.verdict === "CAUTION" ? "orange" : "red"}>
                {guard.verdict_fa}
              </Tag>
              <span className="small muted">افق {guard.horizon_min} دقیقه</span>
            </div>
            <table style={{ marginTop: 10 }}>
              <tbody>
                {guard.checks.map((c, i) => (
                  <tr key={i}>
                    <td>{c.name_fa}</td>
                    <td style={{ width: 60 }}><Tag s={c.ok ? "green" : "red"}>{c.ok ? "قبول" : "رد"}</Tag></td>
                    <td className="muted small">{c.detail_fa}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="kpis" style={{ marginTop: 10 }}>
              <Kpi label="Δ MI" value={nf(guard.delta.mi, 3)} />
              <Kpi label="Δ دانسیته" value={nf(guard.delta.density, 2)} />
              <Kpi label="Δ نرخ تولید" value={nf(guard.delta.production_rate_tph, 2)} unit="t/h" />
            </div>
            {traj.length > 0 && (
              <TrendChart data={traj} legend height={180} series={[
                { key: "MI", label: "MI", axis: "left" },
                { key: "density", label: "دانسیته", axis: "right" },
              ]} />
            )}
          </>
        )}
        {!guard && <div className="muted small">سناریو را تنظیم و اجرا کنید.</div>}
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Advisor */
const CAT_FA = { quality: "کیفیت", process: "فرآیند", energy: "انرژی", market: "بازار" };
export function Advisor({ unit }) {
  const { data, reload } = usePoll(() => api.advisor(unit), [unit], 20000);
  const [busy, setBusy] = useState(null);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const apply = async (rec) => {
    setBusy(rec.id);
    try { await api.applyRecommendation(unit, rec.action); reload(); }
    catch { /* noop */ }
    setBusy(null);
  };

  return (
    <div className="grid">
      <Card span={12} title="تصمیم‌یار و توصیه‌گر عملیاتی">
        <div className="small muted">{data.context_fa}</div>
      </Card>

      <Card span={7} title="توصیه‌های عملیاتی متناسب با شرایط لحظه‌ای">
        {data.recommendations.length === 0 && <div className="muted small">در حال حاضر توصیه فعالی وجود ندارد؛ همه شاخص‌ها در محدوده هدف.</div>}
        {data.recommendations.map((r) => (
          <div className={`note ${r.priority === 0 ? "critical" : r.priority <= 2 ? "warning" : "info"}`} key={r.id}>
            <div className="row between">
              <span className="title">{r.title_fa}</span>
              <span className="row" style={{ gap: 6 }}>
                <Tag s="info">{CAT_FA[r.category] || r.category}</Tag>
                <span className="small muted">اطمینان {pct(r.confidence * 100, 0)}</span>
              </span>
            </div>
            <div className="body">{r.detail_fa}</div>
            <div className="meta">اثر مورد انتظار: {r.expected_impact_fa}</div>
            {["apply_setpoints", "run_optimizer", "run_multiobjective"].includes(r.action?.type) && (
              <button style={{ marginTop: 8 }} onClick={() => apply(r)} disabled={busy === r.id}>
                {r.action.type === "apply_setpoints" ? "اعمال نقاط تنظیم" : "اجرای بهینه‌ساز"}
              </button>
            )}
          </div>
        ))}
      </Card>

      <Card span={5} title="تصمیم‌گیری داده‌محور">
        {data.data_driven_decisions.map((d, i) => (
          <div className="note info" key={i}>
            <div className="title">{d.question_fa}</div>
            <div className="body"><b>{d.recommendation_fa}</b></div>
            <div className="meta">مبنا: {d.basis_fa}</div>
          </div>
        ))}
        <div className="card" style={{ background: "var(--panel-2)", marginTop: 4 }}>
          <div className="row between small"><span>شاخص کیفیت</span><b>{nf(data.quality_index.index, 1)}</b></div>
          <Bar value={data.quality_index.index} status={data.quality_index.status} />
        </div>
      </Card>
    </div>
  );
}
