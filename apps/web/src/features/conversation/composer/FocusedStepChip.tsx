"use client";

import type { Step } from "@strategist/shared";
import { Layers, X } from "lucide-react";

import {
  focusedStepBadgesOf,
  useSelectedStepStore,
} from "@/state/useSelectedStepStore";

export function FocusedStepChip({
  conversationId,
  steps,
}: {
  conversationId: string;
  steps: readonly Step[];
}) {
  const selectedConversationId = useSelectedStepStore((s) => s.conversationId);
  const selectedStepIds = useSelectedStepStore((s) => s.stepIds);
  const toggleInSelection = useSelectedStepStore((s) => s.toggleInSelection);
  const clearStep = useSelectedStepStore((s) => s.clearStep);

  if (selectedConversationId !== conversationId || selectedStepIds.length === 0) {
    return null;
  }
  const badges = focusedStepBadgesOf(steps, selectedStepIds);
  if (badges.length === 0) {
    return null;
  }

  if (badges.length === 1) {
    const only = badges[0];
    if (only === undefined) return null;
    const subtreeCount = only.subtreeCount ?? 1;
    return (
      <div
        data-testid="focused-step-chip"
        className="flex items-center justify-between gap-2 rounded-lg border border-primary/35 bg-primary/10 px-2.5 py-1.5 text-xs text-foreground"
      >
        <div className="flex min-w-0 items-center gap-1.5">
          <Layers className="size-3.5 shrink-0 text-primary" aria-hidden />
          <span className="font-medium text-primary">
            {subtreeCount > 1
              ? `Substrategy (${subtreeCount} steps):`
              : "Focused step:"}
          </span>
          <span className="truncate font-medium">{only.label}</span>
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

  return (
    <div
      data-testid="focused-step-chip"
      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/35 bg-primary/10 px-2.5 py-1.5 text-xs text-foreground"
    >
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
        <Layers className="size-3.5 shrink-0 text-primary" aria-hidden />
        <span className="font-medium text-primary">
          {badges.length} steps selected:
        </span>
        {badges.map((badge) => (
          <span
            key={badge.stepId}
            className="inline-flex max-w-full items-center gap-1 rounded-full border border-primary/30 bg-background/70 px-2 py-0.5 text-xs font-medium text-foreground"
          >
            <span className="max-w-44 truncate">{badge.label}</span>
            <button
              type="button"
              onClick={() => toggleInSelection(conversationId, badge.stepId)}
              aria-label={`Remove ${badge.label}`}
              className="rounded-full p-0.5 text-muted-foreground hover:text-foreground"
            >
              <X className="size-3" aria-hidden />
            </button>
          </span>
        ))}
      </div>
      <button
        type="button"
        onClick={clearStep}
        data-testid="focused-step-chip-clear"
        aria-label="Clear focused steps"
        className="shrink-0 rounded p-0.5 text-muted-foreground transition-colors hover:bg-background/70 hover:text-foreground"
      >
        <X className="size-3.5" aria-hidden />
      </button>
    </div>
  );
}
