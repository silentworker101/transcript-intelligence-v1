"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

const COLORS: Record<string, string> = {
  internal: "#7a7a82",
  support: "#e08a2c",
  external: "#2e8a4a",
  positive: "#2e8a4a",
  neutral: "#a3a3a8",
  negative: "#cf3a3a",
};

type CallTypeRow = { callType: string; meanScore: number; negShare: number; count: number };

export function CallTypeBars({ rows }: { rows: CallTypeRow[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={rows} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
        <CartesianGrid stroke="#efefe9" strokeDasharray="2 2" />
        <XAxis dataKey="callType" tick={{ fontSize: 12 }} />
        <YAxis domain={[0, 5]} tick={{ fontSize: 12 }} />
        <Tooltip cursor={{ fill: "#fafaf7" }} />
        <Bar dataKey="meanScore" radius={[6, 6, 0, 0]}>
          {rows.map((row) => (
            <Cell key={row.callType} fill={COLORS[row.callType] ?? "#3b6ef0"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

type WeeklyRow = { week: string; callType: string; meanScore: number; count: number };

export function WeeklyTrend({ rows }: { rows: WeeklyRow[] }) {
  const weeks = Array.from(new Set(rows.map((r) => r.week))).sort();
  const series = ["internal", "support", "external"].map((ct) => ({
    callType: ct,
    points: weeks.map((wk) => {
      const row = rows.find((r) => r.week === wk && r.callType === ct);
      return { week: wk, score: row ? row.meanScore : null };
    }),
  }));
  const chartRows = weeks.map((wk) => {
    const row: Record<string, string | number | null> = { week: wk };
    for (const s of series) {
      row[s.callType] = s.points.find((p) => p.week === wk)?.score ?? null;
    }
    return row;
  });
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={chartRows} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
        <CartesianGrid stroke="#efefe9" strokeDasharray="2 2" />
        <XAxis dataKey="week" tick={{ fontSize: 11 }} />
        <YAxis domain={[0, 5]} tick={{ fontSize: 12 }} />
        <Tooltip />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        {series.map((s) => (
          <Line
            key={s.callType}
            type="monotone"
            dataKey={s.callType}
            stroke={COLORS[s.callType] ?? "#3b6ef0"}
            strokeWidth={2}
            dot={false}
            connectNulls
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

type TopicRow = { topic: string; meanScore: number; count: number };

export function TopicBars({ rows }: { rows: TopicRow[] }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, rows.length * 28)}>
      <BarChart
        data={rows}
        layout="vertical"
        margin={{ top: 4, right: 16, left: 12, bottom: 4 }}
      >
        <CartesianGrid stroke="#efefe9" strokeDasharray="2 2" />
        <XAxis type="number" domain={[0, 5]} tick={{ fontSize: 11 }} />
        <YAxis
          type="category"
          dataKey="topic"
          width={170}
          tick={{ fontSize: 11 }}
        />
        <Tooltip />
        <Bar dataKey="meanScore" radius={[0, 6, 6, 0]}>
          {rows.map((r) => (
            <Cell
              key={r.topic}
              fill={
                r.meanScore < 2.8 ? "#cf3a3a" : r.meanScore < 3.6 ? "#e08a2c" : "#2e8a4a"
              }
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

type DriftPoint = {
  meetingId: string;
  title: string;
  callType: string;
  first: number;
  last: number;
  drift: number;
};

export function DriftScatter({ rows }: { rows: DriftPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ScatterChart margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
        <CartesianGrid stroke="#efefe9" strokeDasharray="2 2" />
        <XAxis
          type="number"
          dataKey="first"
          name="First quartile sentiment"
          domain={[-1, 1]}
          tick={{ fontSize: 11 }}
        />
        <YAxis
          type="number"
          dataKey="last"
          name="Last quartile sentiment"
          domain={[-1, 1]}
          tick={{ fontSize: 11 }}
        />
        <ZAxis range={[40, 40]} />
        <ReferenceLine x={0} stroke="#e6e6e0" />
        <ReferenceLine y={0} stroke="#e6e6e0" />
        <Tooltip
          cursor={{ strokeDasharray: "3 3" }}
          formatter={(value: number, name: string) => [value.toFixed(2), name]}
          labelFormatter={() => ""}
          content={({ payload }) => {
            if (!payload || !payload[0]) return null;
            const p = payload[0].payload as DriftPoint;
            return (
              <div className="card text-xs" style={{ padding: 10 }}>
                <div className="font-semibold">{p.title}</div>
                <div>{p.callType} · drift {p.drift.toFixed(2)}</div>
              </div>
            );
          }}
        />
        <Scatter data={rows.filter((r) => r.callType === "internal")} fill={COLORS.internal} />
        <Scatter data={rows.filter((r) => r.callType === "support")} fill={COLORS.support} />
        <Scatter data={rows.filter((r) => r.callType === "external")} fill={COLORS.external} />
      </ScatterChart>
    </ResponsiveContainer>
  );
}
