import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const COLORS = ["#4da3ff", "#3ddc97", "#ffb54d", "#c88bff"];

// series: [{ key, label, axis?: "left" | "right" }]
export default function TrendChart({ data, series, height = 220, legend = false }) {
  const hasRight = series.some((s) => s.axis === "right");
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 6, right: hasRight ? 8 : 12, bottom: 0, left: -8 }}>
        <CartesianGrid stroke="#26324c" strokeDasharray="3 3" />
        <XAxis dataKey="t" stroke="#93a1bd" tick={{ fontSize: 11 }} minTickGap={44} />
        <YAxis
          yAxisId="left"
          stroke="#93a1bd"
          tick={{ fontSize: 11 }}
          width={52}
          domain={["auto", "auto"]}
        />
        {hasRight && (
          <YAxis
            yAxisId="right"
            orientation="right"
            stroke="#93a1bd"
            tick={{ fontSize: 11 }}
            width={48}
            domain={["auto", "auto"]}
          />
        )}
        <Tooltip
          contentStyle={{ background: "#131c2e", border: "1px solid #26324c", borderRadius: 8 }}
          labelStyle={{ color: "#93a1bd" }}
        />
        {legend && <Legend wrapperStyle={{ fontSize: 11 }} />}
        {series.map((s, i) => (
          <Line
            key={s.key}
            yAxisId={s.axis === "right" ? "right" : "left"}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stroke={COLORS[i % COLORS.length]}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
