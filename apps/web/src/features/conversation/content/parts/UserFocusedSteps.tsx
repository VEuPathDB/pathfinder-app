"use client";

import { useAuiState } from "@assistant-ui/react";
import type { FocusedStepBadge } from "@strategist/shared";
import { focusedStepsPayloadSchema } from "@strategist/shared/generated/zod/focusedStepsPayloadSchema";
import { Layers } from "lucide-react";

import { useSelectedStepStore } from "@/state/useSelectedStepStore";

import { protocolPart, type StructuralPart } from "../../parts";

const EMPTY_BADGES: readonly FocusedStepBadge[] = [];

function isFocusedStepsPart(part: StructuralPart): boolean {
  return protocolPart(part).type === "data-focused-steps";
}

function badgesFromContent(content: readonly StructuralPart[]): FocusedStepBadge[] {
  const out: FocusedStepBadge[] = [];
  const seen = new Set<string>();
  for (const part of content) {
    if (!isFocusedStepsPart(part)) continue;
    const parsed = focusedStepsPayloadSchema.safeParse(part.data);
    if (!parsed.success) continue;
    for (const step of parsed.data.steps ?? []) {
      if (seen.has(step.stepId)) continue;
      seen.add(step.stepId);
      out.push(step);
    }
  }
  return out;
}

/** Focused strategy steps carried by a user message, rendered above its text bubble. */
export function UserFocusedSteps() {
  const messageId = useAuiState((s) => s.message.id);
  const content = useAuiState((s) => s.message.content);
  const fallback = useSelectedStepStore(
    (s) => s.submittedByMessageId[messageId] ?? EMPTY_BADGES,
  );
  const persisted = badgesFromContent(content);
  const badges = persisted.length > 0 ? persisted : fallback;

  if (badges.length === 0) return null;

  return (
    <div
      data-testid="user-focused-steps"
      className="flex flex-wrap justify-end gap-1.5"
    >
      {badges.map((badge) => (
        <span
          key={badge.stepId}
          data-testid="user-focused-step-pill"
          className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-primary/35 bg-primary/10 px-2.5 py-0.5 text-xs font-medium text-primary"
          title={badge.label}
        >
          <Layers className="size-3 shrink-0" aria-hidden />
          <span className="max-w-[16rem] truncate text-foreground">{badge.label}</span>
          {(badge.subtreeCount ?? 1) > 1 && (
            <span className="shrink-0 tabular-nums text-primary">
              ({badge.subtreeCount} steps)
            </span>
          )}
        </span>
      ))}
    </div>
  );
}
