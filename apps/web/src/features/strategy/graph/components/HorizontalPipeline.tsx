"use client";

import type { Step, StepMark, Strategy } from "@strategist/shared";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { StageStrip } from "@/features/strategy/graph/components/HorizontalStageStrip";
import { findOrphanSteps } from "@/features/strategy/graph/orphans";
import { buildPipelineStages } from "@/features/strategy/graph/utils/compactLayout";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";

export interface HorizontalPipelineProps {
  strategy: Strategy;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  stepSelection?: StepSelection;
}

export function HorizontalPipeline({
  strategy,
  marks,
  showDetails = false,
  stepSelection,
}: HorizontalPipelineProps) {
  const stages = buildPipelineStages(strategy.steps, strategy.rootStepId ?? null);
  const orphans: Step[] = findOrphanSteps(strategy.steps, strategy.rootStepId ?? null);

  return (
    <div className="flex flex-col gap-3">
      <div data-testid="horizontal-strategy-pipeline" className="min-w-max px-2 py-2">
        <StageStrip
          stages={stages}
          fallbackRecordType={strategy.recordType ?? "gene"}
          depth={0}
          showDetails={showDetails}
          {...(marks !== undefined && { marks })}
          {...(stepSelection !== undefined && { stepSelection })}
        />
      </div>
      {orphans.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Disconnected steps ({orphans.length}):{" "}
          {orphans.map((step) => stepName(step)).join(", ")}
        </p>
      )}
    </div>
  );
}
