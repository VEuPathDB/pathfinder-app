import { describe, expect, test } from "vitest";
import type { Step } from "@strategist/shared";
import { stepName, stepTitle } from "./stepTitle";

const WDK_DEFAULT = "boolean_question_TranscriptRecordClasses_TranscriptRecordClass";

function combineStep(displayName: string, searchName = "__combine__"): Step {
  return {
    id: "step_join",
    kind: "combine",
    displayName,
    searchName,
    primaryInputStepId: "a",
    secondaryInputStepId: "b",
    operator: "UNION",
    isFiltered: false,
  };
}

describe("stepTitle", () => {
  test.each([
    ["", "__combine__"],
    [WDK_DEFAULT, WDK_DEFAULT],
    ["Intersect", "__combine__"],
    ["Minus (reversed)", "__combine__"],
    ["Colocated", "__combine__"],
  ])("a combine named %j under %j shows its operator", (name, search) => {
    expect(stepTitle(combineStep(name, search), "combine")).toBe("Union");
  });

  test("a combine a researcher named shows that name", () => {
    expect(stepTitle(combineStep("Exported or secreted"), "combine")).toBe(
      "Exported or secreted",
    );
  });

  test("a search shows the name it was given", () => {
    const step: Step = { ...combineStep("Kinases"), kind: "search", operator: null };

    expect(stepTitle(step, "search")).toBe("Kinases");
  });
});

describe("stepName", () => {
  test("names a combine by its operation", () => {
    expect(stepName(combineStep("__combine__"))).toBe("Union");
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
    expect(
      stepName({
        id: "step_text",
        kind: "search",
        displayName: null,
        searchName: "GenesByText",
        isFiltered: false,
      }),
    ).toBe("GenesByText");
  });
});
