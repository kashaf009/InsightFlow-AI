import { apiRequest } from "./client";

export interface Conversation {
  id: string;
  projectId: string;
  title: string | null;
  status: string;
  createdAt: string;
  updatedAt: string;
}

export interface Message {
  id: string;
  conversationId: string;
  role: string;
  content: string;
  contentType: string;
  metadataJson: Record<string, unknown>;
  createdAt: string;
}

export interface AgentTask {
  id: string;
  conversationId: string;
  taskType: string;
  status: string;
  progressPercent: number;
  currentStep: string | null;
  resultJson: unknown;
  errorJson: unknown;
  createdAt: string;
  updatedAt: string;
}

export interface ChatState {
  conversation: Conversation;
  messages: Message[];
  activeTask: AgentTask | null;
  thoughts: unknown[];
  needsHumanInput: boolean;
  humanPrompt: string | null;
}

function getAccessToken(): string {
  if (typeof window === "undefined") return "";
  return (
    localStorage.getItem("supabase.access_token") ||
    localStorage.getItem("access_token") ||
    ""
  );
}

export async function createConversation(projectId: string, title?: string) {
  const token = getAccessToken();
  return apiRequest<Conversation>(`/projects/${projectId}/chat/sessions`, token, {
    method: "POST",
    body: JSON.stringify({ title }),
  });
}

export async function listConversations(projectId: string) {
  const token = getAccessToken();
  return apiRequest<Conversation[]>(`/projects/${projectId}/chat/sessions`, token);
}

export async function sendMessage(
  projectId: string,
  sessionId: string,
  content: string,
  file?: File,
) {
  const formData = new FormData();
  formData.append("content", content);
  if (file) {
    formData.append("file", file);
  }
  const token = getAccessToken();
  const response = await fetch(
    `${process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1"}/projects/${projectId}/chat/sessions/${sessionId}/messages`,
    {
      method: "POST",
      body: formData,
      headers: {
        Authorization: `Bearer ${token}`,
      },
    },
  );
  if (!response.ok) throw new Error("Failed to send message");
  return response.json();
}

export async function getChatState(projectId: string, sessionId: string) {
  const token = getAccessToken();
  return apiRequest<ChatState>(
    `/projects/${projectId}/chat/sessions/${sessionId}/state`,
    token,
  );
}

export function createChatStream(projectId: string, sessionId: string) {
  const url = `${process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1"}/projects/${projectId}/chat/sessions/${sessionId}/stream`;
  return new EventSource(url);
}
