# InsightFlow AI UI generation prompts

This document is the copy-paste UI brief for generating the InsightFlow AI
frontend. It is derived from `docs/AGENT.md`, `docs/PRD.md`, `docs/PHASES.md`,
and the live implementation plan in `PROGRESS.md`.

For one single copy-paste block, use
[`UI_GENERATION_MASTER_PROMPT.md`](UI_GENERATION_MASTER_PROMPT.md).

Use the **master prompt** first. Then use one phase prompt at a time as the
corresponding backend contract becomes available. Do not generate screens for a
later phase as if those features already exist.

## How to use this document

1. Paste the master prompt into the UI generator.
2. Paste the relevant phase prompt as an additional instruction.
3. Ask for the route, components, typed mock data, loading states, empty states,
   error states, and accessibility behavior together.
4. Replace mock API calls with the generated FastAPI client only after the
   backend endpoint exists.
5. Keep all mock values visibly labeled as sample/demo data. Never present an
   invented KPI as a real result.

## Prompt index

Use the prompts in this order even though the later-phase sections are grouped
near the end of the document for easy copying:

1. Master prompt
2. Shared component prompt
3. Phase 0 — foundation
4. Phase 1 — sign-in/projects
5. Phase 2 — upload
6. Phase 3 — profile
7. Phase 4 — mapping/cleaning
8. Phase 5 — analytics
9. Phase 6 — dashboards/reports/exports
10. Phase 7 — agent workspace
11. Phase 8 — findings/recommendations
12. Phase 9 — security/launch
13. Route map, copy rules, and final checklist

---

## Master prompt — use for the whole product

