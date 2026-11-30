"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  Package,
  AlertTriangle,
  Layers,
  Sparkles,
  Barcode,
  Camera,
  X,
  History as HistoryIcon,
  ChevronDown,
  ChevronUp,
} from "lucide-react";

export type Product = {
  id: number;
  name: string;
  sku: string;
  barcode: string;
  category: string;
  quantity: string;
  unit: string;
  reorder_level: string;
  stock_value?: string;
  batches: { code: string; expiry: string | null; quantity: string }[];
};

type Move = { record: number; date: string; kind: string; change: string };
type History = { rows: Move[]; before: number | null };
type Save = (id: number, data: Record<string, string>) => Promise<void>;

function Details({ p, root, save }: { p: Product; root: string; save?: Save }) {
  const [history, setHistory] = useState<History | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function load() {
    setBusy(true);
    setMessage("");
    try {
      const r = await fetch(
        root +
          "products/" +
          p.id +
          "/history/" +
          (history?.before ? "?before=" + history.before : ""),
        { cache: "no-store" }
      );
      if (!r.ok) throw Error("Could not load stock movements.");
      const next: History = await r.json();
      setHistory({
        rows: [...(history?.rows ?? []), ...next.rows],
        before: next.before,
      });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function edit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMessage("");
    setBusy(true);
    try {
      await save?.(
        p.id,
        Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
      );
      setMessage("Product updated.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="product-details-drawer">
      <div className="drawer-header">
        <h3>{p.name}</h3>
        <span className="sku-tag">{p.sku}</span>
      </div>

      {p.batches.length > 0 && (
        <div className="batch-breakdown-box">
          <h4>Batch inventory & expiry</h4>
          <ul className="batch-pills-list">
            {p.batches.map((b) => (
              <li key={b.code} className="batch-pill-item">
                <span className="batch-code">{b.code}</span>
                <span className="batch-qty">
                  {b.quantity} {p.unit}
                </span>
                {b.expiry && (
                  <span className="batch-expiry">Expiry: {b.expiry}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {save && (
        <form onSubmit={edit} className="product-edit-form">
          <label>
            <span>Product name</span>
            <input name="name" required maxLength={140} defaultValue={p.name} />
          </label>
          <div className="setup-fields">
            <label>
              <span>Category</span>
              <input name="category" maxLength={80} defaultValue={p.category} />
            </label>
            <label>
              <span>Barcode</span>
              <input name="barcode" maxLength={80} defaultValue={p.barcode} />
            </label>
            <label>
              <span>Reorder trigger level</span>
              <input
                name="reorder_level"
                type="number"
                min="0"
                step=".001"
                required
                defaultValue={p.reorder_level}
              />
            </label>
          </div>
          <button className="button modern-btn-emerald" disabled={busy}>
            Save changes
          </button>
        </form>
      )}

      <div className="movement-history-wrap">
        {(!history || history.before) && (
          <button
            type="button"
            className="secondary-button"
            disabled={busy}
            onClick={load}
          >
            <HistoryIcon size={14} />
            <span>{history ? "Older movements" : "View stock movements"}</span>
          </button>
        )}

        {history?.rows.length === 0 && (
          <p className="no-movements">No stock movements recorded yet.</p>
        )}

        {history && history.rows.length > 0 && (
          <ul className="modern-book-list mt-2">
            {history.rows.map((m) => (
              <li key={m.record} className="movement-row">
                <span>
                  {m.date} · #{m.record} · <strong>{m.kind}</strong>
                </span>
                <strong
                  className={
                    Number(m.change) >= 0 ? "text-emerald" : "text-amber"
                  }
                >
                  {Number(m.change) > 0 ? "+" : ""}
                  {m.change} {p.unit}
                </strong>
              </li>
            ))}
          </ul>
        )}
      </div>

      {message && (
        <p role="status" className="notice mt-2">
          {message}
        </p>
      )}
    </div>
  );
}

export default function Catalogue({
  products,
  root,
  save,
}: {
  products: Product[];
  root: string;
  save?: Save;
}) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [scanning, setScanning] = useState(false);
  const [scanError, setScanError] = useState("");
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);

  function stopScan() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setScanning(false);
  }

  useEffect(() => () => stopScan(), []);

  async function startScan() {
    setScanError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setScanError("Camera access is not available in this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      streamRef.current = stream;
      setScanning(true);
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          void videoRef.current.play();
        }
      });
      const Detector = (window as unknown as { BarcodeDetector?: new (opts: { formats: string[] }) => { detect: (src: HTMLVideoElement) => Promise<{ rawValue: string }[]> } }).BarcodeDetector;
      if (!Detector) {
        setScanError("Live barcode detection is not supported in this browser. Type the barcode manually.");
        return;
      }
      const detector = new Detector({ formats: ["ean_13", "ean_8", "code_128", "code_39", "upc_a", "qr_code"] });
      const tick = async () => {
        if (!videoRef.current || !streamRef.current) return;
        try {
          const codes = await detector.detect(videoRef.current);
          if (codes.length > 0 && codes[0].rawValue) {
            setSearch(codes[0].rawValue);
            stopScan();
            return;
          }
        } catch {
          // frame not ready yet
        }
        rafRef.current = requestAnimationFrame(() => void tick());
      };
      rafRef.current = requestAnimationFrame(() => void tick());
    } catch {
      setScanError("Camera permission denied or no camera found.");
      stopScan();
    }
  }

  const query = search.trim().toLowerCase();
  const matches = products.filter((p) =>
    [p.name, p.sku, p.category, p.barcode].some((s) =>
      s.toLowerCase().includes(query)
    )
  );

  // Stock statistics
  const totalItems = products.length;
  const lowStockItems = products.filter(
    (p) => Number(p.quantity) <= Number(p.reorder_level)
  );
  const categories = Array.from(
    new Set(products.map((p) => p.category).filter(Boolean))
  );

  return (
    <article className="profile-card-modern">
      <div className="catalogue-header">
        <div className="flex-center gap-2">
          <div className="icon-badge-round emerald">
            <Package size={18} />
          </div>
          <div>
            <h2>Inventory & Stock on Hand</h2>
            <p className="subtext">
              Real-time batch stock, barcode scan & FIFO valuation
            </p>
          </div>
        </div>
      </div>

      {/* Stock Analytics Quick Cards */}
      <div className="catalogue-analytics-row">
        <div className="cat-stat-card">
          <span>Active SKUs</span>
          <strong>{totalItems}</strong>
        </div>
        <div className="cat-stat-card">
          <span>Categories</span>
          <strong>{categories.length || 1}</strong>
        </div>
        <div className="cat-stat-card">
          <span>Low stock items</span>
          <strong
            className={lowStockItems.length > 0 ? "text-amber" : "text-emerald"}
          >
            {lowStockItems.length}
          </strong>
        </div>
      </div>

      {/* Search Input & Camera Barcode Scanner */}
      <div className="search-bar-wrap" style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
        <label style={{ flex: "1 1 240px", margin: 0 }}>
          <span className="sr-only">Search stock</span>
          <input
            type="search"
            value={search}
            placeholder="Search by product name, category, SKU or barcode..."
            onChange={(e) => setSearch(e.target.value)}
            className="modern-search-input"
          />
        </label>
        <button
          type="button"
          className="secondary-button"
          onClick={() => (scanning ? stopScan() : void startScan())}
        >
          {scanning ? <><X size={16} /> Stop camera</> : <><Camera size={16} /> Scan barcode</>}
        </button>
      </div>
      {scanError && <p role="alert" className="notice mt-2">{scanError}</p>}
      {scanning && (
        <div className="mt-2" style={{ borderRadius: "12px", overflow: "hidden", border: "1px solid var(--line)", maxWidth: "360px" }}>
          <video ref={videoRef} playsInline muted style={{ width: "100%", display: "block" }} />
        </div>
      )}

      {!matches.length && (
        <div className="empty-catalogue-notice">
          <p>{products.length ? "No matching products found." : "No catalogue products added yet."}</p>
        </div>
      )}

      {/* Product List */}
      <ul className="catalogue-modern-list">
        {matches.map((p) => {
          const isLow = Number(p.quantity) <= Number(p.reorder_level);
          const isExpanded = selected === p.id;
          const reorderVal = Math.max(0.1, Number(p.reorder_level));
          const currentVal = Math.max(0, Number(p.quantity));
          const stockRatio = Math.min(100, Math.round((currentVal / (reorderVal * 2)) * 100));

          return (
            <li
              key={p.id}
              className={`product-card-row ${isLow ? "is-low-stock" : ""} ${
                isExpanded ? "is-expanded" : ""
              }`}
            >
              <div className="product-summary-bar">
                <div className="product-identity">
                  <strong className="product-title">{p.name}</strong>
                  <div className="product-tags">
                    <span className="sku-badge">{p.sku}</span>
                    {p.category && (
                      <span className="category-badge">{p.category}</span>
                    )}
                    {p.barcode && (
                      <span className="barcode-badge">
                        <Barcode size={12} /> {p.barcode}
                      </span>
                    )}
                  </div>
                </div>

                <div className="product-stock-gauge-col">
                  <div className="stock-qty-display">
                    <strong className={isLow ? "text-amber font-bold" : ""}>
                      {p.quantity} {p.unit}
                    </strong>
                    {isLow && (
                      <span className="low-stock-warning-badge">
                        <AlertTriangle size={12} /> Low Stock
                      </span>
                    )}
                  </div>
                  {/* Visual micro stock meter */}
                  <div className="micro-stock-meter" title={`Reorder point: ${p.reorder_level}`}>
                    <div
                      className={`micro-meter-fill ${isLow ? "low" : "healthy"}`}
                      style={{ width: `${Math.max(5, stockRatio)}%` }}
                    />
                  </div>
                </div>

                <button
                  type="button"
                  aria-expanded={isExpanded}
                  className="secondary-button product-expand-btn"
                  onClick={() => setSelected(isExpanded ? null : p.id)}
                >
                  <span>{isExpanded ? "Hide" : "Details"}</span>
                  {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                </button>
              </div>

              {isExpanded && <Details p={p} root={root} save={save} />}
            </li>
          );
        })}
      </ul>
    </article>
  );
}

export function BillingProduct({
  products,
  purchasing,
}: {
  products: Product[];
  purchasing: boolean;
}) {
  const [product, setProduct] = useState("");
  const [error, setError] = useState("");
  const batches = products.find((p) => String(p.id) === product)?.batches ?? [];

  return (
    <>
      <label>
        <span>Product item</span>
        <select
          name="product"
          required
          value={product}
          onChange={(e) => {
            setProduct(e.target.value);
            setError("");
          }}
        >
          <option value="">Select product from catalogue</option>
          {products.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.sku}
            </option>
          ))}
        </select>
      </label>

      <label>
        <span>Scan barcode / SKU and press Enter</span>
        <input
          maxLength={80}
          placeholder="Scan or type barcode..."
          onKeyDown={(e) => {
            if (e.key !== "Enter") return;
            e.preventDefault();
            const value = e.currentTarget.value.trim();
            const found =
              value &&
              products.find((p) => p.barcode === value || p.sku.toLowerCase() === value.toLowerCase());
            setProduct(found ? String(found.id) : "");
            setError(
              found
                ? ""
                : "Unknown barcode or SKU. Please select product from the list."
            );
            if (found) e.currentTarget.value = "";
          }}
        />
      </label>

      {error && (
        <p role="alert" className="error-alert-banner">
          {error}
        </p>
      )}

      <div key={product + (purchasing ? "purchase" : "sale")}>
        {purchasing ? (
          <div className="setup-fields">
            <label>
              <span>Batch lot code (optional)</span>
              <input name="batch_code" maxLength={64} placeholder="e.g. LOT-2026-A" />
            </label>
            <label>
              <span>Batch expiry date (optional)</span>
              <input type="date" name="expiry" />
            </label>
          </div>
        ) : (
          <label>
            <span>Stock batch allocation</span>
            <select name="batch_code">
              <option value="">Unassigned stock (Standard FIFO)</option>
              {batches.map((b) => (
                <option key={b.code} value={b.code}>
                  Batch {b.code} · Available: {b.quantity}
                  {b.expiry && " · Exp: " + b.expiry}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </>
  );
}
