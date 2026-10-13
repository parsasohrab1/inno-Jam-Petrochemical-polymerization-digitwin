import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Bar, Card, Kpi, Tag, nf } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

const ST = { met: ["green", "تحقق"], partial: ["orange", "جزئی"], not_met: ["red", "محقق نشده"] };
const OP = { "<=": "≤", ">=": "≥", "==": "=" };

export function TrlLadder({ trl, onPick, picked }) {
  return (
    <div className="row" style={{ gap: 6, flexWrap: "nowrap", alignItems: "stretch" }}>
      {trl.levels.map((lv) => {
        const [color] = ST[lv.status];
        const cur = lv.level === trl.current_trl;
        return (
          <div key={lv.level} onClick={() => onPick(lv.level)}
            style={{
              flex: 1, minWidth: 0, cursor: "pointer", padding: "10px 6px", borderRadius: 10, textAlign: "center",
              border: `1px solid ${picked === lv.level ? "var(--accent)" : "var(--line)"}`,
              background: lv.met ? "rgba(61,220,151,.14)" : "var(--panel-2)",
              boxShadow: cur ? "0 0 0 2px var(--green)" : "none",
            }}>
            <div style={{ fontSize: 22, fontWeight: 800, color: lv.met ? "var(--green)" : "var(--muted)" }}>{lv.level}</div>
            <div className="small" style={{ minHeight: 34 }}>{lv.name_fa}</div>
            <div className="small muted">{lv.n_met}/{lv.n_total}</div>
            <Bar value={(lv.n_met / lv.n_total) * 100} status={color} />
          </div>
        );
      })}
    </div>
  );
}