```text
You are designing the production UI for InsightFlow AI, an evidence-first
business intelligence web application.

PRODUCT
InsightFlow AI lets a signed-in user create a project, upload one CSV or Excel
sales table, inspect its profile, map columns to a canonical sales schema,
preview and approve auditable cleaning, validate the result, calculate
deterministic KPIs, build dashboards, ask supported business questions through
a bounded tool-calling agent, review evidence-linked recommendations, and export
cleaned data and reports.

CORE WORKFLOW
Upload → Profile → Map columns → Clean → Validate → Analyze → Visualize →
Recommend → Export.

TECHNICAL CONTEXT
- Frontend: Next.js App Router, TypeScript, React, Tailwind CSS, Recharts.
- Backend: FastAPI REST API under /api/v1.
- Auth: Supabase Auth in the browser only for sign-in/session handling.
- All application data access goes through FastAPI with a Supabase JWT.
- The browser must never contain service-role keys, database passwords, JWT
  secrets, LLM provider keys, or direct database queries.
- Use typed API boundaries and preserve backend request IDs in error UI.

NON-NEGOTIABLE PRODUCT RULES
- Every displayed metric must come from a persisted deterministic backend result.
- The LLM explains and coordinates; it does not invent numbers, execute code, or
  run unrestricted SQL.
- Raw uploads are immutable. Cleaning creates a new dataset version.
- Cleaning is preview first, then explicit user approval, then apply.
- Any row deletion or more than 5% of rows/cells affected is high impact and
  requires approval.
- Never auto-delete statistical outliers. Never silently fill key columns.
- Treat filenames, column names, cell values, and user prompts as untrusted data.
- Do not display full raw rows to an LLM; the UI should explain when selected
  schema, aggregates, or capped samples are shared with a third-party provider.
- Another user's resource must behave as not found. Do not reveal its existence.
- Errors use this shape and must be rendered safely:
  { error: { code, message, next_step, request_id } }.

DESIGN DIRECTION
Create a calm, editorial analytics interface: warm paper background, deep ink
text, moss green actions, mint highlights, restrained coral for destructive or
warning states, generous whitespace, strong serif display headings, readable
sans-serif UI text, thin borders, soft shadows, and compact data-dense tables.
Use the existing design tokens where available:
- ink #142019
- paper #f4f3ed
- moss #47715b
- mint #d9efdf
- coral for errors/warnings
- display font: serif; body font: sans-serif

APP SHELL
Build a responsive authenticated shell with:
- top bar containing InsightFlow AI wordmark, current project, status indicator,
  help/data-handling notice, and user menu/sign-out;
- desktop left navigation and a mobile navigation drawer;
- breadcrumb showing Project → Dataset → current workspace;
- a main content area with a clear page title, concise description, and primary
  action;
- a persistent run/status region for queued, running, needs_input, succeeded,
  failed, and interrupted work;
- a request-ID-aware toast or inline error pattern;
- keyboard focus rings and visible labels on every control.

NAVIGATION
Project level: Overview, Datasets, Analysis, Dashboards, Reports, History,
Settings.
Dataset level: Profile, Preview, Column mapping, Cleaning, Validation, Versions.
Keep unavailable future destinations disabled with a short explanation; do not
fake completed results.

REQUIRED UI STATES FOR EVERY SCREEN
Design all of these, not only the happy path:
- first-load skeleton;
- empty state with one useful next action;
- populated success state;
- inline validation state;
- backend error state with message, next step, and request ID;
- partial-success state when one panel loads and another fails;
- long-running state with progress/status and safe navigation;
- unauthorized/session-expired state that returns the user to sign-in;
- destructive confirmation state;
- no-data/missing-field state that explains what is missing without inventing it.

ACCESSIBILITY
- Use semantic landmarks, headings in order, labeled inputs, real buttons and
  links, aria-live for progress/errors, and keyboard-operable dialogs.
- Every chart has a visible or expandable data-table alternative.
- Never encode meaning by color alone.
- Support reduced motion and responsive layouts from 320px width upward.
- Ensure tables scroll without trapping keyboard focus.

DATA DISPLAY RULES
- Show dataset version, freshness, date range, anchor date, units, filters,
  assumptions, limitations, and result IDs where applicable.
- Format numbers consistently but preserve a way to inspect the underlying value.
- Distinguish measured fact, hypothesis, and suggested action visually and in
  labels.
- Never label a detected anomaly as a confirmed error without user action.
- Use sample/demo data only in isolated fixtures with a visible “Sample data”
  label.

OUTPUT
Generate a coherent Next.js/Tailwind design system and route-level UI. Prefer
small feature components under src/features, API clients under src/lib/api,
Supabase session code under src/lib/supabase, and shared components under
src/components. Do not add a dependency unless the screen needs it. Keep the
existing visual language and do not create a separate brand system.
```

## Phase 7 prompt — bounded agent analysis workspace

```text
Design the natural-language analysis workspace only after deterministic analytics
and dashboards are available.

Prompt panel:
- Multiline business question input with examples, character limit, submit,
  cancel, and clear actions.
- Show a third-party LLM data-sharing notice before submission.
- Explain that the agent uses approved tools and deterministic results.
- Never offer an “execute SQL” or “run code” control.

Run progress:
- run ID and request ID;
- plan step list;
- registered tool names only;
- queued/running/needs_input/succeeded/failed/interrupted states;
- elapsed time and bounded retry messaging;
- safe cancel/navigation behavior;
- no raw rows or secrets in event details.

Needs-input state:
- ask one clear clarification at a time when a required field, date definition,
  currency, or treatment of returns is missing;
- show the reason and the data field needed;
- preserve the user's original question;
- do not generate a guessed answer.

Result view:
- measured facts separated from hypotheses and suggested actions;
- KPI values linked to deterministic result IDs;
- date range, anchor date, units, filters, assumptions, missing fields, and
  limitations visible;
- buttons to open the supporting dashboard or table;
- cleaning preview may be shown, but there is no agent approval/apply button.

Error states:
- tool failure with safe retry guidance;
- token/rate-limit/timeout state;
- insufficient data state;
- unsupported question state.
```

## Phase 8 prompt — findings, recommendations, and evaluation

