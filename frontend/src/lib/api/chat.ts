import {
  apiBaseUrl,
  apiErrorFromResponse,
  ApiError,
  apiRequest,
  networkError,
} from "./client";

export type ChatAction = "dashboard" | "report" | "both" | "follow_up";

export type Conversation = {
  id: string;
  project_id: string;
  title: string | null;
  status: string;
  created_at: string;
  updated_at: string;
};

export type Message = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  content_type: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type Upload = {
  id: string;
  conversation_id: string | null;
  dataset_id: string | null;
  original_filename: string;
  content_type: string | null;
  size_bytes: number | null;
  status: string;
  error_code: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type AgentTask = {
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

export type AgentThought = {
  id: string;
  task_id: string;
  thought_type: string;
  content: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type ChatState = {
  conversation: Conversation;
  messages: Message[];
  uploads: Upload[];
  active_task: AgentTask | null;
  thoughts: AgentThought[];
  needs_human_input: boolean;
  human_prompt: string | null;
  actions: ChatAction[];
};

export type ChatArtifact = {
  type: "report";
  id: string;
  report_id?: string;
  version?: string | null;
  title?: string | null;
  preview_url?: string | null;
  url?: string | null;
  pdf_url?: string | null;
  generated_at?: string | null;
  etag?: string | null;
};

export type ChatControlStatus = "paused" | "stopped" | "idle";

export type ChatControlResponse = {
  task_id: string | null;
  status: ChatControlStatus;
  message: string;
};

export type SendMessageResponse = {
  message_id: string;
  task_id: string | null;
  status: string;
};

export type ChatStreamEventType =
  | "thought"
  | "step"
  | "search_query"
  | "search_result"
  | "source"
  | "artifact"
  | "eta"
  | "task"
  | "human_input"
  | "error"
  | "paused"
  | "stopped"
  | "done";

export type StreamEvent = {
  type: ChatStreamEventType | string;
  task?: {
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
  id?: string;
  task_id?: string;
  thought_type?: string;
  content?: string;
  metadata?: Record<string, unknown>;
  created_at?: string;
  prompt?: string | null;
  actions?: ChatAction[];
  estimate_range_label?: string | null;
  estimated_remaining_seconds?: number | null;
  estimated_total_seconds?: number | null;
  error?: Record<string, unknown>;
  result?: Record<string, unknown>;
  artifact?: Record<string, unknown>;
};

export function createConversation(
  accessToken: string,
  projectId: string,
  title?: string,
): Promise<Conversation> {
  return apiRequest<Conversation>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions`,
    accessToken,
    {
      body: JSON.stringify({ title: title ?? null }),
      method: "POST",
    },
  );
}

export function listConversations(
  accessToken: string,
  projectId: string,
): Promise<Conversation[]> {
  return apiRequest<Conversation[]>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions`,
    accessToken,
  );
}

export async function sendMessage(
  accessToken: string,
  projectId: string,
  sessionId: string,
  content: string,
  files: File[] = [],
): Promise<SendMessageResponse> {
  const formData = new FormData();
  formData.append("content", content);
  for (const file of files) {
    formData.append("files", file);
  }
  return apiRequest<SendMessageResponse>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions/${encodeURIComponent(
      sessionId,
    )}/messages`,
    accessToken,
    { body: formData, method: "POST" },
  );
}

export function getChatState(
  accessToken: string,
  projectId: string,
  sessionId: string,
): Promise<ChatState> {
  return apiRequest<ChatState>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions/${encodeURIComponent(
      sessionId,
    )}/state`,
    accessToken,
  );
}

export function sendChatAction(
  accessToken: string,
  projectId: string,
  sessionId: string,
  action: ChatAction,
): Promise<AgentTask> {
  return apiRequest<AgentTask>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions/${encodeURIComponent(
      sessionId,
    )}/actions`,
    accessToken,
    { body: JSON.stringify({ action }), method: "POST" },
  );
}

export async function controlChatTask(
  accessToken: string,
  projectId: string,
  sessionId: string,
  action: "pause" | "stop",
  taskId?: string | null,
): Promise<ChatControlResponse> {
  return apiRequest<ChatControlResponse>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions/${encodeURIComponent(
      sessionId,
    )}/${action}`,
    accessToken,
    {
      body: JSON.stringify(taskId ? { task_id: taskId } : {}),
      method: "POST",
    },
  );
}

export function deleteConversation(
  accessToken: string,
  projectId: string,
  sessionId: string,
): Promise<void> {
  return apiRequest<void>(
    `/projects/${encodeURIComponent(projectId)}/chat/sessions/${encodeURIComponent(
      sessionId,
    )}`,
    accessToken,
    { method: "DELETE" },
  );
}

export async function streamChatEvents({
  accessToken,
  onEvent,
  projectId,
  sessionId,
  signal,
}: {
  accessToken: string;
  onEvent: (event: StreamEvent) => void;
  projectId: string;
  sessionId: string;
  signal: AbortSignal;
}): Promise<void> {
  const url = `${apiBaseUrl}/projects/${encodeURIComponent(
    projectId,
  )}/chat/sessions/${encodeURIComponent(sessionId)}/stream`;
  let response: Response;
  try {
    response = await fetch(url, {
      headers: {
        Accept: "text/event-stream",
        Authorization: `Bearer ${accessToken}`,
      },
      signal,
    });
  } catch (cause) {
    throw networkError(cause, url);
  }
  if (!response.ok) {
    throw await apiErrorFromResponse(response);
  }
  if (!response.body) {
    throw new ApiError(
      response.status,
      "STREAM_UNAVAILABLE",
      "The live stream could not be opened.",
      "Retry the stream from the conversation.",
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const event = parseEventBlock(block);
      if (event) onEvent(event);
      boundary = buffer.indexOf("\n\n");
    }
  }
}

function parseEventBlock(block: string): StreamEvent | null {
  const dataLines = block
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart());
  if (dataLines.length === 0) return null;
  try {
    return JSON.parse(dataLines.join("\n")) as StreamEvent;
  } catch {
    return null;
  }
}
