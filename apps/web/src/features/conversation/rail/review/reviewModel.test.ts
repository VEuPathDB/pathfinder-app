import { describe, expect, it } from "vitest";
import type { Strategy } from "@strategist/shared";

import { reviewVerdict } from "./reviewModel";

const STRATEGY: Strategy = {
  id: "c1",
  name: "Transporters",
  siteId: "plasmodb",
  recordType: "transcript",
  steps: [
    {
      id: "s1",
      kind: "search",
      displayName: "Text (product name, notes, etc.)",
      searchName: "GenesByText",
      recordType: "transcript",
      parameters: {},
      isFiltered: false,
      estimatedSize: 45,
    },
  ],
  rootStepId: "s1",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("reviewVerdict", () => {
  it("names a built strategy", () => {
    expect(reviewVerdict(STRATEGY)).toEqual({
      kind: "built",
      title: "Built, not checked yet",
      detail: null,
    });
  });

  it("names an empty conversation", () => {
    expect(reviewVerdict(null)).toEqual({
      kind: "empty",
      title: "Nothing to review yet",
      detail: "Ask a question and the strategy it builds appears here.",
    });
  });
});
