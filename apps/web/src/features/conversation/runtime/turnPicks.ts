import type { ModelProvider } from "@strategist/shared";
import type { QueryClient } from "@tanstack/react-query";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";

import { isPickableRole } from "@/lib/models/phaseRoles";
import {
  useSettingsStore,
  type PhaseModelMap,
  type PhaseReasoningMap,
} from "@/state/useSettingsStore";

interface RolePicks {
  models: PhaseModelMap;
  reasoning: PhaseReasoningMap;
  codeExecutionEnabled: boolean;
  planExecute: boolean;
  planExecuteProvider: ModelProvider | null;
}

function forgetUnlistedPicks(queryClient: QueryClient): void {
  const catalog = queryClient.getQueryData(listModelsQueryOptions().queryKey);
  if (catalog === undefined) return;
  const listed = new Set(catalog.models.map((model) => model.id));
  const { phaseModels, setPhaseModel, setPhaseReasoning } = useSettingsStore.getState();
  for (const [role, id] of Object.entries(phaseModels)) {
    if (!isPickableRole(role) || listed.has(id)) continue;
    setPhaseModel(role, null);
    setPhaseReasoning(role, null);
  }
}

export function picksForTheTurn(queryClient: QueryClient): RolePicks {
  forgetUnlistedPicks(queryClient);
  const {
    phaseModels,
    phaseReasoning,
    codeExecutionEnabled,
    planExecuteEnabled,
    planExecuteProvider,
  } = useSettingsStore.getState();
  return {
    models: phaseModels,
    reasoning: phaseReasoning,
    codeExecutionEnabled,
    planExecute: planExecuteEnabled,
    planExecuteProvider,
  };
}
