// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import type { Step, Strategy } from "@strategist/shared";

import { CompactStrategyView } from "./CompactStrategyView";

const step = (overrides: Partial<Step> & { id: string }): Step => ({
  displayName: overrides.id,
  searchName: "GenesByTaxon",
  recordType: "gene",
  parameters: {},
  isFiltered: false,
  ...overrides,
});

const COUNTED: Strategy = {
  id: "s4",
  name: "Counted",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    step({ id: "step_x", displayName: "Search X", estimatedSize: 373 }),
    step({ id: "step_y", displayName: "Search Y", estimatedSize: 356 }),
    step({
      id: "step_z",
      displayName: "__combine__",
      searchName: "__combine__",
      operator: "UNION",
      primaryInputStepId: "step_x",
      secondaryInputStepId: "step_y",
      estimatedSize: 503,
    }),
  ],
  rootStepId: "step_z",
  isSaved: false,
} as Strategy;

function uncounted(): Strategy {
  return {
    ...COUNTED,
    steps: COUNTED.steps.map((s) =>
      s.id === "step_x" ? { ...s, estimatedSize: null } : s,
    ),
  };
}

function countIn(stepId: string): string | null {
  const row = screen.getByTestId(`compact-step-row-${stepId}`);
  return within(row).getByText(/^[\d,.]+$/).textContent;
}

describe("counts come straight from the wire", () => {
  afterEach(cleanup);

  it("shows a leaf count", () => {
    render(<CompactStrategyView strategy={COUNTED} />);

    expect(countIn("step_x")).toBe("373");
  });

  it("shows a combine count", () => {
    render(<CompactStrategyView strategy={COUNTED} />);

    expect(countIn("step_z")).toBe("503");
  });

  it("shows no placeholder when every step has a count", () => {
    render(<CompactStrategyView strategy={COUNTED} />);

    expect(screen.queryByText("...")).toBe(null);
  });

  it("still shows a placeholder for a step that has no count anywhere", () => {
    render(<CompactStrategyView strategy={uncounted()} />);

    expect(countIn("step_x")).toBe("...");
  });
});
