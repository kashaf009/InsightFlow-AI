import { describe, expect, it } from "vitest";

import type {
  BlogDocumentSummary,
  BlogState,
  BlogStreamEvent,
  BlogThought,
} from "@/lib/api/blog";
import {
  activeBlogDocument,
  blogNodeLabel,
  blogTaskStatusLabel,
  buildSectionChecklist,
  dedupeBlogThoughts,
  groupBlogThoughts,
  isBlogTaskActive,
  headingFromSectionThought,
  latestBlogThought,
  liveBlogTimeline,
  mapBlogState,
  planSectionsFromThoughts,
  safeHttpUrl,
  thoughtFromStreamEvent,
  thoughtPhase,
  thoughtNode,
  thoughtStatus,
} from "./blog-model";

function thought(
  id: string,
  node: string,
  status: string,
  createdAt: string,
  metadata: Record<string, unknown> = {},
): BlogThought {
  return {
    id,
    task_id: "task-1",
    thought_type: `blog.${node}`,
    content: `Thought ${id}`,
    metadata_json: { node, status, ...metadata },
    created_at: createdAt,
  };
}

const documentSummary = (id: string): BlogDocumentSummary => ({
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
  source_count: 0,
  image_count: 0,
  created_at: "2026-11-21T10:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
});

