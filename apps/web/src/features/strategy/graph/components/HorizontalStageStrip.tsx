"use client";

import type { StepMark } from "@strategist/shared";
import { Fragment } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { HorizontalNestedBranch } from "@/features/strategy/graph/components/HorizontalNestedBranch";
import { HorizontalStepBox } from "@/features/strategy/graph/components/HorizontalStepBox";
import {
  buildPipelineStagesFromNode,
  type PipelineStage,
  type TreeNode,
} from "@/features/strategy/graph/utils/compactLayout";
import { cn } from "@/lib/utils/cn";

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

interface BranchContext {
  fallbackRecordType: string;
  depth: number;
  marks?: ReadonlyMap<string, StepMark>;
  showDetails: boolean;
  stepSelection?: StepSelection;
}

function stepBoxProps(stepId: string, ctx: BranchContext) {
  return {
    fallbackRecordType: ctx.fallbackRecordType,
    showDetails: ctx.showDetails,
    ...(ctx.marks !== undefined && { mark: ctx.marks.get(stepId) ?? "kept" }),
    ...(ctx.stepSelection !== undefined && { stepSelection: ctx.stepSelection }),
  };
}

function renderBranchNode(
  node: TreeNode,
  name: string | null,
  isSavedSubstrategy: boolean,
  ctx: BranchContext,
) {
  const incomingStages = buildPipelineStagesFromNode(node);
  const isSingleLeaf =
    incomingStages.length === 1 && node.children.length === 0 && name === null;
  if (isSingleLeaf) {
    return <HorizontalStepBox step={node.step} {...stepBoxProps(node.step.id, ctx)} />;
  }
  return (
    <HorizontalNestedBranch
      name={name ?? "Nested branch"}
      isSavedSubstrategy={isSavedSubstrategy}
      stepCount={countTreeSteps(node)}
      geneCount={node.step.source.estimatedSize}
      recordType={node.step.recordType ?? ctx.fallbackRecordType}
    >
      <StageStrip stages={incomingStages} {...ctx} depth={ctx.depth + 1} />
    </HorizontalNestedBranch>
  );
}

function renderStartChildren(node: TreeNode, ctx: BranchContext, vertical: boolean) {
  return (
    <HorizontalNestedBranch
      name={node.step.expandedName ?? "Nested branch"}
      isSavedSubstrategy={node.step.expandedStrategyId != null}
      stepCount={countTreeSteps(node) - 1}
      geneCount={node.step.source.estimatedSize}
      recordType={node.step.recordType ?? ctx.fallbackRecordType}
    >
      <div className={cn("flex items-start gap-2", vertical ? "flex-col" : "flex-row")}>
        {node.children.map((child) => (
          <Fragment key={child.step.id}>
            {renderBranchNode(
              child,
              child.step.expandedName ?? null,
              child.step.expandedStrategyId != null,
              ctx,
            )}
          </Fragment>
        ))}
      </div>
    </HorizontalNestedBranch>
  );
}

export function StageStrip({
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
  const ctx: BranchContext = {
    fallbackRecordType,
    depth,
    showDetails,
    ...(marks !== undefined && { marks }),
    ...(stepSelection !== undefined && { stepSelection }),
  };
  const isTopLevel = depth === 0;

  if (depth > 2) {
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
            <div key={step.id} className="flex flex-col items-start gap-1.5">
              {stage.kind === "combine" &&
                renderBranchNode(
                  stage.incoming,
                  stage.expandedName,
                  stage.isSavedSubstrategy,
                  ctx,
                )}
              {stage.kind === "start" &&
                stage.node.children.length > 0 &&
                renderStartChildren(stage.node, ctx, true)}
              <HorizontalStepBox step={step} {...stepBoxProps(step.id, ctx)} />
            </div>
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
        const step =
          stage.kind === "combine"
            ? stage.combine
            : stage.kind === "start"
              ? stage.node.step
              : stage.step;
        const topBranch =
          stage.kind === "combine"
            ? renderBranchNode(
                stage.incoming,
                stage.expandedName,
                stage.isSavedSubstrategy,
                ctx,
              )
            : stage.kind === "start" && stage.node.children.length > 0
              ? renderStartChildren(stage.node, ctx, false)
              : null;

        return (
          <Fragment key={step.id}>
            {idx > 0 && (
              <div
                className="row-start-2 flex items-center justify-center"
                style={{ gridColumn: col - 1 }}
              >
                <HorizontalArrow />
              </div>
            )}
            {topBranch !== null && (
              <div
                className="row-start-1 flex flex-col items-center justify-end self-end"
                style={{ gridColumn: col }}
              >
                {topBranch}
                <DownwardArrow />
              </div>
            )}
            <div
              className="relative row-start-2 flex flex-col items-center self-center"
              style={{ gridColumn: col }}
            >
              <HorizontalStepBox step={step} {...stepBoxProps(step.id, ctx)} />
              <StepFooter stepNumber={stepNumber} />
            </div>
          </Fragment>
        );
      })}
    </div>
  );
}
