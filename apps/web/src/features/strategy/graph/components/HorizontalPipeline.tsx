"use client";

import type { Step, StepMark, Strategy } from "@strategist/shared";
import { ArrowRight, Bookmark, Layers } from "lucide-react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalStepBox } from "@/features/strategy/graph/components/HorizontalStepBox";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { findOrphanSteps } from "@/features/strategy/graph/orphans";
import {
  buildPipelineStages,
  buildPipelineStagesFromNode,
  type PipelineStage,
} from "@/features/strategy/graph/utils/compactLayout";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";
import { cn } from "@/lib/utils/cn";
import { operatorBadge } from "@/lib/utils/operatorBadge";

export interface HorizontalPipelineProps {
  strategy: Strategy;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  stepSelection?: StepSelection;
}

function HorizontalConnector() {
  return (
    <div
      aria-hidden
      className="flex shrink-0 items-center self-end pb-10 text-muted-foreground"
    >
      <div className="h-px w-3 bg-border" />
      <ArrowRight className="-ml-0.5 size-3.5 shrink-0 text-border" />
    </div>
  );
}

function StageStrip({
  stages,
  fallbackRecordType,
  depth,
  marks,
  showDetails,
  stepSelection,
}: {
  stages: readonly PipelineStage[];
  fallbackRecordType: string;
  depth: number;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails: boolean;
  stepSelection?: StepSelection;
}) {
  const verticalFallback = depth > 2;
  return (
    <div
      className={cn(
        "flex gap-2",
        verticalFallback ? "flex-col items-start" : "flex-row items-end",
      )}
    >
      {stages.map((stage, idx) => {
        const showConnector = idx > 0 && !verticalFallback;

        if (stage.kind === "start") {
          return (
            <div key={stage.node.step.id} className="flex items-end gap-2">
              {showConnector && <HorizontalConnector />}
              <HorizontalStepBox
                step={stage.node.step}
                fallbackRecordType={fallbackRecordType}
                showDetails={showDetails}
                {...(marks !== undefined && {
                  mark: marks.get(stage.node.step.id) ?? "kept",
                })}
                {...(stepSelection !== undefined && { stepSelection })}
              />
            </div>
          );
        }

        if (stage.kind === "transform") {
          return (
            <div key={stage.step.id} className="flex items-end gap-2">
              {showConnector && <HorizontalConnector />}
              <HorizontalStepBox
                step={stage.step}
                fallbackRecordType={fallbackRecordType}
                showDetails={showDetails}
                {...(marks !== undefined && {
                  mark: marks.get(stage.step.id) ?? "kept",
                })}
                {...(stepSelection !== undefined && { stepSelection })}
              />
            </div>
          );
        }

        const operator = stage.combine.operator ?? "";
        const incomingStages = buildPipelineStagesFromNode(stage.incoming);
        const isSingleLeaf =
          incomingStages.length === 1 &&
          stage.incoming.children.length === 0 &&
          stage.expandedName === null;
        const GroupIcon = stage.isSavedSubstrategy ? Bookmark : Layers;

        const branchContent = isSingleLeaf ? (
          <HorizontalStepBox
            step={stage.incoming.step}
            fallbackRecordType={fallbackRecordType}
            showDetails={showDetails}
            {...(marks !== undefined && {
              mark: marks.get(stage.incoming.step.id) ?? "kept",
            })}
            {...(stepSelection !== undefined && { stepSelection })}
          />
        ) : (
          <div className="rounded-lg border border-dashed border-primary/45 bg-primary/5 p-2">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-primary">
              <GroupIcon className="size-3.5 shrink-0" aria-hidden />
              <span className="truncate">{stage.expandedName ?? "Nested branch"}</span>
            </div>
            <StageStrip
              stages={incomingStages}
              fallbackRecordType={fallbackRecordType}
              depth={depth + 1}
              showDetails={showDetails}
              {...(marks !== undefined && { marks })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </div>
        );

        return (
          <div key={stage.combine.id} className="flex items-end gap-2">
            {showConnector && <HorizontalConnector />}
            <div className="flex shrink-0 flex-col items-center">
              {branchContent}
              <div aria-hidden className="h-4 w-px bg-border" />
              <div className="mb-4 flex flex-col items-center gap-0.5 rounded-md border border-border bg-muted/70 px-2.5 py-1.5">
                <VennIcon operator={operator} width={26} />
                <span className="text-xs font-semibold text-muted-foreground">
                  {operatorBadge(operator)}
                </span>
              </div>
            </div>
            <HorizontalConnector />
            <HorizontalStepBox
              step={stage.combine}
              fallbackRecordType={fallbackRecordType}
              showDetails={showDetails}
              {...(marks !== undefined && {
                mark: marks.get(stage.combine.id) ?? "kept",
              })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </div>
        );
      })}
    </div>
  );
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
      <div data-testid="horizontal-strategy-pipeline" className="overflow-x-auto pb-2">
        <div className="flex min-w-max items-end px-2 py-3">
          <StageStrip
            stages={stages}
            fallbackRecordType={strategy.recordType ?? "gene"}
            depth={0}
            showDetails={showDetails}
            {...(marks !== undefined && { marks })}
            {...(stepSelection !== undefined && { stepSelection })}
          />
        </div>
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
