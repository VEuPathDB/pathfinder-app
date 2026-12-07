import { describe, expect, it } from "vitest";

import { comparisonLine, higherIn, sideCounts } from "./comparison";

const PBM = { groupA: ["24h pbm"], groupB: ["18h pbm", "36h pbm"] };

describe("comparisonLine", () => {
  it("names every label of each group, group A first", () => {
    expect(
      comparisonLine({ groupA: ["24h pbm"], groupB: ["18h pbm", "36h pbm"] }),
    ).toBe("Group A: 24h pbm - Group B: 18h pbm, 36h pbm");
  });
});

describe("higherIn", () => {
  it("names the positive side by group B's labels", () => {
    expect(higherIn(PBM, "B")).toBe("Higher in 18h pbm, 36h pbm");
  });

  it("names the negative side by group A's labels", () => {
    expect(higherIn(PBM, "A")).toBe("Higher in 24h pbm");
  });

  it("names the group letter when the plot carries no comparison", () => {
    expect(higherIn(null, "B")).toBe("Higher in group B");
  });
});

const STAGES = {
  groupA: ["Ring", "Early Trophozoite", "Late Trophozoite", "Schizont"],
  groupB: ["Gametocyte II", "Gametocyte V"],
};

describe("sideCounts", () => {
  it("counts each side the cut keeps by its group's labels, group B first", () => {
    expect(sideCounts(STAGES, "upAndDown", { up: 996, down: 1138 })).toBe(
      "996 higher in Gametocyte II, Gametocyte V; 1,138 higher in Ring, Early Trophozoite, Late Trophozoite, Schizont",
    );
  });

  it("names only the side a one-sided cut keeps", () => {
    expect(sideCounts(STAGES, "upOnly", { up: 996, down: 0 })).toBe(
      "996 higher in Gametocyte II, Gametocyte V",
    );
    expect(sideCounts(STAGES, "downOnly", { up: 0, down: 1138 })).toBe(
      "1,138 higher in Ring, Early Trophozoite, Late Trophozoite, Schizont",
    );
  });

  it("names the group letter when the plot carries no comparison", () => {
    expect(sideCounts(null, "upAndDown", { up: 1, down: 2 })).toBe(
      "1 higher in group B; 2 higher in group A",
    );
  });
});
