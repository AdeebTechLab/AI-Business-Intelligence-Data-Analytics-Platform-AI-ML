"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Download,
  FileSpreadsheet,
  Loader2,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { ApiError, api, uploadFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCount, formatDate } from "@/lib/format";
import type { DataSource } from "@/lib/types";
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

const MAX_BYTES = 10 * 1024 * 1024;

type FileTemplate = {
  title: string;
  purpose: string;
  columns: { name: string; meaning: string }[];
  exampleRows: string[][];
  csvHref: string;
  xlsxHref: string;
  tone: "orange" | "teal";
};

const FILE_TEMPLATES: FileTemplate[] = [
  {
    title: "Sales template",
    purpose:
      "For orders you sold. One row is one order. This file drives revenue, customers, products, and market demand.",
    columns: [
      { name: "order_id", meaning: "Unique identity of the order, like ORD-1001. No two orders share it." },
      { name: "order_date", meaning: "Date of the order, like 2025-01-05." },
      { name: "customer_name", meaning: "Name of the customer who bought." },
      { name: "product_name", meaning: "Name of the product sold." },
      { name: "category", meaning: "Product group, like Furniture or Electronics." },
      { name: "quantity", meaning: "How many units were sold in this order." },
      { name: "revenue", meaning: "Order amount before discount and refund." },
      { name: "discount", meaning: "Discount given on this order. Write 0 if none." },
      { name: "refund", meaning: "Money returned to the customer. Write 0 if none." },
      { name: "status", meaning: "completed, paid, delivered, shipped, cancelled, refunded, or pending." },
    ],
    exampleRows: [
      ["ORD-1001", "2025-01-05", "Ayesha Khan", "Standing Desk", "Furniture", "2", "84000", "0", "0", "completed"],
      ["ORD-1002", "2025-01-12", "Bilal Ahmed", "Desk Lamp", "Lighting", "3", "13500", "500", "0", "paid"],
      ["ORD-1003", "2025-01-19", "Fatima Noor", "Office Chair", "Furniture", "1", "18500", "0", "0", "delivered"],
    ],
    tone: "orange",
    csvHref: "/templates/sales-template.csv",
    xlsxHref: "/templates/sales-template.xlsx",
  },
  {
    title: "Warehouse inventory template",
    purpose:
      "For stock sitting in your store or warehouse. One row is one product in one warehouse.",
    columns: [
      { name: "product_name", meaning: "Name of the product. Use the same name as in the sales file." },
      { name: "category", meaning: "Product group, like Furniture or Electronics." },
      { name: "warehouse", meaning: "Store or warehouse name, like Lahore Warehouse." },
      { name: "stock", meaning: "Units available right now in that warehouse." },
      { name: "reorder_level", meaning: "When stock reaches this number, buy more." },
      { name: "unit_cost", meaning: "Cost of one unit, used for stock value." },
      { name: "supplier", meaning: "Company you buy this product from." },
    ],
    exampleRows: [
      ["Standing Desk", "Furniture", "Lahore Warehouse", "18", "10", "30000", "Ahmed Furniture Co"],
      ["Desk Lamp", "Lighting", "Karachi Warehouse", "4", "10", "2800", "Noor Traders"],
      ["Office Chair", "Furniture", "Lahore Warehouse", "25", "8", "12000", "Ahmed Furniture Co"],
    ],
    tone: "teal",
    csvHref: "/templates/inventory-template.csv",
    xlsxHref: "/templates/inventory-template.xlsx",
  },
];

