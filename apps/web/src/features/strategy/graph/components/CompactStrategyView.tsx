"use client";

import type { StepMark, Strategy } from "@strategist/shared";

import { CompactDisconnectedSection } from "@/features/strategy/graph/components/CompactDisconnectedSection";
import { CompactTreeRow } from "@/features/strategy/graph/components/CompactTree";
import { findOrphanSteps } from "@/features/strategy/graph/orphans";
import { buildPipelineSpine } from "@/features/strategy/graph/utils/compactLayout";

interface CompactStrategyViewProps {
  strategy: Strategy | null;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  /** Optional row-level actions surfaced via a kebab menu. */
  onSaveStep?: (stepId: string) => void;
  onInsertSavedAt?: (stepId: string) => void;
  onRemoveOrphans?: (stepIds: string[]) => void;
}

export function CompactStrategyView({
  strategy,
  marks,
  showDetails = false,
  onSaveStep,
  onInsertSavedAt,
  onRemoveOrphans,
}: CompactStrategyViewProps) {
  if (strategy == null) return null;

  const unreadable = strategy.strategyUnreadable ?? null;
  if (unreadable !== null) {
    return (
      <div
        className="px-3 py-3 text-xs text-muted-foreground"
        data-testid="compact-strategy-unreadable"
      >
        This strategy could not be read: {unreadable}
      </div>
    );
  }

  const tree =
    strategy.steps.length === 0 ||
    strategy.rootStepId == null ||
    strategy.rootStepId === ""
      ? []
      : buildPipelineSpine(strategy.steps, strategy.rootStepId);

  const orphans = findOrphanSteps(strategy.steps, strategy.rootStepId ?? null);

  if (tree.length === 0 && orphans.length === 0) {
    return (
      <div className="px-3 py-3 text-xs text-muted-foreground">
        Building strategy ({strategy.steps.length} steps)...
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 px-3 py-3">
      {tree.length > 0 && (
        <ol data-testid="compact-strategy-view" className="flex flex-col gap-1">
          {tree.map((node) => (
            <CompactTreeRow
              key={node.step.id}
              node={node}
              allSteps={strategy.steps}
              showDetails={showDetails}
              {...(marks !== undefined && { marks })}
              {...(onSaveStep !== undefined && { onSaveStep })}
              {...(onInsertSavedAt !== undefined && { onInsertSavedAt })}
            />
          ))}
        </ol>
      )}
      {orphans.length > 0 && (
        <CompactDisconnectedSection
          orphans={orphans}
          {...(onRemoveOrphans !== undefined && { onRemoveOrphans })}
        />
      )}
    </div>
  );
}
