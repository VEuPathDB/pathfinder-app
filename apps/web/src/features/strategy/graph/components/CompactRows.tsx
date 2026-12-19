"use client";

import type { StepMark } from "@strategist/shared";
import { useState } from "react";

import { OpenStudyLink } from "@/features/strategy/graph/components/OpenStudyLink";
import { TransformIcon } from "@/features/strategy/graph/components/TransformIcon";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import {
  combineOperatorLabel,
  extractStepEdaDatasetId,
  extractStepParamEntries,
  stepErrorDetail,
  stepStatusBadge,
  summarizeEntries,
} from "@/features/strategy/graph/utils/compactRowDetails";
import type { CompactStep } from "@/features/strategy/graph/utils/compactLayout";
import { cn } from "@/lib/utils/cn";
import { operatorBadge } from "@/lib/utils/operatorBadge";

const KIND_DOT: Record<string, string> = {
  search: "bg-[hsl(var(--kind-leaf))]",
  combine: "bg-[hsl(var(--kind-combine))]",
  transform: "bg-[hsl(var(--kind-transform))]",
};

export type StepRowVariant = "card" | "branch" | "checkpoint";

export interface StepRowProps extends RowActions {
  step: CompactStep;
  mark?: StepMark;
  showDetails?: boolean;
  isCheckpoint?: boolean;
  variant?: StepRowVariant;
}

const MARK_ROW: Record<StepMark, string> = {
  added: "border border-success/40 bg-success/10",
  changed: "border border-warning/40 bg-warning/10",
  rewired: "border border-primary/35 bg-primary/5",
  kept: "border border-transparent",
};

const VARIANT_ROW: Record<StepRowVariant, string> = {
  card: "rounded-lg border-border/80 bg-card shadow-2xs",
  branch: "rounded-md border-border/70 bg-card",
  checkpoint: "rounded-lg border-border bg-secondary/60",
};

export interface StepSelectModifiers {
  metaKey: boolean;
  shiftKey: boolean;
}

export interface StepSelection {
  selectedId?: string | null;
  selectedIds?: ReadonlySet<string>;
  highlightedIds: ReadonlySet<string>;
  onSelect: (stepId: string, modifiers?: StepSelectModifiers) => void;
  onRangeStart?: (stepId: string) => void;
  onRangeEnter?: (stepId: string) => void;
  wasDragHandled?: () => boolean;
}

export interface RowActions {
  stepSelection?: StepSelection;
}

export function CompactStepRow({
  step,
  mark = "kept",
  showDetails = false,
  isCheckpoint = false,
  variant,
  stepSelection,
}: StepRowProps) {
  const resolvedVariant: StepRowVariant =
    variant ?? (isCheckpoint ? "checkpoint" : "card");
  const isSelected =
    stepSelection !== undefined &&
    (stepSelection.selectedIds?.has(step.id) ?? stepSelection.selectedId === step.id);
  const inSubtree =
    !isSelected && (stepSelection?.highlightedIds.has(step.id) ?? false);
  const focusState = isSelected ? "self" : inSubtree ? "subtree" : undefined;

  return (
    <div
      data-mark={mark}
      {...(focusState !== undefined && { "data-focused": focusState })}
      className={cn(
        "flex items-center gap-1 rounded-md transition-colors",
        MARK_ROW[mark],
        mark === "kept" && VARIANT_ROW[resolvedVariant],
        mark === "kept" &&
          resolvedVariant === "card" &&
          step.kind === "transform" &&
          "border-l-2 border-l-[hsl(var(--kind-transform))]",
        isSelected && "border-primary bg-primary/12 ring-1 ring-primary/30",
        inSubtree && "border-primary/40 bg-primary/5",
      )}
    >
      <StepRowLabel
        step={step}
        showDetails={showDetails}
        isSelected={isSelected}
        variant={resolvedVariant}
        {...(stepSelection !== undefined && { stepSelection })}
      />
    </div>
  );
}

