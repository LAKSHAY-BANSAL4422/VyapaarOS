"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import {
  InteractiveAreaChart,
  InteractiveBarChart,
  SegmentedRiskGauge,
  ChartPoint,
  formatMoney,
} from "../../../analytics/charts";
import {
  TrendingUp,
  TrendingDown,
  BarChart3,
  LineChart,
  SlidersHorizontal,
  ShieldCheck,
  AlertCircle,
  Volume2,
  Calendar,
  Sparkles,
  ArrowRight,
  Download,
  Package,
  Clock,
  Coins,
  Scale,
} from "lucide-react";

type Report = {
  start: string;
  end: string;
  sales: string;
  cost: string;
  expenses: string;
  profit: string;
  gross_profit: string;
  scenario: { profit: string; change: string; sales: string; expenses: string };
  cash_forecast: {
    start: string;
    end: string;
    weekly_net: string;
    closing: string;
    last_estimate: string;
    last_actual: string;
    last_error: string;
  } | null;
  assets: string;
  liabilities: string;
  equity: string;
  inflow: string;
  outflow: string;
  months: { month: string; sales: string }[];
  output: string;
  input_recorded: string;
  recalculated: string;
  posting_difference: string;
  reported_difference: string | null;
  sale_count: number;
  unusual_sales: number[];
  anomalies?: { type: string; severity: string; title: string; detail: string }[];
  predictive?: {
    next_month_revenue: string;
    next_month_expenses: string;
    projected_net_profit: string;
    trend: string;
    top_demand: { name: string; weekly_units: string; projected_30d: number }[];
  };
  forecast: string | null;
  crm_insights?: { id: number; name: string; phone: string; orders: number; revenue: string; last_purchase: string }[];
  supplier_performance?: { id: number; name: string; total_orders: number; received_orders: number; fill_rate: number; avg_lead_days: number | null; total_spend: string }[];
  dead_stock?: { id: number; name: string; sku: string; quantity: string; unit: string; stock_value: string }[];
  low_stock: string[];
  today: string;
  today_sales: string;
  today_cash_change: string;
  overdue: {
    id: number;
    party: string;
    amount: string;
    days: number;
    account: string;
  }[];
  aging: Record<string, string>;
  stock_plan: {
    name: string;
    weekly_units: string;
    suggested_units: string;
    margin: string;
  }[];
};

