"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import { useParams } from "next/navigation";
import { useAppDispatch, useAppSelector } from "@/store/hooks";
import {
  setCurrentConversation,
  addMessage,
  setMessages,
} from "@/store/slices/chatSlice";
import {
  setCurrentTask,
  addThought,
  setNeedsHumanInput,
  setStreaming,
} from "@/store/slices/agentSlice";
import {
  createConversation,
  listConversations,
  sendMessage,
  getChatState,
  createChatStream,
} from "@/lib/api/chat";

export default function ChatPage() {
  const params = useParams();
  const projectId = params.projectId as string;
  const dispatch = useAppDispatch();

  const { currentConversationId, messages } = useAppSelector((state) => state.chat);
  const { currentTask, thoughts, needsHumanInput, humanPrompt, isStreaming } =
    useAppSelector((state) => state.agent);

  const [input, setInput] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [isSending, setIsSending] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, thoughts]);

  useEffect(() => {
    const init = async () => {
      try {
        const conversations = await listConversations(projectId);
        if (conversations.length > 0 && !currentConversationId) {
          dispatch(setCurrentConversation(conversations[0].id));
        } else if (conversations.length === 0) {
          const conv = await createConversation(projectId, "New Chat");
          dispatch(setCurrentConversation(conv.id));
        }
      } catch (e) {
        console.error(e);
      }
    };
    init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const loadChatState = useCallback(async () => {
    if (!currentConversationId) return;
    try {
      const state = await getChatState(projectId, currentConversationId);
      dispatch(
        setMessages(
          state.messages.map((m) => ({
            id: m.id,
            conversationId: m.conversationId,
            role: m.role as "user" | "assistant" | "system",
            content: m.content,
            contentType: m.contentType as
              | "text"
              | "thought"
              | "tool_call"
              | "tool_result"
              | "file",
            metadata: m.metadataJson,
            createdAt: m.createdAt,
          })),
        ),
      );
      if (state.activeTask) {
        dispatch(
          setCurrentTask({
            id: state.activeTask.id,
            conversationId: state.activeTask.conversationId,
            taskType: state.activeTask.taskType as
              | "upload_process"
              | "clean_validate"
              | "analyze"
              | "create_dashboard"
              | "create_report",
            status: state.activeTask.status as
              | "pending"
              | "running"
              | "waiting_human"
              | "completed"
              | "failed"
              | "cancelled",
            progressPercent: state.activeTask.progressPercent,
            currentStep: state.activeTask.currentStep,
            result: state.activeTask.resultJson,
            error: state.activeTask.errorJson,
          }),
        );
        dispatch(
          setNeedsHumanInput({ needs: state.needsHumanInput, prompt: state.humanPrompt }),
        );
      }
    } catch (e) {
      console.error(e);
    }
  }, [currentConversationId, dispatch, projectId]);

  const startStreaming = useCallback(() => {
    if (!currentConversationId) return;
    dispatch(setStreaming(true));
    const eventSource = createChatStream(projectId, currentConversationId);
    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "thought") {
          dispatch(
            addThought({
              id: Date.now().toString(),
              taskId: currentTask?.id || "",
              thoughtType: data.thought_type,
              content: data.content,
              createdAt: data.created_at || new Date().toISOString(),
            }),
          );
        } else if (data.type === "done") {
          eventSource.close();
          dispatch(setStreaming(false));
          loadChatState();
        }
      } catch (e) {
        console.error(e);
      }
    };
    eventSource.onerror = () => {
      eventSource.close();
      dispatch(setStreaming(false));
    };
  }, [currentConversationId, currentTask?.id, dispatch, loadChatState, projectId]);

  useEffect(() => {
    if (currentConversationId) {
      loadChatState();
      startStreaming();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentConversationId]);

  const handleSend = async () => {
    if ((!input.trim() && !file) || !currentConversationId || isSending) return;
    setIsSending(true);
    try {
      await sendMessage(projectId, currentConversationId, input, file || undefined);
      dispatch(
        addMessage({
          id: Date.now().toString(),
          conversationId: currentConversationId,
          role: "user",
          content: input || (file ? `Uploaded file: ${file.name}` : ""),
          contentType: file ? "file" : "text",
          createdAt: new Date().toISOString(),
        }),
      );
      setInput("");
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      loadChatState();
      startStreaming();
    } catch (e) {
      console.error(e);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <div className="flex h-screen bg-gray-50">
      <div className="w-64 bg-white border-r border-gray-200 p-4">
        <h2 className="text-lg font-semibold mb-4">Conversations</h2>
        <button
          onClick={async () => {
            const conv = await createConversation(projectId);
            dispatch(setCurrentConversation(conv.id));
            dispatch(setMessages([]));
          }}
          className="w-full px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 mb-4"
        >
          + New Chat
        </button>
      </div>

      <div className="flex-1 flex flex-col">
        <div className="bg-white border-b border-gray-200 p-4">
          <h1 className="text-xl font-semibold">AI Agent Chat</h1>
          {currentTask && (
            <div className="mt-2">
              <div className="flex items-center justify-between text-sm text-gray-600 mb-1">
                <span>{currentTask.currentStep || "Processing..."}</span>
                <span>{currentTask.progressPercent}%</span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-2">
                <div
                  className="bg-blue-600 h-2 rounded-full transition-all"
                  style={{ width: `${currentTask.progressPercent}%` }}
                />
              </div>
            </div>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-2xl px-4 py-2 rounded-lg ${
                  msg.role === "user"
                    ? "bg-blue-600 text-white"
                    : "bg-white border border-gray-200 text-gray-900"
                }`}
              >
                {msg.content}
              </div>
            </div>
          ))}

          {thoughts.length > 0 && (
            <div className="bg-gray-100 rounded-lg p-4 space-y-2">
              <div className="text-sm font-semibold text-gray-700">Agent Thoughts</div>
              {thoughts.slice(-5).map((thought) => (
                <div key={thought.id} className="text-sm text-gray-600">
                  <span className="font-medium">[{thought.thoughtType}]</span>{" "}
                  {thought.content}
                </div>
              ))}
              {isStreaming && (
                <div className="text-sm text-blue-600 animate-pulse">
                  Agent is thinking...
                </div>
              )}
            </div>
          )}

          {needsHumanInput && humanPrompt && (
            <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
              <div className="text-sm font-semibold text-yellow-800 mb-2">
                Action Required
              </div>
              <div className="text-sm text-yellow-700">{humanPrompt}</div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        <div className="bg-white border-t border-gray-200 p-4">
          <div className="flex items-center space-x-2">
            <input
              type="file"
              ref={fileInputRef}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="hidden"
              accept=".csv,.xlsx,.xls,.json,.txt"
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
            >
              📎 {file ? file.name : "Attach"}
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={(e) => e.key === "Enter" && !e.shiftKey && handleSend()}
              placeholder="Ask me anything about your data..."
              className="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <button
              onClick={handleSend}
              disabled={isSending || (!input.trim() && !file)}
              className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {isSending ? "Sending..." : "Send"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
