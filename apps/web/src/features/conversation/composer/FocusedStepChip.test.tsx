/**
 * @vitest-environment jsdom
 */
import type { Step } from "@strategist/shared";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { useSelectedStepStore } from "@/state/useSelectedStepStore";

import { FocusedStepChip } from "./FocusedStepChip";

function stepFixture(
  id: string,
  displayName: string,
  primaryInputStepId: string | null = null,
  secondaryInputStepId: string | null = null,
): Step {
  return {
    id,
    kind:
      primaryInputStepId != null && secondaryInputStepId != null ? "combine" : "search",
    searchName: primaryInputStepId != null ? "__combine__" : "GenesByTaxon",
    displayName,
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

describe("FocusedStepChip", () => {
  const STEPS: Step[] = [
    stepFixture("s1", "P. falciparum genes"),
    stepFixture("s2", "Signal peptide"),
    stepFixture("c1", "Secreted P. falciparum", "s1", "s2"),
  ];

  beforeEach(() => {
    useSelectedStepStore.getState().clearStep();
  });

  afterEach(() => {
    cleanup();
  });

  it("shows focused leaf step and clears when dismiss is clicked", () => {
    useSelectedStepStore.getState().selectStep("conv-1", "s2");
    render(<FocusedStepChip conversationId="conv-1" steps={STEPS} />);

    const chip = screen.getByTestId("focused-step-chip");
    expect(chip).toHaveTextContent("Focused step:");
    expect(chip).toHaveTextContent("Signal peptide");

    fireEvent.click(screen.getByTestId("focused-step-chip-clear"));
    expect(screen.queryByTestId("focused-step-chip")).toBeNull();
    expect(useSelectedStepStore.getState().stepId).toBeNull();
  });

  it("labels a combine step with its substrategy step count and ignores other threads", () => {
    useSelectedStepStore.getState().selectStep("conv-1", "c1");
    render(<FocusedStepChip conversationId="conv-1" steps={STEPS} />);
    const substrategyChip = screen.getByTestId("focused-step-chip");
    expect(substrategyChip).toHaveTextContent("Substrategy (3 steps):");
    expect(substrategyChip).toHaveTextContent("Secreted P. falciparum");

    cleanup();
    render(<FocusedStepChip conversationId="conv-other" steps={STEPS} />);
    expect(screen.queryByTestId("focused-step-chip")).toBeNull();
  });

  it("renders removable per-step pills when multiple steps are selected", () => {
    useSelectedStepStore.getState().toggleStep("conv-1", "s1");
    useSelectedStepStore.getState().toggleInSelection("conv-1", "s2");

    render(<FocusedStepChip conversationId="conv-1" steps={STEPS} />);
    const chip = screen.getByTestId("focused-step-chip");
    expect(chip).toHaveTextContent("2 steps selected:");
    expect(chip).toHaveTextContent("P. falciparum genes");
    expect(chip).toHaveTextContent("Signal peptide");

    fireEvent.click(screen.getByRole("button", { name: "Remove Signal peptide" }));
    expect(useSelectedStepStore.getState().stepIds).toEqual(["s1"]);
  });
});
