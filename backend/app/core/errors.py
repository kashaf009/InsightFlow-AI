"""Stable API error responses and request correlation IDs."""

import logging
import re
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..config.settings import Settings, get_settings

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")


class AppError(Exception):
    """An expected, user-safe application error."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        next_step: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.next_step = next_step
        self.details = details


class AuthenticationError(AppError):
    """An authentication or token validation failure."""

    def __init__(self, code: str, message: str, next_step: str) -> None:
        super().__init__(401, code, message, next_step)


class AuthConfigurationError(AppError):
    """The server cannot verify tokens because auth is not configured."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "AUTH_NOT_CONFIGURED",
            "Authentication is not configured on this server.",
            "Configure the Supabase JWT verification settings, then retry.",
        )


class DatabaseConfigurationError(AppError):
    """The server cannot access the database because no URL is configured."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "DATABASE_NOT_CONFIGURED",
            "Database access is not configured on this server.",
            "Configure the database connection, then retry the request.",
        )


class DatabaseMigrationRequiredError(AppError):
    """The database is reachable but is missing a required schema revision."""

    def __init__(
        self,
        message: str = "The database schema is not up to date for this request.",
        next_step: str = "Apply the latest database migrations, then retry the request.",
    ) -> None:
        super().__init__(503, "DATABASE_MIGRATION_REQUIRED", message, next_step)


class ProjectNotFoundError(AppError):
    """A project is absent or belongs to a different user."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "PROJECT_NOT_FOUND",
            "Project not found.",
            "Check the project ID and try again.",
        )


class UploadValidationError(AppError):
    """An upload failed a safe, user-facing validation check."""

    def __init__(
        self,
        code: str,
        message: str,
        next_step: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(400, code, message, next_step, details)


class DatasetNotFoundError(AppError):
    """A dataset is absent or belongs to a different user."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "DATASET_NOT_FOUND",
            "Dataset not found.",
            "Check the dataset ID and try again.",
        )


class DatasetNotReadyError(AppError):
    """A dataset exists but its derived artifact is not ready yet."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "DATASET_NOT_READY",
            "This dataset is still being prepared.",
            "Wait for ingestion to finish, then retry the request.",
        )


class DatasetVersionNotFoundError(AppError):
    """A dataset version is absent or belongs to a different owner or dataset."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "DATASET_VERSION_NOT_FOUND",
            "Dataset version not found.",
            "Reload the dataset version history and choose an existing version.",
        )


class InvalidColumnMappingError(AppError):
    """A confirmed mapping references unsafe or conflicting source columns."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            400,
            "INVALID_COLUMN_MAPPING",
            "The column mapping contains an unknown or conflicting source column.",
            "Choose each source column at most once and confirm the mapping again.",
            details,
        )


class ProfileUnavailableError(AppError):
    """A stored profile or preview could not be read safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "PROFILE_UNAVAILABLE",
            "The dataset quality results could not be loaded.",
            "Retry the request. If it continues, provide the request ID to support.",
        )


class InvalidCleaningPlanError(AppError):
    """A deterministic cleaning plan cannot be safely previewed or applied."""

    def __init__(self, code: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            400,
            code,
            "The cleaning plan could not be applied safely.",
            "Review the cleaning rule and retry the preview.",
            details,
        )


class CleaningPreviewNotFoundError(AppError):
    """A cleaning preview is absent or belongs to another user."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "CLEANING_PREVIEW_NOT_FOUND",
            "Cleaning preview not found.",
            "Create a new preview for this dataset, then retry.",
        )


class CleaningPreviewUnavailableError(AppError):
    """A preview source artifact or persisted result is unavailable."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "CLEANING_PREVIEW_UNAVAILABLE",
            "The cleaning preview is no longer available to apply.",
            "Create a fresh preview from the current dataset version, then retry.",
        )


class CleaningApprovalRequiredError(AppError):
    """A high-impact cleaning plan needs explicit owner approval."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            409,
            "CLEANING_APPROVAL_REQUIRED",
            "This cleaning plan contains high-impact changes and needs approval.",
            "Inspect the preview and approve the changes before applying them.",
            details,
        )


