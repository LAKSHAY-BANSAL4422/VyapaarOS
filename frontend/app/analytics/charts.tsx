"use client";

import { useId, useState, useRef, MouseEvent } from "react";
import { formatMoney } from "./format";
export { formatMoney } from "./format";

export function useSafeId(prefix = "chart"): string {
  const raw = useId();
  return `${prefix}_${raw.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
}

export type ChartPoint = {
  label: string;
  value: number;
  formatted?: string;
  secondaryValue?: number;
  secondaryFormatted?: string;
};

// Natural smooth cubic bezier path generator
export function createSmoothPath(points: { x: number; y: number }[]): string {
  if (!points || points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  if (points.length === 2) {
    return `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)} L ${points[1].x.toFixed(1)} ${points[1].y.toFixed(1)}`;
  }

  let d = `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(0, i - 1)];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[Math.min(points.length - 1, i + 2)];

    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;

    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
}

// Sparkline component for metric cards
export function Sparkline({
  data,
  color = "#10b981",
  height = 32,
  strokeWidth = 2,
  fill = true,
}: {
  data: number[];
  color?: string;
  height?: number;
  strokeWidth?: number;
  fill?: boolean;
}) {
  const gradientId = useSafeId("sparkline_grad");
  if (!data || data.length < 2) return null;

  const validData = data.map((v) => (isNaN(v) ? 0 : v));
  const min = Math.min(...validData);
  const max = Math.max(...validData);
  const range = max - min || 1;
  const paddingY = 3;
  const h = Math.max(1, height - paddingY * 2);
  const width = 120;

  const points = validData.map((val, idx) => ({
    x: (idx / Math.max(1, validData.length - 1)) * width,
    y: height - paddingY - ((val - min) / range) * h,
  }));

  const linePath = createSmoothPath(points);
  const lastX = points[points.length - 1]?.x ?? width;
  const areaPath = `${linePath} L ${lastX} ${height} L 0 ${height} Z`;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="sparkline"
      style={{ overflow: "visible", width: "100%", height }}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.35" />
          <stop offset="100%" stopColor={color} stopOpacity="0.0" />
        </linearGradient>
      </defs>
      {fill && <path d={areaPath} fill={`url(#${gradientId})`} />}
      <path
        d={linePath}
        fill="none"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        className="sparkline-path"
      />
      {points[points.length - 1] && (
        <circle
          cx={points[points.length - 1].x}
          cy={points[points.length - 1].y}
          r="3"
          fill={color}
          className="sparkline-dot"
        />
      )}
    </svg>
  );
}

