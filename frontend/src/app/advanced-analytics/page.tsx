"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatMoney, formatMonth } from "@/lib/format";
import type { AnomaliesResult, DataSource, ForecastResult } from "@/lib/types";
import { ForecastChart } from "@/components/charts";
import { AppShell } from "@/components/shell";
import {
  Card,
  FormError,
  Spinner,
  inputClass,
  labelClass,
  primaryButtonClass,
} from "@/components/ui";

export default function AdvancedAnalyticsPage() {
  const [sources, setSources] = useState<DataSource[] | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [months, setMonths] = useState(3);
  const [forecast, setForecast] = useState<ForecastResult | null>(null);
  const [anomalies, setAnomalies] = useState<AnomaliesResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async (id: string, horizon: number) => {
    const [forecastResult, anomalyResult] = await Promise.all([
      api<ForecastResult>(
        `/api/analytics/forecast?source_id=${id}&months=${horizon}`,
      ),
      api<AnomaliesResult>(`/api/analytics/anomalies?source_id=${id}`),
    ]);
    setForecast(forecastResult);
    setAnomalies(anomalyResult);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api<DataSource[]>("/api/data-sources");
      setSources(list);
      if (list.length > 0) {
        setSourceId(list[0].id);
        await loadAnalytics(list[0].id, 3);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not load advanced analytics. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }, [loadAnalytics]);

  useEffect(() => {
    void load();
  }, [load]);

  async function change(nextSource: string, nextMonths: number) {
    setSourceId(nextSource);
    setMonths(nextMonths);
    setLoading(true);
    setError(null);
    try {
      await loadAnalytics(nextSource, nextMonths);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not load advanced analytics. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell
      title="Advanced analytics"
      subtitle="Forecasts from your own history, plus the months that look out of line."
    >
      <div className="space-y-6">
        <FormError message={error} />
        {sources && sources.length === 0 && !loading ? (
          <Card title="Nothing to forecast yet">
            <p className="text-[15px] leading-relaxed text-[var(--muted)]">
              We need a few months of your sales history before any
              forecast means anything. Upload a file with order dates
              and amounts, and this page will do the rest.
            </p>
            <Link href="/data-sources" className={`${primaryButtonClass} mt-4`}>
              Upload a file
            </Link>
          </Card>
        ) : (
          <>
            <Card>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="advanced-source" className={labelClass}>
                    Data source
                  </label>
                  <select
                    id="advanced-source"
                    className={inputClass}
                    value={sourceId}
                    onChange={(event) =>
                      void change(event.target.value, months)
                    }
                  >
                    {(sources ?? []).map((source) => (
                      <option key={source.id} value={source.id}>
                        {source.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="advanced-months" className={labelClass}>
                    Forecast months
                  </label>
                  <select
                    id="advanced-months"
                    className={inputClass}
                    value={months}
                    onChange={(event) =>
                      void change(sourceId, Number(event.target.value))
                    }
                  >
                    {[1, 2, 3, 4, 5, 6].map((value) => (
                      <option key={value} value={value}>
                        Next {value} month{value > 1 ? "s" : ""}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </Card>

            {loading ? (
              <Spinner label="Reading your monthly history and checking it…" />
            ) : (
              <>
                <Card title="Next months, estimated from your history">
                  {forecast?.status === "ok" ? (
                    <>
                      <ForecastChart result={forecast} />
                      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-[var(--muted)]">
                        <span>
                          <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full bg-[var(--accent)]" />
                          Actual counted revenue
                        </span>
                        <span>
                          <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full bg-[var(--secondary)]" />
                          Forecast estimate
                        </span>
                        <span>Shaded area: uncertainty range</span>
                      </div>
                      <div className="mt-5 overflow-x-auto rounded-lg border border-[var(--border)]">
                        <table className="w-full min-w-[340px] text-left text-[15px]">
                          <thead>
                            <tr className="bg-[var(--surface-muted)]">
                              <th className="px-3.5 py-2.5 font-semibold text-[var(--text)]">
                                Month
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold text-[var(--text)]">
                                Estimate
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold text-[var(--text)]">
                                Low end of range
                              </th>
                              <th className="px-3.5 py-2.5 font-semibold text-[var(--text)]">
                                High end of range
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {forecast.forecast.map((point) => (
                              <tr
                                key={point.month}
                                className="border-t border-[var(--border)]"
                              >
                                <td className="px-3.5 py-2.5 text-[var(--text)]">
                                  {formatMonth(point.month)}
                                </td>
                                <td className="px-3.5 py-2.5 font-semibold text-[var(--text)]">
                                  {formatMoney(point.value)}
                                </td>
                                <td className="px-3.5 py-2.5 text-[var(--text)]">
                                  {formatMoney(point.lower)}
                                </td>
                                <td className="px-3.5 py-2.5 text-[var(--text)]">
                                  {formatMoney(point.upper)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div className="mt-5 space-y-2 text-[15px] leading-relaxed text-[var(--text)]">
                        <p>
                          <strong>Method:</strong> {forecast.method_label},
                          based on {forecast.history_months} months of
                          counted revenue history.
                        </p>
                        {forecast.backtest && (
                          <>
                            <p>
                              <strong>Backtest:</strong> each method was
                              trained on earlier months and tested on the
                              last {forecast.backtest.holdout_months}{" "}
                              held-out month(s). Lower error is better.
                            </p>
                            <ul className="list-disc space-y-1 pl-5">
                              {Object.entries(forecast.backtest.methods).map(
                                ([key, entry]) => (
                                  <li key={key}>
                                    {entry.label}: mean absolute error{" "}
                                    {formatMoney(entry.mae)}
                                    {entry.mape_percent !== null
                                      ? ` (${entry.mape_percent}%)`
                                      : ""}
                                    {key === forecast.method
                                      ? " — chosen"
                                      : ""}
                                  </li>
                                ),
                              )}
                            </ul>
                          </>
                        )}
                        {forecast.uncertainty && (
                          <p>
                            <strong>Uncertainty:</strong>{" "}
                            {forecast.uncertainty.description} Typical
                            past error:{" "}
                            {formatMoney(forecast.uncertainty.sigma)}.
                          </p>
                        )}
                        {(forecast.notes ?? []).map((note) => (
                          <p key={note}>{note}</p>
                        ))}
                      </div>
                      <div className="mt-5 rounded-lg bg-[var(--surface-muted)] px-4 py-3 text-sm leading-relaxed text-[var(--muted)]">
                        <p className="font-semibold text-[var(--text)]">
                          Limitations
                        </p>
                        <ul className="mt-1 list-disc space-y-1 pl-5">
                          {forecast.limitations.map((line) => (
                            <li key={line}>{line}</li>
                          ))}
                        </ul>
                      </div>
                    </>
                  ) : (
                    <p className="rounded-lg bg-[var(--surface-muted)] px-4 py-6 text-[15px] leading-relaxed text-[var(--muted)]">
                      {forecast?.message ??
                        "A forecast is not available for this data source yet."}
                    </p>
                  )}
                </Card>

                <Card title="Months and days that stand out">
                  {anomalies?.status === "insufficient_data" ? (
                    <p className="rounded-lg bg-[var(--surface-muted)] px-4 py-6 text-[15px] leading-relaxed text-[var(--muted)]">
                      {anomalies.message}
                    </p>
                  ) : anomalies && anomalies.anomalies.length === 0 ? (
                    <p className="text-[15px] leading-relaxed text-[var(--text)]">
                      Nothing stands out. We checked{" "}
                      {anomalies.months_checked} month(s) and{" "}
                      {anomalies.days_checked} day(s) of counted revenue.
                    </p>
                  ) : (
                    <ul className="space-y-3">
                      {(anomalies?.anomalies ?? []).map((anomaly) => (
                        <li
                          key={`${anomaly.period_type}-${anomaly.period}`}
                          className="flex items-start gap-3 rounded-lg border border-[var(--border)] px-4 py-3"
                        >
                          <AlertTriangle
                            size={19}
                            className="mt-0.5 shrink-0 text-[var(--accent-strong)]"
                            aria-hidden
                          />
                          <div>
                            <p className="text-[15px] font-semibold text-[var(--text)]">
                              {anomaly.period_type === "month"
                                ? formatMonth(anomaly.period)
                                : anomaly.period}{" "}
                              · {formatMoney(anomaly.value)} (
                              {anomaly.deviation_percent > 0 ? "+" : ""}
                              {anomaly.deviation_percent}% vs typical{" "}
                              {anomaly.period_type})
                            </p>
                            <p className="mt-1 text-[15px] leading-relaxed text-[var(--muted)]">
                              {anomaly.explanation}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                  {anomalies && (
                    <ul className="mt-4 list-disc space-y-1 pl-5 text-sm leading-relaxed text-[var(--muted)]">
                      {anomalies.limitations.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  )}
                </Card>
              </>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