```text
Design the evidence-first findings and recommendations experience.

Findings panel:
- measured fact, hypothesis, and suggested action are separate labeled sections;
- every finding has one or more clickable evidence/result IDs;
- show the exact metric, periods, filters, and dataset version behind the claim;
- distinguish “correlation/descriptive pattern” from causation;
- show material uncertainty and data limitations near the claim, not hidden in a
  footer.

Recommendation card:
- title;
- finding;
- evidence references;
- interpretation;
- recommended action;
- confidence: low/medium/high with explanation;
- limitations;
- optional “inspect evidence” action.

Do not allow:
- unsupported causal language;
- invented impact estimates;
- recommendations without evidence IDs;
- actions that modify an external business system without an explicit approval
  boundary.

Evaluation/review screen:
- fixed evaluation case label;
- expected deterministic answer vs agent answer;
- numeric agreement;
- tool-selection result;
- evidence traceability;
- unsupported-claim flags;
- prompt-injection-in-cell handling result;
- reviewer notes and pass/fail state.

Keep evaluation data clearly separate from production customer data.
```

## Phase 9 prompt — settings, security, resilience, and launch

```text
Design the final settings and operational-readiness experience without exposing
secrets or pretending that deployment is complete.

Settings sections:
- account/session/sign-out;
- data-handling and third-party LLM notice;
- project/data deletion with explicit confirmation;
- retention summary;
- model configuration only where supported, never provider secrets;
- API/storage readiness indicators for authorized administrators only;
- current environment label: local/staging/production;
- support/request ID guidance.

Security UI:
- private storage explanation;
- signed-link expiry explanation;
- authorization/not-found behavior explanation;
- no service-role key, database URL, JWT secret, or LLM key fields in browser UI.

Resilience UI:
- offline/network failure state;
- timeout and retry state;
- interrupted run with safe resume/restart explanation;
- stale running run warning;
- upload/resource-limit error;
- rate-limit and provider-unavailable state.

Launch checklist screen:
- authentication verified;
- ownership isolation verified;
- RLS enabled;
- private buckets verified;
- CORS origin verified;
- request size/rate/timeouts configured;
- health/readiness status;
- backup/restore documentation link;
- E2E flow status: sign in, upload, clean, analyze, dashboard, export.

Do not add a deploy button or change remote infrastructure from the product UI.
Deployment provider selection remains an external operator decision.
```

---

## Exact route and screen map

Use this route map when asking a generator for a complete navigation tree:

```text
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
                          paginated safe row preview
/datasets/[datasetId]/mapping
                          canonical column mapping
/datasets/[datasetId]/cleaning
                          cleaning preview, approval, apply
/datasets/[datasetId]/validation
                          pre-analysis validation
/datasets/[datasetId]/versions
                          raw/cleaned version history
/projects/[projectId]/analysis
                          deterministic metrics and agent workspace
/projects/[projectId]/dashboards
                          saved dashboard list/builder
/dashboards/[dashboardId]
                          validated dashboard view
/projects/[projectId]/reports
                          report and evidence view
/projects/[projectId]/history
                          runs, statuses, request IDs, outputs
/settings                account, data handling, retention, model notice
```

The exact route implementation may be split differently by the Next.js app,
but the information architecture and user-visible boundaries must remain.

## Copy and error-writing rules

Use plain, specific recovery copy:

- Missing field: “Revenue is not mapped. Map revenue, or map quantity and unit
  price, then retry.”
- High-impact cleaning: “This operation affects 8.4% of cells. Review and approve
  it before applying.”
- Missing date: “This question needs a valid date field. Map a date column first.”
- Unauthorized resource: “Project not found. Check the project ID and try again.”
- Provider unavailable: “The token verification provider is temporarily
  unavailable. Retry shortly.”
- Agent limitation: “The data does not establish the cause of this change.”

Never show stack traces, SQL, secret values, raw provider payloads, or an
unexplained generic “Something went wrong”.

## Final generator checklist

Before accepting generated UI, verify:

- [ ] Every PRD core screen exists in the information architecture.
- [ ] Every screen has loading, empty, success, failure, and partial states where
      applicable.
