import { useMemo, useState } from "react";
import { api } from "../api.js";
import Gauge from "../components/Gauge.jsx";
import Machinery3D from "../components/Machinery3D.jsx";
import MwdChart from "../components/MwdChart.jsx";
import TrendChart from "../components/TrendChart.jsx";
import { Bar, Card, Dot, Kpi, STATUS_FA, Tag, nf, pct } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

const CAT_ORDER = ["process", "quality", "equipment", "safety", "energy"];

/* ------------------------------------------------------------------ Dashboard */
export function Dashboard({ unit, snap, trend }) {
  const fc = usePoll(() => api.qualityForecast(unit, 60), [unit], 15000);
  const en = snap?.energy;
  const qi = snap?.quality_index;
  const t = snap?.tags || {};
  const q = snap?.hybrid || {};

  return (
    <div className="grid">
      <Card span={12} title="نمای کلی واحد">
        <div className="kpis">
          <Kpi label="شاخص کیفیت لحظه‌ای" value={nf(qi?.index, 1)} status={qi?.status}
            sub={qi ? `ریسک خارج از مشخصات ${pct(qi.off_spec_risk_pct)}` : ""} />
          <Kpi label="شاخص مذاب (هیبرید)" value={nf(q.mi, 2)} unit="g/10min"
            sub={qi ? `هدف ${qi.mi_target}±${qi.mi_tol}` : ""} />
          <Kpi label="دانسیته (هیبرید)" value={nf(q.density, 1)} unit="kg/m³"
            sub={qi ? `هدف ${qi.density_target}±${qi.density_tol}` : ""} />
          <Kpi label="نرخ تولید" value={nf(t.production_rate_tph, 2)} unit="t/h" />
          <Kpi label="دمای راکتور" value={nf(t.reactor_temp_c, 1)} unit="°C" />
          <Kpi label="صرفه‌جویی انرژی" value={pct(en?.saving?.pct)} status={en?.saving?.pct >= -3 ? "green" : en?.saving?.pct >= -8 ? "orange" : "red"}
            sub={en ? `${nf(en.saving.usd_per_day, 0)} $/روز` : ""} />
        </div>
      </Card>

      <Card span={8} title="روند بلادرنگ">
        <TrendChart data={trend} legend series={[
          { key: "MI", label: "MI (g/10min)", axis: "left" },
          { key: "reactorT", label: "دمای راکتور (°C)", axis: "right" },
        ]} />
      </Card>

      <Card span={4} title="پیش‌بینی کیفیت (۶۰ دقیقه آینده)">
        {fc.data ? (
          <>
            <div className="kpis">
              <Kpi label="MI پیش‌بینی" value={nf(fc.data.forecast.mi, 2)} unit="g/10min" />
              <Kpi label="دانسیته پیش‌بینی" value={nf(fc.data.forecast.density, 1)} unit="kg/m³" />
            </div>
            <div style={{ marginTop: 10 }}>
              <div className="row between small"><span>ریسک تولید خارج از مشخصات</span>
                <b>{pct(fc.data.forecast.off_spec_risk_pct)}</b></div>
              <Bar value={fc.data.forecast.off_spec_risk_pct} status={fc.data.forecast.off_spec_risk_pct > 25 ? "red" : fc.data.forecast.off_spec_risk_pct > 12 ? "orange" : "green"} />
            </div>
            <div className="small muted" style={{ marginTop: 8 }}>
              وضعیت: {fc.data.forecast.within_spec ? "در محدوده مشخصات" : "خارج از مشخصات"}
            </div>
          </>
        ) : <div className="muted small">در حال بارگذاری…</div>}
      </Card>

      <Card span={7} title="توزیع وزن مولکولی (MWD)">
        <MwdChart mwd={snap?.mwd} />
        <div className="small muted">
          Mn {nf((snap?.quality_now?.mn || 0) / 1000, 1)}k · Mw {nf((snap?.quality_now?.mw || 0) / 1000, 0)}k · PDI {nf(snap?.quality_now?.pdi, 2)}
        </div>
      </Card>

      <Card span={5} title="سلامت سنسورها">
        <SensorMini snap={snap} />
      </Card>
    </div>
  );
}

