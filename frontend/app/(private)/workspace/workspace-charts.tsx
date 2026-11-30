"use client";

import { useState } from "react";
import {bookRequest} from "../books/book-request";
import {
  InteractiveAreaChart,
  DonutChart,
  ChartPoint,
  DonutSegment,
  formatMoney,
} from "../../analytics/charts";
import {
  ArrowUpRight,
  PieChart as PieIcon,
  BarChart3,
  ShieldCheck,
  PackageCheck,
  AlertTriangle,
} from "lucide-react";
import Link from "next/link";

export type WeeklyFigures = {start:string; end:string; sales:string; expenses:string; gross_profit:string; net_profit:string};

export function WorkspaceCharts({
  id,
  currency = "₹",
  financial,
  weeks,
  stockStats,
}: {
  id: number;
  currency?: string;
  financial: Record<string, string> | null;
  weeks: WeeklyFigures[];
  stockStats: { products: number; lowStock: number };
}) {
  const [activeView, setActiveView] = useState<"revenue" | "balances">("revenue");
  const [explanation,setExplanation]=useState(""),[loading,setLoading]=useState(false);
  async function explain(){
    setLoading(true);setExplanation("");
    try{const result=await bookRequest("/api/books/"+id+"/","explain/",{});setExplanation(result.answer);}
    catch(e){setExplanation(e instanceof Error?e.message:"Explanation unavailable.");}finally{setLoading(false);}
  }

  const grossVal = Math.max(0, Number(financial?.gross_profit ?? 0));

  const dates = new Intl.DateTimeFormat("en-IN",{day:"numeric",month:"short",timeZone:"UTC"});
  const chartPoints: ChartPoint[] = weeks.map(week=>({
    label: dates.format(new Date(week.start+"T00:00:00Z"))+" – "+dates.format(new Date(week.end+"T00:00:00Z")),
    value:Number(week.sales), formatted:formatMoney(week.sales,currency)
  }));

  // Asset allocation donut segments
  const donutSegments: DonutSegment[] = financial
    ? [
        {
          label: "Cash in hand",
          value: Math.max(0, Number(financial.cash ?? 0)),
          color: "#10b981",
          formatted: formatMoney(financial.cash, currency),
        },
        {
          label: "Bank balance",
          value: Math.max(0, Number(financial.bank ?? 0)),
          color: "#06b6d4",
          formatted: formatMoney(financial.bank, currency),
        },
        {
          label: "Stock value",
          value: Math.max(0, Number(financial.inventory_value ?? 0)),
          color: "#8b5cf6",
          formatted: formatMoney(financial.inventory_value, currency),
        },
        {
          label: "Receivables",
          value: Math.max(0, Number(financial.customer_dues ?? 0)),
          color: "#f59e0b",
          formatted: formatMoney(financial.customer_dues, currency),
        },
      ]
    : [];

  const liquidCash = financial
    ? Number(financial.cash ?? 0) + Number(financial.bank ?? 0)
    : 0;
  const payables = financial ? Number(financial.supplier_dues ?? 0) : 0;
  const netLiquidity = liquidCash - payables;

  const totalStock = Math.max(1, stockStats.products);
  const healthyStock = Math.max(0, totalStock - stockStats.lowStock);
  const stockHealthPct = Math.round((healthyStock / totalStock) * 100);

  return (
    <div className="workspace-analytics-section">
      {/* Chart Navigation Tabs */}
      <div className="analytics-tab-bar">
        <div className="analytics-tab-buttons">
          <button
            type="button"
            className={`analytics-tab-btn ${activeView === "revenue" ? "is-active" : ""}`}
            onClick={() => setActiveView("revenue")}
          >
            <BarChart3 size={15} />
            <span>Trading Momentum</span>
          </button>
          <button
            type="button"
            className={`analytics-tab-btn ${activeView === "balances" ? "is-active" : ""}`}
            onClick={() => setActiveView("balances")}
          >
            <PieIcon size={15} />
            <span>Asset Distribution</span>
          </button>
        </div>

        <Link
          href={`/books/${id}?view=Reports`}
          className="analytics-view-all-link"
        >
          <span>Reports Suite</span>
          <ArrowUpRight size={14} />
        </Link>
      </div>

      {/* Main Visuals Grid */}
      <details className="trend-explanation"><summary>Explain these figures</summary><p>Send four weekly sales, expense and profit totals to Gemini.</p><button disabled={loading} onClick={explain}>{loading?"Requesting explanation…":"Explain with Gemini"}</button>{explanation&&<p role="status">{explanation}</p>}</details>
      <div className="analytics-dual-grid">
        <div className="analytics-card chart-primary-card">
          {activeView === "revenue" ? (
            <InteractiveAreaChart
              data={chartPoints}
              height={240}
              currency={currency}
              accentColor="#10b981"
              title="Sales Momentum"
              subtitle="Net sales in each of the last four 7-day periods"
            />
          ) : (
            <div className="donut-panel-container">
              <div className="donut-panel-header">
                <h3 className="chart-title">Working Capital Distribution</h3>
                <p className="chart-subtitle">
                  Cash, bank, merchandise inventory and receivables
                </p>
              </div>
              <DonutChart
                segments={donutSegments}
                size={180}
                strokeWidth={22}
                currency={currency}
                centerTitle="Assets"
              />
            </div>
          )}
        </div>

        {/* Right Side: Key Ratios */}
        <div className="analytics-card liquidity-pulse-card">
          <div className="pulse-card-header">
            <div>
              <span className="pulse-card-kicker">Position</span>
              <h3 className="pulse-card-title">Cash & Stock Vitals</h3>
            </div>
            <span
              className={`pulse-status-badge ${
                netLiquidity >= 0 ? "is-healthy" : "is-warning"
              }`}
            >
              <ShieldCheck size={14} />
              {netLiquidity >= 0 ? "Positive Coverage" : "Review Due"}
            </span>
          </div>

          <div className="liquidity-stats-list">
            <div className="liquidity-item">
              <div className="liquidity-item-label">
                <span>Net liquidity</span>
                <small>Cash + Bank minus supplier dues</small>
              </div>
              <strong
                className={`liquidity-item-value ${
                  netLiquidity >= 0 ? "text-emerald" : "text-amber"
                }`}
              >
                {formatMoney(netLiquidity, currency)}
              </strong>
            </div>

            <div className="liquidity-item">
              <div className="liquidity-item-label">
                <span>Gross trading profit</span>
                <small>Current period gross</small>
              </div>
              <strong className="liquidity-item-value text-cyan">
                {formatMoney(grossVal, currency)}
              </strong>
            </div>

            {/* Stock Health Bar */}
            <div className="stock-health-container">
              <div className="stock-health-labels">
                <span className="flex-center gap-1">
                  <PackageCheck size={14} /> Stock health
                </span>
                <strong>{stockHealthPct}% safe</strong>
              </div>
              <div className="stock-health-bar">
                <div
                  className={`stock-health-fill ${
                    stockStats.lowStock > 0 ? "has-low-stock" : "optimal"
                  }`}
                  style={{ width: `${stockHealthPct}%` }}
                />
              </div>
              {stockStats.lowStock > 0 ? (
                <p className="stock-warning-note">
                  <AlertTriangle size={13} /> {stockStats.lowStock} item(s) need reordering
                </p>
              ) : (
                <p className="stock-safe-note">
                  All catalogue items adequately stocked
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
