import { ApiError, apiBaseUrl, apiRequest } from "./client";

/**
 * Every blog endpoint takes an access token and a project id side by side. Both
 * are plain strings at runtime, which makes swapping them easy and invisible to
 * the compiler. These brands turn that mistake into a type error instead of a
 * 401 with a JWT in the URL path.
 */
export type BlogAccessToken = string & { readonly __blogArg: "accessToken" };
export type BlogProjectId = string & { readonly __blogArg: "projectId" };

export const asBlogAccessToken = (value: string): BlogAccessToken =>
  value as BlogAccessToken;
export const asBlogProjectId = (value: string): BlogProjectId => value as BlogProjectId;

export type BlogTone =
  | "analytical"
  | "conversational"
  | "authoritative"
  | "practical"
  | "storytelling";
export type BlogResearchMode = "auto" | "always" | "never";
export type BlogImageMode = "auto" | "always" | "never";

/** Optional composer controls; the backend supplies defaults for omitted fields. */
export type BlogBriefInput = {
  audience?: string;
  tone?: BlogTone;
  target_word_count?: number;
  language?: string;
  keywords?: string[];
  must_include?: string[];
  must_avoid?: string[];
  research_mode?: BlogResearchMode;
  image_mode?: BlogImageMode;
};

export type BlogSession = {
  id: string;
  project_id: string;
  title: string | null;
  status: string;
  surface: string;
  created_at: string;
  updated_at: string;
};

export type BlogDocumentSummary = {
  id: string;
  conversation_id: string;
  version: number;
  supersedes_id: string | null;
  status: string;
  title: string;
  slug: string;
  mode: string;
  word_count: number | null;
  reading_time_minutes: number | null;
  has_pdf: boolean;
  has_cover: boolean;
  source_count: number;
  image_count: number;
  created_at: string;
  updated_at: string;
};

export type BlogSource = {
  id: string;
  source_key: string;
  url: string;
  title: string;
  domain: string;
  snippet: string;
  published_at: string | null;
  credibility: string;
  score: number;
  used_in_sections: string[];
};

export type BlogSourceRecord = {
  id: string;
  url: string;
  title: string;
  domain: string;
  snippet: string;
  published_at: string | null;
  score: number;
  credibility: string;
};

export type BlogImage = {
  id: string;
  role: string;
  section_id: string | null;
  anchor: string | null;
  alt_text: string;
  caption: string;
  provider: string;
  model: string;
  size: string;
  width: number | null;
  height: number | null;
  status: string;
  error_code: string | null;
  url: string | null;
  placeholder_data_url?: string | null;
};

export type BlogDocument = {
  summary: BlogDocumentSummary;
  brief: Record<string, unknown>;
  plan: Record<string, unknown> | null;
  research: Record<string, unknown> | null;
  seo: Record<string, unknown> | null;
  quality: Record<string, unknown> | null;
  content_markdown: string;
  sources: BlogSource[];
  images: BlogImage[];
  warnings: string[];
};

export type BlogPreview = {
  document_id: string;
  version: number;
  title: string;
  markdown: string;
  sources: BlogSourceRecord[];
  images: BlogImage[];
  word_count: number;
  reading_time_minutes: number;
  etag: string;
  /** "generating" while a live build is being written, then "ready". */
  status?: string;
  /** True when the markdown is an in-progress draft with pending sections. */
  is_partial?: boolean;
  updated_at?: string | null;
};

