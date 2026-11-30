# VyapaarOS project status

Updated 30 November 2026. The application and its local development environment are in active development. PRODUCT_BRIEF.md contains the full product requirements. DEVELOPMENT_PLAN.md tracks scope by phase.

## Working modules

| Area | Available in the app |
| --- | --- |
| Accounts and onboarding | Registration, sign-in, verified local recovery email, password reset, multiple businesses, initial balance and CSV setup, memberships, and role-aware navigation. |
| Accounting and inventory | Atomic double-entry journals, decimal amounts, weighted-average inventory cost, opening imports, catalogue editing, category and barcode search, stock history, financial reversals and trial balances. |
| Billing and credit | Reviewed purchases and sales, per-line discounts, domestic GST, fiscal-year invoice numbers, printable billing snapshots, searchable unpaid documents, partial collections and payments, ageing and downloadable contact statements. Existing invoices without a fiscal sequence remain accessible by record ID. |
| Payments and reconciliation | Cash, bank and UPI postings, CSV bank statement import and manual matching. The existing optional payment-link adapter is for test accounts. Local financial workflows require no provider credentials. |
| Voice assistant | Local LangGraph prepares single-product cash sale proposals. English and Hindi commands can also retrieve stock and role-authorized financial summaries. Speech input and read-aloud use available browser services. The user confirms every sale. |
| GST, tax and documents | Independent recalculation of recorded output GST and discrepancy reporting. A limited, versioned personal-income tax estimator. Local image OCR with editable human review. |
| Business operations | Customer and supplier records, billing addresses, supplier purchase orders and goods receipt, employee records, attendance and monthly payroll. |
| Reporting and planning | Dashboard metrics, P&L, balance sheet, cash flow, monthly sales and CSV export. Demand estimates, price and expense what-if scenarios, a 28-day weekly cash projection with a chronological holdout comparison, and a spoken daily briefing. |
| Alerts and offline work | Low stock, overdue receivables and payables, due reminders, per-user read, snooze, dismissal and resolution history. Hourly refresh with the optional Celery jobs profile. The offline expense queue binds confirmed writes to their original business and account. |

## Development environment

The default Compose stack runs Next.js on Node 24, Django on Python 3.12, PostgreSQL 17 and Redis 7.4. It starts with the command in README.md and serves the app on port 3000. PostgreSQL and Redis use persistent volumes. Container health checks, dependency caching, polling-based source reload and an optional single-slot worker support local development.

A seeded, read-only fictional store is isolated from private workspaces. Startup runs migrations and seeding against the existing volume. Real business records remain private.

The optional private practice seed creates **Chandni Market · Demo** under the specified owner. It contains ten weeks of transactions, a partially collected invoice, per-batch stock, an open order, a bank matching exercise, a payslip and alerts. Re-running it preserves the owner's practice edits. README.md covers setup.

## Verification

### Tier-3 Features: Camera Barcode Scanner, Udyam/EMI Calculator, Messaging Reminders & PWA · 30 November

- **MSME Loan EMI Calculator & Udyam Registration Guide**: Added interactive EMI calculator and Udyam/MUDRA/CGTMSE eligibility checklist in `reports.tsx`, plus voice handlers (`handle_emi_or_udyam_query` in `voice.py`) for `"EMI 100000 at 12% for 12 months"` (`Finance Agent`) and `"udyam registration"` (`Growth & Compliance Agent`).
- **Camera barcode scanning in Stock**: Added a **Scan barcode** camera button in `catalogue.tsx` using `navigator.mediaDevices.getUserMedia` and `BarcodeDetector` to filter stock by scanned barcodes, with graceful manual fallback on unsupported browsers.
- **WhatsApp, SMS & Email payment reminders**: Added `POST /api/books/<id>/reminders/send/` in `cloud.py` / `urls.py` returning HTTP 503 `"api key not set till now"` when gateway credentials (`WHATSAPP_API_KEY`, `TWILIO_API_KEY`, `SMTP_HOST`) are unset, and added reminder buttons plus one-click **Copy text** fallback in `payments.tsx`.
- **PWA install prompt & offline shell**: Added `pwa-install.tsx` (service worker registration + `beforeinstallprompt` **Install App** button in `workspace-nav.tsx`) and enhanced `sw.js/route.ts` with static shell asset caching while keeping private API/SSR responses uncached.
- **Verification**: All 41 Django tests (`python manage.py test`), `tsc --noEmit`, and `next build --webpack` passed.

### Tier-2 Features & UI/UX Polish · 30 November

