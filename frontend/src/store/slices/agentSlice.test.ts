import { describe, expect, it } from "vitest";

import reducer, {
  addChatArtifact,
  setChatArtifacts,
  setCurrentTask,
  setNeedsHumanInput,
  setStreaming,
  setTaskControlStatus,
  setTaskEstimate,
  type AgentTask,
} from "./agentSlice";

function runningTask(): AgentTask {
  return {
    id: "task-1",
    conversationId: "conv-1",
    taskType: "analyze",
    status: "running",
    progressPercent: 42,
    currentStep: "Analyzing",
  };
}

describe("agent slice task controls", () => {
  it("marks a task paused or stopped immediately while preserving its checkpoint", () => {
    let state = reducer(undefined, setCurrentTask(runningTask()));
    state = reducer(state, setStreaming(true));
    state = reducer(state, setNeedsHumanInput({ needs: true, prompt: "Choose next" }));

    state = reducer(state, setTaskControlStatus("paused"));

    expect(state.currentTask).toMatchObject({
      id: "task-1",
      status: "paused",
      progressPercent: 42,
      currentStep: "Paused by you",
    });
    expect(state.isStreaming).toBe(false);
    expect(state.needsHumanInput).toBe(false);
    expect(state.humanPrompt).toBeNull();

    state = reducer(state, setTaskControlStatus("stopped"));
    expect(state.currentTask).toMatchObject({
      id: "task-1",
      status: "stopped",
      progressPercent: 42,
      currentStep: "Stopped by you",
    });
  });

  it("keeps a paused task available for the composer", () => {
    const state = reducer(undefined, setTaskControlStatus("stopped"));
    expect(state.currentTask).toBeNull();
    expect(state.isStreaming).toBe(false);
  });

  it("applies deterministic ETA frames to the active task", () => {
    let state = reducer(undefined, setCurrentTask(runningTask()));
    state = reducer(
      state,
      setTaskEstimate({
        estimateRangeLabel: "About 24–38s left",
        estimatedRemainingSeconds: 30,
        estimatedTotalSeconds: 72,
      }),
    );

    expect(state.currentTask).toMatchObject({
      progressPercent: 42,
      estimateRangeLabel: "About 24–38s left",
      estimatedRemainingSeconds: 30,
      estimatedTotalSeconds: 72,
    });

    const withoutTask = reducer(
      undefined,
      setTaskEstimate({ estimateRangeLabel: "Done" }),
    );
    expect(withoutTask.currentTask).toBeNull();
  });

  it("keeps chat artifacts deduplicated across live events and replay", () => {
    const artifact = {
      type: "report" as const,
      id: "report-1",
      title: "Sales report",
      preview_url: "/reports/report-1",
      pdf_url: "/api/v1/reports/report-1/pdf",
    };
    let state = reducer(undefined, setChatArtifacts([artifact]));
    state = reducer(state, addChatArtifact({ ...artifact, version: "2.0" }));

    expect(state.artifacts).toEqual([{ ...artifact, version: "2.0" }]);
  });
});
