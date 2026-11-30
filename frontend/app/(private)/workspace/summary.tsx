import { cookies } from "next/headers";
import Link from "next/link";
import {
  ArrowUpRight,
  CalendarDays,
  ChartColumnIncreasing,
  Coins,
  Package,
  ReceiptText,
  ShoppingBag,
  Wallet,
  Sparkles,
  ArrowRight,
} from "lucide-react";
import { MetricCard } from "../../analytics/metric-card";
import { formatMoney } from "../../analytics/format";
import { WorkspaceCharts, type WeeklyFigures } from "./workspace-charts";

type Figures = {
  weeks?: WeeklyFigures[];
  products: number;
  low_stock: number;
  date: string;
  month_start: string;
  currency: string | null;
  financial: Record<string, string> | null;
  health_score?: {
    score: number;
    grade: string;
    factors: { profitability: number; liquidity: number; receivables: number; inventory: number };
  } | null;
  expiring_batches?: { product: string; code: string; expiry: string; quantity: string; expired: boolean }[];
};

const balances = [
  ["Cash in hand", "cash", "Trial balance"],
  ["Bank accounts", "bank", "Trial balance"],
  ["Customer dues", "customer_dues", "Contacts"],
  ["Supplier dues", "supplier_dues", "Contacts"],
  ["Inventory value", "inventory_value", "Stock"],
];

