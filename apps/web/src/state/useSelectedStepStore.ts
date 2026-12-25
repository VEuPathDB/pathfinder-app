import type { FocusedStepBadge, Step } from "@strategist/shared";
import { createStore } from "./middleware";

interface SelectedStepState {
  conversationId: string | null;
  stepId: string | null;
  stepIds: string[];
  anchorStepId: string | null;
  submittedByMessageId: Record<string, FocusedStepBadge[]>;
  selectStep: (conversationId: string, stepId: string | null) => void;
  toggleStep: (conversationId: string, stepId: string) => void;
  toggleInSelection: (conversationId: string, stepId: string) => void;
  selectRange: (
    conversationId: string,
    targetStepId: string,
    orderedStepIds: readonly string[],
    fromStepId?: string,
  ) => void;
  recordSubmitted: (messageId: string, steps: readonly FocusedStepBadge[]) => void;
  clearStep: () => void;
}

function emptySelection(): Pick<
  SelectedStepState,
  "conversationId" | "stepId" | "stepIds" | "anchorStepId"
> {
  return {
    conversationId: null,
    stepId: null,
    stepIds: [],
    anchorStepId: null,
  };
}

export const useSelectedStepStore = createStore<SelectedStepState>(
  "SelectedStepStore",
  (set) => ({
    ...emptySelection(),
    submittedByMessageId: {},

    selectStep: (conversationId, stepId) =>
      set(
        stepId === null
          ? emptySelection()
          : {
              conversationId,
              stepId,
              stepIds: [stepId],
              anchorStepId: stepId,
            },
      ),

    toggleStep: (conversationId, stepId) =>
      set((state) =>
        state.conversationId === conversationId &&
        state.stepIds.length === 1 &&
        state.stepIds[0] === stepId
          ? emptySelection()
          : {
              conversationId,
              stepId,
              stepIds: [stepId],
              anchorStepId: stepId,
            },
      ),

    toggleInSelection: (conversationId, stepId) =>
      set((state) => {
        if (state.conversationId !== conversationId) {
          return {
            conversationId,
            stepId,
            stepIds: [stepId],
            anchorStepId: stepId,
          };
        }
        const exists = state.stepIds.includes(stepId);
        const next = exists
          ? state.stepIds.filter((id) => id !== stepId)
          : [...state.stepIds, stepId];
        if (next.length === 0) return emptySelection();
        return {
          conversationId,
          stepId: next[0] ?? null,
          stepIds: next,
          anchorStepId: stepId,
        };
      }),

    selectRange: (conversationId, targetStepId, orderedStepIds, fromStepId) =>
      set((state) => {
        const anchor =
          fromStepId ??
          (state.conversationId === conversationId ? state.anchorStepId : null);
        const anchorIndex = anchor === null ? -1 : orderedStepIds.indexOf(anchor);
        const targetIndex = orderedStepIds.indexOf(targetStepId);
        if (anchorIndex === -1 || targetIndex === -1 || anchor === null) {
          return {
            conversationId,
            stepId: targetStepId,
            stepIds: [targetStepId],
            anchorStepId: targetStepId,
          };
        }
        const start = Math.min(anchorIndex, targetIndex);
        const end = Math.max(anchorIndex, targetIndex);
        const range = orderedStepIds.slice(start, end + 1);
        return {
          conversationId,
          stepId: range[0] ?? targetStepId,
          stepIds: range,
          anchorStepId: anchor,
        };
      }),

    recordSubmitted: (messageId, steps) =>
      set((state) =>
        steps.length === 0
          ? state
          : {
              submittedByMessageId: {
                ...state.submittedByMessageId,
                [messageId]: [...steps],
              },
            },
      ),

    clearStep: () => set(emptySelection()),
  }),
);

/** Collect `rootStepId` and every ancestor input step feeding it inside `steps`. */
export function subtreeStepIds(
  steps: readonly Step[],
  rootStepId: string | null,
): Set<string> {
  const out = new Set<string>();
  if (rootStepId === null || rootStepId === "") return out;
  const byId = new Map(steps.map((step) => [step.id, step]));
  const stack: string[] = [rootStepId];
  while (stack.length > 0) {
    const current = stack.pop();
    if (current === undefined || out.has(current)) continue;
    const step = byId.get(current);
    if (step === undefined) continue;
    out.add(current);
    if (step.primaryInputStepId != null) stack.push(step.primaryInputStepId);
    if (step.secondaryInputStepId != null) stack.push(step.secondaryInputStepId);
  }
  return out;
}

/** Collect every step in `selectedIds` plus their feeding input steps. */
export function subtreeStepIdsForAll(
  steps: readonly Step[],
  selectedIds: readonly string[],
): Set<string> {
  const out = new Set<string>();
  for (const id of selectedIds) {
    for (const stepId of subtreeStepIds(steps, id)) out.add(stepId);
  }
  return out;
}

/** Build persisted display badges for each valid step in `selectedIds`. */
export function focusedStepBadgesOf(
  steps: readonly Step[],
  selectedIds: readonly string[],
): FocusedStepBadge[] {
  const byId = new Map(steps.map((step) => [step.id, step]));
  const out: FocusedStepBadge[] = [];
  const seen = new Set<string>();
  for (const id of selectedIds) {
    if (seen.has(id)) continue;
    seen.add(id);
    const step = byId.get(id);
    if (step === undefined) continue;
    out.push({
      stepId: step.id,
      label: step.displayName ?? step.searchName ?? "Selected step",
      subtreeCount: subtreeStepIds(steps, step.id).size,
    });
  }
  return out;
}
