"use client";

import type { Step, StepMark, Strategy } from "@strategist/shared";
import { Bookmark, Layers } from "lucide-react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalStepBox } from "@/features/strategy/graph/components/HorizontalStepBox";
import { findOrphanSteps } from "@/features/strategy/graph/orphans";
import {
  buildPipelineStages,
  buildPipelineStagesFromNode,
  type PipelineStage,
} from "@/features/strategy/graph/utils/compactLayout";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";
import { cn } from "@/lib/utils/cn";

export interface HorizontalPipelineProps {
  strategy: Strategy;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  stepSelection?: StepSelection;
}

function HorizontalStem({ flexible = false }: { flexible?: boolean }) {
  return (
    <div
      aria-hidden
      className={cn(
        "h-px bg-muted-foreground/50",
        flexible ? "min-w-4 flex-1" : "w-4 shrink-0",
      )}
    />
  );
}

function HorizontalIncomingArrow({ flexible = false }: { flexible?: boolean }) {
  return (
    <div
      aria-hidden
      className={cn("flex items-center", flexible ? "min-w-5 flex-1" : "w-6 shrink-0")}
    >
      <div className="h-px flex-1 bg-muted-foreground/50" />
      <svg
        width="7"
        height="10"
        viewBox="0 0 7 10"
        className="shrink-0 text-muted-foreground"
      >
        <path d="M0 0L7 5L0 10Z" fill="currentColor" />
      </svg>
    </div>
  );
}

function DownwardArrow() {
  return (
    <div aria-hidden className="flex flex-col items-center">
      <div className="h-4 w-px bg-muted-foreground/50" />
      <svg
        width="10"
        height="7"
        viewBox="0 0 10 7"
        className="shrink-0 text-muted-foreground"
      >
        <path d="M0 0H10L5 7Z" fill="currentColor" />
      </svg>
    </div>
  );
}

function StepFooter({ stepNumber }: { stepNumber: number | null }) {
  if (stepNumber === null) return null;
  return (
    <span className="pointer-events-none absolute top-full mt-1.5 whitespace-nowrap text-xs font-medium tabular-nums text-muted-foreground">
      Step {String(stepNumber)}
    </span>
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
  const isTopLevel = depth === 0;

  return (
    <div
      className={cn(
        "flex",
        verticalFallback ? "flex-col items-start gap-2" : "flex-row items-end",
        isTopLevel && !verticalFallback && "pb-7",
      )}
    >
      {stages.map((stage, idx) => {
        const showIncoming = idx > 0 && !verticalFallback;
        const showOutgoing = idx < stages.length - 1 && !verticalFallback;
        const stepNumber = isTopLevel ? idx + 1 : null;

        if (stage.kind === "start" || stage.kind === "transform") {
          const step = stage.kind === "start" ? stage.node.step : stage.step;
          return (
            <div key={step.id} className="flex items-center">
              {showIncoming && <HorizontalIncomingArrow />}
              <div className="relative flex flex-col items-center">
                <HorizontalStepBox
                  step={step}
                  fallbackRecordType={fallbackRecordType}
                  showDetails={showDetails}
                  {...(marks !== undefined && {
                    mark: marks.get(step.id) ?? "kept",
                  })}
                  {...(stepSelection !== undefined && { stepSelection })}
                />
                <StepFooter stepNumber={stepNumber} />
              </div>
              {showOutgoing && <HorizontalStem />}
            </div>
          );
        }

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
          <div className="rounded-lg border border-dashed border-border bg-muted/20 px-3 py-2.5">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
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
          <div key={stage.combine.id} className="flex shrink-0 flex-col items-center">
            {branchContent}
            <DownwardArrow />
            <div className="flex w-full items-center">
              {showIncoming ? (
                <HorizontalIncomingArrow flexible />
              ) : (
                <div aria-hidden className="flex-1" />
              )}
              <div className="relative flex flex-col items-center">
                <HorizontalStepBox
                  step={stage.combine}
                  fallbackRecordType={fallbackRecordType}
                  showDetails={showDetails}
                  {...(marks !== undefined && {
                    mark: marks.get(stage.combine.id) ?? "kept",
                  })}
                  {...(stepSelection !== undefined && { stepSelection })}
                />
                <StepFooter stepNumber={stepNumber} />
              </div>
              {showOutgoing ? (
                <HorizontalStem flexible />
              ) : (
                <div aria-hidden className="flex-1" />
              )}
            </div>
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
