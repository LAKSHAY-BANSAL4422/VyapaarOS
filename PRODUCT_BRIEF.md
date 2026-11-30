# VyapaarOS AI — Product Brief

**Tagline:** Speak. Manage. Grow.  
**Category:** India’s Voice-First AI Business Operating System  
**Domains:** FinTech · Agentic AI · Voice AI · MSME Empowerment · Digital India

---

## 1. Executive Summary

VyapaarOS AI is a multilingual, voice-first business operating system built for Indian micro, small, and medium enterprises (MSMEs). Instead of forcing shopkeepers and small business owners to navigate complex ERP menus, VyapaarOS AI lets them run accounting, inventory, GST billing, digital *khata*, payroll, and analytics through natural voice conversations in English, Hindi, Hinglish, and regional Indian languages.

**Core Philosophy:** *Business owners should not have to learn complicated software. Their software should learn to understand them.*

---

## 2. Problem Statement

Over 63 million Indian MSMEs power the economy, yet most still rely on paper registers, fragmented spreadsheets, or rigid desktop accounting tools because:
- Traditional software requires accounting literacy and multi-step data entry.
- Existing tools rarely support natural Hinglish/Hindi voice commands or conversational workflows.
- Credit (*udhaar*) tracking, GST compliance, stock expiry, and cash flow forecasting live in disconnected silos.

---

## 3. Target Users

- **Retailers & Kirana Stores:** Fast voice billing, batch/expiry tracking, barcode scanning, and customer *udhaar* management.
- **Wholesalers & Distributors:** Purchase orders, supplier performance tracking, multi-line GST invoicing, and receivables ageing.
- **Service & Small Trading Businesses:** Expense tracking, staff attendance/payroll, P&L reporting, and MSME loan/Udyam readiness.

---

## 4. Product Capabilities

### Voice-First Agentic AI
- **Multilingual Voice Console:** Browser speech recognition + audio transcription (`en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `bn-IN`, `mr-IN`, `gu-IN`) with spoken read-aloud responses.
- **Multi-Turn Slot-Filling:** Conversational flows for adding products (`name → unit → SKU → reorder level`), adding employees, and correcting sale terms before posting.
- **Specialized Agent Routing:** Dispatches requests across named domain agents — *Finance Agent*, *GST & Tax Agent*, *Inventory Agent*, *CRM Agent*, *Payroll Agent*, *Growth & Compliance Agent*, and *Orchestrator Agent*.
- **Human-in-the-Loop Safety:** Every financial mutation previews exact totals, taxes, and stock batches for explicit confirmation before atomic posting.

### Core Financial & Operational Modules
1. **Double-Entry Accounting:** Atomic journal postings using PostgreSQL numeric fields and Python `Decimal`, trial balance, P&L, balance sheet, and cash flow statements.
2. **Inventory & Batch Management:** Weighted-average cost valuation, batch codes, expiry tracking, 30-day expiry alerts, dead stock detection, and camera barcode scanning.
3. **GST Billing & Invoicing:** Fiscal-year invoice sequencing, per-line discounts, CGST/SGST/IGST/UTGST calculation, printable snapshots, and downloadable PDF invoices.
4. **Independent Tax Verification:** Recalculates posted output GST against line items, flags discrepancies, exports inward/outward GST CSV registers, and provides HSN/SAC code lookup and personal income tax estimates.
5. **Digital Khata (Credit & Receivables):** Customer/supplier ledgers, ageing buckets, partial collections, downloadable statements, and payment reminders (WhatsApp/SMS/Email + copy-ready text).
6. **Payments & Bank Reconciliation:** Cash, bank, and UPI tracking, CSV bank statement import and matching, plus optional Razorpay test payment links.
7. **Purchase Orders & Document Intelligence:** Supplier PO lifecycle, goods receipt, and invoice OCR extraction into editable purchase drafts.
8. **Employees & Payroll:** Staff directory, daily attendance & leave management, effective-month salary components, and printable itemized payslips.
9. **Business Intelligence & MSME Growth:**
   - Composite **Business Health Score** (0–100)
   - **Anomaly Detection** (duplicate amounts, invoice gaps, expense spikes, MAD outliers)
   - **Predictive Analytics** (28-day cash projection, 30-day revenue/demand forecast, What-If simulator)
   - **AI Growth Advisor** (Gemini-backed with deterministic local fallback)
   - **Government Schemes, Udyam Registration Guide & Loan EMI Calculator**
10. **Offline Resilience & PWA:** Installable Progressive Web App with service worker shell caching and an IndexedDB-backed offline expense queue.

---

## 5. System Architecture

| Layer | Technology | Responsibility |
| :--- | :--- | :--- |
| **Frontend** | Next.js 16 (App Router), React 19, Strict TypeScript | Responsive light/dark UI, SVG analytics, voice console, camera barcode scanner, PWA offline shell, same-origin `/api/*` proxy. |
| **Backend** | Django 5, Django REST Framework, Uvicorn | Authoritative business logic, role-based access control, multi-tenant isolation, `Decimal` financial engine, PDF generation. |
| **AI Orchestration** | LangGraph + Optional Gemini API | Local deterministic intent graph + optional Gemini natural-language parsing, transcription, and growth advisory. |
| **Data & Jobs** | PostgreSQL 17, Redis 7.4, Celery | ACID-compliant ledger persistence, caching, and scheduled alert/reminder background jobs. |
| **Deployment** | Docker Compose | One-command startup (`docker compose up --build`) on port `3000` with zero mandatory external API keys. |

---

## 6. Security & Reliability Principles

- **Zero-Key Foundation Startup:** All core accounting, inventory, voice, and reporting features operate locally without external credentials; optional cloud adapters surface explicit `"api key not set till now"` notices when unconfigured.
- **Tenant & Role Isolation:** Every API endpoint enforces authenticated business membership and role permissions (`owner`, `manager`, `accountant`, `cashier`, `stock`).
- **CSRF & Private Caching:** Cookie-authenticated writes are protected with CSRF tokens, and private financial responses are excluded from shared caches.
