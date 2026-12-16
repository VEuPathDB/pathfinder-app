"use client";

import type { Step, StepMark } from "@strategist/shared";
import { Bookmark, Layers } from "lucide-react";

import {
  CompactStepRow,
  type RowActions,
} from "@/features/strategy/graph/components/CompactRows";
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
}

interface StageListProps extends RowActions {
  stages: readonly PipelineStage[];
  allSteps: Step[];
  marks?: ReadonlyMap<string, StepMark>;
  showDetails?: boolean;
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
            className="flex flex-col gap-0.5"
          >
            <PipelineStagesView
              stages={incomingStages}
              allSteps={allSteps}
              showDetails={showDetails}
              {...(marks !== undefined && { marks })}
              {...(stepSelection !== undefined && { stepSelection })}
            />
          </ol>
        );

        return (
          <li key={stageKey(stage)}>
            <div
              className={cn(
                "ml-4 border-l border-border py-1.5 pl-3",
                operatorChanged && "pt-2.5",
              )}
            >
              {stage.expandedName !== null ? (
                <section
                  data-testid={
                    stage.isSavedSubstrategy
                      ? "saved-substrategy-container"
                      : "nested-substrategy-container"
                  }
                  className="rounded-md border border-dashed border-primary/40 bg-primary/5 p-1.5"
                >
                  <header className="mb-1 flex items-center gap-2 px-1 text-xs font-medium text-primary">
                    {stage.isSavedSubstrategy ? (
                      <Bookmark className="size-3" aria-hidden />
                    ) : (
                      <Layers className="size-3" aria-hidden />
                    )}
                    <span className="truncate font-semibold">{stage.expandedName}</span>
                  </header>
                  {childList}
                </section>
              ) : (
                childList
              )}
            </div>
            <CompactStepRow
              step={stage.combine}
              isCheckpoint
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
      className="flex flex-col gap-0.5"
    >
      {node.children.map((child) => (
        <CompactTreeRow
          key={child.step.id}
          node={child}
          allSteps={allSteps}
          showDetails={showDetails}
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
        <section
          data-testid="saved-substrategy-container"
          className="rounded-md border border-dashed border-primary/40 bg-primary/5 p-1.5"
        >
          <header className="mb-1 flex items-center gap-2 px-1 text-xs font-medium text-primary">
            <Bookmark className="size-3" aria-hidden />
            <span className="truncate font-semibold">{savedName}</span>
          </header>
          {list}
        </section>
      )}
    </div>
  );
}
