// Semicircular gauge with green / orange / red zones derived from the sensor
// warn/alarm thresholds. Pure SVG, RTL-safe.
const COLORS = { green: "#3ddc97", orange: "#ffb54d", red: "#ff5d6c" };

function polar(cx, cy, r, angDeg) {
  const a = (angDeg - 180) * (Math.PI / 180);
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
}
function arc(cx, cy, r, a0, a1) {
  const [x0, y0] = polar(cx, cy, r, a0);
  const [x1, y1] = polar(cx, cy, r, a1);
  const large = a1 - a0 > 180 ? 1 : 0;
  return `M ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1}`;
}

export default function Gauge({ sensor }) {
  const { value, min, max, warn_lo, warn_hi, alarm_lo, alarm_hi, unit, label_fa, status } = sensor;
  const W = 160, H = 96, cx = W / 2, cy = H - 8, r = 62;
  const span = max - min || 1;
  const toA = (v) => Math.max(0, Math.min(180, ((v - min) / span) * 180));

  // zone edges within [min,max]
  const edges = [
    [min, alarm_lo, "red"],
    [alarm_lo, warn_lo, "orange"],
    [warn_lo, warn_hi, "green"],
    [warn_hi, alarm_hi, "orange"],
    [alarm_hi, max, "red"],
  ].filter(([a, b]) => b > a);

  const needleA = toA(value) - 180;
  const [nx, ny] = polar(cx, cy, r - 6, toA(value));

  return (
    <div className="gauge">
      <div className="name">{label_fa}</div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%">
        <path d={arc(cx, cy, r, 0, 180)} stroke="#26324c" strokeWidth="9" fill="none" />
        {edges.map(([a, b, c], i) => (
          <path key={i} d={arc(cx, cy, r, toA(a), toA(b))} stroke={COLORS[c]} strokeWidth="9"
            fill="none" strokeLinecap="butt" opacity={0.9} />
        ))}
        <line x1={cx} y1={cy} x2={nx} y2={ny} stroke="#e7ecf5" strokeWidth="2.5" />
        <circle cx={cx} cy={cy} r="3.5" fill="#e7ecf5" />
        <text x="6" y={H - 2} fill="#93a1bd" fontSize="9">{min}</text>
        <text x={W - 6} y={H - 2} fill="#93a1bd" fontSize="9" textAnchor="end">{max}</text>
      </svg>
      <div className="read" style={{ color: COLORS[status] }}>
        {value?.toLocaleString?.("en-US", { maximumFractionDigits: 2 }) ?? value}
        <span className="u"> {unit}</span>
      </div>
    </div>
  );
}
