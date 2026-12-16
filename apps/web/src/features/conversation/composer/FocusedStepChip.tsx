"use client";

import type { Step } from "@strategist/shared";
import { Layers, X } from "lucide-react";

import { subtreeStepIds, useSelectedStepStore } from "@/state/useSelectedStepStore";

export function FocusedStepChip({
  conversationId,
  steps,
}: {
  conversationId: string;
  steps: readonly Step[];
}) {
  const selectedConversationId = useSelectedStepStore((s) => s.conversationId);
  const selectedStepId = useSelectedStepStore((s) => s.stepId);
  const clearStep = useSelectedStepStore((s) => s.clearStep);

  if (selectedConversationId !== conversationId || selectedStepId === null) {
    return null;
  }
  const focusedStep = steps.find((step) => step.id === selectedStepId);
  if (focusedStep === undefined) {
    return null;
  }
  const subtreeCount = subtreeStepIds(steps, focusedStep.id).size;
  const label = focusedStep.displayName ?? focusedStep.searchName ?? "Selected step";

  return (
    <div
      data-testid="focused-step-chip"
      className="flex items-center justify-between gap-2 rounded-lg border border-primary/35 bg-primary/10 px-2.5 py-1.5 text-xs text-foreground"
    >
      <div className="flex min-w-0 items-center gap-1.5">
        <Layers className="size-3.5 shrink-0 text-primary" aria-hidden />
        <span className="font-medium text-primary">
          {subtreeCount > 1 ? `Substrategy (${subtreeCount} steps):` : "Focused step:"}
        </span>
        <span className="truncate font-medium">{label}</span>
      </div>
      <button
        type="button"
        onClick={clearStep}
        data-testid="focused-step-chip-clear"
        aria-label="Clear focused step"
        className="shrink-0 rounded p-0.5 text-muted-foreground transition-colors hover:bg-background/70 hover:text-foreground"
      >
        <X className="size-3.5" aria-hidden />
      </button>
    </div>
  );
}
