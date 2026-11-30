# VyapaarOS project instructions

Read PROGRESS.md and DEVELOPMENT_PLAN.md before extending a workflow. Keep all 20 modules in scope and update the checklist and test evidence as work lands.

Use Next.js App Router with strict TypeScript. Keep identity, permissions, tenant isolation, financial calculations and persistence in Django. Proxy browser API requests through the same origin. Protect cookie-authenticated writes with CSRF. Keep private responses out of shared caches.

Use PostgreSQL numeric fields and Python Decimal for money. Post financial actions atomically, preserve audit records, and verify tenant isolation through API tests. Use fictional data only in explicitly labelled demonstrations.

Retain one-command startup on Docker Desktop with Node 24, Python 3.12, PostgreSQL 17 and Redis 7.4. Keep paid integrations and provider credentials out of foundation startup. Run relevant container tests, type checks and builds before marking features complete.
