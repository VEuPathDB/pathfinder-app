import type { Step } from "@strategist/shared";
import { beforeEach, describe, expect, it } from "vitest";

import { subtreeStepIds, useSelectedStepStore } from "./useSelectedStepStore";

function stepFixture(
  id: string,
  primaryInputStepId: string | null = null,
  secondaryInputStepId: string | null = null,
): Step {
  return {
    id,
    kind:
      primaryInputStepId != null && secondaryInputStepId != null ? "combine" : "search",
    searchName: primaryInputStepId != null ? "__combine__" : "GenesByTaxon",
    displayName: id,
    parameters: {},
    operator:
      primaryInputStepId != null && secondaryInputStepId != null ? "INTERSECT" : null,
    colocationParams: null,
    filters: [],
    wdkWeight: null,
    expandedStrategyId: null,
    expandedName: null,
    primaryInputStepId,
    secondaryInputStepId,
    estimatedSize: 10,
    wdkStepId: null,
    status: "ready",
    isFiltered: false,
    wdkPushError: null,
    validation: null,
    analyses: null,
  };
}

describe("useSelectedStepStore", () => {
  beforeEach(() => {
    useSelectedStepStore.getState().clearStep();
  });

  it("toggles selection per conversation and switches conversations cleanly", () => {
    useSelectedStepStore.getState().toggleStep("conv-1", "step_2");
    expect(useSelectedStepStore.getState()).toMatchObject({
      conversationId: "conv-1",
      stepId: "step_2",
    });

    useSelectedStepStore.getState().toggleStep("conv-1", "step_2");
    expect(useSelectedStepStore.getState()).toMatchObject({
      conversationId: null,
      stepId: null,
    });

    useSelectedStepStore.getState().selectStep("conv-1", "step_1");
    useSelectedStepStore.getState().toggleStep("conv-2", "step_9");
    expect(useSelectedStepStore.getState()).toMatchObject({
      conversationId: "conv-2",
      stepId: "step_9",
    });
  });

  it("collects the selected step and all ancestor feeding steps in subtreeStepIds", () => {
    const steps = [
      stepFixture("s1"),
      stepFixture("s2"),
      stepFixture("c1", "s1", "s2"),
      stepFixture("s3"),
      stepFixture("c2", "c1", "s3"),
    ];

    expect([...subtreeStepIds(steps, "c1")].sort()).toEqual(["c1", "s1", "s2"]);
    expect([...subtreeStepIds(steps, "s1")]).toEqual(["s1"]);
    expect([...subtreeStepIds(steps, "missing")]).toEqual([]);
  });
});