class MetricsUnavailableError(AppError):
    """A dataset artifact could not be read for deterministic analytics."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "METRICS_UNAVAILABLE",
            "The dataset could not be read for metrics.",
            "Retry the request. If it continues, re-run cleaning or contact support "
            "with the request ID.",
        )


class InvalidPeriodsError(AppError):
    """A comparison request contains invalid, overlapping or unordered periods."""

    def __init__(self, message: str) -> None:
        super().__init__(
            422,
            "INVALID_PERIODS",
            message,
            "Choose two ordered, non-overlapping periods, or allow overlap explicitly.",
        )


class MetricQueryTooLargeError(AppError):
    """A metric query would return more buckets than the documented bound."""

    def __init__(self, message: str) -> None:
        super().__init__(
            422,
            "RANGE_TOO_LARGE",
            message,
            "Choose a shorter date range or a coarser granularity, then retry.",
        )


class StorageConfigurationError(AppError):
    """Private raw storage is not configured safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "STORAGE_NOT_CONFIGURED",
            "Private file storage is not configured on this server.",
            "Configure the private storage settings, then retry the upload.",
        )


class StorageWriteError(AppError):
    """A private storage operation failed without exposing provider details."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "STORAGE_WRITE_FAILED",
            "The original file could not be stored safely.",
            "Retry the upload. If it continues, provide the request ID to support.",
        )


class DatasetPersistenceError(AppError):
    """Dataset metadata could not be persisted after validation/storage."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "DATASET_PERSISTENCE_FAILED",
            "The dataset metadata could not be saved.",
            "Retry the upload. If it continues, provide the request ID to support.",
        )


class InvalidDashboardSpecError(AppError):
    """A dashboard specification failed a stable semantic check."""

    def __init__(
        self,
        code: str,
        message: str,
        next_step: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(400, code, message, next_step, details)


class AnalysisResultNotFoundError(AppError):
    """A persisted analysis result is absent or belongs to another owner."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "ANALYSIS_RESULT_NOT_FOUND",
            "A dashboard result could not be found.",
            "Rebuild the dashboard from current analysis results and try again.",
        )


class DashboardResultDatasetMismatchError(AppError):
    """A dashboard references a result persisted for a different dataset."""

    def __init__(self) -> None:
        super().__init__(
            400,
            "DASHBOARD_RESULT_DATASET_MISMATCH",
            "A dashboard widget references a result from another dataset.",
            "Recreate the widget from a result for this dashboard's dataset.",
        )


class DashboardResultInvalidError(AppError):
    """A stored metrics result cannot be read through the typed contract."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "DASHBOARD_RESULT_INVALID",
            "A dashboard result is no longer readable.",
            "Re-run the metric query and rebuild the affected widget.",
        )


class ConversationNotFoundError(AppError):
    """Raised when a conversation cannot be resolved for the owner."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "CONVERSATION_NOT_FOUND",
            "Conversation not found.",
            "Return to chat and choose an available conversation.",
        )


class DashboardNotFoundError(AppError):
    """A dashboard is absent or belongs to another owner."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "DASHBOARD_NOT_FOUND",
            "Dashboard not found.",
            "Check the dashboard ID and try again.",
        )


class DashboardSpecInvalidError(AppError):
    """A persisted dashboard specification cannot be read through v1."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "DASHBOARD_SPEC_INVALID",
            "The saved dashboard specification is no longer valid.",
            "Recreate the dashboard from current analysis results.",
        )


class ReportNotFoundError(AppError):
    """A report is absent or belongs to another owner."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "REPORT_NOT_FOUND",
            "Report not found.",
            "Check the report ID and try again.",
        )