- **Interactive multi-turn voice slot-filling**: Fixed `handle_pending_action` and `handle_incomplete_intent` in `voice.py` (plus `cloud.py` and `voice.tsx` / `voice-sale.tsx`) so adding products collects `name` → `unit` → `sku` → `reorder_level` step-by-step and waits until every field is provided before creating the item and navigating to Stock.
- **UI/UX polish & resilient Gemini fallback**:
  - Separated proactive alerts (`Low stock alert` and `Pending dues`) onto dedicated stacked rows in `books.tsx` and `styles.css`.
  - Formatted numbered/bulleted AI Growth Advisor recommendations (`reports.tsx`) and voice answers (`voice-sale.tsx`) into clean bulleted lists instead of single-line paragraphs, and added a data-driven local fallback in `cloud.py` `explain()` when Gemini returns HTTP 429.
  - Replaced the native `<select>` section dropdown in `book-navigation.tsx` with a custom, spacious white-card dropdown menu matching modern SaaS aesthetics (`styles.css`).
- **CRM insights, supplier performance & dead stock**: Added `crm_insights` (top customers by revenue and last purchase date), `supplier_performance` (fill rate, average lead time, total spend), and `dead_stock` (in-stock items with zero sales in 30 days) to `reports.py` and `reports.tsx`.
- **Dashboard batch expiry alerts**: Added `expiring_batches` (30-day window + expired batches) to `overview.py` and surfaced a **Batch Expiry Alerts** card in `summary.tsx`.
- **HSN/SAC lookup, leave management, named agents & regional languages**: Added Indian GST HSN/SAC lookup (`handle_hsn_sac_query`), voice leave marking (`handle_leave_command`) and monthly `leave_summary` (`operations.py` / `operations.tsx`), specialized agent labels (`GST & Tax Agent`, `Inventory Agent`, `Payroll Agent`, `CRM Agent`, `Finance Agent`, `Growth & Compliance Agent`, `Orchestrator Agent`) in voice responses (`voice.py` / `voice-sale.tsx`), and regional speech language options (`ta-IN`, `te-IN`, `bn-IN`, `mr-IN`, `gu-IN`) in `voice-sale.tsx`.
- **Verification**: All 40 Django tests (`python manage.py test`), `tsc --noEmit`, and `next build --webpack` passed.

### Tier-1 Polish: Dark Mode, PDF Invoices, Health Score, Anomaly Detection & Predictive Analytics · 30 November

- **Dark mode & page transitions**: Fixed hardcoded light-theme colors in `styles.css` (`.auth-form input`, `.auth-fields`, `.auth-error`, `.voice-composer input`, `.voice-language option`, `.briefing-audio-btn`, `.download-pill-link:hover`) to use CSS theme variables, and added smooth `panelEnter` transitions for workspace/tab panels.
- **Voice UX polish**: Added speech-synthesis `Stop speaking` button, automatic speech cancellation when starting the microphone or typing/running a new command, and replaced the chaotic `Try ...` text block with clean, clickable quick-command chips (`voice-sale.tsx`).
- **Modern split-screen auth**: Redesigned `/login` and `/register` (`auth-screen.tsx`, `forms.tsx`, `styles.css`) with a responsive two-column fintech layout.
- **Downloadable PDF invoices**: Added zero-dependency PDF 1.4 generation (`backend/business/pdf.py`) served via `GET /api/books/<id>/documents/<entry>/?format_type=pdf` and a **Download PDF** action on the document detail page.
- **Business Health Score**: Added deterministic `0–100` `health_score` (`profitability`, `liquidity`, `receivables`, `inventory`) in `overview.py` and displayed it on `/workspace`.
- **Anomaly detection & predictive analytics**: Expanded `reports.py` and `reports.tsx` with same-day duplicate amount detection, FY invoice sequence gap detection, expense spike detection (>50% above prior average), 30-day revenue/expense/profit projections, and top-demand unit forecasts.
- **Verification**: All 38 Django tests (`python manage.py test`), `tsc --noEmit`, and `next build --webpack` passed.

### Full-dashboard voice control, business advisor, government schemes and proactive alerts · 30 November

