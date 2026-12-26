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
  it("counts every part Notes draws toward notesCount", () => {
    const activity = computeRailActivity([
      message("m1", "user", ["text"]),
      message("m2", "assistant", [
        "draft-snapshot",
        "scratchpad-updated",
        "memory-retrieved",
        "text",
      ]),
    ]);
    expect([activity.notesCount, activity.studyCount]).toEqual([3, 0]);
  });

  it("counts notes activity without a user message", () => {
    const activity = computeRailActivity([
      message("m1", "assistant", ["memory-retrieved"]),
    ]);
    expect([activity.notesCount, activity.studyCount]).toEqual([1, 0]);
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
    expect([activity.studyCount, activity.notesCount]).toEqual([3, 0]);
  });
});