export function TrlView() {
  const { data: trl, reload } = usePoll(() => api.trl(), [], 20000);
  const ing = usePoll(() => api.ingestionStatus(), [], 10000);
  const [picked, setPicked] = useState(5);
  const [run, setRun] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const timer = useRef(null);

  const poll = () => api.trlValidateStatus().then((s) => {
    setRun(s);
    if (s.running) timer.current = setTimeout(poll, 3000);
    else { reload(); setBusy(false); }
  }).catch(() => setBusy(false));

  useEffect(() => { api.trlValidateStatus().then((s) => { setRun(s); if (s.running) { setBusy(true); poll(); } }).catch(() => {}); return () => clearTimeout(timer.current); }, []); // eslint-disable-line

  const start = async (quick) => {
    setErr(null); setBusy(true);
    try { await api.trlValidate(quick); poll(); }
    catch (e) { setErr(e.message); setBusy(false); }
  };

  if (!trl) return <div className="muted">در حال بارگذاری…</div>;
  const ev = trl.evidence;
  const lv = trl.levels.find((l) => l.level === picked) || trl.levels[4];

  return (
    <div className="grid">
      <Card span={12} title="سطح آمادگی فناوری (TRL) — محاسبه‌شده از شواهد اعتبارسنجی">
        <div className="row between" style={{ marginBottom: 12, alignItems: "center" }}>
          <div className="row" style={{ gap: 18 }}>
            <div style={{ fontSize: 54, fontWeight: 900, lineHeight: 1, color: trl.target_met ? "var(--green)" : "var(--orange)" }}>
              TRL {trl.current_trl}
            </div>
            <div>
              <div style={{ fontWeight: 700 }}>{trl.levels[trl.current_trl - 1]?.name_fa || "—"}</div>
              <div className="small muted">هدف: TRL {trl.target_trl} {trl.target_met ? "✔ محقق شد" : "— هنوز محقق نشده"}</div>
            </div>
          </div>
          <div className="row">
            <button disabled={busy} onClick={() => start(true)}>اعتبارسنجی سریع (~۳ دقیقه)</button>
            <button className="primary" disabled={busy} onClick={() => start(false)}>اعتبارسنجی کامل (~۶ دقیقه)</button>
          </div>
        </div>

        <TrlLadder trl={trl} picked={picked} onPick={setPicked} />

        {(busy || run?.running) && (
          <div className="note info" style={{ marginTop: 12 }}>
            <div className="title">اعتبارسنجی در حال اجراست…</div>
            <div className="body">{run?.checks_done || 0} معیار ثبت شد{run?.last_check ? ` · آخرین: ${run.last_check}` : ""}. اجرا در پس‌زمینه است و ممکن است داشبورد کمی کندتر شود.</div>
          </div>
        )}
        {run && !run.running && run.finished && run.passed != null && (
          <div className={`note ${run.failed ? "warning" : "info"}`} style={{ marginTop: 12 }}>
            <div className="body">آخرین اجرا: {run.passed} معیار موفق، {run.failed} ناموفق{run.error ? ` · خطا: ${run.error}` : ""}</div>
          </div>
        )}
        {err && <div className="err" style={{ marginTop: 8 }}>{err}</div>}
        <p className="hint" style={{ marginTop: 6 }}>
          اجرای «سریع» فقط آزمون دودی است و گزارش رسمی را تغییر نمی‌دهد؛ سطح TRL از آخرین اجرای <b>کامل</b> محاسبه می‌شود.
        </p>
        <p className="hint" style={{ marginTop: 10 }}>{trl.scope_note_fa}</p>
      </Card>

      <Card span={8} title={`TRL ${lv.level} — ${lv.name_fa}`}
        right={<Tag s={ST[lv.status][0]}>{ST[lv.status][1]}</Tag>}>
        <p className="hint">{lv.def_fa}</p>
        <table>
          <thead><tr><th>معیار</th><th>الزام</th><th className="num">مقدار</th><th className="num">آستانه</th><th>وضعیت</th></tr></thead>
          <tbody>
            {lv.criteria.map((c, i) => (
              <tr key={i}>
                <td>{c.title_fa}{c.detail && <div className="small muted">{c.detail}</div>}
                  {c.kind !== "check" && c.evidence_fa && <div className="small muted">{c.evidence_fa}</div>}
                  {c.error && <div className="err">{c.error}</div>}</td>
                <td className="small">{c.requirement || (c.kind === "manual" ? "میدانی" : "—")}</td>
                <td className="num">{c.kind === "check" && c.value != null ? `${nf(c.value, 2)} ${c.unit || ""}` : "—"}</td>
                <td className="num muted">{c.kind === "check" ? `${OP[c.op] || c.op} ${c.threshold}` : "—"}</td>
                <td>{c.met ? <Tag s="green">محقق</Tag> : c.pending ? <Tag s="orange">در انتظار</Tag> : <Tag s="red">ناموفق</Tag>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <div className="col-4 stack" style={{ gridColumn: "span 4" }}>
        <Card span={12} title="شواهد اعتبارسنجی">
          <div className="stack">
            <Kpi label="معیارهای موفق" value={ev.summary ? `${ev.summary.passed}/${ev.summary.checks}` : "—"}
              status={ev.summary && ev.summary.failed === 0 ? "green" : "orange"} />
            <div className="small">زمان اجرا: <b>{ev.finished ? new Date(ev.finished).toLocaleString("fa-IR") : "—"}</b></div>
            <div className="small">مدت: <b>{ev.duration_s ? `${nf(ev.duration_s / 60, 1)} دقیقه` : "—"}</b> · حالت: <b>{ev.quick ? "سریع" : "کامل"}</b></div>
            <div className="small">commit گزارش: <span className="mono">{ev.commit_in_report || "—"}</span> · اکنون: <span className="mono">{ev.commit_now}</span></div>
            <div className="small muted">{ev.environment}</div>
          </div>
        </Card>
        <Card span={12} title="دریافت داده OPC UA (حالت سایه)">
          {ing.data?.running ? (
            <div className="small">
              <div>اتصال: <Tag s={ing.data.stats.connected ? "green" : "red"}>{ing.data.stats.connected ? "برقرار" : "قطع"}</Tag></div>
              <div>تگ در هر چرخه: <b>{ing.data.stats.tags_per_cycle}</b> · چرخه p95: <b>{nf(ing.data.stats.cycle_p95_s, 3)}s</b></div>
              <div>کیفیت داده: {Object.entries(ing.data.stats.quality || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>
            </div>
          ) : <div className="small muted">{ing.data?.hint_fa || "غیرفعال"}</div>}
        </Card>
      </div>

      <Card span={12} title="مسیر ارتقا به TRL 6 (نیازمند اقدام در سایت جم)">
        <ul className="hint" style={{ paddingInlineStart: 18 }}>
          {trl.roadmap_trl6.map((r, i) => <li key={i} style={{ marginBottom: 4 }}>{r}</li>)}
        </ul>
      </Card>
    </div>
  );
}