function TemplateCard({ template }: { template: FileTemplate }) {
  return (
    <div className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 sm:p-5">
      <h3 className="font-semibold text-[var(--text)]">{template.title}</h3>
      <p className="mt-1 text-sm leading-relaxed text-[var(--muted)]">
        {template.purpose}
      </p>

      <div className="mt-3 flex flex-wrap gap-1.5" aria-label="Template columns">
        {template.columns.map((column) => (
          <span
            key={column.name}
            className={`rounded-full px-2.5 py-0.5 font-mono text-xs font-medium ${
              template.tone === "teal"
                ? "bg-[var(--secondary-soft)] text-[var(--secondary-strong)]"
                : "bg-[var(--accent-soft)] text-[var(--accent-strong)]"
            }`}
          >
            {column.name}
          </span>
        ))}
      </div>

      <div className="mt-4 overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-[var(--muted)]">
              {template.columns.map((column) => (
                <th
                  key={column.name}
                  scope="col"
                  className="whitespace-nowrap px-3 py-2 font-mono text-xs font-semibold"
                >
                  {column.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {template.exampleRows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, cellIndex) => (
                  <td
                    key={cellIndex}
                    className="whitespace-nowrap px-3 py-2 text-[var(--text)]"
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <a href={template.csvHref} download className={primaryButtonClass}>
          <Download size={16} aria-hidden /> Download CSV template
        </a>
        <a href={template.xlsxHref} download className={secondaryButtonClass}>
          <Download size={16} aria-hidden /> Download Excel template
        </a>
      </div>

      <h4 className="mt-5 text-sm font-semibold text-[var(--text)]">
        Column guide
      </h4>
      <dl className="mt-2 space-y-1.5 text-sm leading-relaxed">
        {template.columns.map((column) => (
          <div key={column.name} className="flex flex-wrap gap-x-2">
            <dt className="font-mono font-semibold text-[var(--text)]">
              {column.name}
            </dt>
            <dd className="text-[var(--muted)]">— {column.meaning}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function cellText(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function DataSourcesPage() {
  const { user } = useAuth();
  const [sources, setSources] = useState<DataSource[] | null>(null);
  const [selected, setSelected] = useState<DataSource | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploadName, setUploadName] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [confirmDelete, setConfirmDelete] = useState<DataSource | null>(null);
  const [deleting, setDeleting] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const canUpload = user?.role === "org_admin" || user?.role === "analyst";
  const isAdmin = user?.role === "org_admin";

  const loadList = useCallback(async () => {
    const list = await api<DataSource[]>("/api/data-sources");
    setSources(list);
    return list;
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setDetailLoading(true);
    try {
      setSelected(await api<DataSource>(`/api/data-sources/${id}`));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not load this data source.",
      );
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const list = await loadList();
        if (list.length > 0) await loadDetail(list[0].id);
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "Your files did not load. Refresh the page to try again.",
        );
      } finally {
        setLoading(false);
      }
    })();
  }, [loadList, loadDetail]);

  async function handleFile(file: File | undefined) {
    if (!file || uploading) return;
    setError(null);
    setNotice(null);
    const lower = file.name.toLowerCase();
    if (
      !lower.endsWith(".csv") &&
      !lower.endsWith(".xlsx") &&
      !lower.endsWith(".pdf")
    ) {
      setError(
        "Only CSV (.csv), Excel (.xlsx), and PDF (.pdf) files are supported.",
      );
      return;
    }
    if (file.size === 0) {
      setError("The uploaded file is empty.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("The file is larger than the 10 MB limit.");
      return;
    }
    setUploading(true);
    setProgress(0);
    try {
      const created = await uploadFile(file, uploadName, setProgress);
      setUploadName("");
      await loadList();
      await loadDetail(created.id);
      setNotice(
        `"${created.name}" was added with ${formatCount(created.row_count)} rows. You can now see it on the dashboard.`,
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "The upload failed. Check the file and try again.",
      );
    } finally {
      setUploading(false);
      setProgress(0);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function handleDelete() {
    if (!confirmDelete) return;
    setDeleting(true);
    setError(null);
    try {
      await api<{ deleted: boolean }>(
        `/api/data-sources/${confirmDelete.id}`,
        { method: "DELETE" },
      );
      const wasSelected = selected?.id === confirmDelete.id;
      setConfirmDelete(null);
      const list = await loadList();
      if (wasSelected) {
        if (list.length > 0) await loadDetail(list[0].id);
        else setSelected(null);
      }
      setNotice("The data source was deleted.");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "That file was not deleted. It is still in your workspace.",
      );
    } finally {
      setDeleting(false);
    }
  }

  const previewColumns =
    selected?.preview_rows && selected.preview_rows.length > 0
      ? Object.keys(selected.preview_rows[0])
      : (selected?.profile?.columns.map((c) => c.name) ?? []);

  return (
    <AppShell
      title="Data sources"
      subtitle="Each file you upload stays in your workspace, ready for the dashboard, reports, and questions."
    >
      <div className="space-y-6">
        <FormError message={error} />
        {notice && (
          <p
            role="status"
            className="rounded-lg border border-[var(--secondary)] bg-[var(--secondary-soft)] px-4 py-3 text-sm text-[var(--text)]"
          >
            {notice}
          </p>
        )}

        <Card title="Upload a CSV, Excel, or PDF file">
          {canUpload ? (
            <div className="space-y-4">
              <div className="max-w-md">
                <label htmlFor="source-name" className={labelClass}>
                  Name (optional)
                </label>
                <input
                  id="source-name"
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                  disabled={uploading}
                  className={inputClass}
                  placeholder="Leave empty to use the file name"
                />
              </div>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  void handleFile(e.dataTransfer.files?.[0]);
                }}
                className={`rounded-2xl border-2 border-dashed px-6 py-10 text-center transition ${
                  dragOver
                    ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                    : "border-[var(--border)] bg-[var(--bg)]"
                }`}
              >
                <UploadCloud
                  size={34}
                  className="mx-auto text-[var(--accent)]"
                  aria-hidden
                />
                <p className="mt-3 font-semibold text-[var(--text)]">
                  Drag and drop your file here
                </p>
                <p className="mx-auto mt-1 max-w-md text-sm leading-relaxed text-[var(--muted)]">
                  CSV (.csv), Excel (.xlsx), or PDF with a clear table (.pdf), up to 10 MB and 50,000 rows. Sales files and store/warehouse stock files both work.
                  Helpful columns: order date, product, category, customer,
                  amount, and status.
                </p>
                <input
                  ref={fileInput}
                  type="file"
                  accept=".csv,.xlsx,.pdf"
                  className="sr-only"
                  aria-label="Choose a CSV or Excel file"
                  onChange={(e) => void handleFile(e.target.files?.[0])}
                />
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => fileInput.current?.click()}
                  className={`${primaryButtonClass} mt-5`}
                >
                  {uploading ? (
                    <Loader2 size={18} className="animate-spin" aria-hidden />
                  ) : (
                    <UploadCloud size={18} aria-hidden />
                  )}
                  {uploading ? "Uploading…" : "Choose a file"}
                </button>
                {uploading && (
                  <div className="mx-auto mt-5 max-w-md">
                    <div
                      role="progressbar"
                      aria-valuenow={progress}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label="Upload progress"
                      className="h-2.5 overflow-hidden rounded-full bg-[var(--surface-muted)]"
                    >
                      <div
                        className="h-full rounded-full bg-[var(--accent)] transition-all"
                        style={{ width: `${progress}%` }}
                      />
                    </div>
                    <p className="mt-2 text-sm text-[var(--muted)]">
                      {progress < 100
                        ? `Uploading… ${progress}%`
                        : "File received. Checking columns and rows…"}
                    </p>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <p className="leading-relaxed text-[var(--muted)]">
              Your role is manager, so you can view data and dashboards but
              cannot upload files. Ask an organization admin or analyst to
              add a data source.
            </p>
          )}
        </Card>

        <Card title="File templates">
          <p className="text-[15px] leading-relaxed text-[var(--muted)]">
            Not sure how your file should look? Download a template, replace
            the example rows with your own data, keep the column names as
            they are, and upload it above. CSV and Excel both work.
          </p>
          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            {FILE_TEMPLATES.map((template) => (
              <TemplateCard key={template.title} template={template} />
            ))}
          </div>
        </Card>

        <Card title="Files in this workspace">
          {loading ? (
            <Spinner label="Loading data sources…" />
          ) : !sources || sources.length === 0 ? (
            <p className="rounded-lg bg-[var(--surface-muted)] px-4 py-8 text-center text-[15px] text-[var(--muted)]">
              No data sources yet. Upload your first CSV, Excel, or PDF file above.
            </p>
          ) : (
            <ul className="divide-y divide-[var(--border)]">
              {sources.map((source) => {
                const active = selected?.id === source.id;
                return (
                  <li
                    key={source.id}
                    className="flex flex-wrap items-center gap-3 py-4 first:pt-0 last:pb-0"
                  >
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-strong)]">
                      <FileSpreadsheet size={20} aria-hidden />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-[var(--text)]">
                        {source.name}{" "}
                        <span className="ml-1 inline-flex rounded-full bg-[var(--secondary-soft)] px-2.5 py-0.5 align-middle text-xs font-semibold capitalize text-[var(--secondary-strong)]">
                          {source.dataset_kind ?? "sales"} ·{" "}
                          {source.file_type.toUpperCase()}
                        </span>
                      </p>
                      <p className="text-sm text-[var(--muted)]">
                        {source.original_filename} ·{" "}
                        {formatCount(source.row_count)} rows ·{" "}
                        {formatCount(source.column_count)} columns · added{" "}
                        {formatDate(source.created_at)}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void loadDetail(source.id)}
                      aria-pressed={active}
                      className={
                        active ? primaryButtonClass : secondaryButtonClass
                      }
                    >
                      {active ? "Viewing" : "View"}
                    </button>
                    {isAdmin ? (
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(source)}
                        aria-label={`Delete ${source.name}`}
                        className="inline-flex items-center gap-2 rounded-lg border border-[var(--danger-border)] px-4 py-2.5 text-[15px] font-semibold text-[var(--danger)] transition hover:bg-[var(--danger-bg)] focus-visible:outline-2 focus-visible:outline-[var(--danger)]"
                      >
                        <Trash2 size={16} aria-hidden /> Delete
                      </button>
                    ) : (
                      <span className="text-sm text-[var(--muted)]">
                        Only an admin can delete
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        {detailLoading ? (
          <Card>
            <Spinner label="Loading data profile…" />
          </Card>
        ) : selected ? (
          <>
            <Card title={`Profile: ${selected.name}`}>
              {selected.profile ? (
                <>
                  <p className="text-[15px] text-[var(--muted)]">
                    {formatCount(selected.row_count)} rows,{" "}
                    {formatCount(selected.column_count)} columns,{" "}
                    {formatCount(selected.profile.duplicate_row_count)}{" "}
                    duplicate{" "}
                    {selected.profile.duplicate_row_count === 1
                      ? "row"
                      : "rows"}
                    .
                  </p>
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full min-w-[640px] text-left text-[15px]">
                      <thead>
                        <tr className="border-b border-[var(--border)] text-sm text-[var(--muted)]">
                          <th scope="col" className="py-2.5 pr-4 font-medium">
                            Column
                          </th>
                          <th scope="col" className="py-2.5 pr-4 font-medium">
                            Detected role
                          </th>
                          <th scope="col" className="py-2.5 pr-4 font-medium">
                            Type
                          </th>
                          <th scope="col" className="py-2.5 pr-4 font-medium">
                            Missing
                          </th>
                          <th scope="col" className="py-2.5 font-medium">
                            Detail
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)]">
                        {selected.profile.columns.map((column) => (
                          <tr key={column.name}>
                            <td className="py-2.5 pr-4 font-medium text-[var(--text)]">
                              {column.name}
                            </td>
                            <td className="py-2.5 pr-4 capitalize text-[var(--muted)]">
                              {column.role
                                ? column.role.replace(/_/g, " ")
                                : "—"}
                            </td>
                            <td className="py-2.5 pr-4 capitalize text-[var(--muted)]">
                              {column.type}
                            </td>
                            <td className="py-2.5 pr-4 text-[var(--muted)]">
                              {column.missing_percent}% (
                              {formatCount(column.missing_count)})
                            </td>
                            <td className="py-2.5 text-[var(--muted)]">
                              {column.numeric
                                ? `min ${column.numeric.min}, max ${column.numeric.max}, average ${column.numeric.mean}`
                                : column.date_range
                                  ? `${column.date_range.min} to ${column.date_range.max}`
                                  : column.top_values?.length
                                    ? column.top_values
                                        .map((v) => `${v.value} (${v.count})`)
                                        .join(", ")
                                    : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <p className="text-[var(--muted)]">
                  No profile is stored for this data source.
                </p>
              )}
            </Card>

            <Card title="Preview (first 20 rows)">
              {selected.preview_rows && selected.preview_rows.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] text-[var(--muted)]">
                        {previewColumns.map((column) => (
                          <th
                            key={column}
                            scope="col"
                            className="whitespace-nowrap py-2.5 pr-4 font-medium"
                          >
                            {column}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {selected.preview_rows.map((row, index) => (
                        <tr key={index}>
                          {previewColumns.map((column) => (
                            <td
                              key={column}
                              className="whitespace-nowrap py-2 pr-4 text-[var(--text)]"
                            >
                              {cellText(row[column])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-[var(--muted)]">
                  This data source has no rows to preview.
                </p>
              )}
            </Card>
          </>
        ) : null}
      </div>

      {confirmDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-[var(--surface)] p-6 shadow-[var(--shadow)]">
            <div className="flex items-start justify-between gap-3">
              <h2
                id="delete-title"
                className="text-lg font-semibold text-[var(--text)]"
              >
                Delete this data source?
              </h2>
              <button
                type="button"
                onClick={() => setConfirmDelete(null)}
                aria-label="Cancel delete"
                className="rounded-md p-1 text-[var(--muted)] hover:bg-[var(--surface-muted)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
              >
                <X size={20} aria-hidden />
              </button>
            </div>
            <p className="mt-3 leading-relaxed text-[var(--muted)]">
              &ldquo;{confirmDelete.name}&rdquo; and its{" "}
              {formatCount(confirmDelete.row_count)} rows will be removed
              from your organization. This cannot be undone.
            </p>
            <div className="mt-6 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmDelete(null)}
                className={secondaryButtonClass}
              >
                Keep it
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void handleDelete()}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-[var(--danger)] px-5 py-2.5 text-[15px] font-semibold text-[var(--on-danger)] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--danger)] disabled:opacity-60"
              >
                {deleting && (
                  <Loader2 size={16} className="animate-spin" aria-hidden />
                )}
                {deleting ? "Deleting…" : "Delete data source"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
