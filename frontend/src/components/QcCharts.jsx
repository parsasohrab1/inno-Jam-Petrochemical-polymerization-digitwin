// SPC control chart (individuals) and Pareto chart for the quality-control views.
import {
  Bar, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from "recharts";

const COLOR = { prime: "#3ddc97", downgrade: "#ffb54d", offspec: "#ff5d6c" };
const AXIS = { stroke: "#93a1bd", tick: { fontSize: 11 } };
const TIP = { contentStyle: { background: "#131c2e", border: "1px solid #26324c", borderRadius: 8 } };

function Dot({ cx, cy, payload }) {
  if (cx == null || cy == null) return null;
  const viol = payload.rules?.length > 0;
  const c = viol ? "#ff5d6c" : COLOR[payload.status] || "#4da3ff";
  return (
    <g>
      {viol && <circle cx={cx} cy={cy} r={8} fill="none" stroke="#ff5d6c" strokeWidth={1.5} />}
      <circle cx={cx} cy={cy} r={3.6} fill={c} stroke="#0b1220" strokeWidth={1} />
    </g>
  );
}

export function ControlChart({ chart, height = 260 }) {
  if (!chart?.points?.length) return <div className="muted small">داده‌ای برای این گرید وجود ندارد.</div>;
  const vals = chart.points.map((p) => p.value);
  const lo = Math.min(...vals, chart.lcl, chart.lsl);
  const hi = Math.max(...vals, chart.ucl, chart.usl);
  const pad = (hi - lo) * 0.08 || 1;
  const line = (y, color, label, dash) => (
    <ReferenceLine y={y} stroke={color} strokeDasharray={dash} ifOverflow="extendDomain"
      label={{ value: label, fill: color, fontSize: 10, position: "insideTopLeft" }} />
  );
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={chart.points} margin={{ top: 10, right: 12, bottom: 0, left: -6 }}>
        <CartesianGrid stroke="#26324c" strokeDasharray="3 3" />
        <XAxis dataKey="i" {...AXIS} minTickGap={16} />
        <YAxis {...AXIS} width={56} domain={[lo - pad, hi + pad]}
          tickFormatter={(v) => Number(v).toPrecision(4)} />
        <Tooltip {...TIP} labelFormatter={(i) => `لات ${i}`}
          formatter={(v, n, p) => [Number(v).toPrecision(5), p.payload.lot]} />
        {line(chart.usl, "#ff5d6c", "USL", "6 3")}
        {line(chart.lsl, "#ff5d6c", "LSL", "6 3")}
        {line(chart.ucl, "#c88bff", "UCL", "2 3")}
        {line(chart.lcl, "#c88bff", "LCL", "2 3")}
        {line(chart.target, "#3ddc97", "هدف", "1 4")}
        <ReferenceLine y={chart.center} stroke="#4da3ff" label={{ value: "CL", fill: "#4da3ff", fontSize: 10, position: "insideBottomLeft" }} />
        <Line type="linear" dataKey="value" stroke="#4da3ff" strokeWidth={1.4} dot={<Dot />}
          isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function ParetoChart({ rows, height = 260 }) {
  if (!rows?.length) return <div className="muted small">موردی برای تحلیل پارتو وجود ندارد.</div>;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -4 }}>
        <CartesianGrid stroke="#26324c" strokeDasharray="3 3" />
        <XAxis dataKey="cause_fa" {...AXIS} interval={0} tick={{ fontSize: 10, fill: "#93a1bd" }} height={46} />
        <YAxis yAxisId="l" {...AXIS} width={56} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
        <YAxis yAxisId="r" orientation="right" {...AXIS} width={40} domain={[0, 100]} />
        <Tooltip {...TIP} formatter={(v, n) => [n === "cum_pct" ? `${v}٪` : `${Math.round(v).toLocaleString("en-US")} $`,
          n === "cum_pct" ? "تجمعی" : "هزینه کیفیت نامطلوب"]} />
        <Bar yAxisId="l" dataKey="copq_usd" fill="#4da3ff" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        <Line yAxisId="r" dataKey="cum_pct" stroke="#ffb54d" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
        <ReferenceLine yAxisId="r" y={80} stroke="#ff5d6c" strokeDasharray="4 3" />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function WeeklyFpyChart({ weeks, target = 97, height = 220 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={weeks} margin={{ top: 8, right: 8, bottom: 0, left: -6 }}>
        <CartesianGrid stroke="#26324c" strokeDasharray="3 3" />
        <XAxis dataKey="week" {...AXIS} interval={1} />
        <YAxis {...AXIS} width={44} domain={[(min) => Math.max(0, Math.floor(min - 3)), 100]} />
        <Tooltip {...TIP} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <ReferenceLine y={target} stroke="#3ddc97" strokeDasharray="5 3"
          label={{ value: `هدف ${target}٪`, fill: "#3ddc97", fontSize: 10, position: "insideTopLeft" }} />
        <Line dataKey="fpy_pct" name="نرخ کیفیت تولید (FPY ٪)" stroke="#4da3ff" strokeWidth={2.2}
          dot={{ r: 3 }} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function LabScatter({ points, xKey, yKey, label, height = 220 }) {
  const data = (points || []).map((p) => ({ x: p[xKey], y: p[yKey], g: p.grade }));
  if (!data.length) return null;
  const lo = Math.min(...data.map((d) => Math.min(d.x, d.y)));
  const hi = Math.max(...data.map((d) => Math.max(d.x, d.y)));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 8, right: 10, bottom: 14, left: -4 }}>
        <CartesianGrid stroke="#26324c" strokeDasharray="3 3" />
        <XAxis type="number" dataKey="x" name="آزمایشگاه" domain={[lo, hi]} {...AXIS}
          tickFormatter={(v) => Number(v).toPrecision(3)}
          label={{ value: `${label} — آزمایشگاه`, position: "insideBottom", offset: -6, fill: "#93a1bd", fontSize: 10 }} />
        <YAxis type="number" dataKey="y" name="پیش‌بینی" domain={[lo, hi]} {...AXIS} width={52}
          tickFormatter={(v) => Number(v).toPrecision(3)} />
        <ZAxis range={[28, 28]} />
        <ReferenceLine segment={[{ x: lo, y: lo }, { x: hi, y: hi }]} stroke="#3ddc97" strokeDasharray="4 3" />
        <Tooltip {...TIP} cursor={{ strokeDasharray: "3 3" }}
          formatter={(v) => Number(v).toPrecision(4)} />
        <Scatter data={data} fill="#4da3ff" isAnimationActive={false} />
      </ScatterChart>
    </ResponsiveContainer>
  );
}
