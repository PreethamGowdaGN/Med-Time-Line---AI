"use client";

import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EVENT_COLORS, EVENT_LABELS, EVENT_TYPES } from "@/lib/utils";

export function EventsByTypeChart({ data }: { data: Record<string, number> }) {
  const rows = EVENT_TYPES.map((t) => ({ type: t, label: EVENT_LABELS[t], count: data[t] ?? 0 })).filter((r) => r.count > 0);
  return (
    <div className="h-64" role="img" aria-label={`Extracted events by category: ${rows.map((r) => `${r.label} ${r.count}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 4 }}>
          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#5b6b85" }} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="label" width={120} tick={{ fontSize: 12, fill: "#0f1f3a" }} axisLine={false} tickLine={false} />
          <Tooltip cursor={{ fill: "#f0f6ff" }} contentStyle={{ borderRadius: 10, border: "1px solid #e3eaf4", fontSize: 12 }} />
          <Bar dataKey="count" name="Events" radius={[0, 6, 6, 0]} barSize={16}>
            {rows.map((r) => <Cell key={r.type} fill={EVENT_COLORS[r.type]} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
