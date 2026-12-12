import { describe, expect, it } from "vitest";
import type { Step, StepMark } from "@strategist/shared";

import { changeShape, type ShapeNode } from "./changeShape";

const leaf = (id: string): Step => ({ id, displayName: id, estimatedSize: 10 });

const combine = (id: string, primary: string, secondary: string): Step => ({
  id,
  displayName: "Intersect",
  operator: "INTERSECT",
  primaryInputStepId: primary,
  secondaryInputStepId: secondary,
  estimatedSize: 5,
});

const NESTED: Step[] = [
  leaf("s1"),
  leaf("s2"),
  combine("c2", "s1", "s2"),
  leaf("s4"),
  leaf("s5"),
  combine("c4", "s4", "s5"),
  leaf("s6"),
  combine("c3", "c4", "s6"),
  leaf("s3"),
  combine("c5", "c3", "s3"),
  combine("c1", "c2", "c5"),
  { id: "t1", displayName: "Orthologs", primaryInputStepId: "c1", estimatedSize: 7 },
];

function text(node: ShapeNode): string {
  switch (node.kind) {
    case "folded":
      return `+${node.steps}`;
    case "step":
      return node.mark === "kept" ? node.id : `${node.id}!`;
    case "transform":
      return `${text(node.input)} > ${node.id}`;
    case "combine": {
      const inner = `${text(node.primary)} ${node.operator} ${text(node.secondary)}`;
      return node.nested ? `(${inner})` : inner;
    }
  }
}

function marked(entries: [string, StepMark][]): ReadonlyMap<string, StepMark> {
  return new Map(entries);
}

describe("changeShape", () => {
  it("draws a small strategy whole", () => {
    const steps = [leaf("a"), leaf("b"), combine("j", "a", "b")];

    const shape = changeShape(steps, "j", marked([["b", "added"]]));

    expect(shape === null ? "" : text(shape)).toBe("a INTERSECT b!");
  });

  it("keeps a deep change with its neighbours and folds the rest of a nested tree", () => {
    const shape = changeShape(NESTED, "t1", marked([["s5", "changed"]]));

    expect(shape === null ? "" : text(shape)).toBe(
      "+3 INTERSECT (((s4 INTERSECT s5!) INTERSECT +1) INTERSECT +1) > t1",
    );
  });

  it("anchors a removal at the step whose inputs moved", () => {
    const shape = changeShape(NESTED, "t1", marked([["c3", "rewired"]]));

    expect(shape === null ? "" : text(shape)).toBe(
      "+3 INTERSECT ((+3 INTERSECT s6) INTERSECT s3) > t1",
    );
  });

  it("folds everything under the root when nothing in the tree is marked", () => {
    const shape = changeShape(NESTED, "t1", marked([]));

    expect(shape === null ? "" : text(shape)).toBe("+11 > t1");
  });

  it("draws nothing for a strategy with no root", () => {
    expect(changeShape([], null, marked([]))).toBe(null);
  });

  it("folds deep subtrees on a large newly built strategy where every step is marked", () => {
    const allAdded = marked(NESTED.map((step) => [step.id, "added"]));
    const shape = changeShape(NESTED, "c1", allAdded);

    expect(shape === null ? "" : text(shape)).toBe("+3 INTERSECT +7");
  });
});
