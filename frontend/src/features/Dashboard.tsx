import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  Boxes,
  CalendarDays,
  CircleAlert,
  FileChartColumn,
  Package,
  RefreshCw,
  Timer,
  Warehouse,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useWorkspace } from "../app/session";
import {
  Badge,
  Button,
  Empty,
  Loading,
  PageTitle,
  Problem,
} from "../components/ui";
import { api, row, rows, scalar } from "../lib/api";

function useMetric(
  path: string,
  enabled: boolean,
  params: Record<string, unknown>,
) {
  return useQuery({
    queryKey: ["dashboard", path, params],
    enabled,
    queryFn: async ({ signal }) =>
      row((await api.get(path, { params, signal })).data),
  });
}
function dateValue(offset: number) {
  const date = new Date();
  date.setDate(date.getDate() - offset);
  return date.toISOString().slice(0, 10);
}
function amount(value: unknown) {
  const number = Number(value);
  return value === null || value === undefined || !Number.isFinite(number)
    ? "—"
    : number.toLocaleString();
}
export default function Dashboard() {
  const { source } = useWorkspace();
  const [period, setPeriod] = useState(30);
  const [currencyPreference, setCurrency] = useState("");
  const commercial = source === "operational";
  const params = {
    source_type: source.toUpperCase(),
    date_from: dateValue(period - 1),
    date_to: dateValue(0),
  };
  const dashboard = useMetric("/analytics/dashboard", true, params);
  const products = useMetric("/products", commercial, { page_size: 1 });
  const warehouses = useMetric("/warehouses", commercial, {
    page_size: 1,
    is_active: true,
  });
  const low = useMetric("/inventory/low-stock", commercial, { page_size: 5 });
  const exposure = useMetric("/inventory/expiry-exposure", commercial, {
    page_size: 1,
  });
  const pending = useMetric("/automation/monitoring/summary", true, { source });
  const recent = useMetric("/stock-transactions", commercial, { page_size: 5 });
  const orders = useMetric("/purchase-orders", commercial, { page_size: 5 });
  const recommendations = useMetric("/agents/recommendations", true, {
    source_type: source.toUpperCase(),
    page_size: 5,
  });
  const intelligence = useMetric("/ml/summary", true, {
    source_type: source.toUpperCase(),
  });
  const data = row(dashboard.data?.data);
  const freshness = row(dashboard.data?.freshness);
  const trend = rows(data.sales_trend);
  const currencies = [
    ...new Set(
      trend.flatMap((item) =>
        typeof item.currency === "string" ? [item.currency] : [],
      ),
    ),
  ];
  const currency = currencies.includes(currencyPreference)
    ? currencyPreference
    : currencies[0];
  const points = trend
    .filter(
      (item) =>
        item.currency === currency && item.gross_fulfilled_sales_value != null,
    )
    .map((item) => ({
      period: scalar(item.period ?? item.date),
      value: Number(item.gross_fulfilled_sales_value),
    }))
    .filter((item) => Number.isFinite(item.value));
  const tiles = [
    {
      label: "Total products",
      value: products.data?.total,
      detail: "Product catalog",
      icon: Package,
      color: "blue",
      path: "/products",
      query: products,
    },
    {
      label: "Active warehouses",
      value: warehouses.data?.total,
      detail: "Warehouse network",
      icon: Warehouse,
      color: "violet",
      path: "/warehouses",
      query: warehouses,
    },
    {
      label: "Low-stock items",
      value: low.data?.total,
      detail: "At or below reorder point",
      icon: CircleAlert,
      color: "amber",
      path: "/inventory",
      query: low,
    },
    {
      label: "Expiry exposure",
      value: exposure.data?.total,
      detail: "Affected stock positions",
      icon: Timer,
      color: "red",
      path: "/expiry",
      query: exposure,
    },
    {
      label: "Pending approvals",
      value: pending.data?.pending_approvals,
      detail: "Advisory decisions",
      icon: FileChartColumn,
      color: "teal",
      path: "/approvals",
      query: pending,
    },
  ];
  return (
    <>
      <PageTitle
        title="Overview Dashboard"
        description="Monitor inventory, sales performance, and operational priorities."
      >
        <div className="page-actions">
          <Button
            onClick={() => {
              void dashboard.refetch();
              if (commercial) {
                void products.refetch();
                void warehouses.refetch();
                void low.refetch();
                void exposure.refetch();
              }
              void pending.refetch();
            }}
          >
            <RefreshCw size={15} /> Refresh
          </Button>
          <Link className="button primary" to="/reports">
            <ArrowDownToLine size={16} /> Reports
          </Link>
        </div>
      </PageTitle>
      <div className="dashboard-meta">
        <span className="source-tag">
          <Activity size={14} />{" "}
          {commercial ? "Operational data" : "Synthetic data"}
        </span>
        <span className="meta-separator" />
        <span>Asia/Kolkata</span>
        <label className="period">
          <CalendarDays size={16} />
          <select
            aria-label="Reporting period"
            value={period}
            onChange={(e) => setPeriod(Number(e.target.value))}
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
        </label>
      </div>
      <section className="metric-grid" aria-label="Key performance indicators">
        {tiles.map((item) => (
          <Link to={item.path} className="metric card" key={item.label}>
            <div className="metric-top">
              <span className={"tile " + item.color}>
                <item.icon size={19} />
              </span>
              <ArrowRight size={16} />
            </div>
            <span>{item.label}</span>
            <strong>
              {item.query.isFetching && !item.query.data
                ? "…"
                : amount(item.value)}
            </strong>
            <small>{item.query.isError ? "Unavailable" : item.detail}</small>
          </Link>
        ))}
      </section>
      <div className="dashboard-columns">
        <section className="card chart-card">
          <div className="panel-header">
            <div>
              <h2>Sales performance</h2>
              <p>Fulfilled sales by reporting period</p>
            </div>
            {currencies.length > 0 && (
              <select
                aria-label="Chart currency"
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
              >
                {currencies.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            )}
          </div>
          {dashboard.isPending ? (
            <Loading />
          ) : dashboard.isError ? (
            <Problem
              error={dashboard.error}
              retry={() => void dashboard.refetch()}
            />
          ) : points.length > 0 ? (
            <>
              <div className="chart">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={points}>
                    <defs>
                      <linearGradient
                        id="sales-gradient"
                        x1="0"
                        x2="0"
                        y1="0"
                        y2="1"
                      >
                        <stop
                          offset="0%"
                          stopColor="#4f73ff"
                          stopOpacity={0.27}
                        />
                        <stop
                          offset="100%"
                          stopColor="#4f73ff"
                          stopOpacity={0.02}
                        />
                      </linearGradient>
                    </defs>
                    <CartesianGrid
                      vertical={false}
                      stroke="var(--border)"
                      strokeDasharray="4 4"
                    />
                    <XAxis
                      dataKey="period"
                      axisLine={false}
                      tickLine={false}
                      minTickGap={24}
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 11 }}
                    />
                    <Tooltip formatter={(value) => [String(value), currency]} />
                    <Area
                      type="monotone"
                      dataKey="value"
                      stroke="#4f73ff"
                      strokeWidth={2.5}
                      fill="url(#sales-gradient)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <details>
                <summary>View sales data as a table</summary>
                <table>
                  <thead>
                    <tr>
                      <th>Period</th>
                      <th>Fulfilled sales ({currency})</th>
                    </tr>
                  </thead>
                  <tbody>
                    {points.map((p) => (
                      <tr key={p.period}>
                        <td>{p.period}</td>
                        <td>{p.value.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </details>
            </>
          ) : (
            <div className="chart chart-empty">
              <Empty
                title="No published sales data"
                detail="Sales trends will appear after a successful publication for this source."
              />
            </div>
          )}
          <div className="chart-foot">
            <span>Publication freshness</span>
            <Badge value={freshness.status ?? "unavailable"} />
          </div>
        </section>
        <section className="card">
          <div className="panel-header">
            <div>
              <h2>Inventory snapshot</h2>
              <p>Published quantities by unit</p>
            </div>
            <Boxes size={20} />
          </div>
          {dashboard.isPending ? (
            <Loading />
          ) : dashboard.isError ? (
            <Problem error={dashboard.error} />
          ) : rows(row(data.kpis).stock).length === 0 ? (
            <Empty
              title="Snapshot unavailable"
              detail="A published inventory snapshot is required."
            />
          ) : (
            rows(row(data.kpis).stock).map((item, i) => (
              <div className="snapshot" key={i}>
                {Object.entries(item).map(([key, value]) => (
                  <div key={key}>
                    <span>{key.replaceAll("_", " ")}</span>
                    <strong>{scalar(value)}</strong>
                  </div>
                ))}
              </div>
            ))
          )}
          <div className="chart-foot">
            <Link to="/inventory">
              View inventory <ArrowRight size={15} />
            </Link>
          </div>
        </section>
      </div>
      <section className="card attention">
        <div className="panel-header">
          <div>
            <h2>Low-stock attention</h2>
            <p>Review stock positions against active reorder policies.</p>
          </div>
          <Link to="/inventory" className="button secondary">
            View inventory <ArrowRight size={15} />
          </Link>
        </div>
        {!commercial ? (
          <Empty title="Operational inventory only" />
        ) : low.isPending ? (
          <Loading />
        ) : low.isError ? (
          <Problem error={low.error} retry={() => void low.refetch()} />
        ) : rows(low.data?.items).length === 0 ? (
          <Empty
            title="No low-stock positions"
            detail="Stock positions below a configured threshold will appear here."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Warehouse</th>
                  <th>Eligible</th>
                  <th>Reorder point</th>
                </tr>
              </thead>
              <tbody>
                {rows(low.data?.items).map((item, i) => (
                  <tr key={i}>
                    <td>{scalar(item.product_id)}</td>
                    <td>{scalar(item.warehouse_id)}</td>
                    <td>{scalar(item.eligible_quantity)}</td>
                    <td>{scalar(item.reorder_point)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="dashboard-activity" aria-label="Operational activity">
        {[
          {
            title: "Recent stock activity",
            link: "/inventory/transactions",
            query: recent,
            enabled: commercial,
            name: "transaction_number",
            status: "transaction_type",
          },
          {
            title: "Purchase order status",
            link: "/purchase-orders",
            query: orders,
            enabled: commercial,
            name: "order_number",
            status: "status",
          },
          {
            title: "AI recommendations",
            link: "/approvals",
            query: recommendations,
            enabled: true,
            name: "requirement_key",
            status: "status",
          },
        ].map(({ title, link, query, enabled, name, status }) => (
          <section className="card" key={link}>
            <div className="panel-header">
              <h2>{title}</h2>
              <Link aria-label={"Open " + title} to={link}>
                <ArrowRight size={16} />
              </Link>
            </div>
            {!enabled ? (
              <Empty title="Operational view" />
            ) : query.isPending ? (
              <Loading />
            ) : query.isError ? (
              <Problem error={query.error} />
            ) : rows(query.data?.items).length === 0 ? (
              <Empty />
            ) : (
              <ul className="activity-list">
                {rows(query.data?.items).map((item, i) => (
                  <li key={scalar(item.id ?? i)}>
                    <span>{scalar(item[name])}</span>
                    <Badge value={item[status]} />
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
        <section className="card">
          <div className="panel-header">
            <h2>Model registry</h2>
            <Link aria-label="Open model registry" to="/ml">
              <ArrowRight size={16} />
            </Link>
          </div>
          {intelligence.isPending ? (
            <Loading />
          ) : intelligence.isError ? (
            <Problem error={intelligence.error} />
          ) : Object.keys(row(intelligence.data?.model_counts)).length === 0 ? (
            <Empty title="No registered models" />
          ) : (
            <ul className="activity-list">
              {Object.entries(row(intelligence.data?.model_counts)).map(
                ([family, count]) => (
                  <li key={family}>
                    <span>{family}</span>
                    <b>{scalar(count)}</b>
                  </li>
                ),
              )}
            </ul>
          )}
        </section>
      </section>
    </>
  );
}
