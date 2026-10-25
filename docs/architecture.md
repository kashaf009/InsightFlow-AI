## 17. Repository structure

```text
ai-bi-agent/
├── frontend/                       # Next.js + TypeScript
│   ├── src/app/
│   ├── src/components/
│   ├── src/features/
│   ├── src/lib/api/                # generated OpenAPI types + client
│   ├── src/lib/supabase/
│   └── package.json
├── backend/                        # FastAPI
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/                   # config, auth, errors, request IDs
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── analytics/
│   │   ├── cleaning/
│   │   ├── agent/
│   │   └── main.py
│   ├── tests/
│   └── pyproject.toml
├── supabase/
│   └── migrations/
├── docs/
│   ├── PRD.md
│   ├── PHASES.md
│   ├── SETUP_ENV_AND_DATABASE.md
│   ├── progress.md
│   └── DECISIONS.md
├── .env.example files (frontend/ and backend/)
└── README.md
```