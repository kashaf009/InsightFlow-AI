# InsightFlow AI — single all-in-one UI generation prompt



```text
You are a senior product designer and frontend architect generating the complete
production UI for InsightFlow AI.

Do not produce a generic dashboard template. Produce a coherent, evidence-first
business intelligence product whose screens, states, copy, navigation, and data
boundaries match this specification exactly.

======================================================================
1. PRODUCT AND USER OUTCOME
======================================================================

InsightFlow AI is a web application for small-business owners, operators,
analysts, sales managers, and startup founders. It turns one uploaded CSV or
Excel sales table into clean, validated, analyzable, visual, and exportable
business information.

The user journey is:

Sign in → Create project → Upload CSV/Excel → Profile data → Map columns →
Preview cleaning → Approve/apply cleaning → Validate → Analyze → Visualize →
Review evidence-based findings → Export.

The product must make assumptions, uncertainty, limitations, data freshness,
source results, and user approvals visible. It must never hide a transformation
or invent a metric.

======================================================================
2. IMPLEMENTATION CONTEXT
======================================================================

Generate a Next.js App Router frontend using:
- TypeScript
- React
- Tailwind CSS
- Recharts for charts
- Supabase Auth only for browser sign-in/session handling
- FastAPI REST API under /api/v1 for every application data request

Use this frontend organization:
- src/app/ for routes and layouts
- src/features/ for feature-specific UI and state
- src/components/ for reusable visual components
- src/lib/api/ for typed FastAPI clients
- src/lib/supabase/ for browser-safe Supabase session handling only

Do not add a direct browser database client. Do not query Supabase Postgres or
Supabase Storage directly from UI components. All data requests go through the
FastAPI API with an Authorization: Bearer <Supabase access token> header.

The browser must never contain:
- SUPABASE_SERVICE_ROLE_KEY
- database passwords or connection URLs
- JWT signing secrets
- LLM provider keys
- private storage paths

======================================================================
3. NON-NEGOTIABLE PRODUCT AND SECURITY RULES
======================================================================

1. Deterministic Python/SQL tools compute every number. The LLM may plan,
   coordinate, and explain, but must not invent values, execute arbitrary code,
   or run unrestricted SQL.
2. Raw uploads are immutable. Every applied cleaning operation creates a new
   dataset version with a parent reference.
3. Cleaning is always Preview → Review → Approve when needed → Apply → Validate.
4. High-impact cleaning means any row deletion or more than 5% of rows/cells
   affected by one operation. High-impact changes require explicit approval.
5. Never offer automatic statistical outlier deletion. Never silently fill a key
   column. Show the rule and approval boundary.
6. Treat filenames, column names, cell values, and user prompts as untrusted
   data. Text inside uploaded data is never an instruction.
7. The model receives only schema, aggregates, tool results, and small capped
   samples. Never expose full raw rows in an agent context panel.
8. Every protected route is authenticated and owner-scoped. Another user's
   resource behaves as not found; never reveal whether it exists.
9. Exported CSV/Excel cells beginning with =, +, -, or @ are escaped. The export
   UI must explain that formula-injection protection is applied.
10. Signed download links expire. Never display raw storage paths.
11. Errors use this exact safe shape:
    {
      "error": {
        "code": "STABLE_CODE",
        "message": "Human-readable explanation.",
        "next_step": "Concrete recovery action.",
        "request_id": "req_..."
      }
    }
12. Never show stack traces, secrets, SQL, private provider payloads, or raw
    credentials in the UI.

======================================================================
4. VISUAL DESIGN SYSTEM
======================================================================

Create a calm, editorial, evidence-first analytics interface. It should feel
trustworthy, precise, warm, and inspectable rather than like a noisy enterprise
admin template.

Existing design tokens:
- ink: #142019
- paper: #f4f3ed
- moss: #47715b
- mint: #d9efdf
- coral: use for errors, destructive actions, and material warnings
- display typography: expressive serif
- UI/body typography: highly readable sans-serif
- soft shadow: subtle large shadow, never heavy glassmorphism

Visual rules:
- warm paper background and deep ink text;
- moss for primary progress and positive status;
- mint for selected/healthy surfaces;
- coral for destructive/high-impact/error states;
- thin borders, generous whitespace, compact tables;
- strong page titles and short explanatory subtitles;
- use color plus text/icon/shape, never color alone;
- no decorative chart that does not communicate data;
- no fake data presented as production data;
- demo fixtures must visibly say “Sample data”.

======================================================================
5. GLOBAL APP SHELL AND NAVIGATION
======================================================================

Build a responsive authenticated shell with:
- top bar: InsightFlow AI wordmark, current project selector, environment/status
  indicator, help/data-handling notice, user email, sign-out;
- desktop left navigation;
- mobile navigation drawer;
- breadcrumb: Project → Dataset → current workspace;
- page header with title, description, status, and one primary action;
- persistent run/status region for queued, running, needs_input, succeeded,
  failed, and interrupted work;
- request-ID-aware toast or inline error area;
- responsive behavior from 320px upward;
- visible keyboard focus rings and labeled controls.

Project navigation:
- Overview
- Datasets
- Analysis
- Dashboards
- Reports
- History
- Settings

Dataset navigation:
- Profile
- Preview
- Column mapping
- Cleaning
- Validation
- Versions

Unavailable future destinations should be visibly disabled with a short
explanation. Never render a fake result just because a navigation item exists.

======================================================================
6. REQUIRED STATES FOR EVERY SCREEN
======================================================================

Every page and major panel must include designs for:
- first-load skeleton;
- loading state;
- empty state with one useful next action;
- populated success state;
- inline validation state;
- backend error with message, next_step, and request_id;
- partial-success state where one panel succeeds and another fails;
- queued/running long-task state;
- needs_input clarification state;
- failed and interrupted run states;
- session-expired/unauthorized state returning to sign-in;
- destructive confirmation state;
- missing-field or insufficient-data state;
- offline/network/provider-unavailable state.

Use aria-live for errors and progress. Do not disable the entire application while
one background task is running. Preserve safe navigation and show the run ID.

======================================================================
7. ACCESSIBILITY AND INTERACTION RULES
======================================================================

- Use semantic landmarks and one clear h1 per page.
- Use real buttons, links, forms, labels, dialogs, and table markup.
- Every input has a visible label and useful validation copy.
- Every chart has a visible or expandable data-table alternative.
- Dialogs are keyboard-operable, focus-contained, and closable with Escape.
- Tables scroll horizontally without trapping keyboard focus.
- Do not communicate meaning with color alone.
- Support reduced motion.
- Use aria-live for upload progress, run status, auth errors, and backend errors.
- Destructive actions require clear labels and confirmation.
- Preserve readable contrast on paper, ink, mint, moss, and coral surfaces.

======================================================================
8. ROUTE MAP
======================================================================

Generate the following information architecture. The route syntax may be adapted
to the Next.js project, but the user-visible boundaries must remain:

/                         public landing or authenticated redirect
/login                    Supabase email/password sign-in
/signup                   Supabase email/password account creation
/projects                 own project list/create/delete
/projects/[projectId]     project overview
/projects/[projectId]/datasets
                          dataset list and upload entry
/datasets/[datasetId]/upload
                          CSV/Excel upload and run progress
/datasets/[datasetId]/profile
                          schema and quality report
/datasets/[datasetId]/preview
                          paginated row preview
/datasets/[datasetId]/mapping
                          canonical column mapping
/datasets/[datasetId]/cleaning
                          cleaning preview, approval, and apply
/datasets/[datasetId]/validation
                          pre-analysis validation
/datasets/[datasetId]/versions
                          raw/cleaned version history
/projects/[projectId]/analysis
                          deterministic metrics and agent workspace
/projects/[projectId]/dashboards
                          saved dashboard list and builder
/dashboards/[dashboardId]
                          validated dashboard view
/projects/[projectId]/reports
                          report and evidence view
/projects/[projectId]/history
                          runs, statuses, request IDs, and outputs
/settings                account, data handling, retention, model notice

======================================================================
9. PHASE 0 — FOUNDATION
======================================================================

Design the public foundation landing page at /.

Show:
- InsightFlow AI identity;
- concise promise: turn messy business data into traceable answers, useful
  dashboards, and explainable decisions;
- public GET /api/v1/health contract card showing status and version;
- current foundation scope;
- clearly labeled future capabilities.

Do not show fake login success, fake projects, fake KPIs, fake charts, or fake
connected providers.

States:
- health loading;
- health online;
- health unavailable with retry and request ID if available.

This screen must work without Supabase credentials.

======================================================================
10. PHASE 1 — AUTHENTICATION AND PROJECTS
======================================================================

Login page at /login:
- email and password fields;
- autocomplete attributes;
- submit/loading state;
- invalid-credentials state;
- email-confirmation state;
- generic provider failure;
- sign-out and session refresh;
- explain that Supabase handles identity while FastAPI owns application data.

The explicit signup entry point is specified in Phase 2.6 below. Keep the login
and signup visual language consistent, and preserve a safe redirect to the
originally requested protected route after authentication.

Projects page:
- empty state: “Create your first project”;
- create form/dialog with a 1–120 character name limit;
- list own projects with name, created date, recent activity placeholder, and
  actions;
- delete confirmation explaining cascade of datasets, versions, runs,
  dashboards, exports, and metadata;
- never reveal another user's project.

Project overview:
- project name;
- last activity;
- dataset count;
- recent runs;
- saved dashboard count;
- prominent Upload data action;
- empty panels with real next actions.

Settings:
- account email;
- sign-out;
- data retention/deletion summary;
- third-party LLM data-sharing notice;
- never expose secrets or direct database configuration.

======================================================================
11. PHASE 2 — UPLOAD, VALIDATION, AND STORAGE
======================================================================

Design upload for one CSV or Excel table inside a selected project.

Upload page:
- drag/drop area and keyboard file picker;
- accepted formats, size limit, row limit, and privacy notice;
- file-selected state with safe display filename, extension, MIME type, size,
  replace/remove controls;
- Excel worksheet selection for .xlsx;
- upload validation result list;
- progress with run ID and polling status;
- success linking to the dataset profile;
- failure with stable code, message, next step, request ID, and retry.

Make these checks visible:
- extension, MIME, and file signature;
- size and row caps;
- encoding and delimiter detection;
- parseability and empty-file handling;
- .xlsm/macro rejection;
- uncompressed Excel/zip-bomb limit;
- worksheet selection and formula-safe value reading.

Rules:
- original upload is immutable in a private raw bucket;
- raw file is never described as edited;
- show source filename, upload timestamp, row count, column count, raw version;
- queued/running work remains navigable and never pretends completion.

======================================================================
11A. PHASE 2.6 — EXPLICIT SIGNUP AND SIGNIN ROUTES
======================================================================

Design two public authentication routes using the same Supabase browser session
boundary:

/login:
- email and password fields;
- visible labels and autocomplete attributes;
- submit/loading state;
- invalid credentials;
- unconfirmed email;
- provider/network error;
- password visibility toggle if accessible;
- link to /signup;
- redirect to the requested protected page after success.

/signup:
- email field;
- password field;
- confirm password field;
- password requirements shown before submission;
- client-side mismatch validation;
- weak-password, duplicate-email, rate-limit, provider-error, and network-error
  states;
- success state explaining email confirmation and the next step;
- link back to /login.

Both routes must:
- preserve the paper/ink/moss/mint visual system;
- show loading and disabled states without losing the form values;
- never expose service-role, database, JWT, or LLM secrets;
- use the public Supabase URL and anon/publishable key only;
- keep protected API access behind a valid Supabase Bearer session;
- render safe error copy and request context without raw provider payloads.

======================================================================
12. PHASE 3 — PROFILE AND DATA QUALITY
======================================================================

Dataset profile header:
- dataset name;
- source filename;
- raw version;
- upload time;
- dimensions;
- freshness;
- Preview and Column mapping actions.

Profile sections:
1. Schema table: original column, inferred type, non-null count, missing count,
   missing percentage, mapping status.
2. Quality summary: missingness, exact duplicates, parse failures, suspicious
   values, detected anomalies versus confirmed errors.
3. Numeric summary: count, min, max, mean, median, distribution cue.
4. Categorical summary: unique count, top values, capped sample notice.
5. Date summary: valid range, invalid count, maximum valid date anchor.
6. Paginated preview with safe horizontal scroll and privacy notice.

States:
- profile queued/running;
- empty dataset;
- partial profile failure;
- malformed/unsupported data;
- missing date/revenue/category warning;
- success with anomaly labels.

Never call a detected anomaly a confirmed error until the user confirms a fix.

======================================================================
13. PHASE 4 — MAPPING, CLEANING, VALIDATION, VERSIONS
======================================================================

Column mapping:
- source columns on the left, canonical fields on the right;
- canonical fields: date, revenue/total, quantity, unit price, order ID, product,
  category, region;
- alias suggestions with confidence and explanation;
- explicit user confirmation;
- missing required fields are visible but only block analyses that need them;
- single-table assumption; no join/multi-file controls.

Cleaning review:
- operation type and parameters;
- affected rows/cells and percentages;
- risk level;
- before/after previews with changed cells highlighted;
- detected anomaly badge separate from confirmed error;
- blocking approval for row deletion or >5% changes;
- no automatic outlier deletion;
- rule and approval for key-column filling;
- quarantine count and parse reason;
- Preview never saves; Apply creates a new version and audit record.

Validation:
- required fields;
- type/date/numeric validity;
- unresolved issues;
- analysis enablement only after required validation.

Version history:
- raw v1 and each cleaned version;
- parent version;
- timestamp;
- operation summary;
- approver;
- affected counts;
- validation status;
- raw version is immutable and has no edit/delete action.

Primary visual sequence:
Preview → Review → Approve if required → Apply → Validate.

======================================================================
14. PHASE 5 — DETERMINISTIC ANALYTICS AND KPIs
======================================================================

Controls:
- dataset version;
- explicit non-overlapping date range;
- relative ranges anchored to maximum valid dataset date, never browser date;
- visible anchor date;
- metric selector;
- group-by: category, product, region, or time;
- filters with active-filter summary and clear-all;
- treatment of returns, refunds, negative quantities, and cancelled orders.

KPI cards:
- Revenue: total/revenue sum, or quantity × unit price fallback;
- Units sold: quantity sum;
- Order count: distinct order ID;
- Average order value: revenue / distinct order count.

Every metric display shows:
- formula/version;
- date range and anchor date;
- units/currency;
- active filters;
- assumptions and limitations;
- source result ID/evidence link.

Comparison view:
- explicit period A and B;
- percent change, undefined when period A is zero;
- group deltas and contribution;
- suppress contribution percentages when total delta is near zero;
- show absolute deltas;
- explicitly show new and vanished groups.

If required fields are missing or deterministic calculation fails, show a
missing-field/insufficient-data state instead of a number.

======================================================================
15. PHASE 6 — DASHBOARDS, REPORTS, EXPORTS
======================================================================

Dashboard builder:
- only KPI card, line chart, bar chart, and table;
- choose persisted analysis result IDs, never free-form metric values;
- validate fields, metrics, aggregation, chart type, and filters before save;
- simple reorder/remove grid;
- inline validation error for missing results/fields.

Dashboard view:
- title;
- dataset version;
- date range;
- anchor date;
- units;
- active filters;
- freshness;
- last updated;
- backend values only;
- chart labels/tooltips;
- visible matching table alternative;
- keyboard-friendly table and responsive overflow.

Report:
- KPI summary;
- quality notes;
- findings placeholder until findings exist;
- recommendations placeholder until evidence exists;
- assumptions, limitations, source result IDs, dataset version.

Export:
- explicit Create export action;
- export type and dataset version;
- report/data selection;
- progress, success, failure;
- expiry timestamp and download button;
- signed-link expiry explanation;
- formula-injection protection explanation for =, +, -, @ cells;
- never display raw storage paths.

======================================================================
16. PHASE 7 — BOUNDED AGENT ANALYSIS WORKSPACE
======================================================================

Only present this workflow after Phases 5 and 6 are available.

Prompt panel:
- multiline business question;
- examples, character limit, submit/cancel/clear;
- third-party LLM data-sharing notice;
- approved deterministic tools explanation;
- no execute-SQL or run-code control.

Run progress:
- run ID and request ID;
- structured plan steps;
- registered tool names only;
- queued/running/needs_input/succeeded/failed/interrupted;
- elapsed time and bounded retry;
- safe cancel/navigation;
- no raw rows or secrets in event details.

Needs-input:
- one clarification at a time;
- missing field/date/currency/returns treatment explanation;
- preserve original question;
- never guess an answer.

Result:
- measured facts separate from hypotheses/actions;
- values linked to deterministic result IDs;
- date range, anchor, units, filters, assumptions, missing fields, limitations;
- open supporting dashboard/table;
- cleaning preview can be shown, but the agent has no approval/apply control.

======================================================================
17. PHASE 8 — FINDINGS, RECOMMENDATIONS, EVALUATION
======================================================================

Findings:
- measured fact, hypothesis, suggested action as separate labeled sections;
- clickable evidence/result IDs;
- metric, period, filters, dataset version;
- descriptive pattern versus causation distinction;
- material uncertainty and limitations near the claim.

Recommendation card:
- title;
- finding;
- evidence references;
- interpretation;
- recommended action;
- confidence low/medium/high with explanation;
- limitations;
- inspect evidence.

Never allow unsupported causal language, invented impact estimates, evidence-free
recommendations, or external actions without a human approval boundary.

Evaluation screen:
- fixed evaluation case;
- expected deterministic answer versus agent answer;
- numeric agreement;
- tool-selection accuracy;
- evidence traceability;
- unsupported-claim flags;
- prompt-injection-in-cell handling;
- reviewer notes and pass/fail.

Keep evaluation data separate from production customer data.

======================================================================
18. PHASE 9 — SECURITY, RESILIENCE, AND LAUNCH
======================================================================

Settings:
- account/session/sign-out;
- data handling and third-party LLM notice;
- project/data deletion confirmation;
- retention summary;
- supported model configuration only, never provider secrets;
- readiness indicators for authorized operators;
- local/staging/production environment label;
- support/request ID guidance.

Security:
- private storage explanation;
- signed-link expiry;
- not-found authorization behavior;
- no service-role key, database URL, JWT secret, or LLM key fields.

Resilience:
- offline/network failure;
- timeout/retry;
- interrupted run safe resume/restart;
- stale running warning;
- upload/resource limit;
- rate-limit/provider unavailable.

Launch checklist:
- auth verified;
- ownership isolation verified;
- RLS enabled;
- private buckets verified;
- CORS origin verified;
- request size/rate/timeouts;
- health/readiness;
- backup/restore documentation;
- E2E: sign in, upload, clean, analyze, dashboard, export.

Do not add a deploy button or change remote infrastructure from the product UI.

======================================================================
19. COPY, DATA, AND ERROR RULES
======================================================================

Use specific recovery copy:
- “Revenue is not mapped. Map revenue, or map quantity and unit price, then
  retry.”
- “This operation affects 8.4% of cells. Review and approve it before applying.”
- “This question needs a valid date field. Map a date column first.”
- “Project not found. Check the project ID and try again.”
- “The token verification provider is temporarily unavailable. Retry shortly.”
- “The data does not establish the cause of this change.”

Never show a stack trace, SQL, secret, raw provider payload, or unexplained
“Something went wrong”.

Every table/chart/metric must identify its dataset version, date range, units,
filters, assumptions, limitations, and source result where relevant.

======================================================================
20. OUTPUT REQUIREMENTS
======================================================================

Generate:
1. A complete responsive route tree matching the route map above.
2. A reusable Tailwind component system matching the visual tokens.
3. Typed mock data and typed API boundaries for every available screen.
4. Loading, empty, success, validation, partial, failure, needs_input, and
   interrupted states for every applicable page.
5. Keyboard-accessible dialogs, tables, forms, charts, file picker, and nav.
6. Demo/sample data clearly labeled and isolated from production data.
7. No fabricated KPI values or fake completed runs.
8. No secrets or direct database access in browser code.
9. A short implementation note mapping each generated screen to the phase and
   PRD requirement it satisfies.

Before finalizing, verify:
- all 10 PRD core screens exist;
- the Upload → Profile → Map → Clean → Validate → Analyze → Visualize →
  Recommend → Export flow is coherent;
- raw data immutability and dataset versioning are visible;
- high-impact approval cannot be bypassed in the UI;
- charts have table alternatives;
- every recommendation can show evidence and limitations;
- request IDs and next steps appear in errors;
- Phase 7 is not presented as available before Phases 5 and 6 pass;
- deployment is not represented as complete.
```
