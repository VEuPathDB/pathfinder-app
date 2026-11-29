"use client";

import type { Step, Strategy } from "@strategist/shared";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { InsertSavedDialog } from "@/features/saved/InsertSavedDialog";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";
import { useRefreshStepCountsMutation } from "@/features/strategy/mutations/useRefreshStepCountsMutation";
import { useRemoveStepsMutation } from "@/features/strategy/mutations/useRemoveStepsMutation";
import { useSaveSubstrategyMutation } from "@/features/strategy/mutations/useSaveSubstrategyMutation";
import { edaTabUrl } from "@/lib/routes";
import { useEdaStore } from "@/state/eda";
import { useConversationExists } from "@/state/useConversationExists";
import { useRightRailStore } from "@/state/useRightRailStore";

import { isActiveTask, tasksListOptions } from "../api/tasks";
import type { RailSource, StrategyActions } from "./railSource";
import { SaveSubstrategyDialog } from "./SaveSubstrategyDialog";

const NO_PRIVATE_INPUTS: RailSource["privateInputs"] = {};

function useStrategyActions(
  conversationId: string,
  strategy: Strategy | null,
  siteId: string,
): StrategyActions {
  const [saveStepId, setSaveStepId] = useState<string | null>(null);
  const [insertTarget, setInsertTarget] = useState<string | null>(null);
  const [insertOpen, setInsertOpen] = useState(false);
  const saveMutation = useSaveSubstrategyMutation({
    conversationId: strategy?.id ?? "",
    siteId,
    onSuccess: () => setSaveStepId(null),
  });
  const removeSteps = useRemoveStepsMutation({ conversationId, siteId });
  const refreshCounts = useRefreshStepCountsMutation({
    conversationId: strategy?.id ?? "",
    siteId,
  });
  const stepOf = (stepId: string | null): Step | null =>
    stepId === null ? null : (strategy?.steps.find((s) => s.id === stepId) ?? null);
  const saveTargetStep = stepOf(saveStepId);
  const insertTargetStep = stepOf(insertTarget);

  return {
    refresh: { run: () => refreshCounts.mutate(), pending: refreshCounts.isPending },
    saveStep: setSaveStepId,
    insertSavedAt: (stepId) => {
      setInsertTarget(stepId);
      setInsertOpen(true);
    },
    insertSavedAsRoot: () => {
      setInsertTarget(null);
      setInsertOpen(true);
    },
    removeSteps: (stepIds) => removeSteps.mutate(stepIds),
    dialogs: (
      <>
        {insertOpen && (
          <InsertSavedDialog
            open
            onOpenChange={setInsertOpen}
            conversationId={conversationId}
            siteId={siteId}
            targetStepName={
              insertTargetStep === null ? null : stepName(insertTargetStep)
            }
          />
        )}
        {strategy != null && (
          <SaveSubstrategyDialog
            open={saveStepId != null}
            onOpenChange={(o) => {
              if (!o) setSaveStepId(null);
            }}
            defaultName={
              saveTargetStep?.displayName ??
              saveTargetStep?.searchName ??
              "Saved strategy"
            }
            isSaving={saveMutation.isPending}
            onConfirm={(input) => {
              if (saveStepId == null) return;
              saveMutation.mutate({
                stepId: saveStepId,
                name: input.name,
                description: input.description === "" ? null : input.description,
              });
            }}
          />
        )}
      </>
    ),
  };
}

export function useOwnerRailSource({
  conversationId,
  strategy,
  siteId,
}: {
  conversationId: string;
  strategy: Strategy | null;
  siteId: string;
}): RailSource {
  const router = useRouter();
  const exists = useConversationExists(conversationId);
  const reviewOpen = useRightRailStore((s) => s.openPanel === "review");
  const tasks =
    useQuery({ ...tasksListOptions(conversationId), enabled: exists && reviewOpen })
      .data?.tasks ?? [];
  const study = useEdaStore((s) => s.analysis);
  const strategyActions = useStrategyActions(conversationId, strategy, siteId);
  return {
    key: conversationId,
    siteId,
    strategy,
    privateInputs: NO_PRIVATE_INPUTS,
    study,
    activeTasks: tasks.filter((t) => isActiveTask(t.status)),
    owner: {
      conversationId,
      strategy: strategyActions,
      openStudy: () => router.push(edaTabUrl(conversationId)),
    },
  };
}
