# VyapaarOS AI — Development Plan & Milestone Checklist

This document tracks the engineering roadmap across all 9 phases and 20 business modules of VyapaarOS AI. See [PROGRESS.md](PROGRESS.md) for detailed release notes and verification logs.

---

## Phase 1 — Foundation & Architecture
- [x] Monorepo structure (`frontend/` Next.js App Router + `backend/` Django REST Framework)
- [x] PostgreSQL 17, Redis 7.4, and one-command Docker Compose setup
- [x] Cookie-based authentication, registration, local email verification, and password reset
- [x] Business onboarding, opening balances, and role-based access control (`owner`, `manager`, `accountant`, `cashier`, `stock`)
- [x] Design system tokens, light/dark themes, responsive sidebar, and global navigation

## Phase 2 — Core Financial & Inventory Engine
- [x] Double-entry accounting (`Decimal` precision, atomic journal postings, reversals, trial balance)
- [x] Inventory management (weighted-average cost, batch codes, expiry tracking, stock history, dead stock)
- [x] Billing & returns (fiscal-year invoice numbering, per-line discounts, downloadable PDF invoices, partial customer/supplier returns)
- [x] GST calculations & period-based inward/outward GST CSV registers
- [x] Digital *khata* (credit sales, receivables/payables ageing, partial collections, contact statements)
- [x] Payments & bank reconciliation (cash/bank/UPI postings, CSV bank statement import and matching)
- [x] Main executive dashboard & owner-scoped writable practice seed (**Chandni Market · Demo**)

## Phase 3 — Voice & Agentic AI
- [x] Browser microphone speech recognition & typed command console
- [x] Optional Gemini audio transcription (`transcribe/`) and natural-language intent parsing
- [x] Multilingual support (`en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `bn-IN`, `mr-IN`, `gu-IN`) + Hinglish parsing
- [x] LangGraph orchestration with structured tools and multi-turn slot-filling (`add_product`, `add_employee`)
- [x] Specialized named agents (*Finance*, *GST & Tax*, *Inventory*, *CRM*, *Payroll*, *Growth & Compliance*, *Orchestrator*)
- [x] Human-in-the-loop sale/credit/expense/purchase/receipt review & spoken confirmation

## Phase 4 — Tax Verification & Document Intelligence
- [x] Versioned personal income tax estimator & independent output GST verification
- [x] Tax discrepancy detection & HSN/SAC code lookup
- [x] Invoice OCR extraction (`documents/extract/`, `documents/parse/`) with editable human review and one-step purchase posting
- [x] Downloadable PDF invoices, CSV registers, and general-ledger exports

## Phase 5 — Business Operations & Alerts
- [x] CRM insights (top customers by revenue, order count, last purchase date)
- [x] Supplier performance analysis (fill rate, average lead time, total spend) & purchase order lifecycle
- [x] Employees, daily attendance, leave management, effective-month salary rates, and printable itemized payslips
- [x] In-app alerts inbox (low stock, overdue credit, 30-day batch expiry, due reminders) with snooze/dismissal

## Phase 6 — Business Intelligence & MSME Growth
- [x] Composite Business Health Score (0–100)
- [x] Anomaly detection (duplicate amounts, invoice gaps, expense spikes, MAD outliers)
- [x] Predictive analytics (30-day revenue/demand forecast, 28-day cash flow projection, What-If simulator)
- [x] AI Growth Advisor (Gemini-backed with deterministic local fallback)
- [x] Government schemes directory (7 MSME schemes), Udyam registration guide, and Loan EMI calculator
- [x] Spoken daily business briefing (English & Hindi)

## Phase 7 — Integrations & Offline PWA
- [x] Razorpay test payment-link adapter (with explicit `"api key not set till now"` when unconfigured)
- [x] WhatsApp, SMS, and Email payment reminder dispatch endpoint + copy-ready text fallback
- [x] Camera barcode scanning in Stock (`BarcodeDetector` + manual fallback)
- [x] Progressive Web App (`manifest.webmanifest`, `sw.js` shell caching, `beforeinstallprompt` install button)
- [x] IndexedDB offline expense queue & synchronization
- [ ] Multi-location inventory & advanced offline conflict resolution (future commercial scope)

## Phase 8 — Visual Polish & Accessibility
- [x] Executive landing page, modern split-screen auth, and smooth panel transitions
- [x] Interactive SVG charts (area, bar, donut, risk gauge, sparklines)
- [x] Custom SaaS navigation dropdown, stacked proactive alerts, and light/dark theme parity
- [x] Mobile-responsive workspace and keyboard search (`Ctrl+K`)

## Phase 9 — Testing & Release Readiness
- [x] 41 Django integration tests covering tenant isolation, accounting, voice AI, Tier 1–3 features
- [x] Strict TypeScript check (`tsc --noEmit`) & Next.js production build (`next build --webpack`)
- [x] One-command Docker Compose startup on port `3000` with `.env.example` and zero mandatory secrets
