import type { Step } from "@strategist/shared";
import { describe, expect, it } from "vitest";

import { extractStepParamEntries } from "./compactRowDetails";

function stepWithMissingParamValues(): Step {
  const params: Record<string, Record<string, unknown>> = {
    text_expr: { type: "string", value: undefined },
    organism: { type: "single-pick-vocabulary", value: undefined },
    created_on: { type: "date", value: undefined },
    held_raw: { type: "held", wire: undefined },
    dataset_ref: { type: "input-dataset", datasetId: undefined },
    multi_pick: { type: "multi-pick-vocabulary", values: undefined },
    valid_text: { type: "string", value: "  kinase  " },
  };
  const step: Step = {
    id: "s1",
    kind: "search",
    displayName: "Text search",
    searchName: "GenesByText",
    recordType: "transcript",
    parameters: {},
    isFiltered: false,
  };
  Object.defineProperty(step, "parameters", { value: params });
  return step;
}

describe("extractStepParamEntries", () => {
  it("skips malformed parameter entries whose string fields are undefined instead of throwing on trim", () => {
    const entries = extractStepParamEntries(stepWithMissingParamValues());
    expect(entries).toEqual([
      { key: "valid_text", label: "Valid text", value: "kinase" },
    ]);
  });
});