- **Full-dashboard voice control**: Extended the local and Gemini-backed voice command router (`voice.py` and `cloud.py`) and the workspace voice UI (`voice.tsx`, `voice-sale.tsx`, `books.tsx`) to support tab navigation (`"show reports"`, `"go to stock"`), product and contact creation (`"add product Sugar SKU SUGAR unit kg"`, `"add customer Mohan"`), expense/purchase/receipt proposals (`"expense 500 for electricity"`, `"purchase 50 rice from Peepal at 60"`, `"receipt 1000 from Rahul"`), outstanding receivables (`"who owes me"`), and P&L summaries (`"profit"`).
- **Business growth advisor & government schemes**: Added voice-triggered business growth advice (`"business advice"`) with optional Gemini personalization and static fallback, plus a 7-scheme Indian MSME directory (`"government schemes"` covering PM SVANidhi, PMEGP, Udyam Registration, MUDRA Yojana, Stand-Up India, CGTMSE, and GeM Portal).
- **Proactive dashboard alerts**: Added a top-level proactive alert bar in `books.tsx` surfacing low-stock SKUs with one-click reorder navigation and pending customer dues with one-click collection navigation.
- **Verification**: All 37 Django integration tests (`python manage.py test`), strict TypeScript (`npm run typecheck`), Next.js production build (`npm run build`), and live HTTP end-to-end smoke checks against the running Compose stack passed.

### Reports and analytics controls · 30 November

Business books now has one grouped section picker, a search shortcut and a direct Analytics action. Report settings show the active period and reveal date, GST and scenario inputs on request. Desktop and mobile Edge checks at 1440 and 390 CSS pixels covered section switching, keyboard search, changing the accounting period and switching chart type in a seeded QA business. The production build, TypeScript check and 31 Django tests passed.

The broader browser smoke run stopped at the separate workspace overflow check. In a seeded workspace the document measured 340 pixels at a 320-pixel viewport. It fit at 390 and 1440 pixels.

### Voice, ledger history, invoice-to-purchase and optional cloud features · 30 November

- **Hinglish voice sale**: Voice commands parse Hinglish and Hindi sales (e.g., `"Aaj 10 packets rice 100 rupaye per packet beche"`, `"Aaj 10 packets chawal 100 rupaye mein beche"`), support quantity/price/product corrections and GST selection (`intrastate`, `interstate`, `ut`), preview the total before posting, navigate to the issued fiscal invoice, and speak confirmation.
- **Ledger-backed workspace trends**: Workspace revenue trajectory and all four KPI sparklines (`overview.py` weekly aggregates) and the public demo analytics use dated ledger postings rather than estimated ratios.
- **Voice connected to books**: Voice commands now handle customer credit drafts (`"Rahul ke naam ₹2,000 udhaar likho"`), customer balance queries (`"Rahul ka udhaar kitna hai"`), GST verification (`"GST check"`), income tax checks (`"income tax on 1400000"`), stock-reorder questions (`"stock reorder"`), and the daily briefing in English or Hindi (`hi-IN` / `en-IN`). Reports also lets the user switch and speak the daily briefing in English or Hindi.
- **Invoice upload to purchase**: Document OCR extracts editable supplier, item, quantity, price, and GST fields (`documents/extract/` and `documents/parse/`) and previews/posts the purchase atomically to stock and accounts after human confirmation.
- **Key-free startup with explicit missing-key notices**: Startup and all core workflows run without external credentials. Optional cloud actions — Gemini audio transcription (`transcribe/`), Gemini trend explanation and growth advisor (`explain/`), Gemini invoice field extraction (`documents/parse/`), Google Vision OCR (`documents/extract/`), and Razorpay test payment links (`payments/`) — return HTTP 503 `"api key not set till now"` and display `"api key not set till now"` when keys are unset.
- **Verification**: `manage.py check`, `makemigrations --check --dry-run`, all 36 Django integration tests, strict TypeScript (`npm run typecheck`), Next.js production build (`npm run build`), and live HTTP end-to-end smoke checks against the running Compose stack passed.

### Minimum remaining work beyond this round

- Verify physical microphone speech recognition on a real audio device (browser speech synthesis and typed/simulated transcript flows were checked).
- Exercise Razorpay test checkout and signed webhook, Gemini transcription/explanation/parsing, and Google Vision OCR against live provider credentials when configured.
- Broaden the remaining longer-term scope in DEVELOPMENT_PLAN.md (multi-location inventory, leave approvals, statutory deductions, offline conflict resolution, security/load testing and hosted deployment).

### Voice-first workspace · 29 November

- The business overview and books open with a microphone for trading roles. The voice console supports English and Hindi, a typed fallback, spoken replies and a review step before posting a sale. The public store has a read-only voice demo for its latest sale and customer dues.
- The redesigned sign-in, workspace and business books use a bundled font, accessible button states, light and dark themes, and mobile navigation. The workspace keeps the active business and its role-restricted figures together.
- The production frontend build and all 31 Django tests passed. Edge checks exercised the public demo, cash and stock queries, a simulated microphone transcript, unavailable speech recognition, and sale review. The workspace was checked at 320, 390 and 1440 CSS pixels. Physical microphone recognition still needs a device check.

