# InsightFlow AI

InsightFlow AI is a full-stack business intelligence workspace that helps teams turn raw data into trusted insights and publish-ready content. It combines deterministic analytics, grounded AI assistance, and an automated blog generation pipeline in one secure, project-based platform.

## Overview

InsightFlow AI is designed around two core workflows:

- **Data Analysis Workspace** — Upload CSV/XLSX datasets, validate and profile data, run deterministic KPI queries, build dashboards, generate reports, and ask grounded analysis questions.
- **Blog Generation Workspace** — Create research-backed, versioned blog drafts from a brief, with live generation progress, preview, image handling, and PDF export.

The platform prioritizes traceability and safety: analytics are computed deterministically, agent responses are grounded in persisted results, and user data is protected by authenticated, owner-scoped access.

## Core Capabilities

### Data Analysis Agent

The analysis agent helps users explore datasets through a controlled, auditable workflow.

- **Grounded analysis** — Answers are generated from deterministic tool outputs and persisted result IDs, not invented numbers.
- **Structured tool execution** — Uses a bounded tool registry for schema inspection, profiling, validation, KPI calculation, comparisons, grouping, dashboard drafting, and report generation.
- **Safe orchestration** — Validates plans before execution, enforces budgets/timeouts, and blocks unsupported or unsafe actions.
- **Transparent workspace** — Displays run progress, tool steps, evidence, clarifications (`needs_input`), and safe failure states.

### Blog Generation Agent

The blog agent produces long-form articles through a staged LangGraph pipeline.

- **Brief-to-article workflow** — Routes requests to research or direct drafting based on the brief.
- **Research-aware drafting** — Uses Tavily for web research when needed and generates structured, versioned content.
- **Quality and enrichment** — Includes planning, parallel section writing, merge/quality checks, SEO metadata, optional image generation, and finalization.
- **Preview and export** — Renders sanitized Markdown previews, supports version history, and exports PDFs.

## Platform Features

- **Secure authentication** — Supabase Auth with JWT-protected FastAPI routes and owner-scoped project access.
- **Dataset ingestion pipeline** — Hardened CSV/XLSX upload, validation, Parquet materialization, profiling, preview, cleaning, and immutable version history.
- **Deterministic analytics** — KPI queries, comparisons, grouping, and contribution analysis with explicit warnings and limitations.
- **Dashboards and reports** — Saved dashboard specs backed by persisted metric results, accessible chart/table views, and deterministic report generation.
- **Exports** — Private CSV/HTML exports with short-lived signed URLs and safe file handling.
- **Blog workspace** — Session-based blog generation, live SSE updates, cached previews, image management, and PDF delivery.

## Tech Stack

### Frontend
- **Next.js 15** (App Router)
- **React 19** + **TypeScript**
- **Tailwind CSS**
- **Redux Toolkit** for state management
- **Recharts** for data visualization
- **Supabase JS** for client auth
- **Vitest** for testing

### Backend
- **FastAPI** (Python 3.12)
- **SQLAlchemy** + **PostgreSQL/Supabase**
- **Pydantic** for schemas and validation
- **PyArrow / OpenPyXL** for data processing
- **LangGraph + LangChain** for agent orchestration
- **OpenAI-compatible LLM integrations** (Euri/Groq/Ollama profiles)
- **Tavily** for blog research
- **FPDF2 / Pillow** for document and image processing
- **Pytest + Ruff** for testing and linting

### Infrastructure & Storage
- **Supabase** (Auth, Postgres, private storage buckets)
- **Docker** for backend containerization
- **Local/Supabase storage adapters** for raw, cleaned, export, and blog media artifacts

## Repository Structure

```text
.
├── backend/                 # FastAPI app, agents, services, schemas, tests
│   ├── app/
│   │   ├── api/endpoints/   # REST endpoints (datasets, analytics, blog, etc.)
│   │   ├── blog/            # LangGraph blog pipeline, nodes, tools, media
│   │   ├── services/        # Business logic, orchestration, storage, reports
│   │   ├── schemas/         # Pydantic contracts
│   │   └── db/              # Models, repositories, migrations/readiness
│   └── tests/               # Backend test suite
├── frontend/                # Next.js application
│   └── src/
│       ├── app/             # App Router pages
│       ├── features/        # Workspace, blog, dashboards, reports, auth
│       ├── lib/             # API clients, utilities, auth helpers
│       └── store/           # Redux slices
├── supabase/migrations/     # SQL migrations
├── docs/                    # Product, architecture, and decision docs
├── Makefile                 # Common dev commands
└── README.md
```

## Getting Started

### Prerequisites

- **Node.js 24.15.0** (see `.nvmrc`)
- **Python 3.12**
- **uv** for Python dependency management
- **Docker** (optional, for containerized backend)
- **Supabase project** (for auth/database/storage features)

### 1. Clone and install

```bash
git clone <repository-url>
cd InsightFlow-AI
make setup
```

### 2. Configure environment variables

Create local env files from templates:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Populate required values for your environment (Supabase, database, storage, and model/provider keys as needed). **Never commit secrets.**

### 3. Run the application

Start backend:

```bash
make run
```

For stable browser/SSE QA (no reload watcher):

```bash
make run-stable
```

Start frontend in a separate terminal:

```bash
make run-frontend
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Health check: `GET http://localhost:8000/api/v1/health`

## Environment Configuration

### Frontend (`frontend/.env.local`)
- `NEXT_PUBLIC_API_BASE_URL` — Backend API base URL (e.g., `http://localhost:8000/api/v1`)
- `NEXT_PUBLIC_SUPABASE_URL` — Supabase project URL
- `NEXT_PUBLIC_SUPABASE_ANON_KEY` — Supabase public anon key

### Backend (`backend/.env`)
Key configuration areas include:

- **App/CORS/Rate limits** — `APP_ENV`, `CORS_ALLOWED_ORIGINS`, `RATE_LIMIT_*`
- **Supabase/Auth** — `SUPABASE_URL`, `SUPABASE_*_KEY`, JWT settings
- **Database/Storage** — `DATABASE_URL`, `STORAGE_BACKEND`, bucket names, signed URL settings
- **Analysis Agent/LLM** — `LLM_PROVIDER`, provider keys/models, agent budgets
- **Blog Agent** — `BLOG_ENABLED`, Euri text/image models, Tavily keys, blog budgets/cache/media settings

Refer to `backend/.env.example` and `frontend/.env.example` for the full, up-to-date list.

## Common Commands

From the repository root:

```bash
make setup          # Install backend and frontend dependencies
make run            # Run FastAPI backend (reload)
make run-stable     # Run FastAPI backend without reload watcher
make run-frontend   # Run Next.js frontend
make test           # Run lint, format checks, migration checks, backend & frontend tests
make lint           # Run backend/frontend lint + type checks
make format         # Run backend/frontend formatting checks/fixes as configured
make docker-build   # Build backend Docker image
make docker-run     # Run backend container on port 8000
```

## Security & Data Handling

- Secrets are loaded from environment variables and should never be committed.
- API routes enforce authentication and owner-scoped access controls.
- Raw uploads and generated artifacts are stored in private buckets/storage paths.
- Export links are short-lived and signed.
- The analysis agent is constrained to deterministic, registered tools; it cannot execute arbitrary code or fabricate metric values.

## Documentation

Additional project documentation is available in the `docs/` directory, including setup notes, decisions, KPI definitions, dashboard specs, and agent tool contracts.

## Status

InsightFlow AI is actively evolving. Core data analysis, dashboards, reporting, exports, and blog generation workflows are implemented, with ongoing improvements to performance, reliability, and user experience.