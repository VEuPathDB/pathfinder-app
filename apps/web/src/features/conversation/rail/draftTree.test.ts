import type { DraftStepSummary } from "@strategist/shared";
import { describe, expect, it } from "vitest";

import { buildDraftTree } from "./draftTree";

function leaf(handle: string, label = handle): DraftStepSummary {
  return { handle, kind: "leaf", label, totalCount: 100 };
}

function combine(
  handle: string,
  inputHandles: string[],
  label = handle,
): DraftStepSummary {
  return {
    handle,
    kind: "combine",
    label,
    operator: "INTERSECT",
    inputHandles,
    leftHandle: inputHandles[0] ?? null,
    rightHandle: inputHandles.at(-1) ?? null,
    totalCount: 50,
  };
}

describe("buildDraftTree", () => {
  it("lists all probed leaves at root level before any combine exists", () => {
    const layout = buildDraftTree([leaf("d1"), leaf("d2"), leaf("d3")], "d3");

    expect(layout.roots.map((n) => n.step.handle)).toEqual(["d1", "d2", "d3"]);
    expect(layout.explored).toEqual([]);
  });

  it("nests active combine inputs and puts unpicked side branches in explored", () => {
    const steps = [
      leaf("d1"),
      leaf("d2"),
      leaf("d3"),
      combine("d4", ["d1", "d2"]),
      combine("d5", ["d4", "d3"]),
    ];

    const layout = buildDraftTree(steps, "d4");

    expect(layout.roots).toHaveLength(1);
    expect(layout.roots[0]?.step.handle).toBe("d4");
    expect(layout.roots[0]?.children.map((c) => c.step.handle)).toEqual(["d1", "d2"]);
    expect(layout.explored.map((s) => s.handle)).toEqual(["d3", "d5"]);
  });

  it("handles cycle-safe child references cleanly", () => {
    const cyclic: DraftStepSummary = {
      handle: "d1",
      kind: "combine",
      label: "Loop",
      operator: "UNION",
      inputHandles: ["d1"],
      totalCount: 10,
    };

    const layout = buildDraftTree([cyclic], "d1");
    expect(layout.roots[0]?.children).toEqual([]);
    expect(layout.explored).toEqual([]);
  });
});
