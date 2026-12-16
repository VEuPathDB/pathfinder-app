"use client";

import type { Step } from "@strategist/shared";
import { useRef } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import {
  buildPipelineStages,
  orderedStageStepIds,
} from "@/features/strategy/graph/utils/compactLayout";
import {
  subtreeStepIdsForAll,
  useSelectedStepStore,
} from "@/state/useSelectedStepStore";

interface UseStrategyStepSelectionArgs {
  conversationId: string | null;
  steps: Step[];
  rootStepId: string | null | undefined;
  enabled: boolean;
}

export function useStrategyStepSelection({
  conversationId,
  steps,
  rootStepId,
  enabled,
}: UseStrategyStepSelectionArgs): StepSelection | undefined {
  const selectedConversationId = useSelectedStepStore((s) => s.conversationId);
  const selectedStepIds = useSelectedStepStore((s) => s.stepIds);
  const toggleStep = useSelectedStepStore((s) => s.toggleStep);
  const toggleInSelection = useSelectedStepStore((s) => s.toggleInSelection);
  const selectRange = useSelectedStepStore((s) => s.selectRange);
  const dragStateRef = useRef<{ anchor: string | null; didDrag: boolean }>({
    anchor: null,
    didDrag: false,
  });

  if (!enabled || conversationId === null) return undefined;

  const activeSelectedIds =
    selectedConversationId === conversationId ? selectedStepIds : [];
  const highlightedIds = subtreeStepIdsForAll(steps, activeSelectedIds);
  const selectedIdSet = new Set(
    activeSelectedIds.filter((id) => highlightedIds.has(id)),
  );
  const orderedIds = (): string[] =>
    rootStepId == null || rootStepId === ""
      ? []
      : orderedStageStepIds(buildPipelineStages(steps, rootStepId));

  return {
    selectedId: selectedIdSet.size === 1 ? (activeSelectedIds[0] ?? null) : null,
    selectedIds: selectedIdSet,
    highlightedIds,
    onSelect: (stepId, modifiers) => {
      if (modifiers?.shiftKey === true) {
        selectRange(conversationId, stepId, orderedIds());
        return;
      }
      if (modifiers?.metaKey === true) {
        toggleInSelection(conversationId, stepId);
        return;
      }
      toggleStep(conversationId, stepId);
    },
    onRangeStart: (stepId) => {
      dragStateRef.current.anchor = stepId;
      dragStateRef.current.didDrag = false;
      window.addEventListener(
        "pointerup",
        () => {
          dragStateRef.current.anchor = null;
        },
        { once: true },
      );
    },
    onRangeEnter: (stepId) => {
      const anchor = dragStateRef.current.anchor;
      if (anchor === null) return;
      if (anchor === stepId && !dragStateRef.current.didDrag) return;
      dragStateRef.current.didDrag = true;
      selectRange(conversationId, stepId, orderedIds(), anchor);
    },
    wasDragHandled: () => {
      if (!dragStateRef.current.didDrag) return false;
      dragStateRef.current.didDrag = false;
      return true;
    },
  };
}