- [ ] Every protected screen assumes a Supabase session and FastAPI Bearer token.
- [ ] No browser component has service-role/database/JWT/LLM secrets.
- [ ] Raw data is described as immutable and cleaned data as versioned.
- [ ] Cleaning approval and high-impact thresholds are visible and not bypassable.
- [ ] Metrics show source result, date range, anchor date, units, assumptions, and
      limitations.
- [ ] Charts have accessible table alternatives.
- [ ] Findings separate fact, hypothesis, and action.
- [ ] Recommendations include evidence IDs and limitations.
- [ ] Exports explain signed-link expiry and formula-injection protection.
- [ ] All errors show recovery guidance and request ID.
- [ ] Keyboard navigation, focus, labels, contrast, and responsive layout are
      covered.
- [ ] Mock/demo values are visibly labeled and are never described as production
      results.
- [ ] Phase 7 agent UI is not presented as available before Phases 5 and 6 pass.
```
## Phase 4 prompt — mapping, cleaning, validation, and versions

```text
Design the data preparation workspace as a guided, inspectable sequence.

### Column mapping screen
- Show detected source columns on the left and canonical fields on the right.
- Canonical fields: date, revenue/total, quantity, unit price, order ID, product,
  category, region.
- Show auto-suggested alias matches with confidence and an explanation.
- Allow one explicit user-confirmed mapping per canonical field.
- Make missing required fields prominent but non-blocking until an analysis needs
  them.
- Show the single-table assumption and prevent join/multi-file UI.
- Save only after explicit Confirm mapping action.

### Cleaning review screen
- Show a proposed operation list with operation type, parameters, affected rows,
  affected cells, percentage affected, and risk level.
- Provide before/after previews with changed cells highlighted.
- Show a “detected anomaly” badge separately from “confirmed error”.
- High-impact operations have a blocking approval control: any row deletion or
  more than 5% of rows/cells affected.
- Outlier removal must never be offered as an automatic action.
- Key-column filling must show the rule and approval requirement.
- Quarantined/unparseable records need an inspectable count and reason.
- Preview does not change data. Apply creates a new version and an audit record.

### Validation screen
- Show required fields, type validity, date validity, numeric validity, and
  unresolved issues before analysis is enabled.
- Show clear missing-field messages such as “Map a revenue field or quantity and
  unit price before calculating revenue.”

### Version history
- Timeline/table of raw v1 and each cleaned version.
- Parent version, timestamp, operation summary, approver, affected counts, and
  validation status.
- Raw version has immutable styling and no edit/delete control.

Never hide a cleaning change. The primary user decision must be visually obvious:
Preview → Review → Approve if required → Apply → Validate.
```

## Phase 5 prompt — deterministic analytics and KPI workspace

```text
Design the non-LLM analytics workspace for validated dataset versions.

Controls:
- dataset version selector;
- explicit non-overlapping date-range controls;
- relative range controls such as “last six months” anchored to the maximum valid
  dataset date, never the browser's current date;
- visible anchor date;
- metric selector;
- dimension/group-by selector for category, product, region, or time;
- filters with active-filter summary and clear-all action;
- include/exclude treatment for returns, refunds, negative quantities, and
  cancelled orders, with assumptions recorded.

KPI cards:
- Revenue: total/revenue sum, or quantity × unit price fallback;
- Units sold: quantity sum;
- Order count: distinct order ID;
- Average order value: revenue / distinct order count.

Every card must show:
- metric definition/version;
- date range and anchor date;
- units/currency;
- active filters;
- assumptions and limitations;
- source result ID or inspectable evidence link.

Comparison view:
- period A and period B with explicit dates;
- percent change, with “undefined” when period A is zero;
- group deltas and contribution;
- when total delta is zero/near-zero, suppress contribution percentages and show
  absolute deltas;
- explicitly list new and vanished groups.

Do not render a number if required fields are missing or the deterministic tool
fails. Show a structured missing-field or insufficient-data state instead.
```

## Phase 6 prompt — dashboards, reports, and exports

```text
Design the shippable no-AI dashboard/report experience.

