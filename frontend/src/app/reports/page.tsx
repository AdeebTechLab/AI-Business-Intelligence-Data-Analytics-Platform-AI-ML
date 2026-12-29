"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Download, FileText } from "lucide-react";
import { ApiError, api, downloadFile } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import type { DataSource, Report, ReportType } from "@/lib/types";
import { AppShell } from "@/components/shell";
import {
  Card,
  FormError,
  Spinner,
  inputClass,
  labelClass,
  primaryButtonClass,
  secondaryButtonClass,
} from "@/components/ui";

const REPORT_TYPES: { value: ReportType; label: string }[] = [
  { value: "sales", label: "Sales report" },
  { value: "revenue", label: "Revenue report" },
  { value: "customer", label: "Customer report" },
  { value: "product", label: "Product performance report" },
  { value: "forecast", label: "Forecast report" },
];

function cellText(
  value: string | number | null,
  rowLabel?: string | number | null,
): string {
  if (value === null || value === undefined) return "Not available";
  if (typeof value === "number") {
    // Counts read as counts (24 orders), money keeps its decimals.
    if (
      typeof rowLabel === "string" &&
      /orders|customers|rows/i.test(rowLabel)
    ) {
      return new Intl.NumberFormat("en-US").format(value);
    }
    return formatMoney(value);
  }
  return value;
}