### Executive Analytics, Modern Visual Identity and Refined Fintech Interactions · 29 November

- Engineered a zero-dependency, React 19-compatible interactive SVG analytics and charting suite (`InteractiveAreaChart`, `InteractiveBarChart`, `DonutChart`, `SegmentedRiskGauge`, and `Sparkline`) with smooth cubic Bézier curves, multi-stop area gradients, and hover tooltips with crosshairs.
- Refined card hover interactions with smooth, calm hardware-accelerated transitions (gentle translateY lift, emerald border highlight, and soft shadow bloom), completely eliminating dizzying 3D card tilts, transform clashes, and jitter.
- Streamlined the landing page (`/`) with a clean two-column layout, voice wave preview, and core architectural trust pills.
- Transformed the Workspace dashboard (`/workspace`) and `Summary` view with executive KPI metric cards featuring animated SVG sparklines and margins, an interactive revenue trajectory curve vs working capital donut chart, a liquidity pulse meter, and fail-safe financial formatting.
- Overhauled the Reports suite (`/books/[id]?view=Reports`) replacing plain HTML meters with interactive bar/curve monthly sales charts, a side-by-side What-If profit simulation visualizer, a 28-day cash projection dashboard, an inflow vs outflow liquidity bar, a credit ageing risk radar, and balance sheet proportion bars.
- Elevated the public Kirana demo store (`/demo`) with an interactive weekly sales trendline, peak revenue day callouts, and metric cards with mini sparklines.

### Inventory, payroll and GST registers · 29 November

- Purchase lines and supplier-order receipts accept an optional batch code and expiry date. Existing stock remains available as unassigned inventory. Manual sales select their source batch. Voice sale proposals select the earliest unexpired batches and show them during review. Stock history aggregates multiple batches on the same document, and alerts track expiring quantities.
- Finance users can post partial customer and supplier returns from the original document, review the allocation between outstanding credit and cash or bank, and print a linked adjustment. Each return restores or removes the original batch quantity. Customer returns restore the original cost. Supplier returns remove current weighted-average stock cost and post the difference against cost of sales.
- Inward and outward GST registers export the selected period with document IDs, original invoice numbers, counterparty snapshots, signed returns and reversals, and four tax components. Older purchases retain the billing details originally recorded.
- Salary rates take effect by pay month. New payslips preserve the employee identity, base salary, allowance, bonus, overtime hours and rate, deductions and net pay. Earlier payslips preserve their recorded gross and net amounts. Payroll documents use the same finance-role restrictions as the payroll ledger.

- All 30 Django tests passed against PostgreSQL, and Django reported no migration drift through migration 0016. The strict TypeScript check and optimized Next.js build passed. The earlier checkout flow was also exercised on a separate local stack serving the production frontend.
- Database integration tests exercise tenant isolation, role permissions, registration and recovery, invoice numbering across fiscal years, retries, settlement and reversal balances, discounted GST, stock costs, dashboard figures, OCR review, payroll, bank matching, forecast arithmetic, and alert recurrence and visibility.
- The final Edge run on the default stack passed with no browser errors. It covered mobile onboarding, a barcode-based batch purchase, a credit invoice and partial receipt, a batch-aware voice sale, profit scenarios, the outward GST download, alert snooze and restore, offline synchronisation, a split refund, a printed-format payroll document and signed-out redirects. Fresh successful browser runs create private QA accounts.
- The README lists the Django, migration drift, TypeScript and production build checks. Hosted CI and deployment are separate from the local checks.
- Playwright and Context7 were configured on the host but did not expose callable tools in this chat. The OpenAI Developer Documentation MCP was available. Browser plugin not available. The local browser smoke tests use Playwright with Edge.

## Remaining product work

- Broaden voice intent and language coverage, including conversational corrections and hardware microphone verification. Key-free voice currently supports a defined command set.
- Extend inventory to multiple storage locations, and broaden tax treatments and verification coverage. Payroll still needs leave approval, check-in and check-out, and statutory deduction cases from the product brief.
- Expand forecasts, anomaly investigation, scheme eligibility, notification preferences, document extraction and offline workflows beyond confirmed expenses.
- Complete accessibility and load testing, production hosting, backup and restore drills, and release verification. External provider credentials and live integrations are deferred.