Dashboard builder:
- Add only validated chart types: KPI card, line chart, bar chart, table.
- Choose from persisted analysis result IDs, never free-form values.
- Validate field, metric, aggregation, chart type, and filters before saving.
- Provide a simple grid layout with reorder/remove controls and a clear Save
  dashboard action.
- Show a dashboard validation error inline with the missing field/result.

Dashboard view:
- Header includes title, dataset version, date range, anchor date, units, active
  filters, freshness, and last updated timestamp.
- KPI cards use backend values only.
- Line/bar charts show labels, units, tooltip values, and a visible table
  alternative with the same result data.
- Tables support keyboard navigation and horizontal scrolling.
- Reloading a saved dashboard must show identical values.

Report view:
- KPI summary;
- quality notes;
- findings placeholder until findings exist;
- recommendations placeholder until evidence-linked recommendations exist;
- assumptions, limitations, source result IDs, and dataset version.

Export flow:
- explicit “Create export” action;
- export type, dataset version, report/data selection, progress, success, failure,
  expiry timestamp, and download button;
- explain that signed links expire;
- never show raw storage paths;
- show formula-injection protection for cells beginning with =, +, -, or @.
```

---

## Phase 0 prompt — foundation and honest scope

```text
Design the Phase 0 foundation experience for InsightFlow AI.

Route/screen:
- Public landing page at /.

Show:
- InsightFlow AI identity and concise promise: turn messy business data into
  traceable answers, dashboards, and decisions.
- A clear public system-health contract card for GET /api/v1/health returning
  { status: "ok", version: "0.1.0" }.
- A “what exists now” section that says this is the foundation build.
- A clearly marked “coming later” list for authentication, upload, profiling,
  analytics, dashboards, and agent workflows.

Do not:
- show fake login success, fake projects, fake KPIs, fake charts, or fake data;
- imply that Supabase or the LLM is connected;
- place secrets or provider keys in the browser.

States:
- health loading;
- health online;
- health unavailable with a safe retry message and request ID if available.

The page must be accessible, responsive, and useful without credentials.
```

## Phase 1 prompt — sign-in, projects, ownership, and settings

```text
Design the Phase 1 authenticated experience.

Screens/routes:
- Sign-in page.
- Session-expired state.
- Projects page with create/list/delete.
- Project overview shell.
- Account/settings page with data-handling notice.

Login at /login:
- Email and password fields with labels and autocomplete attributes.
- Submit, loading, invalid-credentials, email-confirmation, and generic failure
  states.
- Sign-out action and session refresh behavior.
- Explain that Supabase handles identity while InsightFlow API owns app data.
- Never show or request a service-role key, database password, JWT secret, or LLM
  key in the browser.

Keep /login and /signup visually consistent and redirect successfully authenticated
users to the originally requested protected route.

Projects page:
- Empty state: “Create your first project”.
- Create dialog or inline form with a 1–120 character name limit.
- List own projects with name, created date, recent activity placeholder, and
  actions.
- Delete confirmation that explains the cascade: datasets, versions, runs,
  dashboards, exports, and metadata.
- Another user's project must never appear; a not-found response must not reveal
  why a resource is missing.

Project overview:
- Project name, last activity, dataset count, recent runs, saved dashboard
  count, and a prominent Upload data action.
- Empty panels should point to the next real action rather than invent content.

Settings:
- Account email and sign-out.
- Data retention/deletion explanation.
- Notice that selected schema, aggregates, or capped samples may be sent to a
  third-party LLM provider in later analysis workflows.

Use real API states, not optimistic fake success. Render the standard error
envelope with recovery text and request ID.
```

## Phase 2 prompt — upload, validation, and storage

```text
Design the upload flow for one CSV or Excel table inside a selected project.

Screens/states:
- Upload page with drag-and-drop zone, keyboard file picker, accepted formats,
  size/row-limit explanation, and privacy notice.
- File selected state showing sanitized display filename, extension, MIME type,
  size, and remove/replace action.
