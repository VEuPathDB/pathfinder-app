import { describe, expect, test } from "vitest";
import type { Step } from "@strategist/shared";
import { stepName } from "./stepTitle";

describe("stepName", () => {
  test("names a combine by the name the server gives it", () => {
    expect(
      stepName({
        id: "step_join",
        kind: "combine",
        displayName: "In both",
        searchName: "__combine__",
        primaryInputStepId: "a",
        secondaryInputStepId: "b",
        operator: "INTERSECT",
        isFiltered: false,
      }),
    ).toBe("In both");
  });

  test("names a search by its display name", () => {
    expect(
      stepName({
        id: "step_text",
        kind: "search",
        displayName: "Genes by text",
        searchName: "GenesByText",
        isFiltered: false,
      }),
    ).toBe("Genes by text");
  });

  test("names a search with no display name by its search", () => {
    const step: Step = {
      id: "step_text",
      kind: "search",
      displayName: null,
      searchName: "GenesByText",
      isFiltered: false,
    };

    expect(stepName(step)).toBe("GenesByText");
  });
});
