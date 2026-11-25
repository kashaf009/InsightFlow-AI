import { createSlice, type PayloadAction } from "@reduxjs/toolkit";

import type {
  BlogDocumentSummary,
  BlogMessage,
  BlogPreview,
  BlogSession,
  BlogTaskSnapshot,
  BlogThought,
} from "@/lib/api/blog";

interface BlogSliceState {
  currentSessionId: string | null;
  sessions: BlogSession[];
  messages: BlogMessage[];
  thoughts: BlogThought[];
  task: BlogTaskSnapshot | null;
  documents: BlogDocumentSummary[];
  activeDocumentId: string | null;
  preview: BlogPreview | null;
  isStreaming: boolean;
  error: string | null;
}

const initialState: BlogSliceState = {
  currentSessionId: null,
  sessions: [],
  messages: [],
  thoughts: [],
  task: null,
  documents: [],
  activeDocumentId: null,
  preview: null,
  isStreaming: false,
  error: null,
};

const EMPTY_TASK: BlogTaskSnapshot = {
  id: "",
  status: "pending",
  progress_percent: 0,
  current_step: null,
  completed_steps: [],
  step_index: 0,
  error: null,
};

const blogSlice = createSlice({
  name: "blog",
  initialState,
  reducers: {
    setSession: (state, action: PayloadAction<string | null>) => {
      state.currentSessionId = action.payload;
    },
    setSessions: (state, action: PayloadAction<BlogSession[]>) => {
      state.sessions = action.payload;
    },
    addSession: (state, action: PayloadAction<BlogSession>) => {
      if (!state.sessions.some((session) => session.id === action.payload.id)) {
        state.sessions.unshift(action.payload);
      }
    },
    removeSession: (state, action: PayloadAction<string>) => {
      state.sessions = state.sessions.filter((session) => session.id !== action.payload);
      if (state.currentSessionId === action.payload) state.currentSessionId = null;
    },
    setMessages: (state, action: PayloadAction<BlogMessage[]>) => {
      state.messages = action.payload;
    },
    addMessage: (state, action: PayloadAction<BlogMessage>) => {
      if (!state.messages.some((message) => message.id === action.payload.id)) {
        state.messages.push(action.payload);
      }
    },
    removeMessage: (state, action: PayloadAction<string>) => {
      state.messages = state.messages.filter((message) => message.id !== action.payload);
    },
    replaceMessageId: (state, action: PayloadAction<{ from: string; to: string }>) => {
      const message = state.messages.find((item) => item.id === action.payload.from);
      if (message === undefined) return;
      if (state.messages.some((item) => item.id === action.payload.to)) {
        state.messages = state.messages.filter((item) => item.id !== action.payload.from);
        return;
      }
      message.id = action.payload.to;
    },
    setThoughts: (state, action: PayloadAction<BlogThought[]>) => {
      state.thoughts = action.payload;
    },
    addThought: (state, action: PayloadAction<BlogThought>) => {
      // The SSE stream replays persisted thoughts after a reconnect.
      if (state.thoughts.some((thought) => thought.id === action.payload.id)) return;
      state.thoughts.push(action.payload);
    },
    setTask: (state, action: PayloadAction<BlogTaskSnapshot | null>) => {
      state.task = action.payload;
    },
    updateTaskSnapshot: (state, action: PayloadAction<BlogTaskSnapshot>) => {
      const snapshot = action.payload;
      if (state.task && state.task.id !== snapshot.id) return;
      state.task = { ...(state.task ?? EMPTY_TASK), ...snapshot };
    },
    setDocuments: (state, action: PayloadAction<BlogDocumentSummary[]>) => {
      state.documents = action.payload;
    },
    setActiveDocument: (state, action: PayloadAction<string | null>) => {
      state.activeDocumentId = action.payload;
    },
    setPreview: (state, action: PayloadAction<BlogPreview | null>) => {
      state.preview = action.payload;
    },
    setStreaming: (state, action: PayloadAction<boolean>) => {
      state.isStreaming = action.payload;
    },
    setError: (state, action: PayloadAction<string | null>) => {
      state.error = action.payload;
    },
    resetBlog: () => initialState,
  },
});

export const {
  setSession,
  setSessions,
  addSession,
  removeSession,
  setMessages,
  addMessage,
  removeMessage,
  replaceMessageId,
  setThoughts,
  addThought,
  setTask,
  updateTaskSnapshot,
  setDocuments,
  setActiveDocument,
  setPreview,
  setStreaming,
  setError,
  resetBlog,
} = blogSlice.actions;

export type { BlogSliceState };
export default blogSlice.reducer;