function StepRowLabel({
  step,
  showDetails,
  isSelected,
  variant,
  stepSelection,
}: {
  step: CompactStep;
  showDetails: boolean;
  isSelected: boolean;
  variant: StepRowVariant;
  stepSelection?: StepSelection;
}) {
  const [expanded, setExpanded] = useState(false);
  const liveCount = step.source.estimatedSize;
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  const label = step.displayName;
  const title =
    operator === ""
      ? step.displayName
      : combineOperatorLabel(operator, step.operandNames);
  const statusBadge = showDetails ? stepStatusBadge(step.source) : null;
  const paramEntries = showDetails ? extractStepParamEntries(step.source) : [];
  const paramSummary = summarizeEntries(paramEntries);
  const edaDatasetId = showDetails ? extractStepEdaDatasetId(step.source) : null;
  const errorDetail = showDetails ? stepErrorDetail(step.source) : null;
  const expandable = paramEntries.length > 0;

  const headerContent = (
    <>
      {/* One fixed-width column so every label starts at the same x and the
          indentation is what reads as hierarchy. */}
      <span aria-hidden className="flex w-6 shrink-0 items-center justify-start">
        {operator !== "" ? (
          <VennIcon operator={operator} width={22} />
        ) : step.kind === "transform" ? (
          <TransformIcon width={20} />
        ) : (
          <span
            className={cn(
              "inline-block size-2 rounded-full",
              KIND_DOT[step.kind] ?? "bg-muted",
            )}
          />
        )}
      </span>
      <span
        className="flex-1 truncate text-left text-xs font-medium text-foreground"
        title={title}
      >
        {label}
      </span>
      {operator !== "" && (
        <span
          aria-hidden
          className="shrink-0 rounded bg-muted px-1 py-0.5 text-xs font-semibold leading-none text-muted-foreground"
        >
          {operatorBadge(operator)}
        </span>
      )}
      {statusBadge !== null && (
        <span
          data-testid={`compact-step-status-${step.id}`}
          className={cn(
            "shrink-0 rounded px-1.5 py-0.5 text-xs font-medium",
            statusBadge.tone === "error"
              ? "bg-destructive/10 text-destructive"
              : "bg-warning/15 text-warning",
          )}
        >
          {statusBadge.label}
        </span>
      )}
      <span
        className={cn(
          "shrink-0 rounded-full tabular-nums",
          variant === "checkpoint"
            ? "border border-border/80 bg-background px-2 py-0.5 text-xs font-semibold text-foreground"
            : "bg-muted/70 px-1.5 py-0.5 text-xs font-medium text-foreground/85",
        )}
      >
        {typeof liveCount === "number" ? liveCount.toLocaleString() : "..."}
      </span>
    </>
  );

  return (
    <div
      data-testid={`compact-step-row-${step.id}`}
      className="flex w-full min-w-0 flex-col gap-0.5 rounded-md px-1.5 py-1 text-left text-sm"
    >
      {stepSelection !== undefined ? (
        <button
          type="button"
          aria-pressed={isSelected}
          onPointerDown={(event) => {
            if (
              event.button !== 0 ||
              event.metaKey ||
              event.ctrlKey ||
              event.shiftKey
            ) {
              return;
            }
            stepSelection.onRangeStart?.(step.id);
          }}
          onPointerEnter={(event) => {
            if ((event.buttons & 1) === 1) {
              stepSelection.onRangeEnter?.(step.id);
            }
          }}
          onClick={(event) => {
            if (stepSelection.wasDragHandled?.() === true) return;
            const metaKey = event.metaKey || event.ctrlKey;
            const shiftKey = event.shiftKey;
            if (metaKey || shiftKey) {
              stepSelection.onSelect(step.id, { metaKey, shiftKey });
            } else {
              stepSelection.onSelect(step.id);
            }
          }}
          data-testid={`compact-step-select-${step.id}`}
          className="flex w-full select-none items-center gap-1.5 rounded text-left transition-colors hover:text-primary"
          title={
            isSelected
              ? "Click to clear, Ctrl/Cmd+click to add/remove, Shift+click or drag for range"
              : "Focus step (Ctrl/Cmd+click or Shift+drag to select multiple)"
          }
        >
          {headerContent}
        </button>
      ) : (
        <div className="flex w-full items-center gap-1.5">{headerContent}</div>
      )}
      {(paramSummary !== null || errorDetail !== null || edaDatasetId !== null) && (
        <div className="flex flex-col gap-0.5 pl-7.5">
          {paramSummary !== null &&
            (expandable ? (
              <button
                type="button"
                aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}
                data-testid={`compact-step-params-${step.id}`}
                className="w-full text-left text-xs text-muted-foreground transition-colors hover:text-foreground"
                title={expanded ? "Collapse parameters" : "Inspect parameters"}
              >
                {expanded ? (
                  <dl className="mt-0.5 space-y-0.5 border-l border-border/70 pl-2">
                    {paramEntries.map((entry) => (
                      <div key={entry.key} className="flex gap-1.5">
                        <dt className="shrink-0 font-medium text-foreground/75">
                          {entry.label}:
                        </dt>
                        <dd className="break-all text-muted-foreground">
                          {entry.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <span className="block truncate">{paramSummary}</span>
                )}
              </button>
            ) : (
              <p
                data-testid={`compact-step-params-${step.id}`}
                className="truncate text-xs text-muted-foreground"
                title={paramSummary}
              >
                {paramSummary}
              </p>
            ))}
          {errorDetail !== null && (
            <p
              data-testid={`compact-step-error-${step.id}`}
              className="text-xs text-destructive"
            >
              {errorDetail}
            </p>
          )}
          <OpenStudyLink datasetId={edaDatasetId} />
        </div>
      )}
    </div>
  );
}