export type BlogMessage = {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  content_type: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type BlogTask = {
  id: string;
  conversation_id: string;
  task_type: string;
  status: string;
  progress_percent: number;
  current_step: string | null;
  step_index: number;
  completed_steps: string[];
  result_json: Record<string, unknown> | null;
  error_json: Record<string, unknown> | null;
  started_at?: string | null;
  estimated_remaining_seconds?: number | null;
  estimated_total_seconds?: number | null;
  estimate_range_label?: string | null;
  created_at: string;
  updated_at: string;
};

export type BlogThought = {
  id: string;
  task_id: string;
  thought_type: string;
  content: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type BlogState = {
  conversation: {
    id: string;
    project_id: string;
    title: string | null;
    status: string;
    created_at: string;
    updated_at: string;
  };
  messages: BlogMessage[];
  active_task: BlogTask | null;
  thoughts: BlogThought[];
  documents: BlogDocumentSummary[];
  active_document_id: string | null;
  is_generating: boolean;
};

export type BlogMessageAccepted = {
  message_id: string;
  task_id: string | null;
  document_id: string | null;
  status: "processing" | "revision_started" | "duplicate";
};

export type BlogCancelAccepted = {
  task_id: string | null;
  status: "cancelled" | "idle";
  message: string;
};

export type BlogPauseAccepted = {
  task_id: string | null;
  status: "paused" | "idle";
  message: string;
};

/** Compact task snapshot broadcast by the blog SSE stream. */
export type BlogTaskSnapshot = {
  id: string;
  status: string;
  progress_percent: number;
  current_step: string | null;
  completed_steps: string[];
  step_index: number;
  error: Record<string, unknown> | null;
  started_at?: string | null;
  estimated_remaining_seconds?: number | null;
  estimated_total_seconds?: number | null;
  estimate_range_label?: string | null;
};

export type BlogStreamEvent = {
  type: string;
  task?: BlogTaskSnapshot;
  id?: string;
  task_id?: string;
  thought_type?: string;
  content?: string;
  metadata?: Record<string, unknown>;
  created_at?: string;
  status?: string;
  error?: Record<string, unknown>;
  /** Live preview refresh frame: the persisted draft changed. */
  document_id?: string;
  version?: number;
  is_partial?: boolean;
  etag?: string;
  word_count?: number;
  node?: string;
  stage?: string;
  progress_percent?: number;
};

export type BlogStreamHandlers = {
  onEvent: (event: BlogStreamEvent) => void;
  onConnectionError?: (error: Error) => void;
  /** Retry a dropped transport up to this many times; default 2. */
  maxReconnects?: number;
};

const RECONNECT_DELAYS_MS = [500, 1500];

export function createBlogSession(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  title?: string,
): Promise<BlogSession> {
  return apiRequest<BlogSession>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions`,
    accessToken,
    { body: JSON.stringify({ title: title ?? null }), method: "POST" },
  );
}

export function listBlogSessions(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
): Promise<BlogSession[]> {
  return apiRequest<BlogSession[]>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions`,
    accessToken,
  );
}

export function deleteBlogSession(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
): Promise<void> {
  return apiRequest<void>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(sessionId)}`,
    accessToken,
    { method: "DELETE" },
  );
}

export function sendBlogBrief(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
  message: string,
  brief: BlogBriefInput | null = null,
  clientRequestId?: string,
): Promise<BlogMessageAccepted> {
  const body: Record<string, unknown> = { message };
  if (brief && Object.keys(brief).length > 0) body.brief = brief;
  if (clientRequestId) body.client_request_id = clientRequestId;
  return apiRequest<BlogMessageAccepted>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
      sessionId,
    )}/messages`,
    accessToken,
    { body: JSON.stringify(body), method: "POST" },
  );
}

export function cancelBlogGeneration(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
): Promise<BlogCancelAccepted> {
  return apiRequest<BlogCancelAccepted>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
      sessionId,
    )}/cancel`,
    accessToken,
    { body: "{}", method: "POST" },
  );
}

export function pauseBlogGeneration(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
  taskId?: string | null,
): Promise<BlogPauseAccepted> {
  return apiRequest<BlogPauseAccepted>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
      sessionId,
    )}/pause`,
    accessToken,
    {
      body: JSON.stringify(taskId ? { task_id: taskId } : {}),
      method: "POST",
    },
  );
}