// Interactive Area / Spline Chart with hover crosshair and rich floating tooltip
export function InteractiveAreaChart({
  data,
  height = 240,
  accentColor = "#10b981",
  secondaryColor = "#06b6d4",
  currency = "₹",
  title,
  subtitle,
  unit = "",
}: {
  data: ChartPoint[];
  height?: number;
  accentColor?: string;
  secondaryColor?: string;
  currency?: string;
  title?: string;
  subtitle?: string;
  unit?: string;
}) {
  const gradientId = useSafeId("area_grad");
  const secondaryGradientId = useSafeId("sec_grad");
  const containerRef = useRef<HTMLDivElement>(null);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  if (!data || data.length === 0) {
    return <div className="chart-empty">No data available for this period</div>;
  }

  const values = data.map((d) => (isNaN(d.value) ? 0 : d.value));
  const secondaryValues = data.map((d) =>
    d.secondaryValue !== undefined && !isNaN(d.secondaryValue)
      ? d.secondaryValue
      : 0
  );
  const hasSecondary = data.some((d) => d.secondaryValue !== undefined);

  const allVals = hasSecondary ? [...values, ...secondaryValues] : values;
  const minVal = Math.min(0, ...allVals);
  const maxVal = Math.max(1, ...allVals) * 1.12;
  const valRange = maxVal - minVal || 1;

  const width = 640;
  const paddingTop = 24;
  const paddingBottom = 32;
  const paddingLeft = 16;
  const paddingRight = 16;
  const chartWidth = width - paddingLeft - paddingRight;
  const chartHeight = Math.max(1, height - paddingTop - paddingBottom);

  const points = data.map((d, i) => ({
    x: paddingLeft + (i / Math.max(1, data.length - 1)) * chartWidth,
    y: paddingTop + chartHeight - ((d.value - minVal) / valRange) * chartHeight,
  }));

  const secondaryPoints = hasSecondary
    ? data.map((d, i) => ({
        x: paddingLeft + (i / Math.max(1, data.length - 1)) * chartWidth,
        y:
          paddingTop +
          chartHeight -
          (((d.secondaryValue ?? 0) - minVal) / valRange) * chartHeight,
      }))
    : [];

  const mainPath = createSmoothPath(points);
  const lastX = points[points.length - 1]?.x ?? width - paddingRight;
  const firstX = points[0]?.x ?? paddingLeft;
  const mainArea = `${mainPath} L ${lastX} ${
    paddingTop + chartHeight
  } L ${firstX} ${paddingTop + chartHeight} Z`;

  const secondaryPath = hasSecondary ? createSmoothPath(secondaryPoints) : "";

  // Grid lines
  const gridCount = 4;
  const gridY = Array.from({ length: gridCount + 1 }, (_, i) => ({
    y: paddingTop + (i / gridCount) * chartHeight,
  }));

  const activeIdx =
    hoverIndex !== null
      ? Math.max(0, Math.min(data.length - 1, hoverIndex))
      : data.length - 1;
  const activePoint = points[activeIdx];
  const activeData = data[activeIdx];

  const handleMouseMove = (e: MouseEvent<SVGSVGElement>) => {
    if (!containerRef.current) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width) return;
    const mouseX = ((e.clientX - rect.left) / rect.width) * width;
    const relX = Math.max(0, Math.min(chartWidth, mouseX - paddingLeft));
    const ratio = relX / chartWidth;
    const idx = Math.round(ratio * (data.length - 1));
    setHoverIndex(Math.max(0, Math.min(data.length - 1, idx)));
  };

  const handleMouseLeave = () => {
    setHoverIndex(null);
  };

  return (
    <div className="analytics-chart-container" ref={containerRef}>
      {(title || subtitle) && (
        <div className="chart-header">
          <div>
            {title && <h3 className="chart-title">{title}</h3>}
            {subtitle && <p className="chart-subtitle">{subtitle}</p>}
          </div>
          {activeData && (
            <div className="chart-current-stat">
              <span className="chart-stat-label">{activeData.label}</span>
              <strong className="chart-stat-value">
                {activeData.formatted ??
                  formatMoney(activeData.value, currency) + unit}
              </strong>
            </div>
          )}
        </div>
      )}

      <div className="chart-svg-wrap">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="interactive-svg-chart"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={accentColor} stopOpacity="0.32" />
              <stop offset="60%" stopColor={accentColor} stopOpacity="0.08" />
              <stop offset="100%" stopColor={accentColor} stopOpacity="0.0" />
            </linearGradient>
            {hasSecondary && (
              <linearGradient
                id={secondaryGradientId}
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop offset="0%" stopColor={secondaryColor} stopOpacity="0.25" />
                <stop offset="100%" stopColor={secondaryColor} stopOpacity="0.0" />
              </linearGradient>
            )}
          </defs>

          {/* Horizontal grid lines */}
          {gridY.map((g, i) => (
            <line
              key={i}
              x1={paddingLeft}
              y1={g.y}
              x2={width - paddingRight}
              y2={g.y}
              className="chart-grid-line"
              strokeDasharray="4 4"
            />
          ))}

          {/* Area fill */}
          <path d={mainArea} fill={`url(#${gradientId})`} />

          {/* Main stroke line */}
          <path
            d={mainPath}
            fill="none"
            stroke={accentColor}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Secondary stroke line if present */}
          {hasSecondary && (
            <path
              d={secondaryPath}
              fill="none"
              stroke={secondaryColor}
              strokeWidth="2"
              strokeDasharray="5 3"
              strokeLinecap="round"
            />
          )}

          {/* Vertical scrub line */}
          {activePoint && (
            <>
              <line
                x1={activePoint.x}
                y1={paddingTop}
                x2={activePoint.x}
                y2={paddingTop + chartHeight}
                stroke={accentColor}
                strokeWidth="1.5"
                strokeDasharray="3 3"
                className="chart-scrub-line"
              />
              <circle
                cx={activePoint.x}
                cy={activePoint.y}
                r="6"
                fill={accentColor}
                opacity="0.35"
              />
              <circle
                cx={activePoint.x}
                cy={activePoint.y}
                r="3.5"
                fill="#ffffff"
                stroke={accentColor}
                strokeWidth="2"
              />
            </>
          )}

          {/* X Axis labels */}
          {data.map((d, i) => {
            const step = Math.max(1, Math.ceil(data.length / 6));
            if (i % step !== 0 && i !== data.length - 1) return null;
            return (
              <text
                key={i}
                x={points[i]?.x ?? 0}
                y={height - 8}
                textAnchor="middle"
                className="chart-axis-label"
              >
                {d.label}
              </text>
            );
          })}
        </svg>

        {/* Floating tooltip */}
        {activePoint && hoverIndex !== null && activeData && (
          <div
            className="chart-tooltip"
            style={{
              left: `${(activePoint.x / width) * 100}%`,
              top: `${(activePoint.y / height) * 100}%`,
            }}
          >
            <div className="tooltip-header">{activeData.label}</div>
            <div className="tooltip-value" style={{ color: accentColor }}>
              {activeData.formatted ??
                formatMoney(activeData.value, currency) + unit}
            </div>
            {hasSecondary && activeData.secondaryValue !== undefined && (
              <div className="tooltip-secondary" style={{ color: secondaryColor }}>
                {activeData.secondaryFormatted ??
                  formatMoney(activeData.secondaryValue, currency)}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// Interactive Bar Chart with rounded bars and tooltips
export function InteractiveBarChart({
  data,
  height = 220,
  currency = "₹",
  accentColor = "#10b981",
  title,
  subtitle,
}: {
  data: ChartPoint[];
  height?: number;
  currency?: string;
  accentColor?: string;
  title?: string;
  subtitle?: string;
}) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);

  if (!data || data.length === 0) {
    return <div className="chart-empty">No records to chart</div>;
  }

  const values = data.map((d) => (isNaN(d.value) ? 0 : d.value));
  const maxVal = Math.max(1, ...values) * 1.15;
  const width = 600;
  const paddingTop = 20;
  const paddingBottom = 34;
  const paddingLeft = 24;
  const paddingRight = 24;
  const chartWidth = width - paddingLeft - paddingRight;
  const chartHeight = Math.max(1, height - paddingTop - paddingBottom);

  const barSlotWidth = chartWidth / data.length;
  const barWidth = Math.min(38, Math.max(10, barSlotWidth * 0.62));

  const hoveredItem = activeIdx !== null ? data[activeIdx] : null;

  return (
    <div className="analytics-chart-container">
      {(title || subtitle) && (
        <div className="chart-header">
          <div>
            {title && <h3 className="chart-title">{title}</h3>}
            {subtitle && <p className="chart-subtitle">{subtitle}</p>}
          </div>
          {hoveredItem && (
            <div className="chart-current-stat">
              <span className="chart-stat-label">{hoveredItem.label}</span>
              <strong className="chart-stat-value" style={{ color: accentColor }}>
                {hoveredItem.formatted ?? formatMoney(hoveredItem.value, currency)}
              </strong>
            </div>
          )}
        </div>
      )}

      <div className="chart-svg-wrap">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="interactive-svg-chart"
          preserveAspectRatio="none"
        >
          {/* Baseline */}
          <line
            x1={paddingLeft}
            y1={paddingTop + chartHeight}
            x2={width - paddingRight}
            y2={paddingTop + chartHeight}
            stroke="var(--line)"
            strokeWidth="1"
          />

          {data.map((d, i) => {
            const h = Math.max(3, (d.value / maxVal) * chartHeight);
            const x = paddingLeft + i * barSlotWidth + (barSlotWidth - barWidth) / 2;
            const y = paddingTop + chartHeight - h;
            const isHovered = activeIdx === i;

            return (
              <g
                key={i}
                className="chart-bar-group"
                onMouseEnter={() => setActiveIdx(i)}
                onMouseLeave={() => setActiveIdx(null)}
                tabIndex={0}
                role="graphics-symbol"
                aria-label={`${d.label}: ${d.formatted ?? formatMoney(d.value, currency)}`}
              >
                {/* Hit area */}
                <rect
                  x={paddingLeft + i * barSlotWidth}
                  y={paddingTop}
                  width={barSlotWidth}
                  height={chartHeight}
                  fill="transparent"
                />

                {/* Bar */}
                <rect
                  x={x}
                  y={y}
                  width={barWidth}
                  height={h}
                  rx="5"
                  ry="5"
                  fill={isHovered ? "#34d399" : accentColor}
                  opacity={isHovered ? 1 : 0.85}
                  className="chart-bar"
                  style={{
                    transition: "all 0.2s ease",
                  }}
                />

                {/* Value on top when active */}
                {isHovered && (
                  <text
                    x={x + barWidth / 2}
                    y={Math.max(12, y - 5)}
                    textAnchor="middle"
                    className="chart-bar-hover-val"
                  >
                    {d.formatted ?? formatMoney(d.value, currency)}
                  </text>
                )}

                {/* X label */}
                <text
                  x={x + barWidth / 2}
                  y={height - 10}
                  textAnchor="middle"
                  className={`chart-axis-label ${isHovered ? "is-active" : ""}`}
                >
                  {d.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

// Donut / Ring chart with interactive segments
export type DonutSegment = {
  label: string;
  value: number;
  color: string;
  formatted?: string;
};

export function DonutChart({
  segments,
  size = 190,
  strokeWidth = 22,
  currency = "₹",
  centerTitle = "Total",
}: {
  segments: DonutSegment[];
  size?: number;
  strokeWidth?: number;
  currency?: string;
  centerTitle?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  const validSegments = segments.filter((s) => !isNaN(s.value) && s.value > 0);
  const total = validSegments.reduce((acc, s) => acc + s.value, 0);

  if (total <= 0) {
    return (
      <div className="donut-empty">
        <p>No balance activity recorded</p>
      </div>
    );
  }

  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  let accumulatedAngle = 0;

  const currentSegment = hoveredIdx !== null ? validSegments[hoveredIdx] : null;

  return (
    <div className="donut-widget">
      <div className="donut-svg-container" style={{ width: size, height: size }}>
        <svg
          viewBox={`0 0 ${size} ${size}`}
          className="donut-svg"
          style={{ transform: "rotate(-90deg)" }}
        >
          {validSegments.map((seg, i) => {
            const fraction = seg.value / total;
            const dashLength = fraction * circumference;
            const dashOffset = -accumulatedAngle;
            accumulatedAngle += dashLength;
            const isHovered = hoveredIdx === i;

            return (
              <circle
                key={seg.label}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                stroke={seg.color}
                strokeWidth={isHovered ? strokeWidth + 4 : strokeWidth}
                strokeDasharray={`${dashLength} ${circumference - dashLength}`}
                strokeDashoffset={dashOffset}
                strokeLinecap="round"
                className={`donut-slice ${isHovered ? "is-active" : ""}`}
                onMouseEnter={() => setHoveredIdx(i)}
                onMouseLeave={() => setHoveredIdx(null)}
                style={{
                  transition: "all 0.2s ease",
                  cursor: "pointer",
                }}
              />
            );
          })}
        </svg>

        {/* Center label */}
        <div className="donut-center-info">
          <span className="donut-center-title">
            {currentSegment ? currentSegment.label : centerTitle}
          </span>
          <strong className="donut-center-val">
            {currentSegment
              ? currentSegment.formatted ?? formatMoney(currentSegment.value, currency)
              : formatMoney(total, currency)}
          </strong>
          {currentSegment && (
            <span className="donut-center-pct">
              {((currentSegment.value / total) * 100).toFixed(1)}%
            </span>
          )}
        </div>
      </div>

      {/* Legend */}
      <div className="donut-legend">
        {validSegments.map((seg, i) => {
          const isHovered = hoveredIdx === i;
          return (
            <div
              key={seg.label}
              className={`donut-legend-item ${isHovered ? "is-active" : ""}`}
              onMouseEnter={() => setHoveredIdx(i)}
              onMouseLeave={() => setHoveredIdx(null)}
            >
              <span
                className="donut-legend-swatch"
                style={{ backgroundColor: seg.color }}
              />
              <span className="donut-legend-name">{seg.label}</span>
              <span className="donut-legend-value">
                {seg.formatted ?? formatMoney(seg.value, currency)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// Segmented Risk / Progress Gauge
export function SegmentedRiskGauge({
  segments,
  currency = "₹",
  title,
  subtitle,
}: {
  segments: { label: string; value: number; color: string; count?: number }[];
  currency?: string;
  title?: string;
  subtitle?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const total = segments.reduce((sum, s) => sum + (isNaN(s.value) ? 0 : s.value), 0);

  return (
    <div className="risk-gauge-widget">
      {(title || subtitle) && (
        <div className="risk-gauge-header">
          {title && <h3 className="risk-gauge-title">{title}</h3>}
          {subtitle && <p className="risk-gauge-subtitle">{subtitle}</p>}
        </div>
      )}

      {/* Multi-segmented bar */}
      <div className="risk-gauge-bar" role="meter" aria-valuenow={total}>
        {total > 0 ? (
          segments.map((seg, i) => {
            const pct = Math.max(0, (seg.value / total) * 100);
            if (pct <= 0) return null;
            const isHovered = hoveredIdx === i;
            return (
              <div
                key={seg.label}
                className={`risk-gauge-segment ${isHovered ? "is-hovered" : ""}`}
                style={{
                  width: `${pct}%`,
                  backgroundColor: seg.color,
                }}
                onMouseEnter={() => setHoveredIdx(i)}
                onMouseLeave={() => setHoveredIdx(null)}
              />
            );
          })
        ) : (
          <div className="risk-gauge-empty-bar" />
        )}
      </div>

      {/* Chips */}
      <div className="risk-gauge-chips">
        {segments.map((seg, i) => {
          const isHovered = hoveredIdx === i;
          return (
            <div
              key={seg.label}
              className={`risk-chip ${isHovered ? "is-active" : ""}`}
              onMouseEnter={() => setHoveredIdx(i)}
              onMouseLeave={() => setHoveredIdx(null)}
            >
              <span
                className="risk-chip-dot"
                style={{ backgroundColor: seg.color }}
              />
              <span className="risk-chip-label">{seg.label}:</span>
              <strong className="risk-chip-val">
                {formatMoney(seg.value, currency)}
              </strong>
            </div>
          );
        })}
      </div>
    </div>
  );
}