export default async function Summary({ id }: { id: number }) {
  const cookieHeader = (await cookies()).toString();
  const { API_INTERNAL_URL } = await import("../../api-url");

  const response = await fetch(`${API_INTERNAL_URL}/api/books/${id}/overview/`, {
    cache: "no-store",
    headers: { cookie: cookieHeader },
  });

  if (!response.ok) {
    throw new Error("Could not load this business overview.");
  }

  const data: Figures = await response.json();
  const link = (tab: string) => `/books/${id}?view=${encodeURIComponent(tab)}`;

  let month = "Current Period";
  try {
    if (data.month_start) {
      month = new Intl.DateTimeFormat("en-IN", {
        month: "long",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(data.month_start + "T00:00:00Z"));
    }
  } catch {
    month = "Current Period";
  }

  const cur = data.currency ?? "₹";
  const money = (key: string) => formatMoney(data.financial?.[key], cur);

  const rawSales = Number(data.financial?.sales ?? 0);
  const rawGross = Number(data.financial?.gross_profit ?? 0);
  const rawExpenses = Number(data.financial?.expenses ?? 0);
  const rawNet = Number(data.financial?.net_profit ?? 0);

  const grossMarginPct =
    rawSales > 0 ? ((rawGross / rawSales) * 100).toFixed(1) : "0.0";
  const netMarginPct =
    rawSales > 0 ? ((rawNet / rawSales) * 100).toFixed(1) : "0.0";

  return (
    <div className="workspace-summary-wrapper">
      {data.financial && (
        <>
          <section className="trading-section">
            <div className="section-title modern-title-row">
              <div className="title-with-badge">
                <h2>Trading Summary</h2>
                <span className="live-pulse-badge">
                  <span className="pulse-ping" />
                  <span className="pulse-dot" />
                  Active
                </span>
              </div>
              <span className="period-pill">
                <CalendarDays size={14} />
                {month}
              </span>
            </div>

            <div className="metric-grid-enhanced">
              <MetricCard
                href={link("Reports")}
                label="Net sales"
                value={money("sales")}
                icon={<ShoppingBag size={18} />}
                trend="Trading volume"
                trendPositive={true}
                sparklineData={(data.weeks ?? []).map(week=>Number(week.sales))}
                sparklineColor="#10b981"
                color="emerald"
              />
              <MetricCard
                href={link("Reports")}
                label="Gross profit"
                value={money("gross_profit")}
                icon={<Coins size={18} />}
                trend={`${grossMarginPct}% margin`}
                trendPositive={Number(grossMarginPct) >= 20}
                sparklineData={(data.weeks ?? []).map(week=>Number(week.gross_profit))}
                sparklineColor="#06b6d4"
                color="blue"
              />
              <MetricCard
                href={link("Reports")}
                label="Operating expenses"
                value={money("expenses")}
                icon={<ReceiptText size={18} />}
                trend="Operational"
                trendPositive={true}
                sparklineData={(data.weeks ?? []).map(week=>Number(week.expenses))}
                sparklineColor="#f59e0b"
                color="amber"
              />
              <MetricCard
                href={link("Reports")}
                label="Net profit"
                value={money("net_profit")}
                icon={<ChartColumnIncreasing size={18} />}
                trend={`${netMarginPct}% net`}
                trendPositive={rawNet >= 0}
                sparklineData={(data.weeks ?? []).map(week=>Number(week.net_profit))}
                sparklineColor="#8b5cf6"
                color="purple"
              />
            </div>
          </section>

          {data.health_score && (
            <section className="detail-card-premium mt-3" aria-label="Business health score">
              <div className="detail-card-inner">
                <div className="section-title">
                  <div className="flex-center gap-2">
                    <div className="icon-badge-round emerald">
                      <Sparkles size={18} />
                    </div>
                    <h2>Business Health Score</h2>
                  </div>
                  <span className={data.health_score.score >= 60 ? "badge-healthy-stock" : "badge-low-stock-pulse"}>
                    {data.health_score.score}/100 · {data.health_score.grade}
                  </span>
                </div>
                <div className="catalogue-analytics-row mt-2">
                  <div className="cat-stat-card">
                    <span>Profitability</span>
                    <strong>{data.health_score.factors.profitability}/30</strong>
                  </div>
                  <div className="cat-stat-card">
                    <span>Liquidity</span>
                    <strong>{data.health_score.factors.liquidity}/30</strong>
                  </div>
                  <div className="cat-stat-card">
                    <span>Receivables &amp; Stock</span>
                    <strong>{data.health_score.factors.receivables + data.health_score.factors.inventory}/40</strong>
                  </div>
                </div>
              </div>
            </section>
          )}

          <WorkspaceCharts
            id={id}
            currency={cur}
            weeks={data.weeks ?? []}
            financial={data.financial}
            stockStats={{ products: data.products ?? 0, lowStock: data.low_stock ?? 0 }}
          />
        </>
      )}

      {/* Details Grid: Balances & Stock */}
      <div className="detail-grid-enhanced">
        {data.financial && (
          <section className="detail-card-premium">
            <div className="detail-card-inner">
              <div className="section-title">
                <div className="flex-center gap-2">
                  <div className="icon-badge-round emerald">
                    <Wallet size={18} />
                  </div>
                  <h2>Balances</h2>
                </div>
                <time dateTime={data.date} className="detail-timestamp">
                  {data.date}
                </time>
              </div>

              <dl className="balance-list-modern">
                {balances.map(([label, key, tab]) => (
                  <div key={key} className="balance-row-hover">
                    <dt>
                      <Link href={link(tab)} className="balance-link">
                        <span>{label}</span>
                        <ArrowRight size={13} className="hover-arrow" />
                      </Link>
                    </dt>
                    <dd>{money(key)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </section>
        )}

        <section className="detail-card-premium">
          <div className="detail-card-inner">
            <div className="section-title">
              <div className="flex-center gap-2">
                <div className="icon-badge-round cyan">
                  <Package size={18} />
                </div>
                <h2>Inventory</h2>
              </div>
              <Link className="text-action-pill" href={link("Stock")}>
                Catalogue <ArrowUpRight size={14} />
              </Link>
            </div>

            <dl className="stock-list-modern">
              <div className="stock-row-hover">
                <dt>Products in catalogue</dt>
                <dd>
                  <strong className="text-large">{data.products ?? 0}</strong>
                </dd>
              </div>
              <div className="stock-row-hover">
                <dt>At or below reorder level</dt>
                <dd>
                  {(data.low_stock ?? 0) > 0 ? (
                    <span className="badge-low-stock-pulse">
                      {data.low_stock} items low
                    </span>
                  ) : (
                    <span className="badge-healthy-stock">Adequate</span>
                  )}
                </dd>
              </div>
            </dl>

            <div className="inventory-card-footer">
              <Link href={link("Stock")} className="quick-stock-link">
                <Sparkles size={14} />
                <span>View catalogue & batches</span>
              </Link>
            </div>
          </div>
        </section>

        {(data.expiring_batches?.length ?? 0) > 0 && (
          <section className="detail-card-premium" aria-label="Expiring batches">
            <div className="detail-card-inner">
              <div className="section-title">
                <div className="flex-center gap-2">
                  <div className="icon-badge-round amber">
                    <CalendarDays size={18} />
                  </div>
                  <h2>Batch Expiry Alerts</h2>
                </div>
                <span className="badge-low-stock-pulse">{data.expiring_batches!.length} soon</span>
              </div>
              <dl className="stock-list-modern">
                {data.expiring_batches!.map((b, i) => (
                  <div key={i} className="stock-row-hover">
                    <dt>{b.product} ({b.code}) · {b.quantity} left</dt>
                    <dd>
                      <span className={b.expired ? "badge-low-stock-pulse" : "sku-badge"}>
                        {b.expired ? "Expired " : "Exp "} {b.expiry}
                      </span>
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
