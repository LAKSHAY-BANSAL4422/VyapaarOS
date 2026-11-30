"use client";

import { useEffect } from "react";
import Link from "next/link";
import { AlertCircle, RefreshCw, Home } from "lucide-react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("VyapaarOS Application error:", error);
  }, [error]);

  return (
    <section className="panel">
      <div className="flex-center gap-2 mb-2">
        <AlertCircle size={22} className="text-amber" />
        <h1 style={{ margin: 0 }}>Unable to load this page</h1>
      </div>
      <p style={{ color: "var(--muted)", margin: "0.5rem 0 1.25rem" }}>
        {error?.message || "An unexpected error occurred while loading this view."}
      </p>
      <div className="actions">
        <button onClick={reset} className="button modern-btn-emerald">
          <RefreshCw size={15} />
          <span>Try again</span>
        </button>
        <Link href="/" className="secondary-button">
          <Home size={15} />
          <span>Home</span>
        </Link>
      </div>
    </section>
  );
}
