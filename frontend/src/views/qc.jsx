import { Fragment, useMemo, useState } from "react";
import { api } from "../api.js";
import { ControlChart, LabScatter, ParetoChart, WeeklyFpyChart } from "../components/QcCharts.jsx";
import { Bar, Card, Kpi, Tag, irr, nf, pct, usd } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

const LOT_ST = { prime: ["درجه یک", "green"], downgrade: ["درجه دو", "orange"], offspec: ["خارج از مشخصات", "red"] };
const SEV = { critical: "red", warning: "orange", info: "info" };
const fpyStatus = (v) => (v >= 97 ? "green" : v >= 93 ? "orange" : "red");
const cpkStatus = (v) => (v == null ? undefined : v >= 1.33 ? "green" : v >= 1 ? "orange" : "red");

/* ======================================================================= Cockpit */
export function QualityCockpit({ unit, go }) {
  const [scope, setScope] = useState("unit");
  const u = scope === "unit" ? unit : null;
  const { data } = usePoll(() => api.qcOverview(u), [u], 15000);
  const ncrs = usePoll(() => api.qcNcr(`?status=open${u ? `&unit=${u}` : ""}`), [u], 15000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const c = data.current, b = data.baseline, imp = data.improvement;

  return (
    <div className="grid">
      <Card span={12} title="کاکپیت کنترل و بهبود کیفیت محصولات تولیدی"
        right={
          <div className="chip-row">
            <span className={`chip ${scope === "unit" ? "on" : ""}`} onClick={() => setScope("unit")}>واحد {unit}</span>
            <span className={`chip ${scope === "plant" ? "on" : ""}`} onClick={() => setScope("plant")}>کل مجتمع</span>
          </div>
        }>
        <div className="kpis">
          <Kpi label="نرخ کیفیت تولید (FPY) · ۳۰ روز" value={pct(c.fpy_pct)} status={fpyStatus(c.fpy_pct)}
            sub={`هدف ${data.targets.fpy_pct}٪ · ${imp.fpy_gain_pts >= 0 ? "+" : ""}${nf(imp.fpy_gain_pts, 1)} امتیاز نسبت به ۳۰ روز پایه`} />
          <Kpi label="محصول درجه یک" value={nf(c.prime_t, 0)} unit="تن" status="green" sub={`از ${nf(c.tonnes, 0)} تن در ${c.lots} لات`} />
          <Kpi label="درجه دو" value={pct(c.downgrade_pct)} status={c.downgrade_pct < 2 ? "green" : "orange"} sub={`${nf(c.downgrade_t, 0)} تن`} />
          <Kpi label="خارج از مشخصات" value={pct(c.offspec_pct)} status={c.offspec_pct <= data.targets.offspec_pct ? "green" : c.offspec_pct <= 3 ? "orange" : "red"}
            sub={`${nf(c.offspec_t, 0)} تن · ${nf(imp.offspec_reduction_pct, 0)}٪ کاهش نسبت به پایه`} />
          <Kpi label="توانمندی فرآیند Cpk (میانگین گریدها)" value={nf(data.cpk_mean, 2)} status={cpkStatus(data.cpk_mean)} sub={`هدف ≥ ${data.targets.cpk}`} />
          <Kpi label="هزینه کیفیت نامطلوب · ۳۰ روز" value={irr(data.copq_30d.irr)} sub={`${usd(data.copq_30d.usd, 0)} · صرفه‌جویی ${usd(data.copq_saved_30d_usd, 0)} نسبت به پایه`}
            status={data.copq_30d.usd < data.copq_baseline_30d.usd ? "green" : "orange"} />
          <Kpi label="عدم انطباق باز" value={data.open_ncr} status={data.critical_ncr ? "red" : data.open_ncr ? "orange" : "green"}
            sub={`${data.critical_ncr} بحرانی`} />
        </div>
      </Card>

      {data.current_lots.map((l) => {
        const [fa, st] = LOT_ST[l.projected_status];
        return (
          <Card key={l.unit} span={4} title={`لات جاری — ${l.unit} · ${l.grade}`}>
            <div className="row between">
              <Tag s={st}>{`پیش‌بینی: ${fa}`}</Tag>
              <span className="small muted">اطمینان {nf(l.confidence_pct, 0)}٪</span>
            </div>
            <div className="row between small" style={{ marginTop: 10 }}>
              <span>شاخص انطباق مشخصات</span><b>{nf(l.compliance_index, 1)}</b>
            </div>
            <Bar value={l.compliance_index} status={l.compliance_index >= 90 ? "green" : l.compliance_index >= 70 ? "orange" : "red"} />
            <div className="row between small" style={{ marginTop: 8 }}>
              <span>ریسک خارج از مشخصات</span><b>{pct(l.off_spec_risk_pct)}</b>
            </div>
            <Bar value={l.off_spec_risk_pct} status={l.off_spec_risk_pct > 25 ? "red" : l.off_spec_risk_pct > 12 ? "orange" : "green"} />
            <table style={{ marginTop: 8 }}>
              <tbody>
                {l.attributes.filter((a) => a.status !== "green").slice(0, 3).map((a) => (
                  <tr key={a.key}><td className="small">{a.label_fa}</td>
                    <td className="num small">{nf(a.value, 2)}</td><td><Tag s={a.status}>{a.status === "red" ? "خارج" : "مرزی"}</Tag></td></tr>
                ))}
              </tbody>
            </table>
            <button style={{ marginTop: 8 }} onClick={() => go("qualityopt", { unit: l.unit, grade: l.grade })}>بهینه‌سازی کیفیت این لات</button>
          </Card>
        );
      })}

      <Card span={7} title="روند هفتگی نرخ کیفیت تولید (FPY)">
        <WeeklyFpyChart weeks={data.weekly} target={data.targets.fpy_pct} />
        <div className="small muted">
          ۳۰ روز پایه: FPY {pct(b.fpy_pct)} · خارج از مشخصات {pct(b.offspec_pct)} ← اکنون FPY {pct(c.fpy_pct)} · خارج از مشخصات {pct(c.offspec_pct)}
        </div>
      </Card>

      <Card span={5} title="عدم انطباق‌های باز" right={<button className="ghost small" onClick={() => go("ncr")}>همه ←</button>}>
        <div className="feed" style={{ maxHeight: 280 }}>
          {(ncrs.data?.ncrs || []).slice(0, 6).map((n) => (
            <div key={n.id} className={`note ${n.severity === "critical" ? "critical" : "warning"}`}>
              <div className="title">{n.title_fa}</div>
              <div className="meta">{n.root_cause?.[0]?.factor} · {n.status === "open" ? "باز" : "در حال بررسی"}</div>
            </div>
          ))}
          {(ncrs.data?.ncrs || []).length === 0 && <div className="muted small">عدم انطباق بازی وجود ندارد.</div>}
        </div>
      </Card>

      <Card span={12} title="نقشه حرارتی کیفیت گریدها — برای مشاهده کارت کنترل کلیک کنید">
        <div className="gauge-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))" }}>
          {data.grade_matrix.map((r) => (
            <div key={r.unit + r.grade} className="gauge" style={{ cursor: r.status === "none" ? "default" : "pointer",
              borderColor: { green: "var(--green)", orange: "var(--orange)", red: "var(--red)", none: "var(--line)" }[r.status] }}
              onClick={() => r.status !== "none" && go("spc", { unit: r.unit, grade: r.grade })}>
              <div className="read" style={{ fontSize: 14 }}>{r.grade}</div>
              <div className="small muted">{r.unit}</div>
              {r.status === "none" ? <div className="small muted">داده ناکافی</div> : (
                <>
                  <div className="small">FPY <b>{nf(r.fpy_pct, 1)}٪</b></div>
                  <div className="small">Cpk <b>{r.cpk == null ? "—" : nf(r.cpk, 2)}</b></div>
                </>
              )}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

/* ======================================================================= SPC */
export function SpcView({ unit, meta, focus, go }) {
  const grades = meta?.grades || [];
  const [grade, setGrade] = useState(null);
  const g = grade || (focus?.unit === unit && focus?.grade) || meta?.active_grade || grades[0]?.key;
  const [n, setN] = useState(40);
  const mfr = usePoll(() => api.qcControlChart(unit, g, "mfr", n), [unit, g, n], 20000);
  const den = usePoll(() => api.qcControlChart(unit, g, "density", n), [unit, g, n], 20000);
  const ov = usePoll(() => api.qcOverview(unit), [unit], 30000);
  if (!g) return <div className="muted">در حال بارگذاری…</div>;

  const Panel = ({ ch }) => (
    <Card span={12} title={`کارت کنترل انفرادی (I-MR) — ${ch.data?.label_fa || ""} (${ch.data?.unit_label || ""})`}>
      {ch.data ? (
        <>
          <div className="kpis" style={{ marginBottom: 8 }}>
            <Kpi label="وضعیت کنترل آماری" value={ch.data.in_control ? "تحت کنترل" : "خارج از کنترل"} status={ch.data.in_control ? "green" : "red"}
              sub={`${ch.data.violations} نقطه با نقض قاعده`} />
            <Kpi label="خط مرکزی / σ̂" value={`${nf(ch.data.center, 4)}`} sub={`σ̂ = ${nf(ch.data.sigma_hat, 4)}`} />
            <Kpi label="Cp" value={nf(ch.data.capability.cp, 2)} status={cpkStatus(ch.data.capability.cp)} />
            <Kpi label="Cpk" value={nf(ch.data.capability.cpk, 2)} status={cpkStatus(ch.data.capability.cpk)} sub={`n = ${ch.data.capability.n}`} />
            <Kpi label="حدود مشخصات" value={`${nf(ch.data.lsl, 3)} … ${nf(ch.data.usl, 3)}`} sub={`هدف ${ch.data.target}`} />
          </div>
          <ControlChart chart={ch.data} />
          {ch.data.points.some((p) => p.rules.length) && (
            <table style={{ marginTop: 8 }}>
              <thead><tr><th>لات</th><th>زمان</th><th className="num">مقدار</th><th>قاعده نقض‌شده (Western Electric)</th></tr></thead>
              <tbody>
                {ch.data.points.filter((p) => p.rules.length).slice(-6).map((p) => (
                  <tr key={p.lot}><td className="mono">{p.lot}</td><td className="small muted">{p.t}</td>
                    <td className="num">{nf(p.value, 4)}</td><td className="small">{p.rules.join("، ")}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      ) : <div className="muted small">در حال بارگذاری…</div>}
    </Card>
  );

  return (
    <div className="grid">
      <Card span={12} title="کنترل فرآیند آماری (SPC) نتایج آزمایشگاه لات‌ها">
        <div className="row">
          <span className="small muted">گرید</span>
          <select value={g} onChange={(e) => setGrade(e.target.value)}>
            {grades.map((x) => <option key={x.key} value={x.key}>{x.key} — {x.label}</option>)}
          </select>
          <span className="small muted">تعداد لات</span>
          {[20, 40, 80].map((k) => <span key={k} className={`chip ${n === k ? "on" : ""}`} onClick={() => setN(k)}>{k}</span>)}
        </div>
        <p className="hint" style={{ marginTop: 8 }}>
          نقاط = نتیجه LIMS هر لات ۱۲ ساعته؛ حدود کنترل از میانگین دامنه متحرک (σ̂ = MR̄/1.128). دایره قرمز یعنی نقض قاعده‌های
          Western Electric؛ خطوط قرمز حدود مشخصات USL/LSL‌اند.
        </p>
      </Card>
      <Panel ch={mfr} />
      <Panel ch={den} />
      <Card span={12} title={`توانمندی گریدهای واحد ${unit}`}>
        <table>
          <thead><tr><th>گرید</th><th className="num">لات</th><th className="num">FPY ۹۰ روز</th><th className="num">FPY ۱۰ لات اخیر</th>
            <th className="num">Cpk MFR</th><th className="num">Cpk دانسیته</th><th>وضعیت</th></tr></thead>
          <tbody>
            {(ov.data?.grade_matrix || []).filter((r) => r.unit === unit).map((r) => (
              <tr key={r.grade} className="clickable" onClick={() => setGrade(r.grade)}>
                <td><b>{r.grade}</b></td><td className="num">{r.lots}</td>
                <td className="num">{r.fpy_pct == null ? "—" : `${nf(r.fpy_pct, 1)}٪`}</td>
                <td className="num">{r.fpy_recent_pct == null ? "—" : `${nf(r.fpy_recent_pct, 1)}٪`}</td>
                <td className="num">{r.cpk_mfr == null ? "—" : nf(r.cpk_mfr, 2)}</td>
                <td className="num">{r.cpk_density == null ? "—" : nf(r.cpk_density, 2)}</td>
                <td>{r.status === "none" ? <Tag>ناکافی</Tag> : <Tag s={r.status}>{{ green: "توانمند", orange: "مرزی", red: "ناتوان" }[r.status]}</Tag>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/* ======================================================================= Lots */
const DISP = [["release", "ترخیص"], ["sell_downgrade", "فروش درجه دو"], ["blend", "اختلاط"], ["reprocess", "بازفرآوری"], ["hold", "قرنطینه"]];
export function LotsView({ unit }) {
  const [status, setStatus] = useState("");
  const [days, setDays] = useState(30);
  const [open, setOpen] = useState(null);
  const q = `?unit=${unit}&days=${days}&limit=80${status ? `&status=${status}` : ""}`;
  const { data, reload } = usePoll(() => api.qcLots(q), [unit, status, days], 20000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const s = data.summary;
  const setDisp = async (id, d) => { try { await api.qcSetDisposition(id, d); reload(); } catch { /* noop */ } };

  return (
    <div className="grid">
      <Card span={12} title={`لات‌های تولید و ترخیص کیفی — واحد ${unit}`}>
        <div className="kpis">
          <Kpi label="تعداد لات" value={s.lots} sub={`${nf(s.tonnes, 0)} تن`} />
          <Kpi label="درجه یک" value={pct(s.fpy_pct)} status={fpyStatus(s.fpy_pct)} sub={`${nf(s.prime_t, 0)} تن`} />
          <Kpi label="درجه دو" value={pct(s.downgrade_pct)} status={s.downgrade_pct < 2 ? "green" : "orange"} sub={`${nf(s.downgrade_t, 0)} تن`} />
          <Kpi label="خارج از مشخصات" value={pct(s.offspec_pct)} status={s.offspec_pct <= 1 ? "green" : s.offspec_pct <= 3 ? "orange" : "red"} sub={`${nf(s.offspec_t, 0)} تن`} />
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <div className="chip-row">
            {[["", "همه"], ["prime", "درجه یک"], ["downgrade", "درجه دو"], ["offspec", "خارج از مشخصات"]].map(([k, l]) => (
              <span key={k} className={`chip ${status === k ? "on" : ""}`} onClick={() => setStatus(k)}>{l}</span>
            ))}
          </div>
          <div className="chip-row">
            {[7, 30, 90].map((d) => <span key={d} className={`chip ${days === d ? "on" : ""}`} onClick={() => setDays(d)}>{d} روز</span>)}
          </div>
        </div>
      </Card>
      <Card span={12} title={`${data.count} لات`}>
        <table>
          <thead><tr><th>لات</th><th>گرید</th><th>پایان</th><th className="num">تن</th><th className="num">MFR</th>
            <th className="num">دانسیته</th><th>وضعیت کیفی</th><th>علت</th><th>تصمیم ترخیص</th></tr></thead>
          <tbody>
            {data.lots.map((l) => (
              <Fragment key={l.id}>
                <tr className="clickable" onClick={() => setOpen(open === l.id ? null : l.id)}>
                  <td className="mono">{l.id}</td><td><b>{l.grade}</b>{l.transition && <span className="small muted"> · گذار</span>}</td>
                  <td className="small muted">{l.end_ts.slice(5, 16).replace("T", " ")}</td>
                  <td className="num">{nf(l.tonnes, 0)}</td>
                  <td className="num"><span style={{ color: l.z_mfr > 1 ? "var(--crit)" : undefined }}>{nf(l.mfr_lab, 3)}</span></td>
                  <td className="num"><span style={{ color: l.z_density > 1 ? "var(--crit)" : undefined }}>{nf(l.density_lab, 1)}</span></td>
                  <td><Tag s={LOT_ST[l.status][1]}>{l.status_fa}</Tag></td>
                  <td className="small">{l.cause_fa || "—"}</td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <select value={l.disposition} onChange={(e) => setDisp(l.id, e.target.value)}>
                      {DISP.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                  </td>
                </tr>
                {open === l.id && (
                  <tr><td colSpan={9} style={{ background: "var(--panel-2)" }}>
                    <div className="small" style={{ padding: "4px 2px" }}>
                      <b>هدف:</b> MFR {l.mfr_target}±{l.mfr_tol} · دانسیته {l.density_target}±{l.density_tol} ·
                      <b> پیش‌بینی دوقلو:</b> MFR {nf(l.mfr_pred, 3)} / دانسیته {nf(l.density_pred, 1)}
                      {l.reasons.length > 0 && <div style={{ marginTop: 4 }}><b>دلایل:</b> {l.reasons.join("؛ ")}</div>}
                      <div className="row" style={{ gap: 14, marginTop: 6 }}>
                        <span>مدول خمشی <b>{nf(l.secondary.flexural_modulus_mpa, 0)}</b></span>
                        <span>تنش تسلیم <b>{nf(l.secondary.tensile_yield_mpa, 1)}</b></span>
                        <span>ایزود <b>{nf(l.secondary.izod_impact_kj_m2, 1)}</b></span>
                        <span>ESCR <b>{nf(l.secondary.escr_f50_h, 0)}</b></span>
                        <span>ویکات <b>{nf(l.secondary.vicat_c, 0)}</b></span>
                        <span>کدورت <b>{nf(l.secondary.haze_pct, 1)}</b></span>
                      </div>
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/* ======================================================================= NCR / CAPA */
export function NcrView({ unit }) {
  const [scope, setScope] = useState("unit");
  const q = scope === "unit" ? `?unit=${unit}` : "";
  const { data, reload } = usePoll(() => api.qcNcr(q), [q], 12000);
  const [note, setNote] = useState({});
  const [form, setForm] = useState({ title_fa: "", grade: "", severity: "warning", description_fa: "" });
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const upd = async (id, status) => { try { await api.qcNcrUpdate(id, status, note[id]); reload(); } catch { /* noop */ } };
  const create = async () => {
    try { await api.qcNcrCreate({ unit, ...form, grade: form.grade || "-" }); setForm({ ...form, title_fa: "", description_fa: "" }); reload(); }
    catch { /* noop */ }
  };
  const cols = [["open", "باز"], ["investigating", "در حال بررسی"], ["closed", "بسته‌شده"]];

  return (
    <div className="grid">
      <Card span={12} title="عدم انطباق و اقدام اصلاحی/پیشگیرانه (NCR / CAPA)"
        right={<div className="chip-row">
          <span className={`chip ${scope === "unit" ? "on" : ""}`} onClick={() => setScope("unit")}>واحد {unit}</span>
          <span className={`chip ${scope === "plant" ? "on" : ""}`} onClick={() => setScope("plant")}>کل مجتمع</span>
        </div>}>
        <div className="kpis">
          <Kpi label="باز" value={data.by_status.open} status={data.by_status.open ? "orange" : "green"} />
          <Kpi label="در حال بررسی" value={data.by_status.investigating} />
          <Kpi label="بسته‌شده" value={data.by_status.closed} status="green" />
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <input placeholder="عنوان عدم انطباق جدید" value={form.title_fa} onChange={(e) => setForm({ ...form, title_fa: e.target.value })} style={{ minWidth: 240 }} />
          <input placeholder="گرید" value={form.grade} onChange={(e) => setForm({ ...form, grade: e.target.value })} style={{ width: 90 }} />
          <select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
            <option value="warning">هشدار</option><option value="critical">بحرانی</option>
          </select>
          <button className="primary" disabled={!form.title_fa} onClick={create}>ثبت NCR</button>
        </div>
        <p className="hint">NCRها به‌صورت خودکار از لات‌های درجه‌دو/خارج از مشخصات و از وضعیت زنده دوقلو (ریسک خارج از مشخصات، ناهنجاری فرایندی) ساخته می‌شوند.</p>
      </Card>

      {cols.map(([st, label]) => {
        const rows = data.ncrs.filter((n) => n.status === st).slice(0, st === "closed" ? 8 : 20);
        return (
          <Card key={st} span={4} title={`${label} (${data.by_status[st] || 0})`}>
            <div className="feed" style={{ maxHeight: 560 }}>
              {rows.map((n) => (
                <div key={n.id} className={`note ${n.severity === "critical" ? "critical" : "warning"}`}>
                  <div className="row between">
                    <span className="title">{n.title_fa}</span>
                    <Tag s={SEV[n.severity]}>{n.severity === "critical" ? "بحرانی" : "هشدار"}</Tag>
                  </div>
                  <div className="body">{n.description_fa}</div>
                  {n.root_cause.length > 0 && (
                    <div style={{ marginTop: 6 }}>
                      <div className="small muted">تحلیل علت ریشه‌ای</div>
                      {n.root_cause.map((r, i) => (
                        <div key={i} className="small">
                          <div className="row between"><span>{r.factor}</span><b>{nf(r.share * 100, 0)}٪</b></div>
                          <Bar value={r.share * 100} />
                        </div>
                      ))}
                    </div>
                  )}
                  {n.actions.map((a, i) => (
                    <div key={i} className="small" style={{ marginTop: 4 }}>
                      {a.done ? "☑" : "☐"} {a.text}{a.detail ? <span className="muted"> — {a.detail}</span> : null}
                    </div>
                  ))}
                  <div className="meta">{n.unit} · {n.grade} · مسئول: {n.owner_role === "production_manager" ? "مدیر تولید" : "اپراتور"}
                    {n.closure_note ? ` · ${n.closure_note}` : ""}</div>
                  {st !== "closed" && (
                    <div className="row" style={{ marginTop: 6 }}>
                      {st === "open" && <button onClick={() => upd(n.id, "investigating")}>شروع بررسی</button>}
                      <input placeholder="یادداشت بستن" value={note[n.id] || ""} onChange={(e) => setNote({ ...note, [n.id]: e.target.value })} style={{ width: 130 }} />
                      <button className="primary" onClick={() => upd(n.id, "closed")}>بستن</button>
                    </div>
                  )}
                </div>
              ))}
              {rows.length === 0 && <div className="muted small">موردی نیست.</div>}
            </div>
          </Card>
        );
      })}
    </div>
  );
}

/* ======================================================================= Improvement */
export function ImprovementView({ unit, go }) {
  const [scope, setScope] = useState("unit");
  const u = scope === "unit" ? unit : null;
  const { data } = usePoll(() => api.qcImprovement(u), [u], 30000);
  const lab = usePoll(() => api.qcLabCorrelation(u), [u], 30000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const prog = (k) => {
    const lo = k.higher_better ? (k.baseline ?? 0) : k.target;
    const span = Math.abs((k.higher_better ? k.target : (k.baseline ?? k.current)) - lo) || 1;
    const done = k.higher_better ? (k.current - lo) / span : ((k.baseline ?? k.current) - k.current) / Math.abs((k.baseline ?? k.current) - k.target || 1);
    return Math.max(0, Math.min(100, done * 100));
  };

  return (
    <div className="grid">
      <Card span={12} title="برنامه بهبود کیفیت محصول"
        right={<div className="chip-row">
          <span className={`chip ${scope === "unit" ? "on" : ""}`} onClick={() => setScope("unit")}>واحد {unit}</span>
          <span className={`chip ${scope === "plant" ? "on" : ""}`} onClick={() => setScope("plant")}>کل مجتمع</span>
        </div>}>
        <div className="kpis">
          {data.kpis.map((k) => (
            <div key={k.key} className="kpi">
              <div className="label">{k.label_fa}</div>
              <div className="value">{nf(k.current, k.unit === "$" ? 0 : 2)}<span className="unit"> {k.unit}</span></div>
              <div className="sub">پایه {k.baseline == null ? "—" : nf(k.baseline, k.unit === "$" ? 0 : 2)} → هدف {nf(k.target, k.unit === "$" ? 0 : 2)}</div>
              <Bar value={prog(k)} status={prog(k) >= 80 ? "green" : prog(k) >= 40 ? "orange" : "red"} />
            </div>
          ))}
        </div>
        <div className="small muted" style={{ marginTop: 8 }}>
          هزینه کیفیت نامطلوب سالانه (برون‌یابی ۹۰ روز): <b>{usd(data.annual_copq_usd, 0)}</b> — {irr(data.annual_copq_irr)}
        </div>
      </Card>

      <Card span={7} title="تحلیل پارتو علل محصول غیرمطابق (بر مبنای هزینه کیفیت نامطلوب)">
        <ParetoChart rows={data.pareto.rows} />
        <div className="small muted">قاعده ۸۰/۲۰: علل سمت چپ خط ۸۰٪ بیشترین اثر را دارند.</div>
      </Card>

      <Card span={5} title="دقت پیش‌بینی دوقلو در برابر LIMS">
        {lab.data?.points?.length ? (
          <>
            <div className="kpis">
              <Kpi label="MAPE ‏MFR" value={pct(lab.data.mape_mfr_pct, 2)} status={lab.data.mape_mfr_pct < 5 ? "green" : "orange"} sub="هدف SRS < ۵٪" />
              <Kpi label="MAPE دانسیته" value={pct(lab.data.mape_density_pct, 3)} status="green" />
              <Kpi label="اُریب MFR" value={pct(lab.data.bias_mfr_pct, 2)} />
            </div>
            <LabScatter points={lab.data.points} xKey="mfr_lab" yKey="mfr_pred" label="MFR" height={190} />
          </>
        ) : <div className="muted small">داده‌ای نیست.</div>}
      </Card>

      <Card span={12} title="اقدام‌های بهبود اولویت‌بندی‌شده">
        <table>
          <thead><tr><th>#</th><th>علت ریشه‌ای</th><th>اقدام پیشنهادی</th><th className="num">سهم از هزینه</th>
            <th className="num">صرفه‌جویی سالانه (۶۰٪ کاهش)</th><th>تلاش</th><th></th></tr></thead>
          <tbody>
            {data.actions.map((a, i) => (
              <tr key={a.cause}>
                <td>{i + 1}</td><td>{a.cause_fa}</td>
                <td><b>{a.title_fa}</b><div className="small muted">{a.detail_fa}</div></td>
                <td className="num">{nf(a.share_pct, 1)}٪</td>
                <td className="num"><b>{usd(a.est_saving_usd_year, 0)}</b><div className="small muted">{irr(a.est_saving_irr_year)}</div></td>
                <td><Tag s={a.effort === "کم" ? "green" : "orange"}>{a.effort}</Tag></td>
                <td>
                  {a.cause === "transition" ? <button className="ghost small" onClick={() => go("control")}>گذار گرید</button>
                    : <button className="ghost small" onClick={() => go("qualityopt")}>بهینه‌سازی</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row" style={{ marginTop: 10 }}>
          <button className="primary" onClick={() => go("qualityopt")}>بهینه‌سازی کیفیت گرید جاری</button>
          <button onClick={() => go("moo")}>بهینه‌ساز چندهدفه</button>
          <button onClick={() => go("advisor")}>تصمیم‌یار عملیاتی</button>
        </div>
      </Card>
    </div>
  );
}
