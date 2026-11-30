"use client";

import Link from "next/link";
import { Sparkline } from "./charts";
import { ArrowUpRight } from "lucide-react";

export function MetricCard({
  href,
  label,
  value,
  icon,
  trend,
  trendPositive = true,
  sparklineData,
  sparklineColor = "#10b981",
  color = "emerald",
}: {
  href?: string;
  label: string;
  value: string;
  icon?: React.ReactNode;
  trend?: string;
  trendPositive?: boolean;
  sparklineData?: number[];
  sparklineColor?: string;
  color?: "emerald" | "blue" | "amber" | "purple" | "rose";
}) {
  const cardContent = (
    <div className={`premium-metric-card color-${color}`}>
      <div className="metric-inner">
        <div className="metric-top-bar">
          <div className="metric-title-group">
            {icon && (
              <span className="metric-icon-wrap">
                {icon}
              </span>
            )}
            <span className="metric-label">{label}</span>
          </div>
          {href && (
            <span className="metric-link-indicator">
              <ArrowUpRight size={15} />
            </span>
          )}
        </div>

        <div className="metric-value-row">
          <strong className="metric-main-value">{value}</strong>
          {trend && (
            <span
              className={`metric-trend-badge ${
                trendPositive ? "is-positive" : "is-negative"
              }`}
            >
              {trend}
            </span>
          )}
        </div>

        {sparklineData && sparklineData.length > 1 && (
          <div className="metric-sparkline-wrap">
            <Sparkline
              data={sparklineData}
              color={sparklineColor}
              height={30}
              strokeWidth={2}
            />
          </div>
        )}
      </div>
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="metric-card-link">
        {cardContent}
      </Link>
    );
  }

  return cardContent;
}
