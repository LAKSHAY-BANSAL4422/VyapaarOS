"use client";
import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { bookRequest } from "../book-request";
import type { Product } from "./catalogue";

type Document = { id: number; title: string; category: string; content: string };
type Supplier = { id: number; name: string };
type ExtractedPurchase = {
  supplier_id?: string;
  supplier_name?: string;
  product_id?: string;
  item_name?: string;
  quantity?: string;
  unit_price?: string;
  gst_rate?: string;
  tax_treatment?: string;
  memo?: string;
};
type PurchaseDraft = {
  data: Record<string, unknown>;
  total: string;
  currency: string;
  contact: string;
  date: string;
  memo: string;
  lines: { name: string; qty: string; price: string; tax: string; batch: string }[];
};

export default function Documents({
  id,
  products = [],
  suppliers = [],
  currency = "INR",
  onPosted,
}: {
  id: number;
  products?: Product[];
  suppliers?: Supplier[];
  currency?: string | null;
  onPosted?: () => Promise<void>;
}) {
  const [items, setItems] = useState<Document[]>([]);
  const [content, setContent] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const [supplierId, setSupplierId] = useState("");
  const [settlement, setSettlement] = useState("cash");
  const [productId, setProductId] = useState(products[0] ? String(products[0].id) : "");
  const [quantity, setQuantity] = useState("1");
  const [unitPrice, setUnitPrice] = useState("");
  const [taxTreatment, setTaxTreatment] = useState("none");
  const [gstRate, setGstRate] = useState("0");
  const [inclusive, setInclusive] = useState(false);
  const [batchCode, setBatchCode] = useState("");
  const [memo, setMemo] = useState("Purchase from reviewed invoice");
  const [purchaseDraft, setPurchaseDraft] = useState<PurchaseDraft | null>(null);
  const [purchaseMessage, setPurchaseMessage] = useState("");
  const [recordedId, setRecordedId] = useState<number | null>(null);

  const root = "/api/books/" + id + "/";
  const url = root + "documents/";

  useEffect(() => {
    const a = new AbortController();
    fetch(url, { cache: "no-store", signal: a.signal })
      .then(async (r) => {
        if (!r.ok) throw Error("Unable to load documents.");
        setItems(await r.json());
      })
      .catch((e) => {
        if (!a.signal.aborted) setMessage(e.message);
      });
    return () => a.abort();
  }, [url]);

  useEffect(() => {
    if (!productId && products[0]) setProductId(String(products[0].id));
  }, [products, productId]);

  function applyExtracted(extracted?: ExtractedPurchase) {
    if (!extracted) return;
    if (extracted.supplier_id) {
      setSupplierId(extracted.supplier_id);
      setSettlement("credit");
    }
    if (extracted.product_id) setProductId(extracted.product_id);
    if (extracted.quantity) setQuantity(extracted.quantity);
    if (extracted.unit_price) setUnitPrice(extracted.unit_price);
    if (extracted.tax_treatment) setTaxTreatment(extracted.tax_treatment);
    if (extracted.gst_rate !== undefined) setGstRate(extracted.gst_rate);
    if (extracted.memo) setMemo(extracted.memo);
    setPurchaseDraft(null);
    setRecordedId(null);
  }

  async function send(action: string, data: FormData) {
    const { csrf } = await (await fetch("/api/session/", { cache: "no-store" })).json();
    const r = await fetch(url + action, { method: "POST", headers: { "X-CSRFToken": csrf }, body: data });
    const body = await r.json();
    if (!r.ok) throw Error(Object.values(body).flat().join(" "));
    return body;
  }

  async function scan(cloud = false) {
    setBusy(true);
    setMessage("");
    try {
      const data = new FormData();
      if (file) data.set("image", file);
      if (cloud) data.set("provider", "google");
      const res = await send("extract/", data);
      setContent(res.text);
      applyExtracted(res.extracted);
      setMessage(res.text ? "Review extracted text and purchase fields below." : "No readable text found.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not extract text.");
    } finally {
      setBusy(false);
    }
  }

  async function parseFields(provider: "local" | "gemini") {
    setBusy(true);
    setPurchaseMessage("");
    try {
      const res = await bookRequest(root, "documents/parse/", { text: content, provider });
      applyExtracted(res.extracted);
      setPurchaseMessage("Purchase fields updated from text. Review before confirming.");
    } catch (e) {
      setPurchaseMessage(e instanceof Error ? e.message : "Could not parse invoice fields.");
    } finally {
      setBusy(false);
    }
  }

  async function previewPurchase(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setPurchaseMessage("");
    setRecordedId(null);
    try {
      const payload: Record<string, unknown> = {
        kind: "purchase",
        settlement,
        request_id: crypto.randomUUID(),
        tax_treatment: taxTreatment,
        memo,
        lines: [
          {
            product: Number(productId),
            quantity,
            unit_price: unitPrice,
            gst_rate: taxTreatment === "none" ? "0" : gstRate || "0",
            inclusive: taxTreatment !== "none" && inclusive,
            ...(batchCode ? { batch_code: batchCode } : {}),
          },
        ],
      };
      if (supplierId) payload.contact = Number(supplierId);
      const preview = await bookRequest(root, "transactions/?preview=1", payload);
      setPurchaseDraft({ ...preview, data: payload });
    } catch (err) {
      setPurchaseMessage(err instanceof Error ? err.message : "Check purchase fields before reviewing.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmPurchase() {
    if (!purchaseDraft) return;
    setBusy(true);
    setPurchaseMessage("");
    try {
      const record = await bookRequest(root, "transactions/", purchaseDraft.data);
      setPurchaseDraft(null);
      setRecordedId(record.id);
      setPurchaseMessage(`Purchase recorded (#${record.id}) · Total ${currency ?? "INR"} ${record.total}. Stock and accounts updated.`);
      if (onPosted) await onPosted();
    } catch (err) {
      setPurchaseMessage(err instanceof Error ? err.message : "Could not record purchase.");
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setMessage("");
    try {
      const record = await send("", new FormData(form));
      setItems([record, ...items]);
      form.reset();
      setFile(null);
      setContent("");
      setMessage("Reviewed document saved.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <article className="profile-card">
        <h2>Document review</h2>
        <p>Extract printed English or Hindi text locally, or enter it manually.</p>
        <form onSubmit={save}>
          <label>
            Document image
            <input type="file" accept="image/jpeg,image/png" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <div className="actions">
            <button type="button" disabled={!file || busy} onClick={() => scan()}>
              Extract text locally
            </button>
            <button type="button" disabled={busy} onClick={() => scan(true)}>
              Send image to Google Vision
            </button>
          </div>
          <label>
            Title
            <input name="title" required maxLength={160} />
          </label>
          <label>
            Document type
            <select name="category">
              {["invoice", "receipt", "statement", "tax estimate", "other"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Reviewed text
            <textarea
              rows={8}
              maxLength={50000}
              required
              name="content"
              value={content}
              onChange={(e) => setContent(e.target.value)}
            />
          </label>
          <button className="button" disabled={busy}>
            Save reviewed document
          </button>
        </form>
        {message && <p role="status">{message}</p>}
      </article>

      <article className="profile-card">
        <h2>Invoice to purchase</h2>
        <p>Review or edit extracted supplier, item, quantity and GST fields, then confirm once to record the purchase and update stock and accounts.</p>
        <div className="actions">
          <button type="button" disabled={busy || !content.trim()} onClick={() => parseFields("local")}>
            Fill purchase fields from text
          </button>
          <button type="button" disabled={busy || !content.trim()} onClick={() => parseFields("gemini")}>
            Extract purchase fields with Gemini
          </button>
        </div>

        <form hidden={!!purchaseDraft} onSubmit={previewPurchase} className="setup-fields">
          <label>
            Supplier
            <select
              value={supplierId}
              onChange={(e) => {
                setSupplierId(e.target.value);
                setPurchaseDraft(null);
              }}
            >
              <option value="">Walk-in / unnamed</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Settlement
            <select value={settlement} onChange={(e) => setSettlement(e.target.value)}>
              {["cash", "bank", "upi", "credit"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <label>
            Item / Product
            <select value={productId} required onChange={(e) => setProductId(e.target.value)}>
              {products.length === 0 && <option value="">Add a product in Stock first</option>}
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} · {p.sku}
                </option>
              ))}
            </select>
          </label>
          <label>
            Quantity
            <input type="number" min="0.001" step=".001" required value={quantity} onChange={(e) => setQuantity(e.target.value)} />
          </label>
          <label>
            Unit price
            <input type="number" min="0.01" step=".01" required value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} />
          </label>
          <label>
            GST treatment
            <select value={taxTreatment} onChange={(e) => setTaxTreatment(e.target.value)}>
              <option value="none">No GST charged</option>
              <option value="intrastate">Intrastate · CGST and SGST</option>
              <option value="interstate">Interstate · IGST</option>
              <option value="ut">Intraterritory · CGST and UTGST</option>
            </select>
          </label>
          {taxTreatment !== "none" && (
            <>
              <label>
                GST rate (%)
                <input type="number" min="0" max="100" step=".01" value={gstRate} onChange={(e) => setGstRate(e.target.value)} />
              </label>
              <label>
                <input type="checkbox" checked={inclusive} onChange={(e) => setInclusive(e.target.checked)} />
                Price includes GST
              </label>
            </>
          )}
          <label>
            Batch lot code (optional)
            <input value={batchCode} maxLength={64} onChange={(e) => setBatchCode(e.target.value)} />
          </label>
          <label>
            Description
            <input value={memo} maxLength={250} onChange={(e) => setMemo(e.target.value)} />
          </label>
          <button className="button" disabled={busy || !productId}>
            Review purchase
          </button>
        </form>

        {purchaseDraft && (
          <div className="voice-review">
            <h3>Confirm purchase</h3>
            <p>
              {purchaseDraft.date} · {purchaseDraft.contact || "Unnamed supplier"} · {String(purchaseDraft.data.settlement)} ·{" "}
              <strong>
                {purchaseDraft.currency} {purchaseDraft.total}
              </strong>
            </p>
            <ul className="book-list">
              {purchaseDraft.lines.map((line, i) => (
                <li key={i}>
                  <strong>
                    {line.name}
                    {line.batch && " · Batch " + line.batch}
                  </strong>
                  <span>
                    {line.qty} × {line.price} · GST {line.tax}
                  </span>
                </li>
              ))}
            </ul>
            <div className="actions">
              <button type="button" className="button" disabled={busy} onClick={confirmPurchase}>
                {busy ? "Recording…" : "Confirm and record purchase"}
              </button>
              <button type="button" disabled={busy} onClick={() => setPurchaseDraft(null)}>
                Edit fields
              </button>
            </div>
          </div>
        )}
        {purchaseMessage && (
          <p role="status">
            {purchaseMessage}{" "}
            {recordedId && <Link href={`/books/${id}/documents/${recordedId}`}>Open purchase record #{recordedId}</Link>}
          </p>
        )}
      </article>

      <article className="profile-card">
        <h2>Reviewed documents</h2>
        {items.map((d) => (
          <details key={d.id}>
            <summary>
              {d.title} · {d.category}
            </summary>
            <pre className="whitespace-pre-wrap">{d.content}</pre>
          </details>
        ))}
      </article>
    </>
  );
}
