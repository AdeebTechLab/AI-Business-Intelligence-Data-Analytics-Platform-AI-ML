"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Database,
  ReceiptText,
  RefreshCw,
  ShoppingBag,
  UploadCloud,
  Users,
  Wallet,
} from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatCount, formatMoney } from "@/lib/format";
import type {
  DataSource,
  DemandSummary,
  InventorySummary,
  Summary,
} from "@/lib/types";
import { MonthlyRevenueChart, RevenueShareList } from "@/components/charts";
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

function KpiCard({
  title,
  value,
  unavailableReason,
  icon: Icon,
}: {
  title: string;
  value: string | null;
  unavailableReason: string;
  icon: typeof Wallet;
}) {
  return (
    <article className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-[var(--shadow)]">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium text-[var(--muted)]">{title}</h2>
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent-strong)]">
          <Icon size={18} aria-hidden />
        </span>
      </div>
      {value !== null ? (
        <p className="mt-3 break-words text-3xl font-bold tracking-tight text-[var(--text)]">
          {value}
        </p>
      ) : (
        <>
          <p className="mt-3 text-xl font-semibold text-[var(--muted)]">
            Not available
          </p>
          <p className="mt-1 text-sm leading-relaxed text-[var(--muted)]">
            {unavailableReason}
          </p>
        </>
      )}
    </article>
  );
}

function ChartEmpty({ message }: { message: string }) {
  return (
    <p className="rounded-lg bg-[var(--surface-muted)] px-4 py-8 text-center text-[15px] text-[var(--muted)]">
      {message}
    </p>
  );
}

