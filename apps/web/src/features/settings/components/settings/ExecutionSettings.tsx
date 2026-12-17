"use client";

import type {
  ModelCatalogEntry,
  ModelProvider,
  PlanExecutePair,
  TierListResponse,
} from "@strategist/shared";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState, type ReactElement } from "react";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { PROVIDER_TABS } from "@/lib/models/providerMeta";
import { useSettingsStore } from "@/state/useSettingsStore";

import { SettingsRow, SettingsSection, SettingsSwitch } from "./SettingsRow";

interface ExecutionSettingsProps {
  tierData: TierListResponse | undefined;
  payers: Partial<Record<string, string>> | undefined;
  models: ModelCatalogEntry[];
  activeProvider: string;
}

function modelLabel(models: ModelCatalogEntry[], modelId: string): string {
  return models.find((m) => m.id === modelId)?.name ?? modelId;
}

function isModelProvider(key: string): key is ModelProvider {
  return (
    key === "openai" ||
    key === "anthropic" ||
    key === "google" ||
    key === "ollama" ||
    key === "mock"
  );
}

function pairFor(
  pairs: Partial<Record<string, PlanExecutePair>> | undefined,
  provider: string,
): PlanExecutePair | undefined {
  if (pairs === undefined || !isModelProvider(provider)) return undefined;
  return pairs[provider];
}

export function ExecutionSettings({
  tierData,
  payers,
  models,
  activeProvider,
}: ExecutionSettingsProps): ReactElement {
  const codeExecutionEnabled = useSettingsStore((s) => s.codeExecutionEnabled);
  const setCodeExecutionEnabled = useSettingsStore((s) => s.setCodeExecutionEnabled);
  const planExecuteEnabled = useSettingsStore((s) => s.planExecuteEnabled);
  const setPlanExecuteEnabled = useSettingsStore((s) => s.setPlanExecuteEnabled);
  const planExecuteProvider = useSettingsStore((s) => s.planExecuteProvider);
  const setPlanExecuteProvider = useSettingsStore((s) => s.setPlanExecuteProvider);
  const [detailsOpen, setDetailsOpen] = useState(false);

  const pairProviders = PROVIDER_TABS.filter((tab) => {
    if (tab.key === "all" || !isModelProvider(tab.key)) return false;
    if (payers?.[tab.key] === undefined) return false;
    const pairs =
      payers[tab.key] === "user"
        ? tierData?.ownKeyPlanExecutePairs
        : tierData?.planExecutePairs;
    return pairFor(pairs, tab.key) !== undefined;
  });

  const selectedProvider =
    planExecuteProvider !== null &&
    pairProviders.some((tab) => tab.key === planExecuteProvider)
      ? planExecuteProvider
      : pairProviders.some((tab) => tab.key === activeProvider)
        ? activeProvider
        : (pairProviders[0]?.key ?? activeProvider);

  const activePairs =
    payers?.[selectedProvider] === "user"
      ? tierData?.ownKeyPlanExecutePairs
      : tierData?.planExecutePairs;
  const activePair = pairFor(activePairs, selectedProvider);

  return (
    <SettingsSection title="Execution">
      <SettingsSwitch
        testId="code-execution-toggle"
        label="Python analysis"
        hint="Run Python code in a sandbox for calculations, ranking, and figures."
        checked={codeExecutionEnabled}
        onCheckedChange={setCodeExecutionEnabled}
      />

      <SettingsSwitch
        testId="plan-execute-toggle"
        label="Plan & execute"
        hint="Draft a step-by-step plan before running tools, using a balanced planner and fast executor."
        checked={planExecuteEnabled}
        onCheckedChange={setPlanExecuteEnabled}
      />

      {planExecuteEnabled && pairProviders.length > 0 && (
        <div className="divide-y divide-border/60">
          <SettingsRow
            label="Plan & execute provider"
            hint="One provider pick pairs its balanced planner with its fast executor."
          >
            <ToggleGroup
              type="single"
              variant="outline"
              size="sm"
              value={selectedProvider}
              onValueChange={(next) => {
                if (isModelProvider(next)) setPlanExecuteProvider(next);
              }}
            >
              {pairProviders.map((tab) => (
                <ToggleGroupItem key={tab.key} value={tab.key} className="px-3 text-xs">
                  {tab.label}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </SettingsRow>

          {activePair !== undefined && (
            <div className="py-2.5">
              <button
                type="button"
                onClick={() => setDetailsOpen((open) => !open)}
                aria-expanded={detailsOpen}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
              >
                {detailsOpen ? (
                  <ChevronDown className="size-3.5" aria-hidden />
                ) : (
                  <ChevronRight className="size-3.5" aria-hidden />
                )}
                <span>Model details</span>
              </button>
              {detailsOpen && (
                <dl
                  data-testid="plan-execute-model-details"
                  className="mt-2 grid grid-cols-2 gap-2 rounded-md border border-border/60 bg-muted/20 px-3 py-2 text-xs"
                >
                  <div>
                    <dt className="text-muted-foreground">Planner</dt>
                    <dd className="font-medium text-foreground">
                      {modelLabel(models, activePair.planner.modelId)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Executor</dt>
                    <dd className="font-medium text-foreground">
                      {modelLabel(models, activePair.executor.modelId)}
                    </dd>
                  </div>
                </dl>
              )}
            </div>
          )}
        </div>
      )}
    </SettingsSection>
  );
}
