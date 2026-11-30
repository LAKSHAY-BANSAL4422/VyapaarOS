"use client";

import { ReactNode } from "react";

export function TiltCard({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
  glowColor?: string;
  maxTilt?: number;
  scale?: number;
}) {
  return (
    <div className={`modern-card-container ${className}`}>
      {children}
    </div>
  );
}
