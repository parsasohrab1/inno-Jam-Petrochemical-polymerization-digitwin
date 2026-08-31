import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

// mwd: { logM: [...], w: [...] }  ->  weight distribution dW/dlogM (peak-normalised)
export default function MwdChart({ mwd, height = 200 }) {
  if (!mwd?.logM?.length) return <div className="muted small">no distribution</div>;
  const data = mwd.logM.map((lm, i) => ({
    logM: Number(lm.toFixed(2)),
    w: mwd.w[i],
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 5, right: 12, bottom: 0, left: -8 }}>
        <defs>
          <linearGradient id="mwd" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4da3ff" stopOpacity={0.7} />
            <stop offset="100%" stopColor="#4da3ff" stopOpacity={0.05} />
          </linearGradient>
        </defs>
        <XAxis
          dataKey="logM"
          stroke="#93a1bd"
          tick={{ fontSize: 11 }}
          label={{ value: "log₁₀ M", position: "insideBottom", offset: -2, fill: "#93a1bd", fontSize: 11 }}
        />
        <YAxis stroke="#93a1bd" tick={{ fontSize: 11 }} width={40} />
        <Tooltip
          contentStyle={{ background: "#131c2e", border: "1px solid #26324c", borderRadius: 8 }}
          formatter={(v) => v.toFixed(3)}
        />
        <Area type="monotone" dataKey="w" stroke="#4da3ff" strokeWidth={2} fill="url(#mwd)" isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}
