"use client";

import type { Step, StepMark, Strategy } from "@strategist/shared";
import { Fragment } from "react";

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

function HorizontalArrow() {
  return (
    <svg
      aria-hidden
      width="36"
      height="12"
      viewBox="0 0 36 12"
      className="shrink-0 text-muted-foreground"
    >
      <line x1="0" y1="6" x2="29" y2="6" stroke="currentColor" strokeWidth="1.75" />
      <polygon points="28,1.5 36,6 28,10.5" fill="currentColor" />
    </svg>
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
    <span className="pointer-events-none absolute top-full mt-1.5 text-xs font-medium whitespace-nowrap text-muted-foreground tabular-nums">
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

  if (verticalFallback) {
    return (
      <div className="flex flex-col items-start gap-2">
        {stages.map((stage) => {
          const step =
            stage.kind === "combine"
              ? stage.combine
              : stage.kind === "start"
                ? stage.node.step
                : stage.step;
          return (
            <HorizontalStepBox
              key={step.id}
              step={step}
              fallbackRecordType={fallbackRecordType}
              showDetails={showDetails}
              {...(marks !== undefined && {
                mark: marks.get(step.id) ?? "kept",
              })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          );
        })}
      </div>
    );
  }

  return (
    <div
      className={cn("inline-grid items-center", isTopLevel && "pb-7")}
      style={{ gridTemplateRows: "auto auto" }}
    >
      {stages.map((stage, idx) => {
        const col = idx * 2 + 1;
        const stepNumber = isTopLevel ? idx + 1 : null;
        const hasIncomingArrow = idx > 0;

        if (stage.kind === "start" || stage.kind === "transform") {
          const step = stage.kind === "start" ? stage.node.step : stage.step;
          return (
            <Fragment key={step.id}>
              {hasIncomingArrow && (
                <div
                  className="row-start-2 flex items-center justify-center"
                  style={{ gridColumn: col - 1 }}
                >
                  <HorizontalArrow />
                </div>
              )}
              <div
                className="relative row-start-2 flex flex-col items-center self-center"
                style={{ gridColumn: col }}
              >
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
            </Fragment>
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
          <Fragment key={stage.combine.id}>
            {hasIncomingArrow && (
              <div
                className="row-start-2 flex items-center justify-center"
                style={{ gridColumn: col - 1 }}
              >
                <HorizontalArrow />
              </div>
            )}
            <div
              className="row-start-1 flex flex-col items-center justify-end self-end"
              style={{ gridColumn: col }}
            >
              {branchContent}
              <DownwardArrow />
            </div>
            <div
              className="relative row-start-2 flex flex-col items-center self-center"
              style={{ gridColumn: col }}
            >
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
          </Fragment>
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
