import { describe, expect, it } from "vitest";

import type {
  BlogDocumentSummary,
  BlogPreview,
  BlogSession,
  BlogTaskSnapshot,
  BlogThought,
} from "@/lib/api/blog";
import reducer, {
  addMessage,
  addSession,
  addThought,
  removeMessage,
  removeSession,
  replaceMessageId,
  resetBlog,
  setActiveDocument,
  setDocuments,
  setError,
  setMessages,
  setPreview,
  setSession,
  setSessions,
  setStreaming,
  setTask,
  setThoughts,
  updateTaskSnapshot,
} from "./blogSlice";

const session = (id: string): BlogSession => ({
  id,
  project_id: "project-1",
  title: id,
  status: "active",
  surface: "blog",
  created_at: "2026-11-21T10:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
});

const thought = (id: string): BlogThought => ({
  id,
  task_id: "task-1",
  thought_type: "blog.router",
  content: `Thought ${id}`,
  metadata_json: { node: "router", status: "completed" },
  created_at: "2026-11-21T10:00:00Z",
});

const task = (id: string): BlogTaskSnapshot => ({
  id,
  status: "running",
  progress_percent: 42,
  current_step: "Writing sections",
  completed_steps: ["router"],
  step_index: 1,
  error: null,
});

const document = (id: string): BlogDocumentSummary => ({
  id,
  conversation_id: "session-1",
  version: 1,
  supersedes_id: null,
  status: "ready",
  title: "Article",
  slug: "article",
  mode: "direct",
  word_count: 500,
  reading_time_minutes: 3,
  has_pdf: false,
  has_cover: false,
  source_count: 2,
  image_count: 0,
  created_at: "2026-11-21T10:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
});

const preview: BlogPreview = {
  document_id: "document-1",
  version: 1,
  title: "Article",
  markdown: "# Article",
  sources: [],
  images: [],
  word_count: 500,
  reading_time_minutes: 3,
  etag: '"abc"',
};

describe("blog store slice", () => {
  it("starts with an empty workspace", () => {
    expect(reducer(undefined, { type: "init" })).toEqual({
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
    });
  });

  it("tracks sessions and clears the current one when it is deleted", () => {
    let state = reducer(undefined, setSessions([session("s1"), session("s2")]));
    state = reducer(state, setSession("s2"));
    state = reducer(state, addSession(session("s3")));
    state = reducer(state, addSession(session("s3")));

    expect(state.sessions.map((item) => item.id)).toEqual(["s3", "s1", "s2"]);
    expect(state.currentSessionId).toBe("s2");

    state = reducer(state, removeSession("s2"));
    expect(state.sessions.map((item) => item.id)).toEqual(["s3", "s1"]);
    expect(state.currentSessionId).toBeNull();
  });

  it("replaces messages and ignores replayed duplicates", () => {
    const message = {
      id: "m1",
      conversation_id: "session-1",
      role: "user",
      content: "Write an article",
      content_type: "text",
      metadata_json: {},
      created_at: "2026-11-21T10:00:00Z",
    };
    let state = reducer(undefined, setMessages([message]));
    state = reducer(state, addMessage(message));
    state = reducer(state, addMessage({ ...message, id: "m2" }));

    expect(state.messages.map((item) => item.id)).toEqual(["m1", "m2"]);
  });

  it("reconciles and rolls back optimistic user messages", () => {
    const optimistic = {
      id: "optimistic-1",
      conversation_id: "session-1",
      role: "user",
      content: "Write an article",
      content_type: "text",
      metadata_json: { client_request_id: "request-1" },
      created_at: "2026-11-21T10:00:00Z",
    };
    let state = reducer(undefined, addMessage(optimistic));
    state = reducer(state, replaceMessageId({ from: optimistic.id, to: "m1" }));
    expect(state.messages.map((item) => item.id)).toEqual(["m1"]);

    state = reducer(state, addMessage(optimistic));
    state = reducer(state, setMessages([{ ...optimistic, id: "m1" }]));
    state = reducer(state, replaceMessageId({ from: optimistic.id, to: "m1" }));
    expect(state.messages.map((item) => item.id)).toEqual(["m1"]);

    state = reducer(state, addMessage(optimistic));
    state = reducer(state, removeMessage(optimistic.id));
    expect(state.messages.map((item) => item.id)).toEqual(["m1"]);
  });

  it("deduplicates thoughts replayed after a reconnect", () => {
    let state = reducer(undefined, setThoughts([thought("t1")]));
    state = reducer(state, addThought(thought("t1")));
    state = reducer(state, addThought(thought("t2")));

    expect(state.thoughts.map((item) => item.id)).toEqual(["t1", "t2"]);
  });

  it("merges task snapshots but never mixes two runs", () => {
    let state = reducer(undefined, setTask(task("task-1")));
    state = reducer(
      state,
      updateTaskSnapshot({
        ...task("task-1"),
        progress_percent: 88,
        current_step: "Publishing the article",
      }),
    );

    expect(state.task).toMatchObject({
      progress_percent: 88,
      current_step: "Publishing the article",
    });

    const other = reducer(state, updateTaskSnapshot(task("task-2")));
    expect(other.task).toMatchObject({ id: "task-1", progress_percent: 88 });
  });

  it("seeds a task from the first snapshot when none is loaded", () => {
    const state = reducer(undefined, updateTaskSnapshot(task("task-9")));
    expect(state.task).toMatchObject({ id: "task-9", status: "running", step_index: 1 });
  });

  it("tracks documents, the active document, preview, streaming, and errors", () => {
    let state = reducer(undefined, setDocuments([document("d1")]));
    state = reducer(state, setActiveDocument("d1"));
    state = reducer(state, setPreview(preview));
    state = reducer(state, setStreaming(true));
    state = reducer(state, setError("Something went wrong"));

    expect(state.documents[0].id).toBe("d1");
    expect(state.activeDocumentId).toBe("d1");
    expect(state.preview?.etag).toBe('"abc"');
    expect(state.isStreaming).toBe(true);
    expect(state.error).toBe("Something went wrong");

    state = reducer(state, resetBlog());
    expect(state).toEqual(reducer(undefined, { type: "init" }));
  });
});
