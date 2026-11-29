import { describe, expect, it } from "vitest";
import type { Step } from "@strategist/shared";

import { orphanRoots } from "./orphans";

function step(
  id: string,
  primary: string | null = null,
  secondary: string | null = null,
): Step {
  return {
    id,
    kind: secondary === null ? "search" : "combine",
    displayName: id,
    searchName: "GenesByText",
    recordType: "transcript",
    parameters: {},
    isFiltered: false,
    primaryInputStepId: primary,
    secondaryInputStepId: secondary,
  };
}

describe("orphanRoots", () => {
  it("keeps the disconnected steps no other disconnected step reads", () => {
    const orphans = [step("a"), step("b"), step("c", "a", "b"), step("d")];
    expect(orphanRoots(orphans).map((s) => s.id)).toEqual(["c", "d"]);
  });
});
