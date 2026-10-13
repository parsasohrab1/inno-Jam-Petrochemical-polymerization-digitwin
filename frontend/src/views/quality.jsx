import { Fragment, useMemo, useState } from "react";
import { api } from "../api.js";
import TrendChart from "../components/TrendChart.jsx";
import { Bar, Card, Kpi, Tag, irr, nf, pct } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

const ST_FA = { green: "در محدوده", orange: "مرزی", red: "خارج از محدوده" };

/* ================================================================= Quality optimisation */
export function QualityOptimization({ unit, focus }) {
  const [grade, setGrade] = useState(focus?.unit === unit ? focus?.grade ?? null : null);
  const { data, reload } = usePoll(() => api.qualityWorkspace(unit, grade), [unit, grade], 8000);
  const [opt, setOpt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  const gradeList = data?.grades || [];
  const activeGrade = grade || data?.grade;

  const runOptimize = async (apply = false) => {
    setBusy(true); setMsg(null);
    try {
      const r = await api.qualityOptimize(unit, activeGrade, apply);
      setOpt(r);
      if (apply) { setMsg("نقاط تنظیم اعمال شد."); reload(); }
    } catch (e) { setMsg(`خطا: ${e.message}`); }
    setBusy(false);
  };
  const activate = async (g) => {
    setBusy(true);
    try { await api.setQualityGrade(unit, g); setGrade(g); setOpt(null); reload(); }
    catch (e) { setMsg(`خطا: ${e.message}`); }
    setBusy(false);
  };

  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  const c = data.compliance;
  const cap = data.capability;
  const ga = data.giveaway;
  const sheet = c.sheet;

  return (
    <div className="grid">
      <Card span={12} title="بهینه‌سازی کیفیت خط پلیمریزاسیون">
        <div className="row between" style={{ marginBottom: 10 }}>
          <div className="row">
            <span className="small muted">گرید هدف</span>
            <select value={activeGrade} onChange={(e) => { setGrade(e.target.value); setOpt(null); }}>
              {gradeList.map((g) => <option key={g.key} value={g.key}>{g.key} — {g.label_fa}</option>)}
            </select>
            {data.grade !== activeGrade && (
              <button className="ghost small" disabled={busy} onClick={() => activate(activeGrade)}>
                فعال‌سازی این گرید در واحد
              </button>
            )}
            {data.grade === activeGrade && <Tag s="green">در حال تولید</Tag>}
          </div>
          <div className="small muted">{sheet.family_fa} · {sheet.conversion_fa}</div>
        </div>
        <div className="kpis">
          <Kpi label="شاخص انطباق مشخصات" value={nf(c.compliance_index, 1)} status={c.overall_status}
            sub={`${c.n_in_spec} از ${c.n_attributes} مشخصه در محدوده`} />
          <Kpi label="شاخص کیفیت لحظه‌ای" value={nf(data.quality_index.index, 1)} status={data.quality_index.status} />
          <Kpi label="ریسک خارج از مشخصات" value={pct(data.quality_index.off_spec_risk_pct)}
            status={data.quality_index.off_spec_risk_pct > 25 ? "red" : data.quality_index.off_spec_risk_pct > 12 ? "orange" : "green"} />
          <Kpi label="توانمندی فرآیند Cpk (MFR)" value={cap.grade_mismatch ? "—" : nf(cap.mfr.cpk, 2)}
            status={cap.grade_mismatch ? undefined : cap.mfr.cpk >= 1.33 ? "green" : cap.mfr.cpk >= 1 ? "orange" : "red"} />
          <Kpi label="اتلاف ارزش کیفی" value={ga.grade_mismatch ? "—" : irr(ga.irr_per_day)}
            sub={ga.grade_mismatch ? "گرید فعال نیست" : `${nf(ga.usd_per_hour, 1)} $/h`}
            status={ga.grade_mismatch ? undefined : ga.value_at_risk_pct < 1 ? "green" : ga.value_at_risk_pct < 3 ? "orange" : "red"} />
        </div>
      </Card>

      <Card span={7} title="ماتریس انطباق با برگه مشخصات">
        <table>
          <thead><tr><th>مشخصه</th><th className="num">مقدار فعلی</th><th className="num">هدف</th><th>وضعیت</th></tr></thead>
          <tbody>
            {c.attributes.map((a) => (
              <tr key={a.key}>
                <td>{a.label_fa} <span className="muted small">{a.unit}</span></td>
                <td className="num"><b>{nf(a.value, a.kind === "band" && a.key !== "mfr" && a.key !== "density" ? 0 : 3)}</b></td>
                <td className="num muted">
                  {a.kind === "min" ? `≥ ${nf(a.target, 0)}` : a.kind === "max" ? `≤ ${nf(a.target, 0)}`
                    : a.low != null ? `${nf(a.low, 2)}…${nf(a.high, 2)}` : nf(a.target, 0)}
                </td>
                <td><Tag s={a.status}>{ST_FA[a.status]}</Tag></td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="small muted" style={{ marginTop: 8 }}>
          کومونومر: {sheet.comonomer_fa} · افزودنی‌ها: {sheet.additives_fa.join("، ")}
        </div>
      </Card>

      <Card span={5} title="بهینه‌سازی نقاط تنظیم برای گرید">
        <p className="hint">بهینه‌ساز، نقاط تنظیم را برای قرار دادن همه مشخصات در محدوده هدف محاسبه می‌کند (بدون در نظر گرفتن محدودیت جابجایی).</p>
        <div className="row">
          <button className="primary" disabled={busy} onClick={() => runOptimize(false)}>محاسبه بهینه</button>
          <button disabled={busy || !opt} onClick={() => runOptimize(true)}>اعمال به واحد</button>
        </div>
        {msg && <div className="small" style={{ marginTop: 6 }}>{msg}</div>}
        {opt && (
          <div style={{ marginTop: 10 }}>
            <div className="row between small">
              <span>شاخص انطباق</span>
              <span>{nf(opt.compliance_before.compliance_index, 0)} → <b style={{ color: "var(--good)" }}>{nf(opt.compliance_after.compliance_index, 0)}</b></span>
            </div>
            <Bar value={opt.compliance_after.compliance_index} status={opt.compliance_after.overall_status} />
            <table style={{ marginTop: 8 }}>
              <thead><tr><th>متغیر</th><th className="num">فعلی</th><th className="num">پیشنهادی</th></tr></thead>
              <tbody>
                {opt.moves.map((m) => (
                  <tr key={m.key}>
                    <td>{m.label}</td>
                    <td className="num">{nf(m.current, 4)}</td>
                    <td className="num"><b>{nf(m.recommended, 4)}</b> <span className="muted small">({m.direction_fa})</span></td>
                  </tr>
                ))}
                {opt.moves.length === 0 && <tr><td colSpan={3} className="muted small">تغییری لازم نیست.</td></tr>}
              </tbody>
            </table>
            <div className="small muted" style={{ marginTop: 6 }}>{opt.recommendation_fa}</div>
          </div>
        )}
      </Card>

      <Card span={7} title="توانمندی فرآیند (SPC)">
        {cap.grade_mismatch ? (
          <div className="note info"><div className="body">{cap.verdict_fa}</div></div>
        ) : (
          <>
            <table>
              <thead><tr><th>مشخصه</th><th className="num">میانگین</th><th className="num">انحراف معیار</th>
                <th className="num">Cp</th><th className="num">Cpk</th><th className="num">خارج از مشخصات</th></tr></thead>
              <tbody>
                <tr><td>MFR</td><td className="num">{nf(cap.mfr.mean, 3)}</td><td className="num">{nf(cap.mfr.stdev, 4)}</td>
                  <td className="num">{nf(cap.mfr.cp, 2)}</td><td className="num"><b>{nf(cap.mfr.cpk, 2)}</b></td>
                  <td className="num">{pct(cap.mfr.off_spec_pct, 2)}</td></tr>
                <tr><td>دانسیته</td><td className="num">{nf(cap.density.mean, 2)}</td><td className="num">{nf(cap.density.stdev, 3)}</td>
                  <td className="num">{nf(cap.density.cp, 2)}</td><td className="num"><b>{nf(cap.density.cpk, 2)}</b></td>
                  <td className="num">{pct(cap.density.off_spec_pct, 2)}</td></tr>
              </tbody>
            </table>
            <div className="small muted" style={{ marginTop: 6 }}>{cap.verdict_fa}</div>
          </>
        )}
      </Card>

      <Card span={5} title="اتلاف ارزش کیفی (Giveaway)">
        <div className="stack">
          <Kpi label="انحراف دانسیته از مرکز" value={nf(ga.density_offset, 2)} unit="kg/m³" />
          <Kpi label="انحراف MFR از مرکز" value={nf(ga.mfr_offset, 3)} unit="g/10min" />
          <Kpi label="ارزش در معرض ریسک" value={pct(ga.value_at_risk_pct)} />
          <div className="small muted">{ga.note_fa}</div>
        </div>
      </Card>
    </div>
  );
}

/* ================================================================= Grade catalogue */
const PROC_FA = { PP: "پلی‌پروپیلن", HDPE: "HDPE", LLDPE: "LLDPE" };
export function GradeCatalog({ unit }) {
  const { data } = usePoll(() => api.grades(), [], 60000);
  const [proc, setProc] = useState("");
  const [fam, setFam] = useState("");
  const [open, setOpen] = useState(null);

  const rows = useMemo(() => {
    let r = data?.grades || [];
    if (proc) r = r.filter((g) => g.process === proc);
    if (fam) r = r.filter((g) => g.family_fa === fam);
    return r;
  }, [data, proc, fam]);

  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  return (
    <div className="grid">
      <Card span={12} title={`کاتالوگ گریدهای تولیدی (${data.count} گرید)`}>
        <div className="chip-row">
          <span className={`chip ${proc === "" ? "on" : ""}`} onClick={() => setProc("")}>همه واحدها</span>
          {["PP", "HDPE", "LLDPE"].map((p) => (
            <span key={p} className={`chip ${proc === p ? "on" : ""}`} onClick={() => setProc(p)}>{PROC_FA[p]}</span>
          ))}
        </div>
        <div className="chip-row" style={{ marginTop: 6 }}>
          <span className={`chip ${fam === "" ? "on" : ""}`} onClick={() => setFam("")}>همه خانواده‌ها</span>
          {data.families.map((f) => (
            <span key={f} className={`chip ${fam === f ? "on" : ""}`} onClick={() => setFam(f)}>{f}</span>
          ))}
        </div>
      </Card>

      <Card span={12} title={`${rows.length} گرید`}>
        <table>
          <thead><tr>
            <th>کد</th><th>نام</th><th>خانواده</th><th>فرآیند تبدیل</th>
            <th className="num">MFR هدف</th><th className="num">دانسیته هدف</th>
            <th className="num">مدول خمشی</th><th className="num">ضربه ایزود</th><th></th>
          </tr></thead>
          <tbody>
            {rows.map((g) => (
              <Fragment key={g.key}>
                <tr className="clickable" onClick={() => setOpen(open === g.key ? null : g.key)}>
                  <td className="mono"><b>{g.key}</b></td>
                  <td>{g.label_fa}</td>
                  <td className="small">{g.family_fa}</td>
                  <td className="small muted">{g.conversion_fa}</td>
                  <td className="num">{nf(g.mfr_target, 2)} ± {nf(g.mfr_tol, 2)}</td>
                  <td className="num">{nf(g.density_target, 0)} ± {nf(g.density_tol, 1)}</td>
                  <td className="num muted">{nf(g.props_target.flexural_modulus_mpa, 0)}</td>
                  <td className="num muted">{nf(g.props_target.izod_impact_kj_m2, 1)}</td>
                  <td className="small muted">{open === g.key ? "▲" : "▼"}</td>
                </tr>
                {open === g.key && (
                  <tr>
                    <td colSpan={9} style={{ background: "var(--panel-2)" }}>
                      <div className="row" style={{ gap: 24, flexWrap: "wrap", padding: "6px 2px" }}>
                        <div><b>کاربرد:</b> {g.application_fa}</div>
                        <div><b>کومونومر:</b> {g.comonomer_fa}</div>
                        <div><b>افزودنی‌ها:</b> {g.additives_fa.join("، ")}</div>
                      </div>
                      <div className="small" style={{ padding: "0 2px 6px" }}>{g.notes_fa}</div>
                      <table>
                        <tbody>
                          <tr>
                            <td>تنش تسلیم: <b>{nf(g.props_target.tensile_yield_mpa, 1)}</b> MPa</td>
                            <td>ESCR F50: <b>{nf(g.props_target.escr_f50_h, 0)}</b> h</td>
                            <td>ویکات: <b>{nf(g.props_target.vicat_c, 1)}</b> °C</td>
                            <td>کدورت: <b>{nf(g.props_target.haze_pct, 1)}</b> ٪</td>
                            <td>براقیت: <b>{nf(g.props_target.gloss, 0)}</b></td>
                            <td>PDI هدف: <b>{nf(g.pdi_target, 1)}</b></td>
                          </tr>
                        </tbody>
                      </table>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
