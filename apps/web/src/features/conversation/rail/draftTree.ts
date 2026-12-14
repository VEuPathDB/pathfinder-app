import type { DraftStepSummary } from "@strategist/shared";

export interface TestedSearchEntry {
  step: DraftStepSummary;
  inStrategy: boolean;
}

export interface DraftCandidateCombine {
  step: DraftStepSummary;
  inputLabels: string[];
}

export interface DraftWorkspaceView {
  candidateCombines: DraftCandidateCombine[];
  testedSearches: TestedSearchEntry[];
  alternativeCombines: DraftStepSummary[];
}

export function draftChildHandles(step: DraftStepSummary): string[] {
  if (step.inputHandles != null && step.inputHandles.length > 0) {
    return step.inputHandles;
  }
  return [step.leftHandle, step.rightHandle].filter(
    (handle): handle is string => handle != null && handle !== "",
  );
}

/** Separate individual searches tested from the chronological combine funnel
 * leading to the current candidate strategy. */
export function buildDraftWorkspaceView(
  steps: readonly DraftStepSummary[],
  activeHandle?: string | null,
): DraftWorkspaceView {
  if (steps.length === 0) {
    return { candidateCombines: [], testedSearches: [], alternativeCombines: [] };
  }

  const byHandle = new Map(steps.map((step) => [step.handle, step]));
  const candidateCombines: DraftCandidateCombine[] = [];
  const activeSet = new Set<string>();

  const rootCombine =
    (activeHandle != null && byHandle.get(activeHandle)?.kind === "combine"
      ? byHandle.get(activeHandle)
      : undefined) ?? [...steps].reverse().find((step) => step.kind === "combine");

  if (rootCombine !== undefined) {
    const visit = (handle: string): void => {
      if (activeSet.has(handle)) return;
      const step = byHandle.get(handle);
      if (step === undefined) return;
      activeSet.add(handle);
      const childHandles = draftChildHandles(step);
      for (const childHandle of childHandles) {
        visit(childHandle);
      }
      if (step.kind === "combine") {
        candidateCombines.push({
          step,
          inputLabels: childHandles.map((h) => byHandle.get(h)?.label ?? h),
        });
      }
    };
    visit(rootCombine.handle);
  }

  const testedSearches = steps
    .filter((step) => step.kind !== "combine")
    .map((step) => ({
      step,
      inStrategy: activeSet.has(step.handle),
    }));

  const alternativeCombines = steps.filter(
    (step) => step.kind === "combine" && !activeSet.has(step.handle),
  );

  return { candidateCombines, testedSearches, alternativeCombines };
}
