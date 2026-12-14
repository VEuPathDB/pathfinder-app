import type { DraftStepSummary } from "@strategist/shared";
import { describe, expect, it } from "vitest";

import { buildDraftWorkspaceView } from "./draftTree";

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

describe("buildDraftWorkspaceView", () => {
  it("lists all tested searches cleanly before any combine exists", () => {
    const view = buildDraftWorkspaceView([leaf("d1"), leaf("d2"), leaf("d3")], "d3");

    expect(view.candidateCombines).toEqual([]);
    expect(view.testedSearches.map((t) => [t.step.handle, t.inStrategy])).toEqual([
      ["d1", false],
      ["d2", false],
      ["d3", false],
    ]);
    expect(view.alternativeCombines).toEqual([]);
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

    const view = buildDraftWorkspaceView([cyclic], "d1");
    expect(view.candidateCombines).toHaveLength(1);
    expect(view.candidateCombines[0]?.inputLabels).toEqual(["Loop"]);
    expect(view.alternativeCombines).toEqual([]);
  });

  it("separates chronological candidate combines, tested searches, and alternative combines", () => {
    const steps = [
      leaf("d1", "Secretory proteins"),
      leaf("d2", "Expressed in blood stage"),
      leaf("d3", "Conserved orthologs"),
      leaf("d_unused", "Epigenetic marks"),
      combine("c1", ["d1", "d2"], "Secretory in blood stage"),
      combine("c2", ["c1", "d3"], "Shortlist"),
      combine("c_alt", ["d1", "d_unused"], "Alternative screen"),
    ];

    const view = buildDraftWorkspaceView(steps, "c2");

    expect(view.candidateCombines.map((c) => c.step.handle)).toEqual(["c1", "c2"]);
    expect(view.candidateCombines.map((c) => c.inputLabels)).toEqual([
      ["Secretory proteins", "Expressed in blood stage"],
      ["Secretory in blood stage", "Conserved orthologs"],
    ]);
    expect(view.testedSearches.map((t) => [t.step.handle, t.inStrategy])).toEqual([
      ["d1", true],
      ["d2", true],
      ["d3", true],
      ["d_unused", false],
    ]);
    expect(view.alternativeCombines.map((c) => c.handle)).toEqual(["c_alt"]);
  });
});
