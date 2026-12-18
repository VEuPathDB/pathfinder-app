"use client";

import type { Step, StepMark } from "@strategist/shared";

import {
  CompactStepRow,
  type RowActions,
  type StepRowVariant,
} from "@/features/strategy/graph/components/CompactRows";
import {
  combinePreposition,
  CompactSubstrategyGroup,
} from "@/features/strategy/graph/components/CompactSubstrategyGroup";
import {
  buildPipelineStagesFromNode,
  type PipelineStage,
  type TreeNode,
} from "@/features/strategy/graph/utils/compactLayout";
import { cn } from "@/lib/utils/cn";

interface TreeRowProps extends RowActions {
  node: TreeNode;
  allSteps: Step[];
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  rowVariant?: StepRowVariant;
}

interface StageListProps extends RowActions {
  stages: readonly PipelineStage[];
  allSteps: Step[];
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
  rowVariant?: StepRowVariant;
}

function SpineConnector({ spaced = false }: { spaced?: boolean }) {
  return (
    <div aria-hidden className={cn("ml-4 h-2.5 w-px bg-border", spaced && "mt-1.5")} />
  );
}

function stageKey(stage: PipelineStage): string {
  switch (stage.kind) {
    case "start":
      return stage.node.step.id;
    case "combine":
      return stage.combine.id;
    case "transform":
      return stage.step.id;
  }
}

export function PipelineStagesView({
  stages,
  allSteps,
  marks,
  showDetails = false,
  rowVariant = "card",
  stepSelection,
}: StageListProps) {
  return (
    <>
      {stages.map((stage, idx) => {
        const prev = idx > 0 ? stages[idx - 1] : undefined;
        const operatorChanged =
          prev?.kind === "combine" &&
          stage.kind === "combine" &&
          prev.combine.operator !== stage.combine.operator;

        if (stage.kind === "start") {
          return (
            <CompactTreeRow
              key={stageKey(stage)}
              node={stage.node}
              allSteps={allSteps}
              showDetails={showDetails}
              rowVariant={rowVariant}
              {...(marks !== undefined && { marks })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          );
        }

        if (stage.kind === "transform") {
          return (
            <li key={stageKey(stage)}>
              <SpineConnector />
              <CompactStepRow
                step={stage.step}
                isCheckpoint
                variant="card"
                showDetails={showDetails}
                {...(marks !== undefined && {
                  mark: marks.get(stage.step.id) ?? "kept",
                })}
                {...(stepSelection !== undefined && { stepSelection })}
              />
            </li>
          );
        }

        const incomingStages = buildPipelineStagesFromNode(stage.incoming);
        const childList = (
          <ol
            data-testid={`compact-children-${stage.combine.id}`}
            className="flex flex-col gap-1"
          >
            <PipelineStagesView
              stages={incomingStages}
              allSteps={allSteps}
              showDetails={showDetails}
              rowVariant="branch"
              {...(marks !== undefined && { marks })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </ol>
        );

        const incomingBody =
          stage.expandedName !== null ? (
            <CompactSubstrategyGroup
              testId={
                stage.isSavedSubstrategy
                  ? "saved-substrategy-container"
                  : "nested-substrategy-container"
              }
              isSavedSubstrategy={stage.isSavedSubstrategy}
              name={stage.expandedName}
              geneCount={stage.incoming.step.source.estimatedSize}
            >
              {childList}
            </CompactSubstrategyGroup>
          ) : stage.incoming.children.length > 0 ? (
            <CompactSubstrategyGroup
              testId="nested-substrategy-container"
              isSavedSubstrategy={false}
              name="Nested branch"
              geneCount={stage.incoming.step.source.estimatedSize}
            >
              {childList}
            </CompactSubstrategyGroup>
          ) : (
            childList
          );

        return (
          <li key={stageKey(stage)}>
            <SpineConnector spaced={operatorChanged} />
            <div className="rounded-lg border border-border/75 bg-muted/25 p-1.5">
              <div className="px-1 pb-1 text-xs font-medium text-muted-foreground">
                {combinePreposition(stage.combine.operator)}
              </div>
              {incomingBody}
            </div>
            <div aria-hidden className="ml-4 h-2 w-px bg-border" />
            <CompactStepRow
              step={stage.combine}
              isCheckpoint
              variant="checkpoint"
              showDetails={showDetails}
              {...(marks !== undefined && {
                mark: marks.get(stage.combine.id) ?? "kept",
              })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </li>
        );
      })}
    </>
  );
}

/** One atomic step (or a saved substrategy tree with its inputs nested). */
export function CompactTreeRow({
  node,
  allSteps,
  marks,
  showDetails = false,
  rowVariant = "card",
  stepSelection,
}: TreeRowProps) {
  const savedName =
    node.step.expandedStrategyId != null && node.step.expandedName != null
      ? node.step.expandedName
      : null;
  return (
    <li>
      <CompactStepRow
        step={node.step}
        variant={rowVariant}
        showDetails={showDetails}
        {...(marks !== undefined && { mark: marks.get(node.step.id) ?? "kept" })}
        {...(stepSelection !== undefined && { stepSelection })}
      />
      {node.children.length > 0 && (
        <ChildList
          node={node}
          allSteps={allSteps}
          savedName={savedName}
          showDetails={showDetails}
          {...(marks !== undefined && { marks })}
          {...(stepSelection !== undefined && { stepSelection })}
        />
      )}
    </li>
  );
}

function ChildList({
  node,
  allSteps,
  marks,
  savedName,
  showDetails = false,
  stepSelection,
}: TreeRowProps & { savedName: string | null }) {
  const list = (
    <ol
      data-testid={`compact-children-${node.step.id}`}
      className="flex flex-col gap-1"
    >
      {node.children.map((child) => (
        <CompactTreeRow
          key={child.step.id}
          node={child}
          allSteps={allSteps}
          showDetails={showDetails}
          rowVariant="branch"
          {...(marks !== undefined && { marks })}
          {...(stepSelection !== undefined && { stepSelection })}
        />
      ))}
    </ol>
  );

  return (
    <div className="ml-4 border-l border-border py-1 pl-3">
      {savedName == null ? (
        list
      ) : (
        <CompactSubstrategyGroup
          testId="saved-substrategy-container"
          isSavedSubstrategy
          name={savedName}
          geneCount={node.step.source.estimatedSize}
        >
          {list}
        </CompactSubstrategyGroup>
      )}
    </div>
  );
}