class ReportContentInvalidError(AppError):
    """A persisted report content payload cannot be read."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "REPORT_CONTENT_INVALID",
            "The saved report content is no longer readable.",
            "Regenerate the report from the current analysis.",
        )


class DashboardPersistenceError(AppError):
    """Dashboard metadata could not be saved or updated safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "DASHBOARD_PERSISTENCE_FAILED",
            "The dashboard could not be saved.",
            "Retry the request. If it continues, provide the request ID to support.",
        )


class DashboardPresentationInvalidError(AppError):
    """The deterministic presentation failed its own quality gate."""

    def __init__(self) -> None:
        super().__init__(
            500,
            "DASHBOARD_PRESENTATION_INVALID",
            "This dashboard could not be rendered safely.",
            "Regenerate the dashboard, then retry. If it continues, send the request ID.",
        )


class ExportInvalidRequestError(AppError):
    """An export request is incomplete or mixes unrelated selections."""

    def __init__(self) -> None:
        super().__init__(
            400,
            "EXPORT_INVALID_REQUEST",
            "The export request is incomplete or inconsistent.",
            "Choose one export format and the matching dataset or dashboard.",
        )


class ExportTooLargeError(AppError):
    """An export exceeds the configured row or byte bound."""

    def __init__(self) -> None:
        super().__init__(
            413,
            "EXPORT_TOO_LARGE",
            "This export exceeds the configured limit.",
            "Choose a smaller dataset version or reduce the number of rows.",
        )


class ExportUnavailableError(AppError):
    """The source artifact for an export cannot be read safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "EXPORT_UNAVAILABLE",
            "The export source data could not be read.",
            "Retry the export. If it continues, rebuild the dataset version and try again.",
        )


class ExportStorageError(AppError):
    """A private export object could not be stored safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "EXPORT_STORAGE_FAILED",
            "The export could not be stored safely.",
            "Retry the export. If it continues, provide the request ID to support.",
        )


class ExportPersistenceError(AppError):
    """Export metadata could not be saved after the object write."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "EXPORT_PERSISTENCE_FAILED",
            "The export could not be saved.",
            "Retry the export. If it continues, provide the request ID to support.",
        )


class ExportSigningConfigurationError(AppError):
    """Signed export downloads are not configured safely."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "EXPORT_SIGNING_NOT_CONFIGURED",
            "Export downloads are not configured on this server.",
            "Configure the export signing secret and public API base URL, then retry.",
        )


class ExportNotFoundError(AppError):
    """An export is absent, unowned, or its private object is missing."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "EXPORT_NOT_FOUND",
            "Export not found.",
            "Create a new export and try again.",
        )


class ExportLinkInvalidError(AppError):
    """A capability token is expired, tampered with, or not applicable."""

    def __init__(self) -> None:
        super().__init__(
            403,
            "EXPORT_LINK_INVALID",
            "This export link is invalid or has expired.",
            "Create a new export or request a fresh download link.",
        )


class AgentToolUnknownError(AppError):
    """A plan named a tool that is not registered for agent use."""

    def __init__(self) -> None:
        super().__init__(
            400,
            "AGENT_TOOL_UNKNOWN",
            "The analysis plan named a tool that is not available.",
            "Ask for a supported analysis or rebuild the plan with registered tools.",
        )


class AgentToolInvalidInputError(AppError):
    """Tool arguments failed strict schema validation."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            400,
            "AGENT_TOOL_INVALID_INPUT",
            message,
            "Correct the tool arguments and retry the analysis.",
            details,
        )


