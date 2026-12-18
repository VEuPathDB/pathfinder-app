"use client";

import type { Step, StepMark, Strategy } from "@strategist/shared";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalNestedBranch } from "@/features/strategy/graph/components/HorizontalNestedBranch";
import { HorizontalStepBox } from "@/features/strategy/graph/components/HorizontalStepBox";
import { findOrphanSteps } from "@/features/strategy/graph/orphans";
import {
  buildPipelineStages,
  buildPipelineStagesFromNode,
  type PipelineStage,
  type TreeNode,
} from "@/features/strategy/graph/utils/compactLayout";
import { stepName } from "@/features/strategy/graph/utils/stepTitle";
import { cn } from "@/lib/utils/cn";

export interface HorizontalPipelineProps {
  strategy: Strategy;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  stepSelection?: StepSelection;
}

function countTreeSteps(node: TreeNode): number {
  return 1 + node.children.reduce((sum, child) => sum + countTreeSteps(child), 0);
}

function HorizontalStem({ flexible = false }: { flexible?: boolean }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 12"
      preserveAspectRatio="none"
      className={cn(
        "h-3 text-muted-foreground",
        flexible ? "min-w-4 flex-1" : "w-5 shrink-0",
      )}
    >
      <line
        x1="0"
        y1="6"
        x2="24"
        y2="6"
        stroke="currentColor"
        strokeWidth="1.75"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

function HorizontalIncomingArrow({ flexible = false }: { flexible?: boolean }) {
  return (
    <div
      aria-hidden
      className={cn("flex items-center", flexible ? "min-w-5 flex-1" : "w-7 shrink-0")}
    >
      <svg
        viewBox="0 0 20 12"
        preserveAspectRatio="none"
        className="h-3 min-w-2 flex-1 text-muted-foreground"
      >
        <line
          x1="0"
          y1="6"
          x2="20"
          y2="6"
          stroke="currentColor"
          strokeWidth="1.75"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <svg
        width="8"
        height="12"
        viewBox="0 0 8 12"
        className="-ml-px shrink-0 text-muted-foreground"
      >
        <polygon points="0,1.5 8,6 0,10.5" fill="currentColor" />
      </svg>
    </div>
  );
}

function DownwardArrow() {
  return (
    <svg
      aria-hidden
      width="12"
      height="24"
      viewBox="0 0 12 24"
      className="shrink-0 text-muted-foreground"
    >
      <line x1="6" y1="0" x2="6" y2="17" stroke="currentColor" strokeWidth="1.75" />
      <polygon points="1.5,16 10.5,16 6,23.5" fill="currentColor" />
    </svg>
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
          <HorizontalNestedBranch
            name={stage.expandedName ?? "Nested branch"}
            isSavedSubstrategy={stage.isSavedSubstrategy}
            stepCount={countTreeSteps(stage.incoming)}
            geneCount={stage.incoming.step.source.estimatedSize}
          >
            <StageStrip
              stages={incomingStages}
              fallbackRecordType={fallbackRecordType}
              depth={depth + 1}
              showDetails={showDetails}
              {...(marks !== undefined && { marks })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </HorizontalNestedBranch>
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