const dateFormat = new Intl.DateTimeFormat("en-IN",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
const formatDate = (iso:string) => dateFormat.format(new Date(iso+"T00:00:00Z"));

export default function Reports({
  id,
  currency,
  language,
}: {
  id: number;
  currency: string | null;
  language?: string;
}) {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const filters=useRef<HTMLDetailsElement>(null);
  const [chartType, setChartType] = useState<"bar" | "area">("bar");
  const [speaking, setSpeaking] = useState(false);
  const [briefingLang, setBriefingLang] = useState<"en-IN" | "hi-IN">(
    /hindi|हिन्दी|hinglish/i.test(language ?? "") ? "hi-IN" : "en-IN"
  );
  const [advice, setAdvice] = useState("");
  const [adviceBusy, setAdviceBusy] = useState(false);
  const [loanAmount, setLoanAmount] = useState("200000");
  const [loanRate, setLoanRate] = useState("12");
  const [loanMonths, setLoanMonths] = useState("24");

  const cur = currency ?? "₹";

  useEffect(() => {
    const abort = new AbortController();
    setError("");
    setReport(null);
    fetch("/api/books/" + id + "/reports/?" + query, {
      cache: "no-store",
      signal: abort.signal,
    })
      .then(async (r) => {
        const value = await r.json();
        if (!r.ok) throw new Error(Object.values(value).flat().join(" "));
        setReport(value);
      })
      .catch((e) => {
        if (!abort.signal.aborted) setError(e.message);
      });
    return () => abort.abort();
  }, [id, query]);

  function filter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [k, v] of new FormData(e.currentTarget)) {
      if (v) params.set(k, String(v));
    }
    setQuery(params.toString());
    if(filters.current){filters.current.open=false;filters.current.querySelector("summary")?.focus();}
  }

  function briefingText(data: Report) {
    if (briefingLang === "hi-IN") {
      return `आज की शुद्ध बिक्री ${formatMoney(data.today_sales, cur)} है। नकद और बैंक बदलाव ${formatMoney(data.today_cash_change, cur)}। ${data.overdue?.length ?? 0} अतिदेय दस्तावेज़, और ${data.low_stock?.length ?? 0} उत्पाद रीऑर्डर स्तर पर या नीचे हैं।`;
    }
    return `Today's sales are ${formatMoney(data.today_sales, cur)}. Cash movement is ${formatMoney(data.today_cash_change, cur)}. ${data.overdue?.length ?? 0} overdue documents, and ${data.low_stock?.length ?? 0} products at or below reorder level.`;
  }

  function readBriefingAloud() {
    if (!report || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(briefingText(report));
    utterance.lang = briefingLang;
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utterance);
  }

  async function requestGrowthAdvice() {
    setAdviceBusy(true);
    setAdvice("");
    try {
      const { csrf } = await (await fetch("/api/session/", { cache: "no-store" })).json();
      const response = await fetch("/api/books/" + id + "/explain/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify({ mode: "growth" }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(Object.values(body).flat().join(" "));
      setAdvice(body.answer);
    } catch (e) {
      setAdvice(e instanceof Error ? e.message : "Recommendations unavailable.");
    } finally {
      setAdviceBusy(false);
    }
  }

  // Monthly sales points
  const monthChartPoints: ChartPoint[] =
    (report?.months ?? []).map((m) => {
      const val = Number(m.sales) || 0;
      return {
        label: m.month,
        value: val,
        formatted: formatMoney(val, cur),
      };
    });

  const agingColors: Record<string, string> = {
    Current: "#10b981",
    "1–30 days": "#06b6d4",
    "31–60 days": "#f59e0b",
    "61–90 days": "#f97316",
    "Over 90 days": "#ef4444",
  };

  const agingSegments = report?.aging
    ? Object.entries(report.aging).map(([label, val]) => ({
        label,
        value: Math.max(0, Number(val) || 0),
        color: agingColors[label] ?? "#64748b",
      }))
    : [];

  const totalAssets = Math.max(0, Number(report?.assets) || 0);
  const totalLiabilities = Math.max(0, Number(report?.liabilities) || 0);
  const totalEquity = Math.max(0, Number(report?.equity) || 0);
  const balanceSum = totalAssets + totalLiabilities + totalEquity || 1;

  const inflowVal = Math.max(0, Number(report?.inflow) || 0);
  const outflowVal = Math.max(0, Number(report?.outflow) || 0);
  const netCashFlow = inflowVal - outflowVal;

  return (
    <div className="reports-suite-container">
      <section className="report-masthead">
        <div className="report-heading">
          <span className="report-mark"><BarChart3 size={23}/></span>
          <div><h2>Reports &amp; Analytics</h2>
            <p>{report ? <><Calendar size={14}/>{formatDate(report.start)} – {formatDate(report.end)}</> :
              error ? "Period unavailable" : "Loading accounting period…"}</p></div>
        </div>
        <details className="report-filters" ref={filters}>
          <summary><SlidersHorizontal size={16}/> Report settings</summary>
          <form onSubmit={filter}>
            <fieldset><legend>Accounting period</legend><div className="report-fields">
              <label>From date<input type="date" name="start"/></label>
              <label>Through date<input type="date" name="end"/></label>
              <label>Reported output GST (optional)<input type="number" name="reported_output" step=".01" placeholder="0.00"/></label>
            </div></fieldset>
            <details className="report-scenario"><summary>Model a price or expense change</summary>
              <div className="report-fields"><label>Change in selling prices (%)<input type="number" step=".01" min="-100" max="100" name="price_change" defaultValue="0"/></label>
              <label>Change in operating expenses (%)<input type="number" step=".01" min="-100" max="100" name="expense_change" defaultValue="0"/></label></div>
            </details>
            <button className="button">Apply period</button>
          </form>
        </details>
        {error && <p className="report-error" role="alert"><AlertCircle size={16}/>{error}</p>}
      </section>

      {report && (
        <div className="reports-analytics-grid">
          {/* Monthly Sales Graph */}
          {monthChartPoints.length > 0 && (
            <div className="analytics-graph-card">
              <div className="graph-card-header-bar">
                <div>
                  <span className="section-kicker">Revenue</span>
                  <h2>Monthly Sales</h2>
                </div>
                <div className="chart-view-toggle">
                  <button
                    type="button"
                    className={`toggle-btn ${chartType === "bar" ? "active" : ""}`}
                    onClick={() => setChartType("bar")}
                  >
                    <BarChart3 size={15} />
                    <span>Bar</span>
                  </button>
                  <button
                    type="button"
                    className={`toggle-btn ${chartType === "area" ? "active" : ""}`}
                    onClick={() => setChartType("area")}
                  >
                    <LineChart size={15} />
                    <span>Curve</span>
                  </button>
                </div>
              </div>

              {chartType === "bar" ? (
                <InteractiveBarChart
                  data={monthChartPoints}
                  height={220}
                  currency={cur}
                  accentColor="#10b981"
                  subtitle={`${monthChartPoints.length} period(s) recorded`}
                />
              ) : (
                <InteractiveAreaChart
                  data={monthChartPoints}
                  height={220}
                  currency={cur}
                  accentColor="#10b981"
                  subtitle={`${monthChartPoints.length} period(s) recorded`}
                />
              )}
            </div>
          )}

          {/* Profit & Loss */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div>
                <p className="period-badge-sub">
                  {report.start} – {report.end}
                </p>
                <h2>Profit and loss</h2>
              </div>
              <a
                className="download-pill-link"
                href={`/api/books/${id}/reports/?format_type=csv&${query}`}
              >
                <Download size={14} />
                <span>Download general ledger CSV</span>
              </a>
            </div>

            <div className="pnl-stat-cards-grid">
              <div className="pnl-stat-box highlight-emerald">
                <span className="pnl-box-label">Net Sales</span>
                <strong className="pnl-box-val">
                  {formatMoney(report.sales, cur)}
                </strong>
              </div>
              <div className="pnl-stat-box">
                <span className="pnl-box-label">Cost of Sales</span>
                <strong className="pnl-box-val">
                  {formatMoney(report.cost, cur)}
                </strong>
              </div>
              <div className="pnl-stat-box highlight-cyan">
                <span className="pnl-box-label">Gross Profit</span>
                <strong className="pnl-box-val">
                  {formatMoney(report.gross_profit, cur)}
                </strong>
                <span className="margin-tag">
                  {Number(report.sales) > 0
                    ? (
                        (Number(report.gross_profit) /
                          Number(report.sales)) *
                        100
                      ).toFixed(1)
                    : 0}
                  %
                </span>
              </div>
              <div className="pnl-stat-box">
                <span className="pnl-box-label">Operating Expenses</span>
                <strong className="pnl-box-val">
                  {formatMoney(report.expenses, cur)}
                </strong>
              </div>
              <div className="pnl-stat-box highlight-purple full-width">
                <span className="pnl-box-label">Net Profit</span>
                <strong className="pnl-box-val text-large">
                  {formatMoney(report.profit, cur)}
                </strong>
              </div>
            </div>
          </article>

          {/* Profit Scenario / What-If */}
          {report.scenario && (
            <article className="profile-card-modern">
              <div className="reports-card-header">
                <div className="flex-center gap-2">
                  <div className="icon-badge-round purple">
                    <SlidersHorizontal size={18} />
                  </div>
                  <div>
                    <h2>Profit scenario</h2>
                    <p className="subtext">
                      Holds quantities sold and cost of goods constant
                    </p>
                  </div>
                </div>
              </div>

              <div className="scenario-comparison-widget">
                <div className="scenario-comparison-bars">
                  <div className="scenario-col recorded">
                    <span className="col-label">Recorded Profit</span>
                    <strong className="col-val">
                      {formatMoney(report.profit, cur)}
                    </strong>
                    <div
                      className="bar-pillar recorded-pillar"
                      style={{ height: "80px" }}
                    />
                  </div>

                  <div className="scenario-vs-badge">VS</div>

                  <div className="scenario-col projected">
                    <span className="col-label">Projected Profit</span>
                    <strong className="col-val text-purple">
                      {formatMoney(report.scenario.profit, cur)}
                    </strong>
                    <div
                      className="bar-pillar projected-pillar"
                      style={{
                        height: `${Math.min(
                          120,
                          Math.max(
                            25,
                            80 *
                              (Math.abs(Number(report.scenario.profit) || 1) /
                                Math.max(1, Math.abs(Number(report.profit) || 1)))
                          )
                        )}px`,
                      }}
                    />
                  </div>
                </div>

                <div className="scenario-delta-badge">
                  {Number(report.scenario.change) >= 0 ? (
                    <span className="delta-positive flex-center gap-1">
                      <TrendingUp size={15} /> +
                      {formatMoney(report.scenario.change, cur)} Projected Gain
                    </span>
                  ) : (
                    <span className="delta-negative flex-center gap-1">
                      <TrendingDown size={15} />{" "}
                      {formatMoney(report.scenario.change, cur)} Variance
                    </span>
                  )}
                </div>

                <div className="scenario-subgrid">
                  <div>
                    <span>Projected Sales: </span>
                    <strong>{formatMoney(report.scenario.sales, cur)}</strong>
                  </div>
                  <div>
                    <span>Projected Expenses: </span>
                    <strong>{formatMoney(report.scenario.expenses, cur)}</strong>
                  </div>
                </div>
              </div>
            </article>
          )}

          {/* Cash Flow Forecast */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round cyan">
                  <TrendingUp size={18} />
                </div>
                <div>
                  <h2>Cash flow forecast</h2>
                  <p className="subtext">
                    Mean weekly cash and bank movement over the previous 28 days
                  </p>
                </div>
              </div>
            </div>

            {report.cash_forecast ? (
              <div className="cash-forecast-display">
                <div className="forecast-banner">
                  <div className="forecast-stat">
                    <span>Window</span>
                    <strong>
                      {report.cash_forecast.start} → {report.cash_forecast.end}
                    </strong>
                  </div>
                  <div className="forecast-stat highlight">
                    <span>Estimated Weekly Net</span>
                    <strong className="text-cyan text-large">
                      {formatMoney(report.cash_forecast.weekly_net, cur)}
                    </strong>
                  </div>
                  <div className="forecast-stat">
                    <span>Estimated Closing Balance</span>
                    <strong className="text-emerald">
                      {formatMoney(report.cash_forecast.closing, cur)}
                    </strong>
                  </div>
                </div>

                <details className="forecast-holdout-details">
                  <summary className="holdout-summary">
                    <ShieldCheck size={14} />
                    <span>How the previous estimate performed</span>
                  </summary>
                  <div className="holdout-content">
                    <p>
                      The first three weeks projected{" "}
                      <strong>
                        {formatMoney(report.cash_forecast.last_estimate, cur)}
                      </strong>{" "}
                      for week four. Recorded movement was{" "}
                      <strong>
                        {formatMoney(report.cash_forecast.last_actual, cur)}
                      </strong>
                      , an absolute difference of{" "}
                      <strong>
                        {formatMoney(report.cash_forecast.last_error, cur)}
                      </strong>
                      .
                    </p>
                  </div>
                </details>
              </div>
            ) : (
              <p className="notice-subtle">
                Choose a period ending on or before today with at least 28 days of
                recorded cash or bank history.
              </p>
            )}
          </article>

          {/* Inflow vs Outflow */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round emerald">
                  <Coins size={18} />
                </div>
                <div>
                  <h2>Cash Flow (Period Inflow vs Outflow)</h2>
                  <p className="subtext">Deposits vs disbursements</p>
                </div>
              </div>
            </div>

            <div className="inflow-outflow-visual">
              <div className="flow-columns">
                <div className="flow-card inflow">
                  <span className="flow-label">Period cash inflow</span>
                  <strong className="flow-val text-emerald">
                    +{formatMoney(inflowVal, cur)}
                  </strong>
                </div>
                <div className="flow-card outflow">
                  <span className="flow-label">Period cash outflow</span>
                  <strong className="flow-val text-amber">
                    -{formatMoney(outflowVal, cur)}
                  </strong>
                </div>
                <div className="flow-card net">
                  <span className="flow-label">Net cash movement</span>
                  <strong
                    className={`flow-val ${
                      netCashFlow >= 0 ? "text-emerald" : "text-amber"
                    }`}
                  >
                    {netCashFlow >= 0 ? "+" : ""}
                    {formatMoney(netCashFlow, cur)}
                  </strong>
                </div>
              </div>

              <div className="flow-stacked-bar">
                <div
                  className="flow-bar-fill-in"
                  style={{
                    width: `${(inflowVal / Math.max(1, inflowVal + outflowVal)) * 100}%`,
                  }}
                />
                <div
                  className="flow-bar-fill-out"
                  style={{
                    width: `${(outflowVal / Math.max(1, inflowVal + outflowVal)) * 100}%`,
                  }}
                />
              </div>
            </div>
          </article>

          {/* Credit Ageing */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round amber">
                  <Clock size={18} />
                </div>
                <div>
                  <h2>Credit ageing</h2>
                  <p className="subtext">Outstanding receivables breakdown</p>
                </div>
              </div>
            </div>

            <SegmentedRiskGauge
              segments={agingSegments}
              currency={cur}
              title="Receivables Aging Profile"
            />

            {(report.overdue ?? []).length > 0 && (
              <div className="overdue-records-wrap mt-3">
                <h4>Overdue accounts</h4>
                <ul className="modern-book-list">
                  {report.overdue.map((r) => (
                    <li key={r.id} className="overdue-item-row">
                      <div className="overdue-party">
                        <strong>{r.party}</strong>
                        <span className="overdue-doc-tag">
                          #{r.id} · {r.account}
                        </span>
                      </div>
                      <div className="overdue-amount-pill">
                        <span className="overdue-days-badge">
                          {r.days}d overdue
                        </span>
                        <strong className="overdue-figure">
                          {formatMoney(r.amount, cur)}
                        </strong>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </article>

          {/* Financial Position */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round purple">
                  <Scale size={18} />
                </div>
                <div>
                  <h2>Financial position</h2>
                  <p className="subtext">Balances through {report.end}</p>
                </div>
              </div>
            </div>

            <div className="balance-sheet-proportions">
              <div className="sheet-proportion-bar">
                <div
                  className="sheet-bar-assets"
                  style={{ width: `${(totalAssets / balanceSum) * 100}%` }}
                />
                <div
                  className="sheet-bar-liabilities"
                  style={{ width: `${(totalLiabilities / balanceSum) * 100}%` }}
                />
                <div
                  className="sheet-bar-equity"
                  style={{ width: `${(totalEquity / balanceSum) * 100}%` }}
                />
              </div>
              <div className="sheet-legend-row">
                <div className="sheet-legend-chip">
                  <span className="legend-swatch assets" />
                  <span>Assets: </span>
                  <strong>{formatMoney(totalAssets, cur)}</strong>
                </div>
                <div className="sheet-legend-chip">
                  <span className="legend-swatch liabilities" />
                  <span>Liabilities: </span>
                  <strong>{formatMoney(totalLiabilities, cur)}</strong>
                </div>
                <div className="sheet-legend-chip">
                  <span className="legend-swatch equity" />
                  <span>Equity: </span>
                  <strong>{formatMoney(totalEquity, cur)}</strong>
                </div>
              </div>
            </div>
          </article>

          {/* Stock Planning */}
          {(report.stock_plan ?? []).length > 0 && (
            <article className="profile-card-modern">
              <div className="reports-card-header">
                <div className="flex-center gap-2">
                  <div className="icon-badge-round emerald">
                    <Package size={18} />
                  </div>
                  <div>
                    <h2>Stock planning</h2>
                    <p className="subtext">
                      Suggested units cover 1 week sales + reorder level
                    </p>
                  </div>
                </div>
              </div>

              <div className="stock-plan-cards-grid">
                {report.stock_plan.map((p) => (
                  <div key={p.name} className="stock-plan-item-card">
                    <div className="stock-plan-top">
                      <strong className="stock-item-name">{p.name}</strong>
                      <span className="stock-margin-badge">
                        Margin: {formatMoney(p.margin, cur)}
                      </span>
                    </div>
                    <div className="stock-plan-metrics-row">
                      <div>
                        <small>Velocity</small>
                        <p>{p.weekly_units} units/wk</p>
                      </div>
                      <div>
                        <small>Suggested restock</small>
                        <p className="text-emerald font-bold">
                          {p.suggested_units}
                        </p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </article>
          )}

          {/* Daily Briefing */}
          <article className="profile-card-modern briefing-card-highlight">
            <div className="briefing-content-row">
              <div className="briefing-info">
                <div className="flex-center gap-2 mb-2">
                  <span className="live-pulse-badge">
                    <span className="pulse-ping" />
                    <span className="pulse-dot" />
                    Daily Briefing
                  </span>
                  <time className="briefing-time">{report.today}</time>
                </div>
                <h3 className="briefing-headline">
                  {briefingLang === "hi-IN" ? (
                    <>शुद्ध बिक्री {formatMoney(report.today_sales, cur)} · बदलाव {formatMoney(report.today_cash_change, cur)}</>
                  ) : (
                    <>Net sales {formatMoney(report.today_sales, cur)} · Movement {formatMoney(report.today_cash_change, cur)}</>
                  )}
                </h3>
                <p className="briefing-details">
                  {briefingText(report)}
                </p>
                {report.forecast && (
                  <p className="forecast-sales-note mt-1">
                    {briefingLang === "hi-IN" ? "अगले सप्ताह की अनुमानित शुद्ध बिक्री: " : "Next week projected net sales: "}
                    <strong>{formatMoney(report.forecast, cur)}</strong>
                    {briefingLang === "hi-IN" ? " (पिछले 28 दिनों का औसत)।" : " (prior 28-day average)."}
                  </p>
                )}
                {(report.unusual_sales ?? []).length > 0 && (
                  <p className="unusual-sales-alert mt-1">
                    Sales outside 5 MAD:{" "}
                    {report.unusual_sales.map((n) => `#${n}`).join(", ")}.
                  </p>
                )}
              </div>

              <div className="briefing-speaker-cta">
                <label className="briefing-lang-select">
                  <span>Language</span>
                  <select
                    aria-label="Briefing language"
                    value={briefingLang}
                    onChange={(e) => setBriefingLang(e.target.value as "en-IN" | "hi-IN")}
                  >
                    <option value="en-IN">English</option>
                    <option value="hi-IN">हिन्दी</option>
                  </select>
                </label>
                {"speechSynthesis" in window && (
                  <button
                    type="button"
                    className="briefing-audio-btn"
                    onClick={readBriefingAloud}
                    disabled={speaking}
                  >
                    <Volume2 size={18} />
                    <span>{speaking ? "Speaking..." : briefingLang === "hi-IN" ? "ब्रीफिंग सुनें" : "Read briefing aloud"}</span>
                  </button>
                )}
              </div>
            </div>
            <details className="trend-explanation">
              <summary>AI Growth Advisor (Gemini)</summary>
              <p>Send weekly sales, reorder velocity and today&apos;s summary to Gemini for growth recommendations.</p>
              <button type="button" disabled={adviceBusy} onClick={requestGrowthAdvice}>
                {adviceBusy ? "Requesting advice…" : "Get growth recommendations with Gemini"}
              </button>
              {advice && (() => {
                const items = advice
                  .split(/\n+|(?=\d+[.)]\s+)/)
                  .map((s) => s.replace(/^(?:\d+[.)]|•|-|\*)\s*/, "").trim())
                  .filter(Boolean);
                return items.length > 1 ? (
                  <ul className="advice-list" role="status">
                    {items.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                ) : (
                  <p role="status">{advice}</p>
                );
              })()}
            </details>
          </article>

          {/* GST Verification */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round emerald">
                  <ShieldCheck size={18} />
                </div>
                <div>
                  <h2>GST verification</h2>
                  <p className="subtext">
                    Domestic goods · recorded rates and supply treatment · domestic-v1
                  </p>
                </div>
              </div>

              <div className="actions-gst-download">
                {["outward", "inward"].map((side) => (
                  <a
                    key={side}
                    className="download-pill-link"
                    href={`/api/books/${id}/reports/?format_type=gst-${side}&${query}`}
                  >
                    <Download size={13} />
                    <span>Download {side} register CSV</span>
                  </a>
                ))}
              </div>
            </div>

            <dl className="gst-audit-dl">
              {[
                ["Posted output GST", report.output],
                ["Recalculated from sales lines", report.recalculated],
                ["Posting difference", report.posting_difference],
                ["Purchase GST awaiting ITC review", report.input_recorded],
                ...(report.reported_difference === null
                  ? []
                  : [["Reported minus recalculated", report.reported_difference]]),
              ].map(([k, v]) => (
                <div key={k} className="gst-audit-row">
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>

            <p className="notice-subtle">
              Totals cover entries recorded here. Check classification, place of
              supply and credit eligibility before filing.
            </p>
          </article>

          {/* Government Assistance */}
          <article className="profile-card-modern">
            <div className="reports-card-header">
              <h2>Government assistance</h2>
              <p className="subtext">
                Check eligibility and application details with the administering programme.
              </p>
            </div>
            <ul className="modern-book-list">
              <li>
                <a
                  href="https://www.myscheme.gov.in/"
                  target="_blank"
                  rel="noreferrer"
                  className="scheme-link-item"
                >
                  <span>Find schemes by eligibility on myScheme</span>
                  <ArrowRight size={14} />
                </a>
              </li>
              <li>
                <a
                  href="https://www.kviconline.gov.in/pmegpeportal/pmegphome/index.jsp"
                  target="_blank"
                  rel="noreferrer"
                  className="scheme-link-item"
                >
                  <span>PMEGP employment generation programme</span>
                  <ArrowRight size={14} />
                </a>
              </li>
              <li>
                <a
                  href="https://udyamregistration.gov.in/"
                  target="_blank"
                  rel="noreferrer"
                  className="scheme-link-item"
                >
                  <span>Udyam MSME registration</span>
                  <ArrowRight size={14} />
                </a>
              </li>
            </ul>
          </article>

          {report.predictive && (
            <article className="profile-card-modern">
              <div className="reports-card-header">
                <div className="flex-center gap-2">
                  <div className="icon-badge-round purple">
                    <TrendingUp size={18} />
                  </div>
                  <h2>Predictive Analytics (Next 30 Days)</h2>
                </div>
                <span className="sku-badge">Trend: {report.predictive.trend}</span>
              </div>
              <div className="catalogue-analytics-row mt-2">
                <div className="cat-stat-card">
                  <span>Projected Revenue</span>
                  <strong>{formatMoney(report.predictive.next_month_revenue, cur)}</strong>
                </div>
                <div className="cat-stat-card">
                  <span>Projected Expenses</span>
                  <strong>{formatMoney(report.predictive.next_month_expenses, cur)}</strong>
                </div>
                <div className="cat-stat-card">
                  <span>Projected Net Profit</span>
                  <strong>{formatMoney(report.predictive.projected_net_profit, cur)}</strong>
                </div>
              </div>
              {report.predictive.top_demand.length > 0 && (
                <ul className="modern-book-list mt-2">
                  {report.predictive.top_demand.map((item) => (
                    <li key={item.name} className="overdue-item-row">
                      <span><strong>{item.name}</strong> · {item.weekly_units} units/wk</span>
                      <span className="sku-badge">Est. 30d demand: {item.projected_30d}</span>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          )}

          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round amber">
                  <AlertCircle size={18} />
                </div>
                <h2>Financial Anomaly Detection</h2>
              </div>
              <span className={(report.anomalies ?? []).length > 0 ? "low-stock-warning-badge" : "sku-badge"}>
                {(report.anomalies ?? []).length > 0 ? `${report.anomalies!.length} flagged` : "No anomalies"}
              </span>
            </div>
            {(report.anomalies ?? []).length > 0 ? (
              <ul className="modern-book-list mt-2">
                {report.anomalies!.map((a, idx) => (
                  <li key={idx} className="overdue-item-row">
                    <div>
                      <strong>{a.title}</strong>
                      <div className="subtext">{a.detail}</div>
                    </div>
                    <span className="overdue-days-badge">{a.severity}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="subtext mt-2">No duplicate amounts, invoice sequence gaps, expense spikes, or 5× MAD sale outliers detected in this period.</p>
            )}
          </article>

          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round emerald">
                  <Coins size={18} />
                </div>
                <h2>CRM Insights · Top Customers</h2>
              </div>
              <span className="sku-badge">{(report.crm_insights ?? []).length} active</span>
            </div>
            {(report.crm_insights ?? []).length > 0 ? (
              <ul className="modern-book-list mt-2">
                {report.crm_insights!.map((c) => (
                  <li key={c.id} className="overdue-item-row">
                    <div>
                      <strong>{c.name}</strong>
                      <div className="subtext">{c.orders} order(s) · Last purchase {c.last_purchase}</div>
                    </div>
                    <strong>{formatMoney(c.revenue, cur)}</strong>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="subtext mt-2">Record customer-linked sales to track top buyers and purchase recency.</p>
            )}
          </article>

          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round blue">
                  <Package size={18} />
                </div>
                <h2>Supplier Performance &amp; Dead Stock</h2>
              </div>
              <span className={(report.dead_stock ?? []).length > 0 ? "low-stock-warning-badge" : "sku-badge"}>
                {(report.dead_stock ?? []).length} dead stock
              </span>
            </div>
            {(report.supplier_performance ?? []).length > 0 ? (
              <ul className="modern-book-list mt-2">
                {report.supplier_performance!.map((s) => (
                  <li key={s.id} className="overdue-item-row">
                    <div>
                      <strong>{s.name}</strong>
                      <div className="subtext">
                        Fill rate {s.fill_rate}% ({s.received_orders}/{s.total_orders})
                        {s.avg_lead_days !== null ? ` · Avg lead ${s.avg_lead_days}d` : ""}
                      </div>
                    </div>
                    <strong>{formatMoney(s.total_spend, cur)}</strong>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="subtext mt-2">No purchase orders recorded yet.</p>
            )}
            {(report.dead_stock ?? []).length > 0 && (
              <>
                <h3 className="mt-3">Dead Stock (0 sales in 30 days)</h3>
                <ul className="modern-book-list mt-1">
                  {report.dead_stock!.map((d) => (
                    <li key={d.id} className="overdue-item-row">
                      <span><strong>{d.name}</strong> ({d.sku}) · {d.quantity} {d.unit}</span>
                      <span className="sku-badge">{formatMoney(d.stock_value, cur)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </article>

          <article className="profile-card-modern">
            <div className="reports-card-header">
              <div className="flex-center gap-2">
                <div className="icon-badge-round emerald">
                  <Scale size={18} />
                </div>
                <div>
                  <h2>MSME Loan EMI &amp; Udyam Guide</h2>
                  <p className="subtext">Calculate loan EMI &amp; check Udyam / MUDRA eligibility</p>
                </div>
              </div>
              <a
                className="download-pill-link"
                href="https://udyamregistration.gov.in/"
                target="_blank"
                rel="noreferrer"
              >
                Official Udyam Portal
              </a>
            </div>
            {(() => {
              const p = Math.max(0, Number(loanAmount) || 0);
              const annual = Math.max(0, Number(loanRate) || 0);
              const n = Math.max(1, Math.min(600, Math.round(Number(loanMonths) || 1)));
              const r = annual / 1200;
              const emi = r === 0 ? p / n : (p * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1);
              const total = emi * n;
              const interest = Math.max(0, total - p);
              return (
                <>
                  <div className="report-fields mt-2">
                    <label>
                      Loan Amount ({cur})
                      <input type="number" min="1000" step="1000" value={loanAmount} onChange={(e) => setLoanAmount(e.target.value)} />
                    </label>
                    <label>
                      Interest Rate (% p.a.)
                      <input type="number" min="0" max="50" step="0.25" value={loanRate} onChange={(e) => setLoanRate(e.target.value)} />
                    </label>
                    <label>
                      Tenure (Months)
                      <input type="number" min="1" max="360" step="1" value={loanMonths} onChange={(e) => setLoanMonths(e.target.value)} />
                    </label>
                  </div>
                  <div className="catalogue-analytics-row mt-3">
                    <div className="cat-stat-card">
                      <span>Monthly EMI</span>
                      <strong className="text-emerald">{formatMoney(emi.toFixed(2), cur)}</strong>
                    </div>
                    <div className="cat-stat-card">
                      <span>Total Interest</span>
                      <strong>{formatMoney(interest.toFixed(2), cur)}</strong>
                    </div>
                    <div className="cat-stat-card">
                      <span>Total Payable</span>
                      <strong>{formatMoney(total.toFixed(2), cur)}</strong>
                    </div>
                  </div>
                </>
              );
            })()}
            <ul className="advice-list mt-3">
              <li><strong>Udyam Registration (Free):</strong> Register at udyamregistration.gov.in using Aadhaar, PAN &amp; bank details.</li>
              <li><strong>Micro Enterprise Criteria:</strong> Up to ₹1 Cr investment and ₹5 Cr annual turnover.</li>
              <li><strong>MUDRA &amp; CGTMSE Loans:</strong> Collateral-free working capital from ₹50,000 to ₹10 Lakh (MUDRA) and up to ₹5 Cr (CGTMSE).</li>
            </ul>
          </article>
        </div>
      )}
    </div>
  );
}
