# Security Audit (Phase 9.1)

## Secret audit

### Repository hygiene
- [x] `.gitignore` covers `.env`, `.env.*` except `.env.example` (verified)
- [x] `backend/.env.example` and `frontend/.env.example` contain only placeholder values, no real secrets
- [x] `.env` files are not tracked in git (`git ls-files | grep env` shows only .example files)
- [x] No hardcoded secrets found in source code (keys loaded from environment via pydantic-settings)
- [x] Frontend env uses only `NEXT_PUBLIC_*` vars (API base URL, Supabase anon key) - no service keys in browser bundle
- [x] Server-side keys (service role, JWT secrets, LLM keys) are only referenced in backend config/settings

### Logging
- [x] Error handlers do not leak stack traces or internal details (all unexpected errors return generic message)
- [x] Request IDs are safe and not attacker-controlled in problematic ways
- [x] Auth errors use stable codes without leaking token details

### Git history
- [x] Recent commits reviewed - no obvious secret commits

## Route and authentication audit

### Public routes
- [x] `GET /api/v1/health` - public, no auth required (correct)
- [x] `GET /api/v1/exports/{export_id}/download` - public but capability-protected with signed token + expiry (correct for signed downloads)

### Protected routes
- [x] All other API routes require authentication via `get_current_user` dependency
- [x] Projects CRUD - all endpoints require auth + ownership checks
- [x] Datasets - auth required
- [x] Cleaning - auth required
- [x] Mapping - auth required
- [x] Validation - auth required
- [x] Profiles - auth required
- [x] Metrics - auth required
- [x] Dashboards - auth required with ownership
- [x] Reports - auth required
- [x] Exports (create/get) - auth required with ownership
- [x] Analyses/runs - auth required
- [x] Versions - auth required

### Authorization
- [x] Ownership checks via `owner_id_for(user)` and repository methods like `get_for_owner`, `delete_for_owner`
- [x] User ID from JWT sub claim converted to UUID with validation
- [x] RLS enabled on all tables in database schema (defense in depth)
- [x] Cross-user access returns 404 (not 403) to avoid information leakage

## Storage audit

### Configuration
- [x] Private buckets configured (`storage_bucket_raw`, `storage_bucket_cleaned`, `storage_bucket_exports`)
- [x] Storage backend configurable (local for dev, Supabase for prod)
- [x] Local storage paths sanitized to prevent path traversal
- [x] Keys validated to prevent injection of `..`, absolute paths, control chars

### Signed URLs
- [x] Signed URLs used for exports with short expiry (default 300s, configurable)
- [x] Local capability URLs signed with HMAC-SHA256 using `EXPORT_SIGNING_SECRET`
- [x] Signature verification uses constant-time comparison (`hmac.compare_digest`)
- [x] Expiry checked on download
- [x] For local downloads, backend validates signature and expiry before serving
- [x] URLs never expose storage paths or keys in responses
- [x] Base URL configurable via `PUBLIC_API_BASE_URL`

### Access control
- [x] All storage operations go through server-side adapters only
- [x] Service role keys used only server-side (Supabase adapter)
- [x] No direct browser access to private buckets
- [x] Export downloads require valid signed capability token

## Recommendations for Phase 9.2+

- Consider adding rate limiting (Phase 9 task 4)
- Consider adding request size limits beyond upload validation (Phase 9 task 4)
- Add retention job and delete-project cascade (Phase 9 task 6)
- Configure production CORS to real frontend origin (Phase 9 task 7)
- Add health/readiness checks (Phase 9 task 8)
- Add comprehensive logging/monitoring (Phase 9 task 10)

**Audit Date:** 2026-11-04  
**Auditor:** AI Agent  
**Status:** Phase 9.1 Complete
