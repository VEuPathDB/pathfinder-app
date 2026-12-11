import type { UIMessage } from "ai";
import { describe, expect, it } from "vitest";

import { computeRailActivity } from "./railActivity";

function message(id: string, role: UIMessage["role"], kinds: string[]): UIMessage {
  return {
    id,
    role,
    parts: kinds.map((kind) =>
      kind === "text" ? { type: "text", text: "" } : { type: `data-${kind}`, data: {} },
    ),
  };
}

describe("computeRailActivity", () => {
  it("counts every part Strategy draws toward strategyActivityCount", () => {
    const activity = computeRailActivity([
      message("m1", "user", ["text"]),
      message("m2", "assistant", [
        "draft-snapshot",
        "background-task-started",
        "scratchpad-updated",
        "memory-retrieved",
        "text",
      ]),
    ]);
    expect([
      activity.hasUserMessage,
      activity.strategyActivityCount,
      activity.studyCount,
    ]).toEqual([true, 4, 0]);
  });

  it("reports no user message for an assistant-only conversation", () => {
    const activity = computeRailActivity([
      message("m1", "assistant", ["memory-retrieved"]),
    ]);
    expect([activity.hasUserMessage, activity.strategyActivityCount]).toEqual([
      false,
      1,
    ]);
  });

  it("counts every eda part toward study", () => {
    const activity = computeRailActivity([
      message("m1", "assistant", [
        "eda.analysis-state",
        "eda.subset-preview",
        "eda.viz",
        "task-progress",
      ]),
    ]);
    expect([activity.studyCount, activity.strategyActivityCount]).toEqual([3, 0]);
  });
});