- Excel worksheet selection state for .xlsx files.
- Upload validation state with per-check results.
- Upload progress with run ID and polling status.
- Success state linking to the dataset profile.
- Failure state with stable error code, next step, request ID, and retry.

Validation UX must make these checks visible:
- extension and MIME type;
- file signature;
- maximum file size and row count;
- encoding and delimiter detection;
- parseability and empty-file detection;
- .xlsm/macro rejection;
- Excel uncompressed-size/zip-bomb protection;
- worksheet selection and formula-safe value reading.

Rules:
- The original upload is immutable and stored in a private raw bucket.
- Never imply that the raw file was edited.
- Show source filename, upload timestamp, row count, column count, and dataset
  version once accepted.
- Long work is queued/running and must show safe navigation; do not freeze the
  browser or pretend completion.
- If an upload fails, keep the selected filename out of error logs and show only
  safe user-facing metadata.
```

## Phase 2.6 prompt — explicit signup and signin routes

```text
Design two public authentication entry routes for the existing Supabase session
boundary.

/login:
- email and password fields;
- visible labels and autocomplete attributes;
- submit/loading state;
- invalid credentials;
- unconfirmed email;
- provider/network error;
- accessible password visibility toggle if included;
- link to /signup;
- redirect to the originally requested protected page after success.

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
- use the existing paper/ink/moss/mint visual system;
- preserve form values during loading or provider errors;
- use only the public Supabase URL and anon/publishable key in the browser;
- never expose service-role, database, JWT, or LLM secrets;
- keep protected project API access behind a valid Supabase Bearer session;
- render safe auth error copy without raw provider payloads.
```

## Phase 3 prompt — profile and data-quality report

```text
Design the dataset Profile workspace.

Header:
- dataset name, source filename, raw version, upload time, dimensions,
  freshness, and actions for Preview and Column mapping.

Profile sections:
1. Schema table: original column name, inferred type, non-null count, missing
   count, missing percentage, and mapping status.
2. Quality summary: missingness, exact duplicate row count, parse failures,
   suspicious values, and a clear distinction between “detected anomaly” and
   “confirmed error”.
3. Numeric summary: count, min, max, mean, median, and useful distribution cue.
4. Categorical summary: unique count, top values, and capped sample notice.
5. Date summary: valid range, invalid count, and maximum valid date as the
   relative-date anchor when available.
6. Paginated row preview with column headers, safe horizontal scrolling, and a
   privacy notice. Never send full raw rows to an LLM from this screen.

States:
- profile run queued/running with run status;
- empty dataset;
- partial profile with failed panels;
- malformed or unsupported data;
- no date/revenue/category field warning;
- success with “detected anomalies” labels.

Every warning must explain what the user can do next. Do not call anomalies
errors unless the user confirms a correction.
```

---

## Shared component prompt

```text
Create the shared InsightFlow AI component layer before building later screens.

Components:
- AppShell, TopBar, ProjectSwitcher, Breadcrumbs, SideNav, MobileNav;
- PageHeader with title, description, status, and primary action;
- StatusBadge for queued/running/needs_input/succeeded/failed/interrupted;
- LoadingSkeleton, EmptyState, ErrorState, PartialState, SessionExpiredState;
- ErrorNotice that renders code, message, next_step, and request_id without a
  stack trace;
- ConfirmDialog for deletion or high-impact cleaning approval;
- Stepper for Upload/Profile/Map/Clean/Validate/Analyze;
- MetricCard with value, label, unit, date range, version, and limitation;
- DataTable with sorting indicators, pagination, keyboard navigation, and a
  mobile overflow treatment;
- ChartFrame with title, source/result ID, filters, and an accessible data table;
- RunStatusPanel with polling state and retry behavior;
- FileDropzone with keyboard file selection and validation messaging;
- NoticeBanner for data-handling and third-party LLM disclosure.

Use the backend error envelope and run statuses as typed inputs. Every component
must have loading, empty, error, disabled, and narrow-screen behavior where it
makes sense. Do not put business calculations in components.
```
