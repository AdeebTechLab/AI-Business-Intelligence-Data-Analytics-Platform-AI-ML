export type Role = "org_admin" | "analyst" | "manager";

export interface Organization {
  id: string;
  name: string;
  created_at: string | null;
}

export interface User {
  id: string;
  name: string;
  email: string;
  role?: Role;
  organization_id?: string;
  organization?: Organization;
}

export interface AuthResult {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Member {
  user_id: string;
  name: string;
  email: string;
  role: Role;
}

export interface ProfileColumn {
  name: string;
  type: string;
  role: string | null;
  missing_count: number;
  missing_percent: number;
  numeric?: { min: number; max: number; mean: number };
  date_range?: { min: string; max: string };
  top_values?: { value: string; count: number }[];
}

export interface DataProfile {
  columns: ProfileColumn[];
  roles: Record<string, string | null>;
  dataset_kind?: "sales" | "inventory" | "mixed";
  duplicate_row_count: number;
}

export interface DataSource {
  id: string;
  name: string;
  original_filename: string;
  file_type: string;
  dataset_kind?: "sales" | "inventory" | "mixed";
  row_count: number;
  column_count: number;
  status: string;
  uploaded_by: string;
  created_at: string | null;
  roles?: Record<string, string | null> | null;
  profile?: DataProfile | null;
  preview_rows?: Record<string, unknown>[];
}

export interface RevenueSlice {
  name: string;
  revenue: number;
  orders: number;
}

export interface Summary {
  source_id: string;
  source_name: string;
  total_revenue: number | null;
  total_orders: number;
  total_customers: number | null;
  average_order_value: number | null;
  monthly_revenue_trend: { month: string; revenue: number }[];
  top_products: RevenueSlice[];
  revenue_by_category: RevenueSlice[];
  customer_activity: {
    top_customers: RevenueSlice[];
    repeat_customer_rate: number | null;
  };
  calculation_context: {
    rows_in_source: number;
    rows_total: number;
    rows_counted: number;
    statuses_excluded: Record<string, number>;
    columns_used: Record<string, string>;
    date_range_applied: { date_from: string | null; date_to: string | null };
    category_applied: string | null;
    notes: string[];
  };
}

export const ROLE_LABELS: Record<Role, string> = {
  org_admin: "Organization admin",
  analyst: "Analyst",
  manager: "Manager",
};

export interface CalculationContext {
  rows_in_source: number;
  rows_total: number;
  rows_counted: number;
  statuses_excluded: Record<string, number>;
  columns_used: Record<string, string>;
  date_range_applied: { date_from: string | null; date_to: string | null };
  category_applied: string | null;
  notes: string[];
  anchor_date?: string;
}

export interface AnalystChart {
  type: "bar" | "line" | "kpi";
  title: string;
  data: { label: string; value: number }[];
}

export interface AnalystTable {
  columns: string[];
  rows: (string | number)[][];
}

export interface AnalystAnswer {
  answer: string;
  intent: string;
  plan: Record<string, unknown>;
  chart: AnalystChart | null;
  table: AnalystTable | null;
  calculation_context: CalculationContext | null;
  engine: "rule_based" | "llm" | "llm_assistant";
  conversation_id: string;
  message_id: string;
  report_id?: string | null;
}

export interface Conversation {
  id: string;
  title: string;
  source_id: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string | null;
  intent?: string;
  chart?: AnalystChart | null;
  table?: AnalystTable | null;
  calculation_context?: CalculationContext | null;
  engine?: "rule_based" | "llm" | "llm_assistant";
}

export type ReportType =
  | "sales"
  | "revenue"
  | "customer"
  | "product"
  | "forecast";

export interface ReportSection {
  title: string;
  kind: "table" | "text";
  columns?: string[];
  rows?: (string | number | null)[][];
  lines?: string[];
}

export interface ForecastPoint {
  month: string;
  value: number;
  lower: number;
  upper: number;
}

export interface ForecastResult {
  status: "ok" | "insufficient_data";
  source_id?: string;
  source_name?: string;
  history: { month: string; revenue: number }[];
  history_months: number;
  forecast_months: number;
  forecast: ForecastPoint[];
  method: string | null;
  method_label: string | null;
  backtest: {
    holdout_months: number;
    chosen_method: string;
    note: string;
    methods: Record<
      string,
      { label: string; mae: number; mape_percent: number | null }
    >;
  } | null;
  uncertainty: {
    sigma: number;
    band_half_width: number;
    description: string;
  } | null;
  limitations: string[];
  notes?: string[];
  message: string | null;
  calculation_context?: CalculationContext;
}

export interface Report {
  id: string;
  title: string;
  report_type: ReportType;
  source_id: string;
  source_name: string | null;
  organization_name: string | null;
  period: { date_from: string | null; date_to: string | null; label: string };
  metrics: {
    total_revenue: number | null;
    total_orders: number;
    total_customers: number | null;
    average_order_value: number | null;
    repeat_customer_rate: number | null;
  };
  created_by: string | null;
  created_at: string | null;
  sections?: ReportSection[];
  monthly_revenue_trend?: { month: string; revenue: number }[];
  top_products?: RevenueSlice[];
  forecast?: ForecastResult | null;
  calculation_context?: CalculationContext;
}

export interface Anomaly {
  period_type: "month" | "day";
  period: string;
  value: number;
  expected_range: { low: number; high: number };
  typical_value: number;
  deviation_percent: number;
  direction: "higher" | "lower";
  explanation: string;
}

export interface AnomaliesResult {
  status: "ok" | "insufficient_data";
  anomalies: Anomaly[];
  months_checked: number;
  days_checked: number;
  message: string | null;
  limitations: string[];
  source_id: string;
  source_name: string;
  calculation_context?: CalculationContext;
}

export interface InventoryItem {
  product: string | null;
  warehouse: string | null;
  category: string | null;
  stock: number;
  reorder_level: number;
}

export interface InventorySummary {
  available: boolean;
  dataset_kind: string;
  source_id: string;
  source_name: string;
  total_products?: number;
  total_items?: number;
  total_units_in_stock?: number;
  stock_value?: number | null;
  low_stock_count?: number;
  low_stock_items?: InventoryItem[];
  out_of_stock_count?: number;
  out_of_stock_items?: InventoryItem[];
  stock_by_warehouse?: {
    name: string;
    units: number;
    items: number;
    value: number | null;
  }[];
  stock_by_category?: {
    name: string;
    units: number;
    items: number;
    value: number | null;
  }[];
  low_stock_rule?: string;
  notes: string[];
}

export interface DemandProduct {
  product: string;
  total_quantity_sold: number | null;
  average_monthly_demand: number | null;
  recent_3_month_average: number | null;
  earlier_monthly_average: number | null;
  demand_trend: string;
  demand_change_percent: number | null;
  next_month_demand_estimate: number | null;
  estimate_method: string | null;
  current_stock: number | null;
  stock_cover_months: number | null;
  stock_cover_days: number | null;
  reorder_suggestion: number | null;
}

export interface DemandSummary {
  has_sales: boolean;
  has_inventory: boolean;
  month_count: number;
  products: DemandProduct[];
  rising_products: string[];
  falling_products: string[];
  finishing_soon: DemandProduct[];
  reorder_suggestions: DemandProduct[];
  total_units_in_stock: number | null;
  stock_by_warehouse: {
    name: string;
    units: number;
    items: number;
    value: number | null;
  }[];
  sales_source_name: string | null;
  inventory_source_name: string | null;
  definitions: string;
  notes: string[];
}
