# AI Business Intelligence & Data Analytics Platform

<img src="frontend/src/app/icon.svg" alt="AI Business Intelligence & Data Analytics Platform logo" width="64" height="64" />

Business analytics for a company that keeps its numbers in spreadsheets.
Upload a sales file or a warehouse stock sheet, see the dashboard, and
ask questions in plain English. Every number comes from your own rows,
and the page shows how it was counted. Empty screens say they are empty.

Built by Muhammad Akhtar, AI Engineer. More about him at the end of
this file.

## What works today

Working now:

- Register, login, logout, and profile name update
- Creating an organization at registration, and more organizations later
- Roles: organization admin, analyst, manager
- Admins can add existing users to their organization
- Tenant isolation: a user can only see their own organization's data
- CSV, Excel (.xlsx), and PDF upload (admin and analyst; managers
  cannot upload). A PDF must contain a clear table with a header row;
  the best table is extracted with pdfplumber and then treated exactly
  like a CSV. A PDF with no readable table is rejected with guidance,
  never guessed at
- The Data sources page shows file templates before you upload: a
  sales template and a warehouse inventory template, each with the
  full column list, example rows, a plain-English column guide, and
  CSV and Excel download buttons. Fill in your rows, keep the column
  names, and upload.
- Sales files and store/warehouse inventory files are both supported.
  Inventory columns are detected by header (product_name, stock or
  quantity_on_hand, warehouse or store, reorder_level, unit_cost or
  unit_price, supplier, expiry_date, category) and each file is
  classified as sales, inventory, or mixed, shown as a badge in the UI.
  Example inventory header:
  `product_name,category,warehouse,stock,reorder_level,unit_cost,supplier`
- Store/warehouse analytics: total units in stock, stock value
  (stock x unit cost), low-stock items (at or below the reorder
  level, or 5 units by default when the file has no reorder column),
  out-of-stock items, and stock by warehouse and category
- Market demand analysis joins sales history with inventory (same
  mixed file, or the latest sales + inventory files in the
  organization, matched by product name): average monthly demand per
  product, recent 3-month demand vs earlier months with rising /
  falling / stable trend, next-month demand estimate, stock cover in
  days, and a reorder suggestion quantity. With only sales, demand
  answers and stock is honestly unavailable; with only inventory,
  stock answers and demand is honestly unavailable
- Upload checks: file type, size limit (10 MB), row limit (50,000),
  empty or corrupt files rejected with a clear message
- Data profiling: column types, missing values, duplicate rows, numeric
  ranges, date ranges, top text values, and detected column roles
  (revenue, order, customer, product, category, date, status, and more)
- KPI summary computed only from uploaded rows: total revenue, orders,
  customers, average order value, monthly trend, top products, revenue
  by category, and customer activity, with date and category filters
- Every summary includes a calculation context: rows counted, statuses
  excluded, columns used, and honest notes when a column is missing
