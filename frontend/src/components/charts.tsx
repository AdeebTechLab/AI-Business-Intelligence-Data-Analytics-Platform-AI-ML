"use client";

import { useEffect, useState } from "react";

import {
  Area,
  AreaChart,
  ComposedChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  formatMoney,
  formatMonth,
  formatSharePercent,
} from "@/lib/format";
import type { AnalystChart, ForecastResult, RevenueSlice } from "@/lib/types";

const AMBER = "#f59e0b";
const STONE = "#78716c";

// Chart series follow the picked colour theme (Warm Orange / Teal Ocean).
function useChartColours() {
  const [colours, setColours] = useState({ accent: "#ea580c", secondary: "#0d9488" });
  useEffect(() => {
    const read = () => {
      const styles = getComputedStyle(document.documentElement);
      setColours({
        accent: styles.getPropertyValue("--accent").trim() || "#ea580c",
        secondary: styles.getPropertyValue("--secondary").trim() || "#0d9488",
      });
    };
    read();
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-color-theme", "class"],
    });
    return () => observer.disconnect();
  }, []);
  return colours;
}

function tooltipStyle() {
  return {
    backgroundColor: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: 10,
    color: "var(--text)",
    fontSize: 14,
  } as const;
}

export function MonthlyRevenueChart({
  data,
}: {
  data: { month: string; revenue: number }[];
}) {
  const { accent: ACCENT } = useChartColours();
  const chartData = data.map((d) => ({
    label: formatMonth(d.month),
    revenue: d.revenue,
  }));
  return (
    <div className="h-72 w-full" role="img" aria-label="Monthly revenue chart">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: 4 }}>
          <defs>
            <linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={ACCENT} stopOpacity={0.32} />
              <stop offset="100%" stopColor={ACCENT} stopOpacity={0.03} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: "var(--chart-text)", fontSize: 12 }}
            tickLine={false}
            axisLine={{ stroke: "var(--chart-grid)" }}
          />
          <YAxis
            tick={{ fill: "var(--chart-text)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => formatMoney(v)}
            width={76}
          />
          <Tooltip
            contentStyle={tooltipStyle()}
            formatter={(value) => [formatMoney(Number(value)), "Revenue"]}
          />
          <Area
            type="monotone"
            dataKey="revenue"
            stroke={ACCENT}
            strokeWidth={2.5}
            fill="url(#revenueFill)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/**
 * Ranked revenue list with numbers and percentage shares. No bars:
 * each row shows its own revenue and what share of the total counted
 * revenue that is, so every row carries a different percentage.
 */
export function RevenueShareList({
  data,
  totalRevenue,
  itemLabel,
  partialNote,
}: {
  data: RevenueSlice[];
  totalRevenue: number | null;
  /** Column heading for the names, e.g. "Product" or "Category". */
  itemLabel: string;
  /** Shown when the list is only part of the total, e.g. top 5. */
  partialNote?: string;
}) {
  const { accent: ACCENT, secondary: TEAL } = useChartColours();
  const colors = [ACCENT, TEAL, AMBER, STONE, "#9a3412", "#65a30d"];
  const shownTotal = data.reduce((sum, entry) => sum + entry.revenue, 0);
  const coversTotal =
    totalRevenue !== null &&
    totalRevenue > 0 &&
    Math.abs(shownTotal - totalRevenue) <= Math.max(1, totalRevenue * 0.001);

  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="text-sm text-[var(--muted)]">
          {totalRevenue !== null ? (
            <>
              Total counted revenue{" "}
              <span className="font-semibold tabular-nums text-[var(--text)]">
                {formatMoney(totalRevenue)}
              </span>
            </>
          ) : (
            "Total counted revenue is not available for this data."
          )}
        </p>
        <p className="text-sm text-[var(--muted)]">
          Percentage = share of this total.
        </p>
      </div>

      <div
        className="mt-4 grid grid-cols-[2rem_minmax(0,1fr)_auto] items-baseline gap-x-3 border-b border-[var(--border)] pb-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted)] sm:grid-cols-[2.5rem_minmax(0,1fr)_auto_5.5rem]"
        aria-hidden
      >
        <span>Rank</span>
        <span>{itemLabel}</span>
        <span className="text-right">Revenue</span>
        <span className="hidden text-right sm:block">Share</span>
      </div>

      <ol className="divide-y divide-[var(--border)]">
        {data.map((entry, index) => (
          <li
            key={entry.name}
            className="grid grid-cols-[2rem_minmax(0,1fr)_auto] items-center gap-x-3 py-3 sm:grid-cols-[2.5rem_minmax(0,1fr)_auto_5.5rem]"
          >
            <span className="text-sm font-semibold tabular-nums text-[var(--muted)]">
              {index + 1}
            </span>
            <span className="flex min-w-0 items-center gap-2.5">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: colors[index % colors.length] }}
                aria-hidden
              />
              <span className="min-w-0 break-words font-medium text-[var(--text)]">
                {entry.name}
              </span>
            </span>
            <span className="text-right">
              <span className="block font-semibold tabular-nums text-[var(--text)]">
                {formatMoney(entry.revenue)}
              </span>
              <span className="mt-0.5 block text-sm font-semibold tabular-nums text-[var(--accent-strong)] sm:hidden">
                {formatSharePercent(entry.revenue, totalRevenue)}
              </span>
            </span>
            <span className="hidden text-right sm:block">
              <span className="inline-block min-w-16 rounded-full bg-[var(--accent-soft)] px-2.5 py-1 text-center text-sm font-bold tabular-nums text-[var(--accent-strong)]">
                {formatSharePercent(entry.revenue, totalRevenue)}
              </span>
            </span>
          </li>
        ))}
      </ol>

      <p className="mt-3 text-sm leading-relaxed text-[var(--muted)]">
        {totalRevenue === null || totalRevenue <= 0
          ? "Percentages cannot be counted without a total revenue above zero."
          : coversTotal
            ? `These ${itemLabel.toLowerCase()} rows add up to the total above. Percentages are rounded to one decimal, so they may not add to exactly 100.0%.`
            : `Together these rows are ${formatMoney(shownTotal)}, which is ${formatSharePercent(shownTotal, totalRevenue)} of the total counted revenue.${partialNote ? ` ${partialNote}` : ""}`}
      </p>
    </div>
  );
}


