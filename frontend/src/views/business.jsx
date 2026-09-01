import { useState } from "react";
import { api } from "../api.js";
import TrendChart from "../components/TrendChart.jsx";
import { Bar, Card, Dot, Kpi, SEV_FA, Tag, irr, nf, pct, usd } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

/* ------------------------------------------------------------------ Energy */
export function Energy({ unit }) {
  const { data } = usePoll(() => api.energy(unit), [unit], 4000);
  const plant = usePoll(() => api.plantEnergy(), [], 8000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const s = data.saving;
  const st = (p) => (p >= -3 ? "green" : p >= -8 ? "orange" : "red");
  return (
    <div className="grid">
      <Card span={12} title="پایش مصرف حامل‌های انرژی و صرفه‌جویی ناشی از بهینه‌سازی">
        <div className="kpis">
          <Kpi label="صرفه‌جویی / زیان لحظه‌ای" value={pct(s.pct)} status={st(s.pct)}
            sub={`${usd(s.usd_per_hour, 1)} در ساعت`} />
          <Kpi label="اثر روزانه" value={usd(s.usd_per_day, 0)} sub={irr(s.irr_per_day)} status={st(s.pct)} />
          <Kpi label="اثر سالانه" value={usd(s.usd_per_year, 0)} sub={irr(s.irr_per_year)} status={st(s.pct)} />
          <Kpi label="هزینه انرژی فعلی" value={usd(data.total_cost_usd_per_hour, 0)} unit="$/h" />
          <Kpi label="خط پایه" value={usd(data.baseline_cost_usd_per_hour, 0)} unit="$/h" />
          <Kpi label="انتشار CO₂" value={nf(data.co2_kg_per_hour, 0)} unit="kg/h" />
          <Kpi label="انرژی ویژه" value={nf(data.specific_energy_gj_t, 2)} unit="GJ/t" />
        </div>
        <div className="small muted" style={{ marginTop: 8 }}>نرخ تبدیل: هر دلار = {irr(s.fx_usd_irr)}</div>
      </Card>

      <Card span={8} title="مصرف به تفکیک حامل انرژی">
        <table>
          <thead><tr><th>حامل</th><th className="num">مصرف/ساعت</th><th className="num">شدت (بر تن)</th>
            <th className="num">خط پایه</th><th className="num">انحراف</th><th className="num">هزینه $/h</th><th className="num">CO₂ kg/h</th></tr></thead>
          <tbody>
            {data.carriers.map((c) => (
              <tr key={c.key}>
                <td>{c.label_fa}</td>
                <td className="num">{nf(c.consumption_per_hour, 0)} {c.unit}</td>
                <td className="num">{nf(c.intensity_per_tonne, 2)}</td>
                <td className="num muted">{nf(c.baseline_intensity_per_tonne, 2)}</td>
                <td className="num"><Tag s={c.delta_vs_baseline_pct <= 2 ? "green" : c.delta_vs_baseline_pct <= 10 ? "orange" : "red"}>
                  {c.delta_vs_baseline_pct > 0 ? "+" : ""}{nf(c.delta_vs_baseline_pct, 1)}٪</Tag></td>
                <td className="num">{nf(c.cost_usd_per_hour, 1)}</td>
                <td className="num muted">{nf(c.co2_kg_per_hour, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card span={4} title="جمع کل مجتمع">
        {plant.data && (
          <div className="stack">
            <Kpi label="صرفه‌جویی مجتمع" value={pct(plant.data.plant.saving.pct)}
              status={st(plant.data.plant.saving.pct)} sub={irr(plant.data.plant.saving.irr_per_year) + " در سال"} />
            <Kpi label="هزینه انرژی مجتمع" value={usd(plant.data.plant.total_cost_usd_per_hour, 0)} unit="$/h" />
            <Kpi label="CO₂ سالانه مجتمع" value={nf(plant.data.plant.co2_t_per_year, 0)} unit="t/سال" />
          </div>
        )}
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Notifications */
const ROLE_TABS = [
  ["", "همه"], ["operator", "اپراتور"], ["production_manager", "مدیر تولید"],
  ["ceo", "مدیر عامل"], ["commercial_manager", "مدیر بازرگانی"], ["maintenance", "تعمیرات"],
];
export function Notifications() {
  const { data, reload } = usePoll(() => api.notifications(), [], 6000);
  const [role, setRole] = useState("");
  const [busy, setBusy] = useState(null);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const rows = data.notifications.filter((n) => n.status !== "resolved" && (!role || n.recipients.includes(role)));

  const act = async (id, kind) => {
    setBusy(id);
    try { kind === "dispatch" ? await api.dispatchNotification(id) : await api.ackNotification(id); reload(); }
    catch { /* noop */ }
    setBusy(null);
  };

  return (
    <div className="grid">
      <Card span={12} title="مرکز اعلان‌ها — شناسایی، دسته‌بندی و مسیردهی">
        <div className="kpis">
          <Kpi label="اعلان فعال" value={data.summary.total_active} />
          <Kpi label="بحرانی" value={data.summary.by_severity?.critical || 0} status="red" />
          <Kpi label="هشدار" value={data.summary.by_severity?.warning || 0} status="orange" />
          {Object.entries(data.summary.by_role || {}).slice(0, 3).map(([k, v]) => (
            <Kpi key={k} label={k} value={v} />
          ))}
        </div>
        <div className="chip-row" style={{ marginTop: 10 }}>
          {ROLE_TABS.map(([k, l]) => (
            <span key={k} className={`chip ${role === k ? "on" : ""}`} onClick={() => setRole(k)}>{l}</span>
          ))}
        </div>
      </Card>

      <Card span={12} title={`اعلان‌ها (${rows.length})`}>
        <div className="feed">
          {rows.map((n) => (
            <div className={`note ${n.severity === "critical" ? "critical" : n.severity === "warning" ? "warning" : "info"}`} key={n.id}>
              <div className="row between">
                <span className="title">{n.title_fa}</span>
                <span className="row" style={{ gap: 6 }}>
                  <Tag s="info">{n.category_fa}</Tag>
                  <Tag s={n.severity === "critical" ? "red" : n.severity === "warning" ? "orange" : "info"}>{SEV_FA[n.severity]}</Tag>
                </span>
              </div>
              <div className="body">{n.body_fa}</div>
              <div className="meta">اثر: {n.impact_fa} — اقدام پیشنهادی: {n.recommended_action_fa}</div>
              <div className="meta">گیرندگان: {n.recipients_fa.join("، ")} · کانال: {n.channels.join("، ")} · وضعیت: {n.status}</div>
              <div className="row" style={{ marginTop: 6 }}>
                <button disabled={busy === n.id || n.status === "dispatched"} onClick={() => act(n.id, "dispatch")}>
                  ارسال به گیرندگان
                </button>
                <button className="ghost" disabled={busy === n.id} onClick={() => act(n.id, "ack")}>تایید دریافت</button>
              </div>
            </div>
          ))}
          {rows.length === 0 && <div className="muted small">اعلان فعالی برای این نقش وجود ندارد.</div>}
        </div>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Market / exchange */
export function Market() {
  const { data } = usePoll(() => api.market(), [], 5000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  return (
    <div className="grid">
      <Card span={12} title="نشان بورسی و بازار — بورس کالای ایران و بازار جهانی">
        <div className="kpis">
          <Kpi label="نرخ دلار" value={nf(data.fx_usd_irr, 0)} unit="ریال" />
          <Kpi label="بهترین حاشیه سود" value={data.best_margin_grade || "—"} />
          {data.margins.slice(0, 3).map((m) => (
            <Kpi key={m.grade} label={`حاشیه ${m.grade}`} value={usd(m.margin_usd_t, 0)} unit="$/t"
              status={m.margin_pct >= 12 ? "green" : m.margin_pct >= 6 ? "orange" : "red"} />
          ))}
        </div>
      </Card>

      <Card span={7} title="قیمت گریدها (نشان بورسی)">
        <table>
          <thead><tr><th>گرید</th><th>واحد</th><th className="num">قیمت پایه</th><th className="num">قیمت تسویه</th>
            <th className="num">پرمیوم</th><th className="num">تغییر</th><th className="num">حجم روز</th></tr></thead>
          <tbody>
            {data.prices.map((p) => (
              <tr key={p.grade}>
                <td><b>{p.grade}</b></td>
                <td className="muted">{p.unit}</td>
                <td className="num">{nf(p.base_price_usd_t, 0)}</td>
                <td className="num"><b>{nf(p.settle_usd_t, 0)}</b></td>
                <td className="num">{nf(p.premium_pct, 1)}٪</td>
                <td className="num"><Tag s={p.change_pct >= 0 ? "green" : "red"}>{p.change_pct > 0 ? "+" : ""}{nf(p.change_pct, 2)}٪</Tag></td>
                <td className="num muted">{nf(p.day_volume_t, 0)} t</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card span={5} title="خوراک و حاشیه سود تولید">
        <table>
          <thead><tr><th>خوراک</th><th className="num">قیمت ($/t)</th></tr></thead>
          <tbody>
            {Object.entries(data.feedstocks).map(([k, v]) => (
              <tr key={k}><td>{v.label_fa}</td><td className="num">{nf(v.price_usd_t, 0)}</td></tr>
            ))}
          </tbody>
        </table>
        <table style={{ marginTop: 10 }}>
          <thead><tr><th>واحد/گرید</th><th className="num">حاشیه $/t</th><th className="num">$/h</th><th className="num">سهم صادرات</th></tr></thead>
          <tbody>
            {data.margins.map((m) => (
              <tr key={m.grade}>
                <td>{m.unit} · {m.grade}</td>
                <td className="num">{nf(m.margin_usd_t, 0)}</td>
                <td className="num">{nf(m.margin_usd_per_hour, 0)}</td>
                <td className="num muted">{pct(m.export_share * 100, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Commercial / inventory */
export function Commercial() {
  const { data, reload } = usePoll(() => api.commercialRecs(), [], 6000);
  const [busy, setBusy] = useState(null);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const move = async (unit, delta) => {
    setBusy(unit); try { await api.adjustStock(unit, delta); reload(); } catch { /* noop */ } setBusy(null);
  };

  return (
    <div className="grid">
      <Card span={12} title="مدیریت بازرگانی و انبار محصول">
        <table>
          <thead><tr><th>انبار</th><th>واحد</th><th className="num">موجودی</th><th className="num">پرشدگی</th>
            <th className="num">ورودی t/h</th><th className="num">فروش روزانه</th><th className="num">پوشش (روز)</th><th>وضعیت</th><th>اقدام دستی</th></tr></thead>
          <tbody>
            {data.inventory.map((w) => (
              <tr key={w.key}>
                <td>{w.label_fa}</td>
                <td className="mono">{w.unit}</td>
                <td className="num">{nf(w.stock_t, 0)} / {nf(w.capacity_t, 0)}</td>
                <td className="num" style={{ minWidth: 90 }}>
                  <Bar value={w.fill_pct} status={w.status} /><span className="small">{nf(w.fill_pct, 0)}٪</span>
                </td>
                <td className="num">{nf(w.inbound_tph, 2)}</td>
                <td className="num muted">{nf(w.daily_sales_t, 0)}</td>
                <td className="num"><b>{nf(w.days_of_cover, 1)}</b> / {w.target_days}</td>
                <td><Tag s={w.status}>{w.status}</Tag></td>
                <td>
                  <button className="ghost small" disabled={busy === w.unit} onClick={() => move(w.unit, -500)}>−۵۰۰</button>
                  <button className="ghost small" disabled={busy === w.unit} onClick={() => move(w.unit, 500)}>+۵۰۰</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card span={12} title="پیشنهادهای تخلیه / پرکردن انبار">
        {data.recommendations.map((r, i) => (
          <div className={`note ${r.severity === "high" ? "critical" : r.severity === "medium" ? "warning" : "info"}`} key={i}>
            <div className="row between">
              <span className="title">{r.action_fa} — {r.unit}</span>
              {r.quantity_t > 0 && <Tag s="info">{nf(r.quantity_t, 0)} تن</Tag>}
            </div>
            <div className="body">{r.rationale_fa}</div>
          </div>
        ))}
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Sales / CRM */
const MARKET_FA = { domestic: "داخلی", export: "صادراتی" };
const STATUS_C = { active: "فعال", prospect: "آتی" };
export function Sales() {
  const { data, reload } = usePoll(() => api.customers(), [], 8000);
  const orders = usePoll(() => api.orders(), [], 8000);
  const [tab, setTab] = useState("all");
  const [form, setForm] = useState({ name_fa: "", market: "export", grades: "", monthly_demand_t: 500, credit_rating: "B" });
  const [evalRes, setEvalRes] = useState(null);
  const [busy, setBusy] = useState(false);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const list = data.customers.filter((c) =>
    tab === "all" ? true : tab === "domestic" || tab === "export" ? c.market === tab : c.status === tab);

  const payload = () => ({
    ...form, grades: form.grades.split(/[,،\s]+/).filter(Boolean),
    monthly_demand_t: Number(form.monthly_demand_t),
  });
  const doEval = async () => { setBusy(true); try { setEvalRes(await api.evaluateCustomer(payload())); } catch (e) { setEvalRes({ error: e.message }); } setBusy(false); };
  const doAdd = async () => { setBusy(true); try { const r = await api.addCustomer(payload()); setEvalRes(r.evaluation); reload(); } catch (e) { setEvalRes({ error: e.message }); } setBusy(false); };

  return (
    <div className="grid">
      <Card span={12} title="فروش داخلی و خارجی — مشتریان فعال و آتی">
        <div className="kpis">
          <Kpi label="مشتری فعال" value={data.pipeline.active_count} sub={`${nf(data.pipeline.active_demand_t_month, 0)} تن/ماه`} />
          <Kpi label="مشتری آتی" value={data.pipeline.prospect_count} sub={`${nf(data.pipeline.prospect_demand_t_month, 0)} تن/ماه`} />
          <Kpi label="سهم بازار داخلی" value={pct(data.pipeline.domestic_share, 0)} />
          <Kpi label="سفارش ثبت‌شده" value={orders.data?.orders?.length || 0} />
        </div>
        <div className="chip-row" style={{ marginTop: 10 }}>
          {[["all", "همه"], ["domestic", "داخلی"], ["export", "صادراتی"], ["active", "فعال"], ["prospect", "آتی"]].map(([k, l]) => (
            <span key={k} className={`chip ${tab === k ? "on" : ""}`} onClick={() => setTab(k)}>{l}</span>
          ))}
        </div>
      </Card>

      <Card span={7} title={`مشتریان (${list.length})`}>
        <table>
          <thead><tr><th>مشتری</th><th>بازار</th><th>کشور</th><th>گریدها</th><th className="num">تقاضا t/ماه</th><th>اعتبار</th><th>وضعیت</th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={c.key}>
                <td>{c.name_fa}</td>
                <td>{MARKET_FA[c.market]}</td>
                <td className="muted">{c.country_fa}</td>
                <td className="mono small">{c.grades.join("، ")}</td>
                <td className="num">{nf(c.monthly_demand_t, 0)}</td>
                <td><Tag s={c.credit_rating === "A" ? "green" : c.credit_rating === "B" ? "orange" : "red"}>{c.credit_rating}</Tag></td>
                <td><Tag s={c.status === "active" ? "green" : "info"}>{STATUS_C[c.status]}</Tag></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card span={5} title="سناریوی افزودن مشتری جدید">
        <div className="stack">
          <input placeholder="نام مشتری" value={form.name_fa} onChange={(e) => setForm({ ...form, name_fa: e.target.value })} />
          <select value={form.market} onChange={(e) => setForm({ ...form, market: e.target.value })}>
            <option value="export">صادراتی</option><option value="domestic">داخلی</option>
          </select>
          <input placeholder="گریدها (با کاما): PE100, HP550J" value={form.grades} onChange={(e) => setForm({ ...form, grades: e.target.value })} />
          <input type="number" placeholder="تقاضای ماهانه (تن)" value={form.monthly_demand_t} onChange={(e) => setForm({ ...form, monthly_demand_t: e.target.value })} />
          <div className="row">
            <button onClick={doEval} disabled={busy}>ارزیابی امکان‌سنجی</button>
            <button className="primary" onClick={doAdd} disabled={busy || !form.name_fa}>افزودن مشتری</button>
          </div>
        </div>
        {evalRes && !evalRes.error && (
          <div style={{ marginTop: 10 }}>
            <div className="row between">
              <span>نتیجه امکان‌سنجی</span>
              <Tag s={evalRes.feasible ? "green" : "red"}>{evalRes.feasible ? "امکان‌پذیر" : "نیازمند ظرفیت"}</Tag>
            </div>
            <table style={{ marginTop: 6 }}>
              <tbody>
                {evalRes.lines.map((l, i) => (
                  <tr key={i}>
                    <td>{l.grade} {l.unit && `(${l.unit})`}</td>
                    <td><Tag s={l.feasible ? "green" : "red"}>{l.feasible ? "ok" : "کمبود"}</Tag></td>
                    <td className="muted small">{l.reason_fa}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="small" style={{ marginTop: 6 }}>
              افزایش حاشیه سود: <b>{usd(evalRes.total_margin_uplift_usd_month, 0)}</b> در ماه ({irr(evalRes.total_margin_uplift_irr_month)})
            </div>
            <ul className="hint" style={{ paddingInlineStart: 18, marginTop: 6 }}>
              {evalRes.recommendations_fa.map((r, i) => <li key={i}>{r}</li>)}
            </ul>
          </div>
        )}
        {evalRes?.error && <div className="err" style={{ marginTop: 8 }}>خطا: {evalRes.error}</div>}
      </Card>
    </div>
  );
}
