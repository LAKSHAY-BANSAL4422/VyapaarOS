# VyapaarOS AI

VyapaarOS is a business workspace for inventory, billing, accounting and daily operations. It runs locally with Docker Desktop in Linux container mode. From the repository root run

```powershell
docker compose up --build --wait
```

Open [VyapaarOS](http://127.0.0.1:3000). Sign in to an existing workspace or register and add a business. **Open business books** takes you from the dashboard to the selected business. The public preview uses a separate fictional store. Startup migrations and seeding preserve existing businesses.

The first build downloads images and dependencies. Later builds reuse Docker layers and package caches. PostgreSQL and Redis keep named volumes across ordinary stops. Run `docker compose down` to stop. Source edits under frontend/app and backend reload in development. Rebuild after changing dependencies or Next configuration.

Compose runs four services by default. PostgreSQL and Redis are internal. Web and API ports bind to loopback. Copy .env.example to .env only to override local defaults before the first start. PostgreSQL initialisation variables apply to a new volume. No external API credentials are required. This configuration is intended for local development.

## Try the writable demo

For hands-on testing with populated books, an existing owner can use a separate fictional store called **Chandni Market · Demo**. From the project directory, substitute an existing business ID from its `/books/<id>` URL and run:

```powershell
docker compose exec api python manage.py seed_demo --practice-for-business <id>
```

Open the workspace URL printed by the command while signed in as that owner. Subsequent runs reopen the same demo and preserve edits. The store includes ten weeks of transactions, two tea batches, an open supplier order, bank statement rows, attendance and a posted payslip. The **Canteen tea order** invoice starts at ₹525 with ₹200 collected. In the voice assistant, try `stock TEA` or `sell 2 TEA at 100`.

## Record and collect a credit sale

1. In **Stock**, add a product with a unique SKU and, optionally, a barcode.
2. In **Transactions**, choose **Purchase**, select the product, enter the quantity and price, review the total and confirm. This adds stock and posts the journal.
3. Add a customer in **Contacts**. Include their billing address and GSTIN when applicable.
4. In **Transactions**, choose **Sale**, select credit settlement and the customer, then scan the barcode or select the product. Enter its quantity, price, optional discount, applicable GST and due date. Review and confirm.
5. Open the issued invoice from **Records** to view or print it. To collect part or all of the balance, choose **Receipt** in **Transactions** and search for the invoice number. The customer's statement shows each payment and the remaining balance.

## Other workflows

- **Stock** shows the quantity and expiry date for each batch. Enter a batch code on a purchase or when receiving a supplier order. On a sale, select the batch on each line. The voice assistant proposes unexpired batches in expiry order. The alerts inbox flags on-hand batches expiring within 30 days and those already expired.
- To return goods, open the original sale or purchase in **Records**, choose the return action, enter the quantities and reason, and review the amounts. The return first reduces the outstanding balance. Confirm the cash or bank amount when you pay or receive the remainder. The return document links back to the original.
- In **Reports**, apply a date range and download the inward or outward GST register. It lists the recorded documents, return adjustments and reversals, with separate CGST, SGST, UTGST and IGST columns. Supplier billing snapshots are available for purchases recorded since the batch and return update.
- In **Operations**, choose **Set salary rate** for an employee and effective month. **Post payroll** uses the applicable basic pay plus allowances, bonuses and approved overtime, less the entered deductions. **Open payslip** shows the posted calculation and offers printing. Earlier payroll records show the totals available at the time of posting.

- The dashboard shows business balances and monthly performance according to the signed-in person's role. Reports include profit and loss, stock planning, GST reconciliation, ageing, a general-ledger CSV, and price and expense scenarios.
- **Voice assistant** answers stock, cash balance and daily sales queries and prepares single-product cash sales in English or Hindi. Financial answers respect the user's role. Typed commands work without credentials. Microphone input and spoken answers depend on browser support.
- **Operations** records supplier orders and receipts, attendance, payroll and reminders. **Alerts** tracks due reminders, overdue invoices and purchases, and low stock. Read, snooze and dismissal preferences belong to each account.
- **Documents** extracts text locally from supported invoice images and saves the result after review. **Payments** supports statement CSV imports and matching. **Offline** queues confirmed expenses for the originating account and business and syncs when connectivity returns.

## Development checks

For password recovery, open **Account settings**, enter a recovery email and your current password, then select **Send verification email**. Django delivers messages to the API container's local development mailbox. From the project directory, substitute the address you entered:

```powershell
docker compose exec api python manage.py local_mail you@example.test
```

Open the displayed link and confirm the address. On the sign-in page, **Forgot password?** accepts your username and sends a link to its verified address. Read that message with the same command. Links expire after 30 minutes and can be used once. Keep them private. Recreating the API container clears its development mailbox. A real email provider is a later integration.

```powershell
docker compose ps
docker compose exec api python manage.py check
docker compose exec api python manage.py test
docker compose exec api python manage.py makemigrations --check --dry-run
docker compose run --rm --no-deps web npm run typecheck
docker compose run --rm --no-deps web npm run build
```

The API readiness probe at [localhost:8000/api/health/](http://127.0.0.1:8000/api/health/) checks PostgreSQL and Redis. To refresh alerts hourly in the background, run `docker compose --profile jobs up --build --wait`. Celery uses one worker slot. The default four-service setup refreshes alerts when the inbox opens.

See DEVELOPMENT_PLAN.md for the nine phases and all 20 modules. PROGRESS.md records verification and outstanding scope.
