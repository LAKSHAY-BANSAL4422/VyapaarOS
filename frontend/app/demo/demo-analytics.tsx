"use client";

import { useState } from "react";
import {
  InteractiveAreaChart,
  InteractiveBarChart,
  ChartPoint,
  formatMoney,
} from "../analytics/charts";
import { MetricCard } from "../analytics/metric-card";
import {
  ShoppingBag,
  Coins,
  Wallet,
  BarChart3,
  LineChart,
  Sparkles,
  ArrowRight,
} from "lucide-react";
import Link from "next/link";

type Sale = { date: string; amount: string };

export function DemoAnalytics({
  sales = [],
  outstanding = "0",
}: {
  sales: Sale[];
  outstanding: string;
}) {
  const [chartMode, setChartMode] = useState<"area" | "bar">("area");

  const safeSales = Array.isArray(sales) ? sales : [];
  const totalSales = safeSales.reduce((acc, s) => acc + (Number(s.amount) || 0), 0);
  const avgSales = safeSales.length > 0 ? totalSales / safeSales.length : 0;
  const maxSale = safeSales.length > 0 ? Math.max(...safeSales.map((s) => Number(s.amount) || 0)) : 0;
  const bestDay = safeSales.find((s) => Number(s.amount) === maxSale);

  const chartData: ChartPoint[] = safeSales.map((s) => {
    const val = Number(s.amount) || 0;
    const label = s.date.slice(5); // e.g. "11-28"
    return {
      label,
      value: val,
      formatted: formatMoney(val, "₹"),
    };
  });

  const sparklineData = safeSales.map(s=>Number(s.amount));

  return (
    <div className="demo-analytics-wrapper">
      {/* Metric Cards Row */}
      <div className="metric-grid-enhanced mb-4">
        <MetricCard
          label="Weekly Sales Total"
          value={formatMoney(totalSales, "₹")}
          icon={<ShoppingBag size={18} />}
          trend="Trading velocity"
          trendPositive={true}
          sparklineData={sparklineData}
          sparklineColor="#10b981"
          color="emerald"
        />
        <MetricCard
          label="Daily Average"
          value={formatMoney(avgSales, "₹")}
          icon={<Coins size={18} />}
          trend="Store tempo"
          trendPositive={true}
          sparklineColor="#06b6d4"
          color="blue"
        />
        <MetricCard
          label="Customer Dues"
          value={formatMoney(outstanding, "₹")}
          icon={<Wallet size={18} />}
          trend="Receivables"
          trendPositive={false}
          sparklineColor="#f59e0b"
          color="amber"
        />
      </div>

      {/* Main Interactive Chart Card */}
      <div className="analytics-card">
        <div className="graph-card-header-bar">
          <div>
            <div className="flex-center gap-2 mb-1">
              <span className="live-pulse-badge">
                <span className="pulse-ping" />
                <span className="pulse-dot" />
                Store Feed
              </span>
              {bestDay && (
                <span className="peak-day-badge">
                  <Sparkles size={12} />
                  Peak day: {bestDay.date} ({formatMoney(bestDay.amount, "₹")})
                </span>
              )}
            </div>
            <h2 className="text-xl font-bold">Weekly Sales Analytics</h2>
          </div>

          <div className="chart-view-toggle">
            <button
              type="button"
              className={`toggle-btn ${chartMode === "area" ? "active" : ""}`}
              onClick={() => setChartMode("area")}
            >
              <LineChart size={14} />
              <span>Curve</span>
            </button>
            <button
              type="button"
              className={`toggle-btn ${chartMode === "bar" ? "active" : ""}`}
              onClick={() => setChartMode("bar")}
            >
              <BarChart3 size={14} />
              <span>Bars</span>
            </button>
          </div>
        </div>

        {chartMode === "area" ? (
          <InteractiveAreaChart
            data={chartData}
            height={240}
            currency="₹"
            accentColor="#10b981"
            subtitle="Recorded sales timeline"
          />
        ) : (
          <InteractiveBarChart
            data={chartData}
            height={240}
            currency="₹"
            accentColor="#10b981"
            subtitle="Day-by-day sales volume"
          />
        )}

        <div className="demo-chart-footer mt-3">
          <Link href="/register" className="button modern-btn-emerald">
            <span>Create Your Workspace</span>
            <ArrowRight size={15} />
          </Link>
        </div>
      </div>
    </div>
  );
}
