# VyapaarOS AI — Speak. Manage. Grow.

**VyapaarOS AI** is a multilingual, voice-first business operating system built for Indian MSMEs. It unifies double-entry accounting, GST billing and verification, batch inventory, digital *khata*, payroll, predictive analytics, and an AI growth advisor behind natural voice commands in English, Hindi, Hinglish, and regional Indian languages.

---

## Quick Start (One-Command Docker Startup)

VyapaarOS AI runs locally with **Docker Desktop** (Node 24, Python 3.12, PostgreSQL 17, Redis 7.4) and requires **no external API keys** to start or use core features.

```bash
docker compose up --build --wait
```

Open **[http://localhost:3000](http://localhost:3000)** in your browser:
- **Evaluator Demo Account (pre-seeded automatically on startup):**
  - **Username:** `evaluator`
  - **Password:** `VyapaarDemo@2026`
  - Includes **Bharat Kirana & Wholesale · Demo** with **22 inventory items** (batches, expiry alerts, barcodes), **4 employees** (attendance & payroll), **10 weeks of sales/udhaar/expenses**, purchase orders, and full analytics.
- Or sign up for a fresh private workspace and create your own business.
- Optional cloud integrations (Gemini AI, Google Vision OCR, Razorpay test links, WhatsApp/SMS/Email reminders) are configured via `.env` (see [`.env.example`](.env.example)). Without keys, core workflows run locally and optional cloud actions display `"api key not set till now"`.

---

## Key Capabilities

### Voice-First Agentic AI
- **Multilingual Voice Console:** Browser speech recognition (`en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `bn-IN`, `mr-IN`, `gu-IN`) with spoken read-aloud replies and optional Gemini audio transcription.
- **Multi-Turn Slot-Filling:** Conversational step-by-step creation for products (`name → unit → SKU → reorder level`) and employees.
- **Named Domain Agents:** Dispatches queries across *Finance Agent*, *GST & Tax Agent*, *Inventory Agent*, *CRM Agent*, *Payroll Agent*, *Growth & Compliance Agent*, and *Orchestrator Agent*.
- **Human-in-the-Loop Confirmation:** Every sale, credit (*udhaar*), purchase, expense, and receipt previews exact totals, GST, and batches before atomic posting.

### Accounting, GST & Operations
- **Double-Entry Ledger:** Atomic journal postings (`Decimal` precision), trial balance, P&L, balance sheet, and cash flow reports.
- **GST Billing & Independent Verification:** Fiscal-year invoice numbers, CGST/SGST/IGST/UTGST calculation, downloadable **PDF invoices**, inward/outward **GST CSV registers**, discrepancy checks, and **HSN/SAC code lookup**.
- **Inventory & Camera Barcode Scanner:** Weighted-average cost, batch codes, 30-day expiry alerts, dead stock detection, and live camera barcode scanning in Stock.
- **Digital Khata & Reminders:** Customer/supplier statements, ageing buckets, partial receipts, bank CSV reconciliation, and WhatsApp/SMS/Email payment reminders (with one-click copy fallback).
- **Payroll & CRM:** Employee directory, attendance & leave tracking, itemized printable payslips, top-customer CRM insights, and supplier fill-rate analytics.

### Business Intelligence & PWA
- **Business Health Score (0–100)**, **Anomaly Detection** (duplicate amounts, invoice gaps, expense spikes), and **30-Day Demand & 28-Day Cash Projections**.
- **AI Growth Advisor**, **7 Indian MSME Government Schemes**, **Udyam Registration Guide**, and **Loan EMI Calculator**.
- **Installable PWA:** Offline expense queue (IndexedDB) with sync and install prompt.

---

## Try the Writable Demo (**Chandni Market · Demo**)

An existing business owner can seed a realistic practice store (10 weeks of ledger history, tea batches, an open purchase order, bank rows, attendance, and a payslip) by substituting their business ID from `/books/<id>`:

```bash
docker compose exec api python manage.py seed_demo --practice-for-business <id>
```

Try voice commands such as:
- `sell 2 TEA at 50`
- `Rahul ke naam 2000 udhaar likho`
- `I want to add a new item`
- `HSN code for rice`
- `EMI 100000 at 12% for 12 months`
- `udyam registration`

---

## Verification & Checks

Run the full backend test suite, migration check, TypeScript check, and Next.js production build:

```bash
docker compose exec api python manage.py check
docker compose exec api python manage.py test
docker compose exec api python manage.py makemigrations --check --dry-run
docker compose run --rm --no-deps web npm run typecheck
docker compose run --rm --no-deps web npm run build
```

API health probe: `GET http://127.0.0.1:8000/api/health/` (verifies PostgreSQL and Redis connectivity).

See [PRODUCT_BRIEF.md](PRODUCT_BRIEF.md), [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), and [PROGRESS.md](PROGRESS.md) for architecture details, roadmap milestones, and test verification logs.