class AgentPlanInvalidError(AppError):
    """The analysis plan shape, order, or bounds are invalid."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            400,
            "AGENT_PLAN_INVALID",
            message,
            "Regenerate the analysis plan and try again.",
            details,
        )


class AgentBudgetExceededError(AppError):
    """The analysis run exceeded a tool-call or token budget."""

    def __init__(self, message: str) -> None:
        super().__init__(
            422,
            "AGENT_BUDGET_EXCEEDED",
            message,
            "Ask a narrower question or split it into smaller analyses.",
        )


class AgentTimeoutError(AppError):
    """The analysis run exceeded its wall-clock limit."""

    def __init__(self) -> None:
        super().__init__(
            504,
            "AGENT_TIMEOUT",
            "The analysis took too long to finish.",
            "Try a narrower question or retry the analysis.",
        )


class AgentInvalidOutputError(AppError):
    """The model returned output that failed schema validation."""

    def __init__(self) -> None:
        super().__init__(
            502,
            "AGENT_LLM_INVALID_OUTPUT",
            "The analysis service returned unusable output.",
            "Retry the analysis. If it continues, contact support with the request ID.",
        )


class AgentNeedsInputError(AppError):
    """A required column, metric, period, or definition is missing."""

    def __init__(self, message: str) -> None:
        super().__init__(
            409,
            "AGENT_NEEDS_INPUT",
            message,
            "Answer the clarification, then retry the analysis.",
        )


class AgentToolFailedError(AppError):
    """A registered tool failed safely."""

    def __init__(self, message: str = "A required analysis tool failed.") -> None:
        super().__init__(
            502,
            "AGENT_TOOL_FAILED",
            message,
            "Retry the analysis. If it continues, check the dataset and try again.",
        )


class AgentAnalysisNotFoundError(AppError):
    """An analysis run is absent or belongs to another user."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "AGENT_ANALYSIS_NOT_FOUND",
            "Analysis not found.",
            "Check the analysis ID and try again.",
        )


class AgentAnalysisNotReadyError(AppError):
    """An analysis cannot produce a dashboard yet."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "AGENT_ANALYSIS_NOT_READY",
            "This analysis does not have a dashboard-ready result yet.",
            "Wait for the analysis to finish with a supported metric result and try again.",
        )


class AgentApplyForbiddenError(AppError):
    """A plan attempted an action the agent is never allowed to perform."""

    def __init__(self) -> None:
        super().__init__(
            403,
            "AGENT_APPLY_FORBIDDEN",
            "The agent cannot apply cleaning or other state-changing actions.",
            "Review the cleaning preview and approve it yourself.",
        )


class BlogDisabledError(AppError):
    """The blog workspace is not enabled on this server."""

    def __init__(self) -> None:
        super().__init__(
            403,
            "BLOG_DISABLED",
            "The blog workspace is not available on this server.",
            "Contact an administrator to enable the blog workspace.",
        )


class BlogNotFoundError(AppError):
    """A blog session, document, or image is absent or belongs to another user."""

    def __init__(self) -> None:
        super().__init__(
            404,
            "BLOG_NOT_FOUND",
            "Blog content not found.",
            "Check the blog ID and try again.",
        )


class BlogDocumentNotReadyError(AppError):
    """A document exists but generation has not finished yet."""

    def __init__(self) -> None:
        super().__init__(
            409,
            "BLOG_DOCUMENT_NOT_READY",
            "This article is still being generated.",
            "Wait for generation to finish, then retry the request.",
        )


class BlogResearchError(AppError):
    """Research could not be retrieved and the brief requires it."""

    def __init__(self) -> None:
        super().__init__(
            502,
            "BLOG_RESEARCH_FAILED",
            "Research sources could not be retrieved.",
            "Retry the request, or write the article without research.",
        )


class BlogImageError(AppError):
    """A requested article image could not be generated or delivered."""

    def __init__(self) -> None:
        super().__init__(
            502,
            "BLOG_IMAGE_FAILED",
            "An article image could not be generated.",
            "Retry the request. The article is still available without generated images.",
        )


class BlogPDFError(AppError):
    """The PDF for an article could not be prepared."""

    def __init__(self) -> None:
        super().__init__(
            503,
            "BLOG_PDF_FAILED",
            "The PDF could not be prepared.",
            "Retry the request. If it continues, provide the request ID to support.",
        )


class BlogMediaLinkInvalidError(AppError):
    """A private image capability token is expired, tampered with, or unowned."""

    def __init__(self) -> None:
        super().__init__(
            403,
            "BLOG_MEDIA_LINK_INVALID",
            "This image link is invalid or has expired.",
            "Open the article again to get a fresh image link.",
        )


def request_id_for(request: Request) -> str:
    """Return the middleware-assigned request ID or create a safe fallback."""

    request_id = getattr(request.state, "request_id", None)
    return request_id if isinstance(request_id, str) else f"req_{uuid4().hex}"


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    next_step: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build the documented error envelope without internal details."""

    request_id = request_id_for(request)
    error_payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "next_step": next_step,
        "request_id": request_id,
    }
    if details:
        error_payload["details"] = details

    return JSONResponse(
        status_code=status_code,
        content={"error": error_payload},
        headers={REQUEST_ID_HEADER: request_id},
    )


