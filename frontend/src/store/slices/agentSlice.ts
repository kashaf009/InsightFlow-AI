import { createSlice, PayloadAction } from "@reduxjs/toolkit";

import type { ChatArtifact } from "@/lib/api/chat";

export interface AgentThought {
  id: string;
  taskId: string;
  thoughtType: "thought" | "action" | "tool_call" | "observation" | "summary";
  content: string;
  metadata: Record<string, unknown>;
  createdAt: string;
}

export interface AgentTask {
  id: string;
  conversationId: string;
  taskType:
    | "upload_process"
    | "clean_validate"
    | "analyze"
    | "create_dashboard"
    | "create_report";
  status:
    | "pending"
    | "running"
    | "waiting_human"
    | "paused"
    | "stopped"
    | "completed"
    | "failed"
    | "cancelled";
  progressPercent: number;
  currentStep: string | null;
  estimateRangeLabel?: string | null;
  estimatedRemainingSeconds?: number | null;
  estimatedTotalSeconds?: number | null;
  result?: unknown;
  error?: unknown;
}

interface AgentState {
  currentTask: AgentTask | null;
  thoughts: AgentThought[];
  artifacts: ChatArtifact[];
  isStreaming: boolean;
  needsHumanInput: boolean;
  humanPrompt: string | null;
}

const initialState: AgentState = {
  currentTask: null,
  thoughts: [],
  artifacts: [],
  isStreaming: false,
  needsHumanInput: false,
  humanPrompt: null,
};

const agentSlice = createSlice({
  name: "agent",
  initialState,
  reducers: {
    setCurrentTask: (state, action: PayloadAction<AgentTask | null>) => {
      state.currentTask = action.payload;
    },
    updateTaskProgress: (
      state,
      action: PayloadAction<{
        progressPercent: number;
        currentStep: string | null;
        status?: string;
      }>,
    ) => {
      if (state.currentTask) {
        state.currentTask.progressPercent = action.payload.progressPercent;
        state.currentTask.currentStep = action.payload.currentStep;
        if (action.payload.status) {
          state.currentTask.status = action.payload.status as AgentTask["status"];
        }
      }
    },
    setTaskControlStatus: (state, action: PayloadAction<"paused" | "stopped">) => {
      if (!state.currentTask) return;
      state.currentTask.status = action.payload;
      state.currentTask.currentStep =
        action.payload === "paused" ? "Paused by you" : "Stopped by you";
      state.isStreaming = false;
      state.needsHumanInput = false;
      state.humanPrompt = null;
    },
    setTaskEstimate: (
      state,
      action: PayloadAction<{
        estimateRangeLabel?: string | null;
        estimatedRemainingSeconds?: number | null;
        estimatedTotalSeconds?: number | null;
      }>,
    ) => {
      if (!state.currentTask) return;
      state.currentTask.estimateRangeLabel = action.payload.estimateRangeLabel ?? null;
      state.currentTask.estimatedRemainingSeconds =
        action.payload.estimatedRemainingSeconds ?? null;
      state.currentTask.estimatedTotalSeconds =
        action.payload.estimatedTotalSeconds ?? null;
    },
    setThoughts: (state, action: PayloadAction<AgentThought[]>) => {
      state.thoughts = action.payload;
    },
    addThought: (state, action: PayloadAction<AgentThought>) => {
      // The stream replays persisted events on reconnect, so ignore repeats.
      if (state.thoughts.some((thought) => thought.id === action.payload.id)) return;
      state.thoughts.push(action.payload);
    },
    setChatArtifacts: (state, action: PayloadAction<ChatArtifact[]>) => {
      state.artifacts = action.payload;
    },
    addChatArtifact: (state, action: PayloadAction<ChatArtifact>) => {
      const index = state.artifacts.findIndex(
        (artifact) => artifact.id === action.payload.id,
      );
      if (index >= 0) {
        state.artifacts[index] = action.payload;
        return;
      }
      state.artifacts.push(action.payload);
    },
    setStreaming: (state, action: PayloadAction<boolean>) => {
      state.isStreaming = action.payload;
    },
    setNeedsHumanInput: (
      state,
      action: PayloadAction<{ needs: boolean; prompt?: string | null }>,
    ) => {
      state.needsHumanInput = action.payload.needs;
      state.humanPrompt = action.payload.prompt || null;
    },
    clearAgent: (state) => {
      state.currentTask = null;
      state.thoughts = [];
      state.artifacts = [];
      state.isStreaming = false;
      state.needsHumanInput = false;
      state.humanPrompt = null;
    },
  },
});

export const {
  setCurrentTask,
  setTaskControlStatus,
  setTaskEstimate,
  updateTaskProgress,
  setThoughts,
  addThought,
  setChatArtifacts,
  addChatArtifact,
  setStreaming,
  setNeedsHumanInput,
  clearAgent,
} = agentSlice.actions;

export default agentSlice.reducer;