- AI analyst chat: ask about the whole uploaded file in plain English,
  including imperfect wording. Supported questions include revenue,
  orders, customers, and average order value for a period or category
  ("Furniture revenue in June 2025", "How many orders in December?");
  top and worst products, categories, and customers by revenue or
  quantity; how many products, customers, or categories are in the file
  and their lists; which products did not sell this month and which
  customers did not buy; total quantity sold and quantity by product;
  biggest and smallest order; cancelled, refunded, and pending order
  counts and amounts; "What is in this file?" for a data overview;
  monthly trend, period comparison, inactive and repeat customers,
  why revenue changed, forecast, and report generation; warehouse
  stock ("how much product in warehouse", "stock in Lahore
  warehouse", low stock, out of stock, stock value); and market
  demand ("market demand of Standing Desk", "which product demand is
  increasing", "which product will finish soon", "what should I
  reorder next month"). Questions the columns cannot answer, such as
  stock on hand from a sales file alone, get an honest explanation
  and the closest answer the data supports.
  With an LLM key configured (see below), the analyst becomes a full
  AI assistant: natural conversation about the uploaded data,
  follow-ups ("and last month?", "why?"), and business advice ("how
  can I increase sales?", "which product should I promote?"). Python
  first builds a compact facts packet from your rows (totals, monthly
  series, top/bottom products, categories, customers, statuses,
  inventory, market demand and stock cover, plus the exact calculated
  result when the question matches a calculable intent). The model
  may only quote numbers from that packet; a numeric guard retries
  once and then removes sentences with unverified large numbers.
  Facts, patterns, and suggestions stay separate, advice is labelled
  as suggestion, and off-topic questions are politely redirected.
  Without a key, the rule-based engine still answers every calculable
  question and says plainly that a key enables full conversation.
  A LangGraph workflow understands the question into a validated query
  plan, then deterministic Python calculates the answer from stored
  rows. Answers include a chart, a table, and the calculation context,
  with verified findings, observed patterns, labelled hypotheses, and
  suggested next steps kept separate. Ambiguous or unsupported
  questions get an honest clarification, never a guessed number.
  "Forecast next 3 months revenue" runs the forecasting baseline and
  "Generate a revenue report" saves a real report you can download.
  Conversation history is saved per user and organization.
- Reports: sales, revenue, customer, product, and forecast reports are
  saved as snapshots of verified numbers and download as PDF, Excel
  (multi-sheet), or CSV with the calculation context included
- Forecasting baseline: naive last value, 3-month moving average, and
  linear trend compete in a time-aware backtest (train on earlier
  months, test on the held-out last months); the winner forecasts
  1-6 months with an uncertainty band, method, backtest error, and
  limitations shown. Under 4 months of history, no forecast is shown
- Anomaly detection: months and days whose counted revenue stands far
  out from the typical period are flagged with the expected range,
  deviation, and a plain explanation
- Audit log for auth, organizations, uploads, deletes, analyst
  queries, and report creation and export
- Health endpoint that honestly reports database trouble
- Rate limiting on login and register

Frontend pages, all wired to the real API: landing, register, login,
dashboard (KPI cards, monthly revenue trend, top products and revenue by
category as ranked lists showing each revenue number with its percentage
share of total counted revenue, date/category filters, calculation
context, honest empty state), data
sources (drag-and-drop CSV/Excel upload with progress, profile, 20-row
preview, admin delete with confirmation), AI analyst (source selector,
example questions, answer cards with charts and calculation context,
conversation history), advanced analytics (forecast chart with
uncertainty band, backtest errors, limitations, unusual periods),
reports (create, view sections, download PDF/Excel/CSV), and
organization (members with initials avatars, admin add-member,
profile name edit). Light and dark themes both work. Security work is in: security headers on API responses, CORS
limited to the configured origins and the methods and headers the
frontend sends, tenant-isolation tests on every organization-scoped
endpoint, prompt-injection and plan-bound tests for the analyst,
upload filename path stripping, and spreadsheet formula-injection
escaping in CSV and Excel exports.

This is still not production-ready. Read "Known limitations" below
before putting real company data in it.

## Technology

- Backend: Python 3.12, FastAPI, Pydantic
- Database: MongoDB, through the PyMongo driver. We picked PyMongo over an
  async driver because the record handling is simple, and the
  analysis work is CPU work in Python anyway. One simple, well-tested
  driver keeps the code easy to follow.
- Passwords: bcrypt hashing. Sessions: JWT with expiry.
  Logout raises a token version number on the user record, so old tokens
  stop working at once.
- Frontend: Next.js (App Router), TypeScript strict, Tailwind CSS,
  Recharts, lucide-react icons. Warm orange primary (#ea580c) with teal
  secondary accent (#0d9488) on warm cream tints, warm dark variant at
  night. All theme colours live
  as CSS variables in `frontend/src/app/globals.css`, light and dark.
- AI analyst: LangGraph workflow (authenticate, understand, route,
  validate plan, execute, analyze, chart, insight, save, respond).
  Calculable questions become a validated query plan and deterministic
  Python calculates the exact answer. With a model configured (set
  `LLM_API_KEY`, `LLM_MODEL`, and optionally `LLM_BASE_URL` for any
  OpenAI-compatible endpoint), the full assistant layer writes the
  conversational answer from a facts packet calculated in Python,
  with recent conversation history for follow-ups and a numeric guard
  against invented figures. The model never sees raw rows. Without a
  key, the built-in rule-based parser answers calculable questions.
  Each answer says which engine produced it, in plain words. If the model
  fails or times out, the deterministic answer is used and labelled
  accordingly. Relative periods ("this month") anchor to the latest
  date in the data source, shown in the calculation context.
- Data: pandas reads CSV and Excel uploads (openpyxl for .xlsx),
  pdfplumber extracts tables from PDF uploads, and Python calculates
  every KPI, inventory total, and demand figure. External MongoDB
  connections come later.

## Run with Docker (recommended)

You need Docker Desktop running, and internet for the first build.

```powershell
cd path\to\ai-business-intelligence-platform
Copy-Item .env.example .env
docker compose up --build
```

Then open:

- AI Business Intelligence & Data Analytics Platform app: http://localhost:3000
- Health check: http://localhost:8000/health
- API documentation: http://localhost:8000/docs

Stop it with Ctrl+C, then `docker compose down`.
Your data stays in a Docker volume between runs.

Before any real deployment, edit `.env` and set a long random
`JWT_SECRET`. In production mode the backend refuses to start with the
default secret.

## Try it with the sample file

`samples/sample-sales.csv` is sample data made only for trying the
upload. It is not real business data and its numbers are not real
results. It has 39 order rows over 12 months of 2025, with products,
categories, customers, discounts, and completed, paid, delivered,
shipped, cancelled, refunded, and pending statuses, so you can see
the revenue rule work. After registering, upload it from the Data
sources page. You should see 36 counted orders, 8 customers, counted
revenue of 1,317,420.00, and cancelled, refunded, and pending rows
listed as excluded in the calculation context.

`samples/sample-inventory.csv` is the matching store/warehouse file:
8 stock rows for the same 6 products in Lahore and Karachi
warehouses. Upload it too and the dashboard shows 215 units in
stock, stock value 1,161,300.00, 3 low-stock items, and 1
out-of-stock item, plus market demand joined from the sales sample
(for example Notebook Pack demand rising, Standing Desk and Monitor
Arm falling, Wireless Keyboard finishing within about one month).
Ask the analyst "how much product in warehouse", "which products
are low stock", or "what should I reorder next month".

## Enable the full AI assistant (optional)

Without a key, the rule-based engine answers calculable questions.
For full conversation, follow-ups, and business advice, add one
provider to `.env` (Groq shown; any OpenAI-compatible endpoint
works). Never share the key or commit `.env`:

```text
LLM_API_KEY=your_groq_key_here
LLM_MODEL=llama-3.3-70b-versatile
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_TIMEOUT_SECONDS=20
```

Restart the backend after saving. Answers then say the assistant
chat is on, and that the numbers were counted from your file.

## Run without Docker (development)

You need Python 3.12, Node 24, and a MongoDB you can reach: either a
local MongoDB service or a free MongoDB Atlas cluster. Put its
connection string in `MONGODB_URI` in `.env` (never share that file).

Backend, in PowerShell from the project root:

```powershell
Copy-Item .env.example .env
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend, in a second PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

Then open http://localhost:3000. With Atlas, also allow your IP
address in the Atlas network access settings, or the backend cannot
connect. The health check at http://localhost:8000/health tells you
honestly whether the database answered.

## Environment variables

Copy `.env.example` to `.env` and change the values there. Never
commit or share a real `.env` file.

| Variable | What it does | Default |
| --- | --- | --- |
| APP_ENV | development or production; production refuses a weak secret | development |
| JWT_SECRET | Signs login tokens. Set a long random value, never share it | dev placeholder |
| JWT_EXPIRE_MINUTES | Login token lifetime | 60 |
| MONGODB_URI | MongoDB connection string (Docker sets this for you) | mongodb://mongo:27017 |
| MONGODB_DB_NAME | Database name | ai_business_intelligence |
| CORS_ORIGINS | Browser origins allowed to call the API, comma separated | http://localhost:3000 |
| AUTH_RATE_LIMIT_PER_MINUTE | Login/register attempts per minute per address | 30 |
| ANALYST_RATE_LIMIT_PER_MINUTE | Analyst questions per minute per user | 20 |
| BCRYPT_ROUNDS | Password hashing cost | 12 |
| MAX_UPLOAD_MB | Largest upload file | 10 |
| MAX_DATASET_ROWS | Most rows in one data source | 50000 |
| LLM_API_KEY | Optional. Empty means the rule-based analyst; set it (with LLM_MODEL) for the full AI assistant | empty |
| LLM_MODEL | Optional model name, needed with the key | empty |
| LLM_BASE_URL | Optional OpenAI-compatible endpoint | empty |
| LLM_TIMEOUT_SECONDS | How long to wait for the model | 20 |
| NEXT_PUBLIC_API_URL | Backend address as the browser sees it; baked in at frontend build time | http://localhost:8000 |

## Deployment

The platform has three parts: MongoDB, the backend, and the frontend.
You can run all three on your own PC with Docker, or put them online
with MongoDB Atlas, Render, and Vercel. Nothing here needs a paid plan
to try, but free tiers sleep when idle, so the first request after a
quiet period can be slow. That is normal on free hosting.

### Option 1: Local Docker deployment

You need Docker Desktop running and internet for the first build.

```powershell
cd path\to\ai-business-intelligence-platform
Copy-Item .env.example .env
docker compose up --build
```

Open http://localhost:3000 for the app and
http://localhost:8000/health for the health check. Stop with Ctrl+C,
then `docker compose down`. Your data stays in the Docker volume;
do not add `-v` unless you want the data deleted.

Two notes from real use on a slow connection:

- If package downloads time out, build one service at a time so the
  downloads do not fight for bandwidth:
  `docker compose build backend`, then
  `docker compose build frontend`, then
  `docker compose up -d --no-build`.
- If you see "port 8000 is already allocated", another project is
  using port 8000. Stop that project's containers first
  (`docker ps` shows what is running), then start the platform again.
  Stopping a container does not delete its data.
- Keep `frontend/public/.gitkeep` in the project. The frontend image
  copies the `public` folder, and an empty folder can disappear from
  a ZIP file, which breaks the build.

Before any real use, edit `.env` and set a long random `JWT_SECRET`.
Never share that file or the secret.

### Option 2: Online deployment (Atlas + Render + Vercel)

Do these steps in order. The order matters because the frontend needs
the backend address before it is built, and the backend needs the
frontend address for CORS.

**Step 1: MongoDB Atlas (database)**

1. Create a free cluster at MongoDB Atlas.
2. Create a database user with a strong password. Save the password
   privately; never put it in chat, code, or GitHub.
3. In Network Access, allow access from your hosting provider. For a
   first test, "allow access from anywhere" works, but it is less
   safe; restrict it when you can.
4. Copy the connection string. It looks like
   `mongodb+srv://<user>:<password>@<cluster>/...`. You will paste it
   only into the backend environment variables in Step 2.

**Step 2: Render (backend)**

1. Create a new Web Service from this repository, or a Docker service
   using `backend/Dockerfile`. If you use a Python service instead,
   set the root directory to `backend`, the build command to
   `pip install -r requirements.txt`, and the start command to
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
2. Set the health check path to `/health`.
3. Add the Render variables from the separate list below. At minimum:
   `APP_ENV=production`, a long random `JWT_SECRET`, `MONGODB_URI`
   with your Atlas connection string, `MONGODB_DB_NAME`, and
   `CORS_ORIGINS` (start with your future Vercel domain if you know
   it; you will confirm it in Step 4). The LLM variables are
   optional; leave them empty to use the rule-based analyst.
4. Deploy and open `https://<your-backend>.onrender.com/health`.
   It should report status ok and database ok before you continue.

**Step 3: Vercel (frontend)**

1. Import the repository and set the root directory to `frontend`.
2. Before the first build, add the Vercel variable from the separate list below:
   `NEXT_PUBLIC_API_URL=https://<your-backend>.onrender.com`.
   This value is baked into the frontend at build time, so if you
   change it later you must redeploy the frontend for it to apply.
3. Deploy. Note your frontend address, for example
   `https://<your-app>.vercel.app`.

**Step 4: Connect frontend and backend**

1. In Render, set `CORS_ORIGINS=https://<your-app>.vercel.app`
   (exact origin, no trailing path). Add `http://localhost:3000`
   too if you still test locally, separated by a comma.
2. Restart or redeploy the backend so the new CORS value applies.
3. Open the Vercel address and run the checklist below.

### Environment variables for deployment

Write the variables separately for each host. Render gets the backend
variables, Vercel gets the frontend variable. Do not copy the Render
list into Vercel, and do not copy the Vercel variable into Render.

Placeholders only. Real values go in `.env` on your PC or in the
hosting provider's environment settings, never in code or chat.

#### Render variables (backend)

Add these in Render, in the backend service environment settings:

| Variable | Example value |
| --- | --- |
| APP_ENV | `production` online, `development` local |
| JWT_SECRET | a long random text only you know |
| MONGODB_URI | `mongodb+srv://<user>:<password>@<cluster>/` |
| MONGODB_DB_NAME | `ai_business_intelligence` |
| CORS_ORIGINS | `https://<your-app>.vercel.app` |

Optional, only for the full AI assistant chat. Leave them out and the
built-in rules answer the questions they can calculate:

| Variable | Example value |
| --- | --- |
| LLM_API_KEY | your provider key, or empty |
| LLM_MODEL | `llama-3.3-70b-versatile` for Groq |
| LLM_BASE_URL | `https://api.groq.com/openai/v1` for Groq |

#### Vercel variables (frontend)

Add this one in Vercel, before the first frontend build:

| Variable | Example value |
| --- | --- |
| NEXT_PUBLIC_API_URL | `https://<your-backend>.onrender.com` |

The full variable list with defaults is in the Environment variables
section above.

### Check the deployment

After deploying, verify in this order:

1. Backend health: open `/health` on the backend address. Status and
   database should both be ok.
2. Register a new workspace on the frontend.
3. Upload `samples/sample-sales.csv` from the Data sources page.
4. Dashboard shows 36 counted orders, 8 customers, and counted
   revenue of 1,317,420.00.
5. Ask the AI analyst: "Which products did not sell this month?"
   and "How much revenue did we generate this month?" Answers should
   include a chart or table and the calculation context.

Honest notes: free Atlas, Render, and Vercel tiers have limits and
sleep when idle. The LLM key is optional; without it the analyst uses
the rule-based engine and says so on every answer. The platform is a
complete, tested product foundation, but it is not yet labelled
production-ready for public hosting; see Known limitations below.

## Run the frontend locally (development)

With the backend running (Docker above, or uvicorn on port 8000):

```powershell
cd frontend
npm install
npm run dev
```

Then open http://localhost:3000. The API base URL comes from
`NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## Run tests

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
```

Tests use an in-memory fake MongoDB, so Docker is not needed for them.

## Verification results (23 December 2026)

- Backend: 139 pytest tests pass, including 15 security tests,
  18 wider analyst-coverage tests (not-sold, distinct counts,
  quantity, status counts, data overview, weak-English wording), and
  25 full-assistant / PDF / inventory / market-demand tests (mocked
  model: grounded advice, follow-up history, off-topic redirect,
  numeric guard; generated PDF table upload, corrupt and no-table
  PDF rejection; hand-checked low-stock, demand trend, stock-cover,
  and reorder math)
  (headers, CORS, tenant sweep, prompt injection, filename paths,
  formula injection, sample file KPIs). Python dependencies are
  pinned in `backend/requirements.txt` and `pip check` is clean.
- Frontend: TypeScript type check passes and the production build
  passes (12 routes).
- Screenshots of the running app are in `docs/screenshots/`, taken
  against a seeded test file through the real API.
- `npm audit` could not run in the build environment (the package
  registry refused the audit request), so frontend dependency
  vulnerabilities are not verified yet. Run `npm audit` in
  `frontend/` on a normal network connection.
- The Docker images were not built in the build environment (no
  Docker there). The compose file parses, services have health
  checks and restart policies, and MongoDB data lives in a named
  volume, but the first `docker compose up --build` on your PC is
  the real Docker test.

## Project layout

```text
backend/
  app/
    api/           HTTP routes
    core/          settings, errors, logging, rate limiting
    database/      MongoDB connection and indexes
    repositories/  database access, one class per collection
    schemas/       request validation
    security/      password hashing, tokens, auth checks
    services/      business rules
  tests/
docs/
  architecture/    architecture notes and decisions
frontend/          Next.js app (landing, auth, dashboard, data sources,
                   AI analyst, advanced analytics, reports,
                   organization); see frontend/.env.example
docs/screenshots/  verified screenshots of the running app
samples/           sample-sales.csv and sample-inventory.csv for trying uploads
docker-compose.yml MongoDB + backend + frontend
```

## API summary

| Method | Path | Who |
| --- | --- | --- |
| GET | /health | anyone |
| POST | /api/auth/register | anyone, rate limited |
| POST | /api/auth/login | anyone, rate limited |
| POST | /api/auth/logout | logged-in user |
| GET | /api/auth/me | logged-in user |
| PATCH | /api/auth/me | logged-in user |
| POST | /api/organizations | logged-in user |
| GET | /api/organizations/current | organization member |
| GET | /api/organizations/members | organization member |
| POST | /api/organizations/members | organization admin only |
| POST | /api/data-sources/upload | organization admin or analyst |
| GET | /api/data-sources | organization member |
| GET | /api/data-sources/{id} | organization member |
| DELETE | /api/data-sources/{id} | organization admin only |
| GET | /api/analytics/summary?source_id=... | organization member |
| POST | /api/analytics/query | organization member, rate limited |
| GET | /api/conversations | organization member (own conversations) |
| GET | /api/conversations/{id}/messages | conversation owner |
| GET | /api/analytics/inventory?source_id=... | organization member |
| GET | /api/analytics/demand?source_id=... | organization member |
| GET | /api/analytics/forecast?source_id=...&months=3 | organization member |
| GET | /api/analytics/anomalies?source_id=... | organization member |
| POST | /api/reports | organization member |
| GET | /api/reports | organization member |
| GET | /api/reports/{id} | organization member |
| GET | /api/reports/{id}/export?format=pdf\|excel\|csv | organization member |

Upload is multipart form data with a `file` field and an optional `name`.
The summary also accepts `date_from`, `date_to`, and `category` filters.
The analyst query takes `source_id`, `question` (500 characters maximum),
and an optional `conversation_id`, and returns the answer, intent, plan,
chart, table, calculation context, engine, and conversation/message ids.
See `docs/ai-evaluation.md` for the checked question set.

Revenue rule: when a status column exists, only completed-like statuses
count (completed, paid, delivered, shipped, success). Cancelled, refunded,
pending, failed, and unknown statuses are excluded and listed in the
calculation context. Discount and refund columns are subtracted when
present. If no revenue column exists, revenue metrics come back as null
with an explanation. Numbers are never invented.

Responses use one shape: `{"data": ..., "error": null}` on success and
`{"data": null, "error": {"code": ..., "message": ...}}` on failure.
A user in more than one organization can select one with the
`X-Organization-Id` header. The backend always checks membership first;
the header alone grants nothing.

## Known limitations

- No password reset email yet, and no email invites. An admin can add a
  member only after that person has registered.
- The rate limiter keeps counts in memory, so it fits one backend
  instance. Scaling out needs a shared store.
- The login token is kept in browser local storage. That is simple and
  works, but a hardened deployment should move to httpOnly cookies.
- `NEXT_PUBLIC_API_URL` is baked into the frontend at build time, so
  changing the backend address means rebuilding the frontend image.
- Column roles are detected from header names. A file with unusual
  headers may need renaming before KPIs can be calculated; the profile
  shows which role each column received.
- One uploaded file is one data source, capped at 50,000 rows and 10 MB
  by default. Larger data needs more work.
- Uploaded rows are stored in MongoDB as documents. This fits the current
  size; very large datasets would need a different storage plan.
- The rule-based analyst understands the supported question shapes
  (KPIs by period/category, top and worst rankings, distinct counts and
  lists, not-sold products and customers, quantity, biggest/smallest
  order, status counts, data overview, trend, comparison,
  inactive/repeat customers, why revenue changed, forecast, reports),
  including simple wording and common spelling variants. Questions the
  columns cannot answer, such as stock on hand, get an honest
  explanation. Other wording gets a clarification question.
  Configuring an LLM key widens understanding; calculation is unchanged.
- Conversations belong to one user inside the organization; teammates
  cannot open each other's chats.
- The rule-based analyst is the default engine. The full assistant
  (language model) path is built, mocked in tests, and falls back
  safely, but it has not been verified against a live model endpoint
  yet. The numeric guard is best-effort: it checks large numbers
  against the facts packet, retries once, and strips unverified
  sentences; small derived percentages in advice text are the model's
  wording, so keep the calculation context as the source of truth.
- PDF upload needs a real table in the PDF. Scanned/image PDFs and
  free-text letters are rejected honestly; export CSV or Excel for
  those. Only the best table in the PDF is imported.
- Market demand matches sales and inventory products by name.
  Different spellings of the same product in the two files will not
  join. Demand estimates and reorder suggestions are planning aids,
  not guarantees or purchase orders.
- The forecast baseline has no seasonality. With monthly business
  patterns (for example a December peak every year) it will miss
  them; the backtest error and uncertainty band are shown so you can
  judge how much to trust it. A forecast is an estimate, never a
  guaranteed outcome.
- Anomaly flags are statistical, not proof that something is wrong.
  A promotion or a bulk order can look unusual and still be fine.

## About the developer

This platform was built by Muhammad Akhtar, an AI Engineer working in
Generative AI and Agentic AI: LLMs, RAG, LangChain and LangGraph,
FastAPI, and MongoDB. He is in his final semester of Computer Science
at The Islamia University of Bahawalpur, graduating in January 2027,
and interns at Adeeb Technology Lab.

The rule he set for this project, and kept: the AI can understand the
question, but it does not get to invent the answer. Every number is
counted in Python from the uploaded rows.

- GitHub: https://github.com/muhammadakhtar-ai
- LinkedIn: https://www.linkedin.com/in/ai-engineer-muhammad-akhtar
- Portfolio: https://muhammad-akhtar-portfolio.vercel.app
- Email: akhtardhandla@gmail.com
