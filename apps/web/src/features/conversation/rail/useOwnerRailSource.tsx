"use client";

import type { Strategy } from "@strategist/shared";
import { useRouter } from "next/navigation";

import { useRefreshStepCountsMutation } from "@/features/strategy/mutations/useRefreshStepCountsMutation";
import { useRemoveStepsMutation } from "@/features/strategy/mutations/useRemoveStepsMutation";
import { studyTabUrl } from "@/lib/routes";
import { useEdaStore } from "@/state/eda";

import type { RailSource, StrategyActions } from "./railSource";

function useStrategyActions(
  conversationId: string,
  strategy: Strategy | null,
  siteId: string,
): StrategyActions {
  const removeSteps = useRemoveStepsMutation({ conversationId, siteId });
  const refreshCounts = useRefreshStepCountsMutation({
    conversationId: strategy?.id ?? "",
    siteId,
  });

  return {
    refresh: { run: () => refreshCounts.mutate(), pending: refreshCounts.isPending },
    removeSteps: (stepIds) => removeSteps.mutate(stepIds),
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
  const study = useEdaStore((s) => s.analysis);
  const strategyActions = useStrategyActions(conversationId, strategy, siteId);
  return {
    key: conversationId,
    siteId,
    strategy,
    study,
    owner: {
      conversationId,
      strategy: strategyActions,
      openStudy: () => router.push(studyTabUrl(conversationId)),
    },
  };
}