export default function DashboardPage() {
  const [sources, setSources] = useState<DataSource[] | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [category, setCategory] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [inventory, setInventory] = useState<InventorySummary | null>(
    null,
  );
  const [demand, setDemand] = useState<DemandSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(
    async (id: string, from: string, to: string, cat: string) => {
      const params = new URLSearchParams({ source_id: id });
      if (from) params.set("date_from", from);
      if (to) params.set("date_to", to);
      if (cat) params.set("category", cat);
      return api<Summary>(`/api/analytics/summary?${params.toString()}`);
    },
    [],
  );

  const loadStore = useCallback(async (id: string) => {
    const [inv, dem] = await Promise.all([
      api<InventorySummary>(
        `/api/analytics/inventory?source_id=${id}`,
      ).catch(() => null),
      api<DemandSummary>(`/api/analytics/demand?source_id=${id}`).catch(
        () => null,
      ),
    ]);
    setInventory(inv);
    setDemand(dem);
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api<DataSource[]>("/api/data-sources");
      setSources(list);
      if (list.length > 0) {
        const first = list[0];
        setSourceId(first.id);
        const [result, detail] = await Promise.all([
          loadSummary(first.id, "", "", ""),
          api<DataSource>(`/api/data-sources/${first.id}`),
        ]);
        setSummary(result);
        void loadStore(first.id);
        const categoryColumn = detail.profile?.columns.find(
          (c) => c.role === "category",
        );
        setCategories(
          categoryColumn?.top_values?.map((v) => v.value) ?? [],
        );
      } else {
        setSummary(null);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "The dashboard did not load. Check the backend is running, then refresh.",
      );
    } finally {
      setLoading(false);
    }
  }, [loadSummary, loadStore]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function applyFilters(next: {
    id?: string;
    from?: string;
    to?: string;
    cat?: string;
  }) {
    const id = next.id ?? sourceId;
    if (!id) return;
    setRefreshing(true);
    setError(null);
    try {
      const result = await loadSummary(
        id,
        next.from ?? dateFrom,
        next.to ?? dateTo,
        next.cat ?? category,
      );
      setSummary(result);
      if (next.id && next.id !== sourceId) {
        void loadStore(next.id);
        const detail = await api<DataSource>(`/api/data-sources/${next.id}`);
        const categoryColumn = detail.profile?.columns.find(
          (c) => c.role === "category",
        );
        setCategories(categoryColumn?.top_values?.map((v) => v.value) ?? []);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Those filters did not apply. Try again in a moment.",
      );
    } finally {
      setRefreshing(false);
    }
  }

  function clearFilters() {
    setDateFrom("");
    setDateTo("");
    setCategory("");
    void applyFilters({ from: "", to: "", cat: "" });
  }

  const context = summary?.calculation_context;

  return (
    <AppShell
      title="Dashboard"
      subtitle="Your numbers, counted from the file you uploaded. Nothing here is made up."
    >
      {loading ? (
        <Spinner label="Loading your dashboard…" />
      ) : error && !summary ? (
        <div className="space-y-4">
          <FormError message={error} />
          <button
            type="button"
            onClick={() => void loadAll()}
            className={secondaryButtonClass}
          >
            <RefreshCw size={16} aria-hidden /> Try again
          </button>
        </div>
      ) : !sources || sources.length === 0 ? (
        <section className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--surface)] px-6 py-14 text-center shadow-[var(--shadow)]">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-strong)]">
            <Database size={28} aria-hidden />
          </span>
          <h2 className="mt-5 text-2xl font-bold tracking-tight text-[var(--text)]">
            No data yet
          </h2>
          <p className="mx-auto mt-3 max-w-md leading-relaxed text-[var(--muted)]">
            Your dashboard is empty because no data source has been added.
            Upload a CSV, Excel, or PDF file with your orders, sales, or warehouse stock, and your
            KPIs will be calculated from those rows.
          </p>
          <Link href="/data-sources" className={`${primaryButtonClass} mt-7`}>
            <UploadCloud size={18} aria-hidden /> Upload a file
          </Link>
        </section>
      ) : (
        <div className="space-y-6">
          <Card>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-[1.4fr_1fr_1fr_1fr_auto]">
              <div>
                <label htmlFor="source" className={labelClass}>
                  Data source
                </label>
                <select
                  id="source"
                  value={sourceId}
                  onChange={(e) => {
                    setSourceId(e.target.value);
                    setCategory("");
                    void applyFilters({ id: e.target.value, cat: "" });
                  }}
                  className={inputClass}
                >
                  {sources.map((source) => (
                    <option key={source.id} value={source.id}>
                      {source.name} ({formatCount(source.row_count)} rows)
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="date-from" className={labelClass}>
                  From date
                </label>
                <input
                  id="date-from"
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="date-to" className={labelClass}>
                  To date
                </label>
                <input
                  id="date-to"
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="category" className={labelClass}>
                  Category
                </label>
                <select
                  id="category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  disabled={categories.length === 0}
                  className={inputClass}
                >
                  <option value="">
                    {categories.length === 0
                      ? "No category column"
                      : "All categories"}
                  </option>
                  {categories.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end gap-2">
                <button
                  type="button"
                  disabled={refreshing}
                  onClick={() => void applyFilters({})}
                  className={primaryButtonClass}
                >
                  <RefreshCw
                    size={16}
                    className={refreshing ? "animate-spin" : ""}
                    aria-hidden
                  />
                  {refreshing ? "Updating…" : "Apply"}
                </button>
                <button
                  type="button"
                  disabled={refreshing}
                  onClick={clearFilters}
                  className={secondaryButtonClass}
                >
                  Clear
                </button>
              </div>
            </div>
            {error && (
              <div className="mt-4">
                <FormError message={error} />
              </div>
            )}
          </Card>

          {summary && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <KpiCard
                  title="Total revenue"
                  value={
                    summary.total_revenue !== null
                      ? formatMoney(summary.total_revenue)
                      : null
                  }
                  unavailableReason="No revenue or amount column was found in this data source."
                  icon={Wallet}
                />
                <KpiCard
                  title="Total orders"
                  value={formatCount(summary.total_orders)}
                  unavailableReason=""
                  icon={ShoppingBag}
                />
                <KpiCard
                  title="Total customers"
                  value={
                    summary.total_customers !== null
                      ? formatCount(summary.total_customers)
                      : null
                  }
                  unavailableReason="No customer column was found in this data source."
                  icon={Users}
                />
                <KpiCard
                  title="Average order value"
                  value={
                    summary.average_order_value !== null
                      ? formatMoney(summary.average_order_value)
                      : null
                  }
                  unavailableReason="Average order value needs a revenue column."
                  icon={ReceiptText}
                />
              </div>

              <Card title="Monthly revenue">
                {summary.monthly_revenue_trend.length > 0 ? (
                  <MonthlyRevenueChart data={summary.monthly_revenue_trend} />
                ) : (
                  <ChartEmpty message="Monthly revenue is not available for this data. It needs a date column and a revenue column with counted rows." />
                )}
              </Card>

              <div className="grid gap-6 xl:grid-cols-2">
                <Card title="Top products by revenue">
                  {summary.top_products.length > 0 ? (
                    <RevenueShareList
                      data={summary.top_products}
                      totalRevenue={summary.total_revenue}
                      itemLabel="Product"
                      partialNote="Only the top 6 products are shown, so these percentages do not add to 100%."
                    />
                  ) : (
                    <ChartEmpty message="Top products are not available. This data needs a product column and a revenue column." />
                  )}
                </Card>
                <Card title="Revenue by category">
                  {summary.revenue_by_category.length > 0 ? (
                    <RevenueShareList
                      data={summary.revenue_by_category.slice(0, 6)}
                      totalRevenue={summary.total_revenue}
                      itemLabel="Category"
                      partialNote="Only the top 6 categories are shown, so these percentages do not add to 100%."
                    />
                  ) : (
                    <ChartEmpty message="Revenue by category is not available. This data needs a category column and a revenue column." />
                  )}
                </Card>
              </div>


              {inventory?.available && (
                <>
                  <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                    <KpiCard
                      title="Units in stock"
                      value={formatCount(
                        inventory.total_units_in_stock ?? 0,
                      )}
                      unavailableReason=""
                      icon={ShoppingBag}
                    />
                    <KpiCard
                      title="Stock value"
                      value={
                        inventory.stock_value !== null &&
                        inventory.stock_value !== undefined
                          ? formatMoney(inventory.stock_value)
                          : null
                      }
                      unavailableReason="Add a unit cost or price column to value your stock."
                      icon={Wallet}
                    />
                    <KpiCard
                      title="Low stock items"
                      value={formatCount(inventory.low_stock_count ?? 0)}
                      unavailableReason=""
                      icon={ReceiptText}
                    />
                    <KpiCard
                      title="Out of stock items"
                      value={formatCount(
                        inventory.out_of_stock_count ?? 0,
                      )}
                      unavailableReason=""
                      icon={Database}
                    />
                  </div>
                  <Card title="Store and warehouse stock">
                    {(inventory.stock_by_warehouse?.length ?? 0) > 0 ? (
                      <ul className="divide-y divide-[var(--border)]">
                        {inventory.stock_by_warehouse?.map((entry) => (
                          <li
                            key={entry.name}
                            className="flex flex-wrap items-baseline justify-between gap-2 py-3 first:pt-0 last:pb-0"
                          >
                            <span className="font-medium text-[var(--text)]">
                              {entry.name}
                            </span>
                            <span className="text-[15px] text-[var(--muted)]">
                              {formatCount(entry.units)} units ·{" "}
                              {formatCount(entry.items)} item rows
                              {entry.value !== null
                                ? ` · ${formatMoney(entry.value)}`
                                : ""}
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <ChartEmpty message="No warehouse or store column was found, so stock is shown as one total." />
                    )}
                    {(inventory.low_stock_items?.length ?? 0) > 0 && (
                      <div className="mt-5">
                        <h3 className="text-sm font-semibold text-[var(--text)]">
                          Low stock — check these first
                        </h3>
                        <ul className="mt-2 space-y-1.5 text-[15px] text-[var(--muted)]">
                          {inventory.low_stock_items?.map((item, i) => (
                            <li key={`${item.product}-${i}`}>
                              {item.product}
                              {item.warehouse
                                ? ` (${item.warehouse})`
                                : ""}
                              : {formatCount(item.stock)} left,
                              reorder level{" "}
                              {formatCount(item.reorder_level)}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {inventory.low_stock_rule && (
                      <p className="mt-4 text-sm leading-relaxed text-[var(--muted)]">
                        {inventory.low_stock_rule}
                      </p>
                    )}
                  </Card>
                </>
              )}

              {demand?.has_sales && (
                <Card title="Market demand">
                  <p className="text-[15px] leading-relaxed text-[var(--muted)]">
                    Average units sold per month over{" "}
                    {formatCount(demand.month_count)} month(s) of sales
                    history
                    {demand.inventory_source_name
                      ? `, joined with stock from ${demand.inventory_source_name}`
                      : ""}
                    . Estimates are not guarantees.
                  </p>
                  {demand.products.length > 0 ? (
                    <div className="mt-4 max-w-full overflow-x-auto rounded-xl border border-[var(--border)]">
                      <table className="w-full min-w-[640px] text-left text-sm">
                        <thead>
                          <tr className="bg-[var(--surface-muted)]">
                            {[
                              "Product",
                              "Avg monthly demand",
                              "Trend",
                              "Next month estimate",
                              "Current stock",
                              "Stock cover",
                              "Reorder suggestion",
                            ].map((column) => (
                              <th
                                key={column}
                                className="px-4 py-2.5 font-semibold text-[var(--text)]"
                              >
                                {column}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {demand.products.slice(0, 10).map((item) => (
                            <tr
                              key={item.product}
                              className="border-t border-[var(--border)]"
                            >
                              <td className="px-4 py-2.5 font-medium text-[var(--text)]">
                                {item.product}
                              </td>
                              <td className="px-4 py-2.5 text-[var(--text)]">
                                {item.average_monthly_demand ?? "—"}
                              </td>
                              <td className="px-4 py-2.5 capitalize text-[var(--text)]">
                                {item.demand_trend}
                                {item.demand_change_percent !== null
                                  ? ` (${item.demand_change_percent > 0 ? "+" : ""}${item.demand_change_percent}%)`
                                  : ""}
                              </td>
                              <td className="px-4 py-2.5 text-[var(--text)]">
                                {item.next_month_demand_estimate ?? "—"}
                              </td>
                              <td className="px-4 py-2.5 text-[var(--text)]">
                                {item.current_stock ?? "—"}
                              </td>
                              <td className="px-4 py-2.5 text-[var(--text)]">
                                {item.stock_cover_days !== null
                                  ? `${formatCount(item.stock_cover_days)} days`
                                  : "—"}
                              </td>
                              <td className="px-4 py-2.5 text-[var(--text)]">
                                {item.reorder_suggestion ?? "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <ChartEmpty message="No product demand could be calculated from this sales data." />
                  )}
                  {(demand.rising_products.length > 0 ||
                    demand.falling_products.length > 0 ||
                    demand.finishing_soon.length > 0) && (
                    <ul className="mt-4 list-disc space-y-1 pl-5 text-[15px] leading-relaxed text-[var(--muted)]">
                      {demand.rising_products.length > 0 && (
                        <li>
                          Rising demand:{" "}
                          {demand.rising_products.join(", ")}
                        </li>
                      )}
                      {demand.falling_products.length > 0 && (
                        <li>
                          Falling demand:{" "}
                          {demand.falling_products.join(", ")}
                        </li>
                      )}
                      {demand.finishing_soon.length > 0 && (
                        <li>
                          Finishing within about one month:{" "}
                          {demand.finishing_soon
                            .map((item) => item.product)
                            .join(", ")}
                        </li>
                      )}
                    </ul>
                  )}
                  <p className="mt-4 text-sm leading-relaxed text-[var(--muted)]">
                    {demand.definitions}
                  </p>
                </Card>
              )}

              {context && (
                <Card title="How these numbers were calculated">
                  <dl className="grid gap-4 text-[15px] sm:grid-cols-3">
                    <div>
                      <dt className="text-[var(--muted)]">Rows in source</dt>
                      <dd className="mt-1 text-lg font-semibold text-[var(--text)]">
                        {formatCount(context.rows_in_source)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[var(--muted)]">
                        Rows after filters
                      </dt>
                      <dd className="mt-1 text-lg font-semibold text-[var(--text)]">
                        {formatCount(context.rows_total)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[var(--muted)]">Rows counted</dt>
                      <dd className="mt-1 text-lg font-semibold text-[var(--text)]">
                        {formatCount(context.rows_counted)}
                      </dd>
                    </div>
                  </dl>

                  {Object.keys(context.statuses_excluded).length > 0 && (
                    <div className="mt-5">
                      <h3 className="text-sm font-semibold text-[var(--text)]">
                        Statuses excluded from revenue
                      </h3>
                      <ul className="mt-2 flex flex-wrap gap-2">
                        {Object.entries(context.statuses_excluded).map(
                          ([status, count]) => (
                            <li
                              key={status}
                              className="rounded-full bg-[var(--surface-muted)] px-3 py-1 text-sm text-[var(--text)]"
                            >
                              {status}: {formatCount(count)}{" "}
                              {count === 1 ? "row" : "rows"}
                            </li>
                          ),
                        )}
                      </ul>
                    </div>
                  )}

                  {Object.keys(context.columns_used).length > 0 && (
                    <div className="mt-5">
                      <h3 className="text-sm font-semibold text-[var(--text)]">
                        Columns used
                      </h3>
                      <ul className="mt-2 grid gap-x-6 gap-y-1.5 text-[15px] text-[var(--muted)] sm:grid-cols-2">
                        {Object.entries(context.columns_used).map(
                          ([role, column]) => (
                            <li key={role}>
                              <span className="font-medium capitalize text-[var(--text)]">
                                {role.replace(/_/g, " ")}
                              </span>
                              {": "}
                              {column}
                            </li>
                          ),
                        )}
                      </ul>
                    </div>
                  )}

                  {(context.date_range_applied.date_from ||
                    context.date_range_applied.date_to ||
                    context.category_applied) && (
                    <p className="mt-5 text-[15px] text-[var(--muted)]">
                      Filters applied:
                      {context.date_range_applied.date_from
                        ? ` from ${context.date_range_applied.date_from}`
                        : ""}
                      {context.date_range_applied.date_to
                        ? ` to ${context.date_range_applied.date_to}`
                        : ""}
                      {context.category_applied
                        ? `, category "${context.category_applied}"`
                        : ""}
                      .
                    </p>
                  )}

                  {context.notes.length > 0 && (
                    <div className="mt-5 rounded-lg bg-[var(--surface-muted)] px-4 py-3">
                      <h3 className="text-sm font-semibold text-[var(--text)]">
                        Notes
                      </h3>
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px] leading-relaxed text-[var(--muted)]">
                        {context.notes.map((note) => (
                          <li key={note}>{note}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </Card>
              )}
            </>
          )}
        </div>
      )}
    </AppShell>
  );
}
