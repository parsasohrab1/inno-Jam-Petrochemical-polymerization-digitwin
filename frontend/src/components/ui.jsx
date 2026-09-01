// Shared presentational primitives + formatting helpers for the RTL dashboard.

export const nf = (v, d = 1) =>
  v == null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: 0 });

export const pct = (v, d = 1) => (v == null ? "—" : `${nf(v, d)}٪`);

export const irr = (v) => {
  if (v == null) return "—";
  const a = Math.abs(v);
  if (a >= 1e9) return `${nf(v / 1e9, 2)} میلیارد ریال`;
  if (a >= 1e6) return `${nf(v / 1e6, 1)} میلیون ریال`;
  return `${nf(v, 0)} ریال`;
};
export const usd = (v, d = 0) => (v == null ? "—" : `${nf(v, d)} $`);

export function Card({ title, span = 12, children, right }) {
  return (
    <div className={`card col-${span}`}>
      {(title || right) && (
        <div className="row between" style={{ marginBottom: 10 }}>
          {title && <h2 style={{ margin: 0 }}>{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </div>
  );
}

export function Kpi({ label, value, unit, sub, status }) {
  return (
    <div className={`kpi ${status || ""}`}>
      <div className="label">{label}</div>
      <div className="value">
        {value}
        {unit && <span className="unit"> {unit}</span>}
      </div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}

export const Dot = ({ s }) => <span className={`dot ${s}`} />;
export const Tag = ({ s, children }) => <span className={`tag ${s || ""}`}>{children}</span>;

export function Bar({ value, max = 100, status }) {
  const w = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className="bar">
      <span className={status} style={{ width: `${w}%` }} />
    </div>
  );
}

export const STATUS_FA = { green: "نرمال", orange: "هشدار", red: "بحرانی" };
export const SEV_FA = { info: "اطلاع", warning: "هشدار", critical: "بحرانی" };
