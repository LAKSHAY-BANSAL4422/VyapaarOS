# VyapaarOS development plan

Use PROGRESS.md for verified workflows and outstanding product work. A checked item below has a working implementation at the scope described there. The module acceptance checklist tracks the broader requirements in PRODUCT_BRIEF.md.

## Phase 1 — Foundation

Build:

- [x] Repository.
- [x] Next.js frontend.
- [x] Django backend.
- [x] PostgreSQL.
- [x] Redis.
- [x] Docker Compose.
- [x] Authentication.
- [x] Business onboarding.
- [x] Database migrations.
- [x] Design tokens.
- [x] Light/dark themes.
- [x] Sidebar.
- [x] Global header.
- [x] Routing.
- [x] Base components.

Run initial builds and tests.

## Phase 2 — Core Business Engine

Build:

- [ ] Accounting.
- [ ] Inventory.
  - [x] Purchase and sale batches, expiry alerts, remaining quantities and batch-aware reversals.
- [ ] Billing.
  - [x] Partial customer and supplier returns, outstanding credit adjustments and cash or bank refunds.
- [ ] GST calculations.
  - [x] Period-based inward and outward GST registers with document-level returns and reversals.
- [ ] Digital khata.
- [ ] Payments.
- [x] Main dashboard.
- [x] Database seed command.
  - [x] Owner-scoped writable practice store with transaction history, stock batches, credit, bank reconciliation and payroll.

Ensure core modules work together before proceeding.

## Phase 3 — Voice and Agentic AI

Build:

- [x] Microphone interface.
- [ ] Speech-to-text.
- [ ] Multilingual processing.
- [x] LangGraph orchestration.
- [ ] Specialised agents.
- [x] Structured tools.
- [x] Clarification handling.
- [x] Confirmation.
- [x] Spoken responses for supported stock and financial queries in browsers with speech synthesis.
- [x] Contextual conversations.

Implement and test the complete voice-driven sale workflow.

## Phase 4 — Tax Verification and Document Intelligence

Build:

- [ ] Versioned tax rules.
- [ ] Independent tax verification.
- [ ] Discrepancy detection.
- [x] OCR.
- [x] Document extraction.
  - [x] Invoice OCR to editable supplier, item, quantity and GST fields with one-step purchase confirmation.
- [x] Review and confirmation.
- [x] Downloadable reports.

## Phase 5 — Business Operations

Build:

- [ ] CRM.
- [ ] Suppliers.
- [x] Purchase orders.
- [x] Employees.
- [x] Attendance.
- [x] Payroll.
  - [x] Effective-month salary rates, overtime and bonus inputs, and printable itemized payslips.
- [x] In-app notifications for low stock, overdue credit and due reminders.

## Phase 6 — Business Intelligence

Build:

- [x] Predictive analytics.
- [x] Demand forecasting.
- [x] Cash flow forecasting.
- [x] Growth advisor.
- [x] What-if simulations.
- [x] Anomaly detection.
- [x] Government schemes.
- [x] Daily voice briefings.

## Phase 7 — Integrations and Offline Support

Build:

- [ ] Razorpay.
- [ ] WhatsApp.
- [ ] Authorised GST adapters.
- [ ] Banking adapters.
- [ ] SMS.
- [ ] Email.
- [ ] PWA.
- [x] Offline operation queue.
- [x] Synchronisation.
- [ ] Conflict handling.

## Phase 8 — Premium Visual Polish

Complete:

- [x] Landing page.
- [ ] Advanced animations.
- [x] Hover, pressed and keyboard-focus states for workspace controls and summary links.
- [ ] Chart interactions.
  - [x] Compact role-filtered books navigation, collapsible report settings and monthly sales chart switching.
  - [x] Source all workspace trend and sparkline points from dated postings.
- [x] Voice entry, listening, processing, answer, sale review and typed fallback.
- [ ] Cursor effects.
- [ ] Responsive refinement.
  - [x] Voice-first workspace and collapsible mobile navigation.
- [ ] Accessibility.
- [x] Theme consistency.

Apply the base design system throughout earlier phases rather than postponing all styling.

## Phase 9 — Testing and Deployment

Complete:

- [x] Automated tests.
- [x] End-to-end tests.
- [ ] Security checks.
- [ ] Performance optimisation.
- [ ] Deployment configuration.
- [ ] Documentation.
- [ ] Demonstration instructions.

At the end of every phase:

- [ ] Run relevant tests.
- [ ] Fix discovered errors.
- [ ] Update PROGRESS.md.
- [ ] Document blockers.
- [ ] Identify next implementation steps.

If a session reaches its execution limits, preserve a precise continuation checklist.

Do not claim later phases were completed if they were not implemented.

---


## Module acceptance checklist

- [ ] MODULE 01 — Multilingual Voice Assistant
- [ ] MODULE 02 — Smart Accounting
- [ ] MODULE 03 — GST Management
- [ ] MODULE 04 — Independent Tax Verification
- [ ] MODULE 05 — Intelligent Inventory Management
- [ ] MODULE 06 — Smart Billing and Invoicing
- [ ] MODULE 07 — Digital Khata and Credit Management
- [ ] MODULE 08 — Payments and Cash Flow
- [ ] MODULE 09 — Customer Relationship Management
- [ ] MODULE 10 — Supplier Management
- [ ] MODULE 11 — Employee and Payroll Management
- [ ] MODULE 12 — AI Document Intelligence
- [ ] MODULE 13 — AI Business Growth Advisor
- [ ] MODULE 14 — Predictive Business Analytics
- [ ] MODULE 15 — Government Schemes and Financial Assistance
- [ ] MODULE 16 — Financial Anomaly Detection
- [ ] MODULE 17 — Intelligent Alerts and Reminders
- [ ] MODULE 18 — Daily AI Voice Briefing
- [ ] MODULE 19 — Unified Dashboard and Reports
- [ ] MODULE 20 — Accessibility and Offline Support
