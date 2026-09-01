import { useState } from "react";
import { api } from "../api.js";
import { Card, Tag, nf } from "../components/ui.jsx";
import { usePoll } from "../lib/hooks.js";

const KIND_FA = { erp: "ERP", bpms: "BPMS", mes: "MES", historian: "Historian", lims: "LIMS" };

/* ------------------------------------------------------------------ Integrations */
export function Integrations() {
  const { data, reload } = usePoll(() => api.integrations(), [], 8000);
  const events = usePoll(() => api.integrationEvents(30), [], 6000);
  const [busy, setBusy] = useState(null);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;

  const test = async (k) => { setBusy(k); try { await api.testIntegration(k); reload(); events.reload(); } catch { /* noop */ } setBusy(null); };

  return (
    <div className="grid">
      <Card span={12} title="یکپارچه‌سازی با سامانه‌های سازمانی (ERP / BPMS / MES / LIMS)">
        <p className="hint">
          گذرگاه رویداد پلتفرم امکان اتصال دوسویه به ERP (سفارش تولید، رسید کالا، سفارش فروش،
          موجودی، مرکز هزینه) و BPMS (کارتابل تایید، گردش‌کار انحراف، درخواست تعمیرات) را فراهم می‌کند.
          ورودی‌ها با هدر <span className="mono">X-API-Key</span> احراز می‌شوند.
        </p>
        <table style={{ marginTop: 8 }}>
          <thead><tr><th>سامانه</th><th>نوع</th><th>جهت</th><th>انتقال</th><th>موجودیت‌ها</th><th className="num">رویداد اخیر</th><th>وضعیت</th><th></th></tr></thead>
          <tbody>
            {data.integrations.map((it) => (
              <tr key={it.key}>
                <td>{it.label_fa}</td>
                <td><Tag s="info">{KIND_FA[it.kind] || it.kind}</Tag></td>
                <td className="small">{it.direction === "bidirectional" ? "دوسویه" : it.direction === "inbound" ? "ورودی" : "خروجی"}</td>
                <td className="mono small">{it.transport}</td>
                <td className="mono small">{it.entities.join(", ")}</td>
                <td className="num">{it.recent_events}</td>
                <td><Tag s={it.status === "connected" ? "green" : it.status === "error" ? "red" : "orange"}>{it.status}</Tag></td>
                <td><button className="ghost small" disabled={busy === it.key} onClick={() => test(it.key)}>تست</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card span={7} title="رویدادهای یکپارچه‌سازی (اخیر)">
        <table>
          <thead><tr><th>زمان</th><th>سامانه</th><th>جهت</th><th>موجودیت</th><th>عمل</th><th>وضعیت</th></tr></thead>
          <tbody>
            {(events.data?.events || []).map((e) => (
              <tr key={e.id}>
                <td className="small muted">{new Date(e.ts).toLocaleTimeString("fa-IR")}</td>
                <td className="mono small">{e.system}</td>
                <td className="small">{e.direction === "inbound" ? "ورودی" : "خروجی"}</td>
                <td className="mono small">{e.entity}</td>
                <td className="small">{e.verb}</td>
                <td><Tag s={e.status === "processed" ? "green" : "info"}>{e.status}</Tag></td>
              </tr>
            ))}
            {(events.data?.events || []).length === 0 && <tr><td colSpan={6} className="muted small">رویدادی ثبت نشده است.</td></tr>}
          </tbody>
        </table>
      </Card>

      <Card span={5} title="نمونه فراخوانی ورودی">
        <pre className="mono" style={{ whiteSpace: "pre-wrap", background: "var(--panel-2)", padding: 10, borderRadius: 8 }}>
{`POST /api/v1/integrations/erp
X-API-Key: jam-dt-dev-key
{
  "entity": "production_order",
  "verb": "create",
  "payload": {
    "unit": "PP-1",
    "grade": "RP340",
    "quantity_t": 1000
  }
}`}
        </pre>
        <p className="hint">پاسخ شامل شناسه رویداد و نتیجه پردازش (مثلاً اعمال گرید روی دوقلوی دیجیتال) است.</p>
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Data catalog */
export function DataCatalog({ unit }) {
  const { data } = usePoll(() => api.dataCatalog(unit, 120), [unit], 15000);
  const audit = usePoll(() => api.audit(40), [], 10000);
  const soft = usePoll(() => api.softSensor(unit), [unit], 20000);
  if (!data) return <div className="muted">در حال بارگذاری…</div>;
  return (
    <div className="grid">
      <Card span={7} title="مجموعه‌داده‌های پلتفرم">
        <table>
          <thead><tr><th>مجموعه‌داده</th><th>عنوان</th><th className="num">حجم/نقطه دسترسی</th></tr></thead>
          <tbody>
            {data.datasets.map((d) => (
              <tr key={d.name}>
                <td className="mono small">{d.name}</td>
                <td>{d.label_fa}</td>
                <td className="num small mono">{d.rows_in_window != null ? `${nf(d.rows_in_window, 0)} ردیف` : d.endpoint}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="small muted" style={{ marginTop: 8 }}>
          تگ‌های فرایندی ({data.datasets[0].tags?.length || 0}): <span className="mono">{(data.datasets[0].tags || []).join(", ")}</span>
        </div>
      </Card>

      <Card span={5} title="کیفیت مدل حسگر مجازی">
        {soft.data?.metrics ? (
          <table>
            <tbody>
              {Object.entries(soft.data.metrics).map(([k, v]) => (
                <tr key={k}><td className="mono">{k}</td><td className="num">{typeof v === "number" ? nf(v, 4) : JSON.stringify(v)}</td></tr>
              ))}
            </tbody>
          </table>
        ) : <div className="muted small">در دسترس نیست</div>}
        <div className="small muted" style={{ marginTop: 6 }}>
          تصحیح‌گر هیبرید: {soft.data?.hybrid ? JSON.stringify(soft.data.hybrid) : "—"}
        </div>
      </Card>

      <Card span={12} title="گزارش ممیزی (Audit Log)">
        <table>
          <thead><tr><th>زمان</th><th>کاربر/سامانه</th><th>عمل</th><th>جزئیات</th></tr></thead>
          <tbody>
            {(audit.data?.entries || []).map((e, i) => (
              <tr key={i}>
                <td className="small muted">{new Date(e.ts).toLocaleString("fa-IR")}</td>
                <td className="small">{e.actor}</td>
                <td className="mono small">{e.action}</td>
                <td className="mono small" style={{ maxWidth: 480, overflow: "hidden", textOverflow: "ellipsis" }}>{JSON.stringify(e.detail)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
