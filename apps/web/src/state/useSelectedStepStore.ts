import type { Step } from "@strategist/shared";
import { create } from "zustand";

interface SelectedStepState {
  conversationId: string | null;
  stepId: string | null;
  selectStep: (conversationId: string, stepId: string | null) => void;
  toggleStep: (conversationId: string, stepId: string) => void;
  clearStep: () => void;
}

export const useSelectedStepStore = create<SelectedStepState>((set) => ({
  conversationId: null,
  stepId: null,
  selectStep: (conversationId, stepId) =>
    set(
      stepId === null
        ? { conversationId: null, stepId: null }
        : { conversationId, stepId },
    ),
  toggleStep: (conversationId, stepId) =>
    set((state) =>
      state.conversationId === conversationId && state.stepId === stepId
        ? { conversationId: null, stepId: null }
        : { conversationId, stepId },
    ),
  clearStep: () => set({ conversationId: null, stepId: null }),
}));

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