export default function ReportsPage() {
  const [sources, setSources] = useState<DataSource[] | null>(null);
  const [reports, setReports] = useState<Report[] | null>(null);
  const [selected, setSelected] = useState<Report | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [reportType, setReportType] = useState<ReportType>("revenue");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [forecastMonths, setForecastMonths] = useState(3);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sourceList, reportList] = await Promise.all([
        api<DataSource[]>("/api/data-sources"),
        api<Report[]>("/api/reports"),
      ]);
      setSources(sourceList);
      setReports(reportList);
      if (sourceList.length > 0) setSourceId(sourceList[0].id);
      if (reportList.length > 0) {
        setSelected(await api<Report>(`/api/reports/${reportList[0].id}`));
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not load your reports. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createReport() {
    if (!sourceId) return;
    setCreating(true);
    setError(null);
    try {
      const report = await api<Report>("/api/reports", {
        method: "POST",
        body: JSON.stringify({
          source_id: sourceId,
          report_type: reportType,
          date_from: dateFrom || null,
          date_to: dateTo || null,
          forecast_months: forecastMonths,
        }),
      });
      setSelected(report);
      setReports((current) => [report, ...(current ?? [])]);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "The report was not created. Nothing was saved.",
      );
    } finally {
      setCreating(false);
    }
  }

  async function openReport(id: string) {
    setError(null);
    try {
      setSelected(await api<Report>(`/api/reports/${id}`));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not open that report. Please try again.",
      );
    }
  }

  async function download(format: "pdf" | "excel" | "csv") {
    if (!selected) return;
    setDownloading(format);
    setError(null);
    try {
      const extension = format === "excel" ? "xlsx" : format;
      await downloadFile(
        `/api/reports/${selected.id}/export?format=${format}`,
        `ai-business-intelligence-report.${extension}`,
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "The file did not download. Try the button again.",
      );
    } finally {
      setDownloading(null);
    }
  }

  return (
    <AppShell
      title="Reports"
      subtitle="Reports you saved from your own numbers. Take one with you as a PDF, an Excel file, or a CSV."
    >
      <div className="space-y-6">
        <FormError message={error} />
        {loading ? (
          <Spinner label="Fetching your saved reports…" />
        ) : sources && sources.length === 0 ? (
          <Card title="No file to report on yet">
            <p className="text-[15px] leading-relaxed text-[var(--muted)]">
              A report needs rows to count, and your workspace has no
              file yet. Upload your orders or sales file first. Then
              come back and pick the kind of report you want.
            </p>
            <Link href="/data-sources" className={`${primaryButtonClass} mt-4`}>
              Upload a file
            </Link>
          </Card>
        ) : (
          <>
            <Card title="Make a new report">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label htmlFor="report-source" className={labelClass}>
                    Data source
                  </label>
                  <select
                    id="report-source"
                    className={inputClass}
                    value={sourceId}
                    onChange={(event) => setSourceId(event.target.value)}
                  >
                    {(sources ?? []).map((source) => (
                      <option key={source.id} value={source.id}>
                        {source.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="report-type" className={labelClass}>
                    Report type
                  </label>
                  <select
                    id="report-type"
                    className={inputClass}
                    value={reportType}
                    onChange={(event) =>
                      setReportType(event.target.value as ReportType)
                    }
                  >
                    {REPORT_TYPES.map((type) => (
                      <option key={type.value} value={type.value}>
                        {type.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="report-from" className={labelClass}>
                    Date from (optional)
                  </label>
                  <input
                    id="report-from"
                    type="date"
                    className={inputClass}
                    value={dateFrom}
                    onChange={(event) => setDateFrom(event.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="report-to" className={labelClass}>
                    Date to (optional)
                  </label>
                  <input
                    id="report-to"
                    type="date"
                    className={inputClass}
                    value={dateTo}
                    onChange={(event) => setDateTo(event.target.value)}
                  />
                </div>
                {reportType === "forecast" && (
                  <div>
                    <label htmlFor="report-months" className={labelClass}>
                      Forecast months
                    </label>
                    <select
                      id="report-months"
                      className={inputClass}
                      value={forecastMonths}
                      onChange={(event) =>
                        setForecastMonths(Number(event.target.value))
                      }
                    >
                      {[1, 2, 3, 4, 5, 6].map((months) => (
                        <option key={months} value={months}>
                          {months} month{months > 1 ? "s" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => void createReport()}
                disabled={creating || !sourceId}
                className={`${primaryButtonClass} mt-5`}
              >
                <FileText size={17} aria-hidden />
                {creating ? "Working on it…" : "Create report"}
              </button>
            </Card>

            <div className="grid min-w-0 items-start gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
              <Card title="Saved reports">
                {reports && reports.length === 0 ? (
                  <p className="text-[15px] leading-relaxed text-[var(--muted)]">
                    Nothing saved yet. The first report you make will
                    show up here, and everyone in your organization can
                    open it.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {(reports ?? []).map((report) => (
                      <li key={report.id}>
                        <button
                          type="button"
                          onClick={() => void openReport(report.id)}
                          aria-current={
                            selected?.id === report.id ? "true" : undefined
                          }
                          className={`w-full rounded-lg border px-3.5 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-[var(--accent)] ${
                            selected?.id === report.id
                              ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                              : "border-[var(--border)] hover:bg-[var(--surface-muted)]"
                          }`}
                        >
                          <span className="block text-[15px] font-semibold text-[var(--text)]">
                            {report.title}
                          </span>
                          <span className="mt-0.5 block text-sm text-[var(--muted)]">
                            {report.period.label} ·{" "}
                            {formatDate(report.created_at)}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              {selected ? (
                <Card
                  title={selected.title}
                  action={
                    <div className="flex flex-wrap gap-2">
                      {(["pdf", "excel", "csv"] as const).map((format) => (
                        <button
                          key={format}
                          type="button"
                          onClick={() => void download(format)}
                          disabled={downloading !== null}
                          className={secondaryButtonClass}
                        >
                          <Download size={16} aria-hidden />
                          {downloading === format
                            ? "Downloading…"
                            : format === "excel"
                              ? "Download Excel"
                              : `Download ${format.toUpperCase()}`}
                        </button>
                      ))}
                    </div>
                  }
                >
                  <p className="text-sm text-[var(--muted)]">
                    Made on {formatDate(selected.created_at)} from{" "}
                    {selected.source_name} · {selected.organization_name}{" "}
                    · {selected.period.label}
                  </p>
                  <div className="mt-5 space-y-6">
                    {(selected.sections ?? []).map((section) => (
                      <section key={section.title}>
                        <h3 className="mb-2 text-[15px] font-semibold text-[var(--text)]">
                          {section.title}
                        </h3>
                        {section.kind === "text" ? (
                          <ul className="list-disc space-y-1.5 pl-5 text-[15px] leading-relaxed text-[var(--text)]">
                            {(section.lines ?? []).map((line) => (
                              <li key={line}>{line}</li>
                            ))}
                          </ul>
                        ) : section.rows && section.rows.length > 0 ? (
                          <div className="max-w-full overflow-x-auto rounded-lg border border-[var(--border)]">
                            <table className="w-full min-w-[340px] text-left text-[15px]">
                              <thead>
                                <tr className="bg-[var(--surface-muted)]">
                                  {(section.columns ?? []).map((column) => (
                                    <th
                                      key={column}
                                      className="px-3.5 py-2.5 font-semibold text-[var(--text)]"
                                    >
                                      {column}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody>
                                {section.rows.map((row, rowIndex) => (
                                  <tr
                                    key={rowIndex}
                                    className="border-t border-[var(--border)]"
                                  >
                                    {row.map((value, cellIndex) => (
                                      <td
                                        key={cellIndex}
                                        className="px-3.5 py-2.5 text-[var(--text)]"
                                      >
                                        {cellText(value, row[0])}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ) : (
                          <p className="text-[15px] text-[var(--muted)]">
                            No data for this section in the selected
                            period.
                          </p>
                        )}
                      </section>
                    ))}
                  </div>
                  {selected.calculation_context && (
                    <div className="mt-6 rounded-lg bg-[var(--surface-muted)] px-4 py-3 text-sm leading-relaxed text-[var(--muted)]">
                      <p className="font-semibold text-[var(--text)]">
                        Calculation context
                      </p>
                      <p className="mt-1">
                        Rows in source:{" "}
                        {selected.calculation_context.rows_in_source} ·
                        Rows in period:{" "}
                        {selected.calculation_context.rows_total} · Rows
                        counted:{" "}
                        {selected.calculation_context.rows_counted}
                      </p>
                      {Object.keys(
                        selected.calculation_context.statuses_excluded,
                      ).length > 0 && (
                        <p>
                          Excluded statuses:{" "}
                          {Object.entries(
                            selected.calculation_context.statuses_excluded,
                          )
                            .map(([name, count]) => `${name} (${count})`)
                            .join(", ")}
                        </p>
                      )}
                      {selected.calculation_context.notes.map((note) => (
                        <p key={note}>{note}</p>
                      ))}
                    </div>
                  )}
                </Card>
              ) : (
                <Card title="Pick a report to read it">
                  <p className="text-[15px] leading-relaxed text-[var(--muted)]">
                    When you open a report, its tables and download
                    buttons will appear here.
                  </p>
                </Card>
              )}
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