/** Chart returned by the AI analyst API (bar, line, or single KPI). */
export function AnalystChartView({ chart }: { chart: AnalystChart }) {
  const { accent: ACCENT, secondary: TEAL } = useChartColours();
  if (chart.type === "kpi") {
    const point = chart.data[0];
    return (
      <div className="rounded-xl bg-[var(--accent-soft)] px-5 py-4">
        <p className="text-sm font-medium text-[var(--muted)]">
          {chart.title} · {point.label}
        </p>
        <p className="mt-1 text-3xl font-bold tracking-tight text-[var(--text)]">
          {formatMoney(point.value)}
        </p>
      </div>
    );
  }
  // Ranking bars carry each value's share of the total shown in the
  // chart, so the percentage is visible without hovering.
  const shownTotal = chart.data.reduce((sum, point) => sum + point.value, 0);
  return (
    <div
      className="h-64 w-full min-w-0"
      role="img"
      aria-label={chart.title}
    >
      <ResponsiveContainer width="100%" height="100%">
        {chart.type === "line" ? (
          <LineChart
            data={chart.data}
            margin={{ top: 8, right: 12, bottom: 0, left: 4 }}
          >
            <CartesianGrid
              stroke="var(--chart-grid)"
              strokeDasharray="3 3"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tick={{ fill: "var(--chart-text)", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "var(--chart-grid)" }}
            />
            <YAxis
              tick={{ fill: "var(--chart-text)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => formatMoney(v)}
              width={76}
            />
            <Tooltip
              contentStyle={tooltipStyle()}
              formatter={(value) => [formatMoney(Number(value)), chart.title]}
            />
            <Line
              type="monotone"
              dataKey="value"
              stroke={ACCENT}
              strokeWidth={2.5}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          </LineChart>
        ) : (
          <BarChart
            data={chart.data}
            margin={{ top: 24, right: 12, bottom: 0, left: 4 }}
          >
            <CartesianGrid
              stroke="var(--chart-grid)"
              strokeDasharray="3 3"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tick={{ fill: "var(--chart-text)", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "var(--chart-grid)" }}
              interval={0}
              angle={chart.data.length > 4 ? -25 : 0}
              textAnchor={chart.data.length > 4 ? "end" : "middle"}
              height={chart.data.length > 4 ? 56 : 30}
            />
            <YAxis
              tick={{ fill: "var(--chart-text)", fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => formatMoney(v)}
              width={76}
            />
            <Tooltip
              contentStyle={tooltipStyle()}
              formatter={(value) => [
                `${formatMoney(Number(value))} (${formatSharePercent(Number(value), shownTotal)} of the total shown)`,
                chart.title,
              ]}
            />
            <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={56} isAnimationActive={false}>
              {chart.data.map((entry, index) => (
                <Cell
                  key={entry.label}
                  fill={[ACCENT, TEAL, AMBER][index % 3]}
                />
              ))}
              <LabelList
                dataKey="value"
                position="top"
                fill="var(--chart-text)"
                fontSize={12}
                fontWeight={600}
                formatter={(value: unknown) =>
                  formatSharePercent(Number(value), shownTotal)
                }
              />
            </Bar>
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}


/** History line, forecast line, and uncertainty band. */
export function ForecastChart({ result }: { result: ForecastResult }) {
  const { accent: ACCENT, secondary: TEAL } = useChartColours();
  const data = [
    ...result.history.map((point, index) => ({
      label: formatMonth(point.month),
      actual: point.revenue,
      // Join the forecast line to the last actual point.
      forecast:
        index === result.history.length - 1 ? point.revenue : undefined,
      band: undefined as [number, number] | undefined,
    })),
    ...result.forecast.map((point) => ({
      label: formatMonth(point.month),
      actual: undefined as number | undefined,
      forecast: point.value,
      band: [point.lower, point.upper] as [number, number],
    })),
  ];
  return (
    <div
      className="h-80 w-full min-w-0"
      role="img"
      aria-label="Monthly revenue history and forecast with uncertainty band"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={data}
          margin={{ top: 8, right: 12, bottom: 0, left: 4 }}
        >
          <CartesianGrid
            stroke="var(--chart-grid)"
            strokeDasharray="3 3"
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fill: "var(--chart-text)", fontSize: 12 }}
            tickLine={false}
            axisLine={{ stroke: "var(--chart-grid)" }}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fill: "var(--chart-text)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => formatMoney(v)}
            width={76}
          />
          <Tooltip
            contentStyle={tooltipStyle()}
            formatter={(value, name) => {
              if (name === "band" && Array.isArray(value)) {
                return [
                  `${formatMoney(Number(value[0]))} to ${formatMoney(Number(value[1]))}`,
                  "Uncertainty range",
                ];
              }
              return [
                formatMoney(Number(value)),
                name === "actual" ? "Actual revenue" : "Forecast estimate",
              ];
            }}
          />
          <Area
            type="monotone"
            dataKey="band"
            stroke="none"
            fill={ACCENT}
            fillOpacity={0.16}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="actual"
            stroke={ACCENT}
            strokeWidth={2.5}
            dot={{ r: 3 }}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="forecast"
            stroke={TEAL}
            strokeWidth={2.5}
            strokeDasharray="6 4"
            dot={{ r: 3 }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
