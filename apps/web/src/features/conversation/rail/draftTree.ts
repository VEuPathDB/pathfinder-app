import type { DraftStepSummary } from "@strategist/shared";

export interface DraftTreeNode {
  step: DraftStepSummary;
  children: DraftTreeNode[];
}

export interface DraftTreeLayout {
  roots: DraftTreeNode[];
  explored: DraftStepSummary[];
}

export function draftChildHandles(step: DraftStepSummary): string[] {
  if (step.inputHandles != null && step.inputHandles.length > 0) {
    return step.inputHandles;
  }
  return [step.leftHandle, step.rightHandle].filter(
    (handle): handle is string => handle != null && handle !== "",
  );
}

/** Group drafted steps into the active tree (leading to activeHandle) and any
 * unrelated side branches explored outside that funnel. */
export function buildDraftTree(
  steps: readonly DraftStepSummary[],
  activeHandle?: string | null,
): DraftTreeLayout {
  if (steps.length === 0) return { roots: [], explored: [] };

  const byHandle = new Map(steps.map((step) => [step.handle, step]));
  const hasCombine = steps.some((step) => step.kind === "combine");
  if (!hasCombine) {
    return {
      roots: steps.map((step) => ({ step, children: [] })),
      explored: [],
    };
  }

  const rootStep =
    (activeHandle != null ? byHandle.get(activeHandle) : undefined) ??
    [...steps].reverse().find((step) => step.kind === "combine") ??
    steps.at(-1);
  if (rootStep === undefined) return { roots: [], explored: [] };

  const activeSet = new Set<string>();
  function buildNode(handle: string): DraftTreeNode | null {
    if (activeSet.has(handle)) return null;
    const step = byHandle.get(handle);
    if (step === undefined) return null;
    activeSet.add(handle);
    const children = draftChildHandles(step)
      .map((childHandle) => buildNode(childHandle))
      .filter((node): node is DraftTreeNode => node !== null);
    return { step, children };
  }

  const rootNode = buildNode(rootStep.handle);
  const explored = steps.filter((step) => !activeSet.has(step.handle));
  return {
    roots: rootNode === null ? [] : [rootNode],
    explored,
  };
}