function SensorMini({ snap }) {
  const rows = snap?.sensors || [];
  const counts = { green: 0, orange: 0, red: 0 };
  rows.forEach((r) => counts[r.status]++);
  return (
    <>
      <div className="row" style={{ gap: 16, marginBottom: 10 }}>
        <span><Dot s="green" /> {counts.green} نرمال</span>
        <span><Dot s="orange" /> {counts.orange} هشدار</span>
        <span><Dot s="red" /> {counts.red} بحرانی</span>
      </div>
      <table>
        <tbody>
          {rows.filter((r) => r.status !== "green").slice(0, 8).map((r) => (
            <tr key={r.key}>
              <td>{r.label_fa}</td>
              <td className="num">{nf(r.value, 2)} {r.unit}</td>
              <td style={{ width: 60 }}><Tag s={r.status}>{STATUS_FA[r.status]}</Tag></td>
            </tr>
          ))}
          {counts.orange + counts.red === 0 && <tr><td className="muted small">همه سنسورها در محدوده نرمال</td></tr>}
        </tbody>
      </table>
    </>
  );
}

/* ------------------------------------------------------------------ Real-time monitoring */
export function Monitoring({ unit, trend }) {
  const { data } = usePoll(() => api.monitoring(unit), [unit], 5000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  return (
    <div className="grid">
      <Card span={12} title="پایش بلادرنگ فرآیند">
        <div className="kpis">
          {data.headline_kpis.map((k) => (
            <Kpi key={k.key} label={k.label_fa} value={nf(k.value, 2)} unit={k.unit} status={k.status} />
          ))}
        </div>
      </Card>
      <Card span={8} title="روند متغیرهای کلیدی">
        <TrendChart data={trend} legend series={[
          { key: "MI", label: "MI", axis: "left" },
          { key: "density", label: "دانسیته", axis: "right" },
        ]} />
        <TrendChart data={trend} legend height={160} series={[
          { key: "reactorT", label: "دمای راکتور (°C)", axis: "left" },
          { key: "prod", label: "تولید (t/h)", axis: "right" },
        ]} />
      </Card>
      <Card span={4} title="وضعیت و راهنما">
        <div className="row" style={{ gap: 14, marginBottom: 8 }}>
          <span><Dot s="green" /> {data.sensor_health.green}</span>
          <span><Dot s="orange" /> {data.sensor_health.orange}</span>
          <span><Dot s="red" /> {data.sensor_health.red}</span>
        </div>
        <div className="small">ناهنجاری: <b>{data.anomaly?.severity || "ok"}</b></div>
        <div className="small">توصیه‌های فعال: <b>{data.recommendation_count}</b></div>
        <ul className="hint" style={{ paddingInlineStart: 18, marginTop: 8 }}>
          {data.guidance_fa.map((g, i) => <li key={i}>{g}</li>)}
        </ul>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Process data */
const TS_MIN = [30, 60, 180, 480];
export function ProcessData({ unit }) {
  const { data } = usePoll(() => api.processData(unit), [unit], 4000);
  const [win, setWin] = useState(60);
  const ts = usePoll(() => api.processTimeseries(unit, win), [unit, win], 10000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const S = ts.data?.series || [];
  return (
    <div className="grid">
      <Card span={12} title="دیتای فرایندی — روند تاریخی">
        <div className="chip-row" style={{ marginBottom: 8 }}>
          {TS_MIN.map((m) => (
            <span key={m} className={`chip ${win === m ? "on" : ""}`} onClick={() => setWin(m)}>{m} دقیقه</span>
          ))}
        </div>
        <div className="row" style={{ gap: 16 }}>
          <div style={{ flex: 1, minWidth: 280 }}>
            <TrendChart data={S} legend height={190} series={[
              { key: "reactor_temp_c", label: "دمای راکتور (°C)", axis: "left" },
              { key: "reactor_pressure_bar", label: "فشار راکتور (bar)", axis: "right" },
            ]} />
          </div>
          <div style={{ flex: 1, minWidth: 280 }}>
            <TrendChart data={S} legend height={190} series={[
              { key: "quality.mi", label: "MI (g/10min)", axis: "left" },
              { key: "quality.density", label: "دانسیته (kg/m³)", axis: "right" },
            ]} />
          </div>
        </div>
        <TrendChart data={S} legend height={170} series={[
          { key: "production_rate_tph", label: "نرخ تولید (t/h)", axis: "left" },
          { key: "bed_level_pct", label: "سطح بستر (%)", axis: "right" },
        ]} />
      </Card>

      <Card span={12} title="آمار متغیرهای فرایندی در بازه انتخابی">
        <table>
          <thead><tr><th>متغیر</th><th className="num">آخرین</th><th className="num">میانگین</th>
            <th className="num">کمینه</th><th className="num">بیشینه</th><th className="num">انحراف معیار</th><th className="num">نمونه</th></tr></thead>
          <tbody>
            {(ts.data?.stats || []).map((r) => (
              <tr key={r.tag}>
                <td>{r.label_fa}</td>
                <td className="num"><b>{nf(r.last, 3)}</b></td>
                <td className="num">{nf(r.mean, 3)}</td>
                <td className="num muted">{nf(r.min, 3)}</td>
                <td className="num muted">{nf(r.max, 3)}</td>
                <td className="num">{nf(r.stdev, 4)}</td>
                <td className="num muted">{r.n}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {data.groups.map((g) => (
        <Card key={g.key} span={6} title={g.label_fa}>
          <table>
            <thead><tr><th>متغیر</th><th className="num">مقدار</th><th>واحد</th><th>محدوده مجاز</th><th>وضعیت</th></tr></thead>
            <tbody>
              {g.tags.map((r) => (
                <tr key={r.key}>
                  <td>{r.label_fa}</td>
                  <td className="num"><b>{nf(r.value, 2)}</b></td>
                  <td className="muted">{r.unit}</td>
                  <td className="muted mono">{r.warn_lo}…{r.warn_hi}</td>
                  <td><Tag s={r.status}>{STATUS_FA[r.status]}</Tag></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
      <Card span={12} title="نقاط تنظیم فعلی (Setpoints)">
        <table>
          <thead><tr><th>متغیر دستکاری‌شونده</th><th className="num">مقدار</th><th>واحد</th><th>بازه مجاز</th></tr></thead>
          <tbody>
            {Object.entries(data.setpoints).map(([k, v]) => (
              <tr key={k}>
                <td>{v.label}</td>
                <td className="num"><b>{nf(v.value, 4)}</b></td>
                <td className="muted">{v.unit}</td>
                <td className="muted mono">{v.lo} – {v.hi}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Sensors (gauges) */
export function Sensors({ unit }) {
  const { data } = usePoll(() => api.sensors(unit), [unit], 3000);
  const byCat = useMemo(() => {
    const m = {};
    (data?.sensors || []).forEach((s) => (m[s.category] = m[s.category] || []).push(s));
    return m;
  }, [data]);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  return (
    <div className="grid">
      <Card span={12} title="خلاصه وضعیت">
        <div className="row" style={{ gap: 18 }}>
          <span><Dot s="green" /> {data.counts.green} نرمال</span>
          <span><Dot s="orange" /> {data.counts.orange} هشدار</span>
          <span><Dot s="red" /> {data.counts.red} بحرانی</span>
        </div>
      </Card>
      {CAT_ORDER.filter((c) => byCat[c]).map((c) => (
        <Card key={c} span={12} title={`${data.categories[c]} (${byCat[c].length})`}>
          <div className="gauge-grid">
            {byCat[c].map((s) => (
              <div key={s.key}>
                <Gauge sensor={s} />
                {s.recommended && <div className="small" style={{ textAlign: "center", color: "var(--accent)" }}>پیشنهادی</div>}
              </div>
            ))}
          </div>
        </Card>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ 3D machinery */
export function Machinery({ unit }) {
  const { data } = usePoll(() => api.equipment(unit), [unit], 5000);
  return (
    <div className="grid">
      <Card span={12} title="ماشین‌آلات سنگین خط تولید — نمای سه‌بعدی">
        {data ? <Machinery3D equipment={data.equipment} /> : <div className="muted">در حال بارگذاری…</div>}
      </Card>
      {data && (
        <Card span={12} title="فهرست تجهیزات">
          <table>
            <thead><tr><th>کد</th><th>تجهیز</th><th>وظیفه</th><th>سنسورها</th><th>وضعیت</th></tr></thead>
            <tbody>
              {data.equipment.map((e) => (
                <tr key={e.key}>
                  <td className="mono">{e.key}</td>
                  <td>{e.label_fa}</td>
                  <td className="muted small">{e.duty_fa}</td>
                  <td className="num">{e.sensors.length}</td>
                  <td><Tag s={e.status}>{STATUS_FA[e.status]}</Tag></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ Quality prediction */
export function QualityPrediction({ unit }) {
  const { data } = usePoll(() => api.qualityForecast(unit, 120), [unit], 12000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const traj = data.trajectory.map((p) => ({ t: `${p.t_min}′`, MI: p.mi, density: p.density }));
  return (
    <div className="grid">
      <Card span={12} title="پیش‌بینی بلادرنگ مشخصات کیفی محصول پلیمری">
        <div className="kpis">
          <Kpi label="شاخص کیفیت فعلی" value={nf(data.now.index, 1)} status={data.now.status} />
          <Kpi label="MI فعلی" value={nf(data.now.mi, 2)} unit="g/10min" />
          <Kpi label="MI پیش‌بینی (۱۲۰′)" value={nf(data.forecast.mi, 2)} unit="g/10min" />
          <Kpi label="دانسیته پیش‌بینی" value={nf(data.forecast.density, 1)} unit="kg/m³" />
          <Kpi label="ریسک خارج از مشخصات" value={pct(data.forecast.off_spec_risk_pct)}
            status={data.forecast.off_spec_risk_pct > 25 ? "red" : data.forecast.off_spec_risk_pct > 12 ? "orange" : "green"} />
        </div>
      </Card>
      <Card span={7} title="مسیر پیش‌بینی‌شده کیفیت">
        <TrendChart data={traj} legend series={[
          { key: "MI", label: "MI", axis: "left" },
          { key: "density", label: "دانسیته", axis: "right" },
        ]} />
      </Card>
      <Card span={5} title="کاهش ریسک تولید خارج از مشخصات">
        <p className="hint">
          مدل هیبریدی (مکانیستیک + تصحیح یادگیری ماشین) مشخصات کیفی را تا ۲ ساعت آینده
          پیش‌بینی می‌کند. هدف گرید <b>{data.grade}</b>: MI برابر {data.targets.mi}±{data.targets.mi_tol} و
          دانسیته {data.targets.density}±{data.targets.density_tol}.
        </p>
        <div className="row between small"><span>ریسک MI</span><b>{pct(data.now.off_spec_risk_mi_pct)}</b></div>
        <Bar value={data.now.off_spec_risk_mi_pct} status={data.now.off_spec_risk_mi_pct > 25 ? "red" : "orange"} />
        <div className="row between small" style={{ marginTop: 8 }}><span>ریسک دانسیته</span><b>{pct(data.now.off_spec_risk_density_pct)}</b></div>
        <Bar value={data.now.off_spec_risk_density_pct} status={data.now.off_spec_risk_density_pct > 25 ? "red" : "orange"} />
        <div className="small muted" style={{ marginTop: 10 }}>مدل: {data.model_version}</div>
      </Card>
    </div>
  );
}