describe("blog state model", () => {
  it("labels known and unknown nodes", () => {
    expect(blogNodeLabel("write_section")).toBe("Writing sections");
    expect(blogNodeLabel("custom_node")).toBe("custom node");
  });

  it("reads node and status from trace metadata", () => {
    const item = thought("t1", "router", "completed", "2026-11-21T10:00:00Z");
    expect(thoughtNode(item)).toBe("router");
    expect(thoughtStatus(item)).toBe("completed");
    expect(thoughtNode({ ...item, metadata_json: {} })).toBe("unknown");
    expect(thoughtStatus({ ...item, metadata_json: {} })).toBe("info");
  });

  it("deduplicates thoughts by id", () => {
    const items = [
      thought("t1", "router", "completed", "2026-11-21T10:00:00Z"),
      thought("t1", "router", "completed", "2026-11-21T10:00:00Z"),
      thought("t2", "research", "running", "2026-11-21T10:01:00Z"),
    ];
    expect(dedupeBlogThoughts(items).map((item) => item.id)).toEqual(["t1", "t2"]);
  });

  it("selects the newest thought only from the current task", () => {
    const thoughts = [
      thought("t1", "router", "completed", "2026-11-21T10:00:00Z"),
      thought("t2", "research", "running", "2026-11-21T10:00:02Z"),
      {
        ...thought("old", "finalize", "completed", "2026-11-21T10:00:09Z"),
        task_id: "old-task",
      },
    ];

    expect(latestBlogThought(thoughts, "task-1")?.id).toBe("t2");
    expect(latestBlogThought(thoughts, null)?.id).toBe("old");
    expect(latestBlogThought([], "task-1")).toBeNull();
  });

  it("groups thoughts by node with the current spinner and a duration", () => {
    const groups = groupBlogThoughts([
      thought("t1", "router", "running", "2026-11-21T10:00:00Z"),
      thought("t2", "router", "completed", "2026-11-21T10:00:02Z"),
      thought("t3", "write_section", "running", "2026-11-21T10:00:03Z", {
        section_id: "intro",
      }),
      thought("t4", "write_section", "running", "2026-11-21T10:00:07Z", {
        section_id: "body",
      }),
    ]);

    expect(groups.map((group) => group.node)).toEqual(["router", "write_section"]);
    expect(groups[0].label).toBe("Choosing a research strategy");
    expect(groups[0].thoughts.map((item) => item.id)).toEqual(["t1", "t2"]);
    expect(groups[0].durationMs).toBe(2000);
    expect(groups[0].isCurrent).toBe(false);
    expect(groups[1].thoughts.map((item) => item.id)).toEqual(["t3", "t4"]);
    expect(groups[1].isCurrent).toBe(true);
  });

  it("derives the section checklist from worker metadata", () => {
    const plan = {
      sections: [
        { id: "intro", heading: "Introduction" },
        { id: "body", heading: "Body" },
        { id: "conclusion", heading: "Conclusion" },
      ],
    };
    const thoughts = [
      thought("t1", "write_section", "completed", "2026-11-21T10:00:00Z", {
        section_id: "intro",
        word_count: 120,
      }),
      thought("t2", "write_section", "running", "2026-11-21T10:00:01Z", {
        section_id: "body",
      }),
      thought("t3", "write_section", "warning", "2026-11-21T10:00:02Z", {
        section_id: "conclusion",
      }),
    ];

    expect(buildSectionChecklist(plan, thoughts)).toEqual([
      { id: "intro", heading: "Introduction", status: "done", wordCount: 120 },
      { id: "body", heading: "Body", status: "writing", wordCount: 0 },
      { id: "conclusion", heading: "Conclusion", status: "failed", wordCount: 0 },
    ]);
    expect(buildSectionChecklist(null, thoughts)).toEqual([]);
  });

  it("recovers live section headings from worker thought messages", () => {
    const writing = {
      ...thought("t1", "write_section", "running", "2026-11-21T10:00:00Z", {
        section_id: "s1",
      }),
      content: "Writing section: The market opportunity",
    };
    const drafted = {
      ...thought("t2", "write_section", "completed", "2026-11-21T10:00:01Z", {
        section_id: "s2",
      }),
      content: "Drafted section: Risks and mitigations (320 words)",
    };
    const failed = {
      ...thought("t3", "write_section", "warning", "2026-11-21T10:00:02Z", {
        section_id: "s3",
      }),
      content: "Section failed: Final recommendations",
    };

    expect(headingFromSectionThought(writing)).toBe("The market opportunity");
    expect(headingFromSectionThought(drafted)).toBe("Risks and mitigations");
    expect(headingFromSectionThought(failed)).toBe("Final recommendations");
    expect(
      headingFromSectionThought({ ...writing, content: "An unrelated message" }),
    ).toBe("");

    expect(planSectionsFromThoughts([writing, drafted, failed])).toEqual({
      sections: [
        { id: "s1", heading: "The market opportunity" },
        { id: "s2", heading: "Risks and mitigations" },
        { id: "s3", heading: "Final recommendations" },
      ],
    });
    expect(planSectionsFromThoughts([])).toEqual({ sections: [] });
  });

  it("classifies and labels task statuses", () => {
    expect(isBlogTaskActive("running")).toBe(true);
    expect(isBlogTaskActive("waiting_human")).toBe(true);
    expect(isBlogTaskActive("completed")).toBe(false);
    expect(isBlogTaskActive(null)).toBe(false);
    expect(blogTaskStatusLabel("running")).toBe("Writing your article");
    expect(blogTaskStatusLabel("paused")).toBe("Paused by you");
    expect(blogTaskStatusLabel(null)).toBe("Not started");
    expect(blogTaskStatusLabel("custom_state")).toBe("custom state");
  });

  it("normalizes a state response for the store", () => {
    const state: BlogState = {
      conversation: {
        id: "session-1",
        project_id: "project-1",
        title: null,
        status: "active",
        created_at: "2026-11-21T10:00:00Z",
        updated_at: "2026-11-21T10:00:00Z",
      },
      messages: [],
      thoughts: [
        thought("t1", "router", "completed", "2026-11-21T10:00:00Z"),
        thought("t1", "router", "completed", "2026-11-21T10:00:00Z"),
      ],
      active_task: {
        id: "task-1",
        conversation_id: "session-1",
        task_type: "blog_generate",
        status: "running",
        progress_percent: 30,
        current_step: "Writing sections",
        step_index: 2,
        completed_steps: ["router"],
        result_json: null,
        error_json: { code: "BLOG_RESEARCH_FAILED" },
        created_at: "2026-11-21T10:00:00Z",
        updated_at: "2026-11-21T10:00:00Z",
      },
      documents: [documentSummary("d1")],
      active_document_id: null,
      is_generating: false,
    };

    const replay = mapBlogState(state);

    expect(replay.messages).toEqual([]);
    expect(replay.thoughts.map((item) => item.id)).toEqual(["t1"]);
    expect(replay.task).toMatchObject({
      id: "task-1",
      progress_percent: 30,
      error: { code: "BLOG_RESEARCH_FAILED" },
    });
    expect(replay.documents[0].id).toBe("d1");
    expect(replay.activeDocumentId).toBe("d1");
    expect(replay.isGenerating).toBe(true);
  });

  it("converts thought stream events and ignores other frames", () => {
    const event: BlogStreamEvent = {
      type: "thought",
      id: "t1",
      task_id: "task-1",
      thought_type: "blog.research",
      content: "Found 3 sources",
      metadata: { node: "research", status: "completed" },
      created_at: "2026-11-21T10:00:00Z",
    };

    expect(thoughtFromStreamEvent(event)).toEqual({
      id: "t1",
      task_id: "task-1",
      thought_type: "blog.research",
      content: "Found 3 sources",
      metadata_json: { node: "research", status: "completed" },
      created_at: "2026-11-21T10:00:00Z",
    });
    expect(thoughtFromStreamEvent({ type: "done" })).toBeNull();
    expect(thoughtFromStreamEvent({ type: "thought" })).toBeNull();
    expect(thoughtFromStreamEvent({ type: "thought", id: "t2" }, "task-1")?.task_id).toBe(
      "task-1",
    );
  });

  it("maps typed research frames into the narration timeline", () => {
    const query = thoughtFromStreamEvent({
      type: "search_query",
      id: "q1",
      task_id: "task-1",
      content: 'Searching: "data quality benchmarks"',
      metadata: { node: "research", status: "running" },
      created_at: "2026-11-21T10:00:00Z",
    });
    const source = thoughtFromStreamEvent({
      type: "source",
      id: "s1",
      task_id: "task-1",
      content: "Found: HBR — hbr.org",
      metadata: {
        node: "research",
        status: "completed",
        phase: "source_found",
        url: "https://hbr.org/quality",
      },
      created_at: "2026-11-21T10:00:01Z",
    });

    expect(query?.metadata_json.phase).toBe("search_query");
    expect(thoughtPhase(source!)).toBe("source_found");
    expect(safeHttpUrl(source?.metadata_json.url)).toBe("https://hbr.org/quality");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    const fromOtherTask = {
      ...thought("old", "router", "completed", "2026-11-21T10:00:02Z"),
      task_id: "old-task",
    };
    expect(
      liveBlogTimeline([query!, source!, fromOtherTask], "task-1").map((item) => item.id),
    ).toEqual(["q1", "s1"]);
    expect(
      thoughtFromStreamEvent({ type: "step", id: "step-1" })?.metadata_json.phase,
    ).toBe("step");
  });

  it("carries the task ETA through state replay", () => {
    const state: BlogState = {
      conversation: {
        id: "session-1",
        project_id: "project-1",
        title: null,
        status: "active",
        created_at: "2026-11-21T10:00:00Z",
        updated_at: "2026-11-21T10:00:00Z",
      },
      messages: [],
      thoughts: [],
      active_task: {
        id: "task-1",
        conversation_id: "session-1",
        task_type: "blog_generate",
        status: "running",
        progress_percent: 30,
        current_step: "Gathering credible sources",
        step_index: 1,
        completed_steps: [],
        result_json: null,
        error_json: null,
        started_at: "2026-11-21T10:00:00Z",
        estimated_remaining_seconds: 48,
        estimated_total_seconds: 90,
        estimate_range_label: "About 36–60s left",
        created_at: "2026-11-21T10:00:00Z",
        updated_at: "2026-11-21T10:00:00Z",
      },
      documents: [],
      active_document_id: null,
      is_generating: false,
    };

    expect(mapBlogState(state).task).toMatchObject({
      estimate_range_label: "About 36–60s left",
      estimated_remaining_seconds: 48,
      started_at: "2026-11-21T10:00:00Z",
    });
  });

  it("selects the active document with a first-document fallback", () => {
    const documents = [documentSummary("d1"), documentSummary("d2")];
    expect(activeBlogDocument(documents, "d2")?.id).toBe("d2");
    expect(activeBlogDocument(documents, "missing")?.id).toBe("d1");
    expect(activeBlogDocument([], null)).toBeNull();
  });
});
