import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
export default function Chart({ data }: { data: { x: number; y: number }[] }) {
  return (
    <div style={{ width: "100%", height: 145, overflow: "clip" }}>
      <ResponsiveContainer>
        <AreaChart data={data}>
          <XAxis dataKey="x" fontSize={11} stroke="#a5aec5" minTickGap={20} />
          <YAxis
            width={55}
            stroke="#a5aec5"
            fontSize={11}
            tickFormatter={(v) =>
              Math.abs(v) >= 1000
                ? `${+(v / 1000).toFixed(1)}k`
                : String(+Number(v).toPrecision(3))
            }
          />
          <Tooltip
            contentStyle={{
              background: "#171d2a",
              border: "1px solid #343c52",
            }}
          />
          <Area
            isAnimationActive={false}
            type="linear"
            stroke="#91a6ff"
            fill="#4858bc"
            dataKey="y"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
