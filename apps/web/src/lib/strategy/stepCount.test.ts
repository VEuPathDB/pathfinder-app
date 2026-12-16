import { describe, expect, it } from "vitest";

import { countStrategySteps } from "./stepCount";

describe("countStrategySteps", () => {
  it("counts searches and transforms while excluding combine nodes", () => {
    expect(
      countStrategySteps([
        { kind: "search" },
        { kind: "transform" },
        { kind: "combine" },
        { kind: "leaf" },
        { kind: null },
      ]),
    ).toBe(4);
  });

  it("returns zero for an empty list", () => {
    expect(countStrategySteps([])).toBe(0);
  });
});