export function resumeBlogGeneration(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
  taskId?: string | null,
): Promise<BlogTask> {
  return apiRequest<BlogTask>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
      sessionId,
    )}/resume`,
    accessToken,
    {
      body: JSON.stringify(taskId ? { task_id: taskId } : {}),
      method: "POST",
    },
  );
}

export function getBlogState(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  sessionId: string,
): Promise<BlogState> {
  return apiRequest<BlogState>(
    `/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
      sessionId,
    )}/state`,
    accessToken,
  );
}

export function getBlogDocument(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
): Promise<BlogDocument> {
  return apiRequest<BlogDocument>(
    `/projects/${encodeURIComponent(projectId)}/blog/documents/${encodeURIComponent(documentId)}`,
    accessToken,
  );
}

export function getBlogPreview(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
): Promise<BlogPreview> {
  return apiRequest<BlogPreview>(
    `/projects/${encodeURIComponent(projectId)}/blog/documents/${encodeURIComponent(
      documentId,
    )}/preview`,
    accessToken,
  );
}

export function reviseBlog(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
  instruction: string,
  brief?: BlogBriefInput,
): Promise<BlogMessageAccepted> {
  const body: Record<string, unknown> = { instruction };
  if (brief && Object.keys(brief).length > 0) body.brief = brief;
  return apiRequest<BlogMessageAccepted>(
    `/projects/${encodeURIComponent(projectId)}/blog/documents/${encodeURIComponent(
      documentId,
    )}/revise`,
    accessToken,
    { body: JSON.stringify(body), method: "POST" },
  );
}

export function regenerateBlog(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
  forceRefresh = true,
): Promise<BlogMessageAccepted> {
  return apiRequest<BlogMessageAccepted>(
    `/projects/${encodeURIComponent(projectId)}/blog/documents/${encodeURIComponent(
      documentId,
    )}/regenerate`,
    accessToken,
    { body: JSON.stringify({ force_refresh: forceRefresh }), method: "POST" },
  );
}

export function warmBlogPdf(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
): Promise<void> {
  return apiRequest<void>(
    `/projects/${encodeURIComponent(projectId)}/blog/documents/${encodeURIComponent(
      documentId,
    )}/pdf/warm`,
    accessToken,
    { method: "POST" },
  );
}

function blogPdfPath(projectId: BlogProjectId, documentId: string): string {
  return `${apiBaseUrl}/projects/${encodeURIComponent(
    projectId,
  )}/blog/documents/${encodeURIComponent(documentId)}/pdf`;
}

const prefetchedPdfs = new Map<string, Blob>();

function prefetchKey(
  projectId: BlogProjectId,
  documentId: string,
  version?: number | string,
): string {
  return `${projectId}:${documentId}:${version ?? ""}`;
}

async function fetchPdfBlob(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
): Promise<Blob> {
  const response = await fetch(blogPdfPath(projectId, documentId), {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!response.ok) {
    const envelope = (await response.json().catch(() => null)) as {
      error?: {
        code?: string;
        message?: string;
        next_step?: string;
        request_id?: string;
        details?: Record<string, unknown>;
      };
    } | null;
    const detail = envelope?.error;
    throw new ApiError(
      response.status,
      detail?.code ?? "HTTP_ERROR",
      detail?.message ?? "The article PDF could not be generated.",
      detail?.next_step ?? "Try again.",
      detail?.request_id,
      detail?.details,
    );
  }
  return response.blob();
}

/** Warm the browser's copy before the reader clicks Download. Failures are quiet. */
export async function prefetchBlogPdf(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
  version?: number | string,
): Promise<void> {
  const key = prefetchKey(projectId, documentId, version);
  if (prefetchedPdfs.has(key)) return;
  try {
    prefetchedPdfs.set(key, await fetchPdfBlob(accessToken, projectId, documentId));
  } catch {
    // The click path still fetches normally; prefetch is only an optimization.
  }
}

export async function downloadBlogPdf(
  accessToken: BlogAccessToken,
  projectId: BlogProjectId,
  documentId: string,
  title: string,
  version?: number | string,
): Promise<void> {
  const key = prefetchKey(projectId, documentId, version);
  const cached = prefetchedPdfs.get(key);
  if (cached) prefetchedPdfs.delete(key);
  const blob = cached ?? (await fetchPdfBlob(accessToken, projectId, documentId));
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug(title)}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Revoking synchronously can cancel the download before the browser starts
  // reading the blob, so release the object URL on a later task.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Parse one SSE frame. Comment/keep-alive and malformed frames are ignored. */
export function parseBlogEventBlock(block: string): BlogStreamEvent | null {
  const dataLines = block
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart());
  if (dataLines.length === 0) return null;
  try {
    const parsed = JSON.parse(dataLines.join("\n")) as BlogStreamEvent;
    return parsed && typeof parsed.type === "string" ? parsed : null;
  } catch {
    return null;
  }
}

export function isBlogTerminalEvent(event: BlogStreamEvent): boolean {
  return (
    event.type === "done" ||
    event.type === "error" ||
    event.type === "cancelled" ||
    event.type === "paused"
  );
}

/**
 * Open the blog SSE stream and deliver events until a terminal event arrives
 * or the returned cleanup function is called. A transport drop (stream closed
 * without `done`/`error`, or a failed fetch) is retried with backoff; the
 * backend replays persisted thoughts on reconnect, so callers dedupe by id.
 */
export function streamBlogEvents({
  accessToken,
  projectId,
  sessionId,
  onEvent,
  onConnectionError,
  maxReconnects = RECONNECT_DELAYS_MS.length,
}: BlogStreamHandlers & {
  accessToken: BlogAccessToken;
  projectId: BlogProjectId;
  sessionId: string;
}): () => void {
  const controller = new AbortController();
  let stopped = false;

  const cleanup = () => {
    if (stopped) return;
    stopped = true;
    controller.abort();
  };

  const run = async () => {
    let attempt = 0;
    while (!stopped) {
      let terminal = false;
      try {
        terminal = await openOnce();
      } catch (error) {
        if (stopped || controller.signal.aborted) return;
        const reason =
          error instanceof Error ? error : new Error("The blog event stream failed.");
        onConnectionError?.(reason);
      }
      if (terminal || stopped || controller.signal.aborted) return;
      if (attempt >= maxReconnects) return;
      try {
        await delay(
          RECONNECT_DELAYS_MS[attempt] ?? RECONNECT_DELAYS_MS.at(-1) ?? 0,
          controller.signal,
        );
      } catch {
        return;
      }
      attempt += 1;
    }
  };

  const openOnce = async (): Promise<boolean> => {
    const response = await fetch(
      `${apiBaseUrl}/projects/${encodeURIComponent(projectId)}/blog/sessions/${encodeURIComponent(
        sessionId,
      )}/stream`,
      {
        headers: {
          Accept: "text/event-stream",
          Authorization: `Bearer ${accessToken}`,
        },
        signal: controller.signal,
      },
    );
    if (!response.ok || !response.body) {
      throw new Error("The live article stream could not be opened.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let sawTerminal = false;

    try {
      outer: while (!stopped) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const event = parseBlogEventBlock(block);
          if (event) {
            onEvent(event);
            if (isBlogTerminalEvent(event)) {
              sawTerminal = true;
              break outer;
            }
          }
          boundary = buffer.indexOf("\n\n");
        }
      }
    } finally {
      if (!sawTerminal) {
        try {
          await reader.cancel();
        } catch {
          // The transport may already be closed; nothing to release.
        }
      }
    }
    return sawTerminal;
  };

  void run();
  return cleanup;
}

function delay(ms: number, signal: AbortSignal): Promise<void> {
  if (signal.aborted) return Promise.reject(signal.reason ?? new Error("aborted"));
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer);
      reject(signal.reason ?? new Error("aborted"));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

function slug(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "article"
  );
}
