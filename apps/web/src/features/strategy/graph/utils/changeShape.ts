import type { Step, StepMark } from "@strategist/shared";

import { inferStepKind } from "@/features/strategy/graph/kind";

export type ShapeNode =
  | { kind: "folded"; steps: number }
  | { kind: "step"; id: string; count: number | null; mark: StepMark }
  | {
      kind: "transform";
      id: string;
      count: number | null;
      mark: StepMark;
      input: ShapeNode;
    }
  | {
      kind: "combine";
      id: string;
      operator: string;
      mark: StepMark;
      nested: boolean;
      primary: ShapeNode;
      secondary: ShapeNode;
    };

const WHOLE_UP_TO = 6;

function inputsOf(step: Step): string[] {
  return [step.primaryInputStepId, step.secondaryInputStepId].filter(
    (id): id is string => id != null && id !== "",
  );
}

class Tree {
  readonly byId: Map<string, Step>;
  readonly parentOf = new Map<string, string>();
  readonly sizes = new Map<string, number>();

  constructor(steps: readonly Step[], root: string) {
    this.byId = new Map(steps.map((step) => [step.id, step]));
    this.measure(root, new Set());
  }

  private measure(id: string, seen: Set<string>): number {
    const step = this.byId.get(id);
    if (step === undefined || seen.has(id)) return 0;
    seen.add(id);
    let size = 1;
    for (const input of inputsOf(step)) {
      this.parentOf.set(input, id);
      size += this.measure(input, seen);
    }
    this.sizes.set(id, size);
    return size;
  }

  inputs(id: string): string[] {
    const step = this.byId.get(id);
    return step === undefined ? [] : inputsOf(step).filter((i) => this.sizes.has(i));
  }

  isLeaf(id: string): boolean {
    return this.inputs(id).length === 0;
  }
}

function keptAround(
  tree: Tree,
  root: string,
  marks: ReadonlyMap<string, StepMark>,
): Set<string> {
  if ((tree.sizes.get(root) ?? 0) <= WHOLE_UP_TO) return new Set(tree.sizes.keys());
  const seeds = [...marks.entries()]
    .filter(([id, mark]) => mark !== "kept" && tree.sizes.has(id))
    .map(([id]) => id);
  if (seeds.length > WHOLE_UP_TO) {
    // A brand-new multi-branch tree marks every node; keep only the root and
    // its direct leaves so deep branches fold instead of overflowing the header.
    const compact = new Set([root]);
    for (const input of tree.inputs(root)) {
      if (tree.isLeaf(input)) compact.add(input);
    }
    return compact;
  }
  const kept = new Set(seeds.length === 0 ? [root] : seeds);
  for (const id of seeds) {
    const parent = tree.parentOf.get(id);
    const near = [
      ...tree.inputs(id),
      ...(parent === undefined ? [] : tree.inputs(parent)),
    ];
    for (const other of near) if (tree.isLeaf(other)) kept.add(other);
  }
  return kept;
}

function holdsKept(tree: Tree, id: string, kept: Set<string>): boolean {
  return kept.has(id) || tree.inputs(id).some((input) => holdsKept(tree, input, kept));
}

export function changeShape(
  steps: readonly Step[],
  rootStepId: string | null,
  marks: ReadonlyMap<string, StepMark>,
): ShapeNode | null {
  if (rootStepId === null) return null;
  const tree = new Tree(steps, rootStepId);
  if (!tree.sizes.has(rootStepId)) return null;
  const kept = keptAround(tree, rootStepId, marks);

  function draw(id: string, underCombine: boolean): ShapeNode {
    const step = tree.byId.get(id);
    if (step === undefined || !holdsKept(tree, id, kept)) {
      return { kind: "folded", steps: tree.sizes.get(id) ?? 0 };
    }
    const mark = marks.get(id) ?? "kept";
    const count = step.estimatedSize ?? null;
    const [primary, secondary] = tree.inputs(id);
    if (inferStepKind(step) === "combine" && primary != null && secondary != null) {
      return {
        kind: "combine",
        id,
        operator: step.operator ?? "",
        mark,
        nested: underCombine,
        primary: draw(primary, true),
        secondary: draw(secondary, true),
      };
    }
    if (primary != null) {
      return { kind: "transform", id, count, mark, input: draw(primary, underCombine) };
    }
    return { kind: "step", id, count, mark };
  }

  return draw(rootStepId, false);
}