def safe_request_id(candidate: str | None) -> str:
    """Accept a caller ID only when it is safe to place in a response header."""

    if candidate and _SAFE_REQUEST_ID.fullmatch(candidate):
        return candidate
    return f"req_{uuid4().hex}"


def cors_headers_for_origin(origin: str | None, settings: Settings) -> dict[str, str]:
    """Return simple-response CORS headers when the origin is allowed.

    ``ServerErrorMiddleware`` runs outside ``CORSMiddleware``, so an unhandled
    exception would otherwise return a 500 the browser cannot read. Reusing the
    same allow-list keeps error envelopes visible without widening production
    CORS.
    """

    if not origin:
        return {}
    allowed = origin in settings.allowed_cors_origins
    if not allowed and (regex := settings.allowed_cors_origin_regex):
        allowed = re.fullmatch(regex, origin) is not None
    if not allowed:
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Credentials": "true",
        "Vary": "Origin",
    }


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(
        request,
        exc.status_code,
        exc.code,
        exc.message,
        exc.next_step,
        exc.details,
    )


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
    return error_response(
        request,
        exc.status_code,
        "HTTP_ERROR",
        message,
        "Check the request and try again.",
    )


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    del exc
    return error_response(
        request,
        422,
        "VALIDATION_ERROR",
        "The request contains invalid fields.",
        "Review the request fields and try again.",
    )


_MISSING_SCHEMA_MARKERS = (
    "no such column",
    "no such table",
    "undefinedcolumn",
    "undefinedtable",
    "does not exist",
    "undefined column",
    "undefined table",
    "unknown column",
    "unknown table",
)


def is_migration_required_error(exc: BaseException) -> bool:
    """Return True when a database error indicates unapplied migrations."""

    name = type(exc).__name__.lower()
    if "undefined" in name and ("column" in name or "table" in name):
        return True
    parts = [str(exc)]
    orig = getattr(exc, "orig", None)
    if orig is not None:
        parts.append(str(orig))
        parts.append(type(orig).__name__)
    message = " ".join(parts).lower()
    if "conversations.surface" in message or "blog_documents" in message:
        return True
    if any(marker in message for marker in _MISSING_SCHEMA_MARKERS) and (
        "column" in message or "table" in message or "relation" in message
    ):
        return True
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return sqlstate in {"42P01", "42703"}  # undefined_table, undefined_column


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    if is_migration_required_error(exc):
        migration_error = DatabaseMigrationRequiredError()
        return error_response(
            request,
            migration_error.status_code,
            migration_error.code,
            migration_error.message,
            migration_error.next_step,
        )

    request_id = getattr(request.state, "request_id", None)
    logger.warning("unhandled exception type=%s request_id=%s", type(exc).__name__, request_id)
    response = error_response(
        request,
        500,
        "INTERNAL_ERROR",
        "The server could not complete the request.",
        "Retry the request. If it continues, provide the request ID to support.",
    )
    # This handler runs outside CORSMiddleware; without these headers a browser
    # reports the 500 as a network failure.
    response.headers.update(cors_headers_for_origin(request.headers.get("origin"), get_settings()))
    return response
