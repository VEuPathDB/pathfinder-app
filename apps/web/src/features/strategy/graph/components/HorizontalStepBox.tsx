"use client";

import type { StepMark } from "@strategist/shared";
import { useState } from "react";

import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { TransformIcon } from "@/features/strategy/graph/components/TransformIcon";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import type { CompactStep } from "@/features/strategy/graph/utils/compactLayout";
import {
  combineOperatorLabel,
  extractStepParamEntries,
  stepErrorDetail,
  stepStatusBadge,
  summarizeEntries,
} from "@/features/strategy/graph/utils/compactRowDetails";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";
import { operatorBadge } from "@/lib/utils/operatorBadge";

const MARK_BORDER: Record<StepMark, string> = {
  added: "border-success/50 bg-success/5",
  changed: "border-warning/50 bg-warning/5",
  rewired: "border-primary/45 bg-primary/5",
  kept: "",
};

export function HorizontalStepBox({
  step,
  fallbackRecordType,
  mark = "kept",
  showDetails = false,
  stepSelection,
}: {
  step: CompactStep;
  fallbackRecordType: string;
  mark?: StepMark;
  showDetails?: boolean;
  stepSelection?: StepSelection;
}) {
  const [expanded, setExpanded] = useState(false);
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  const title =
    operator === ""
      ? step.displayName
      : combineOperatorLabel(operator, step.operandNames);
  const liveCount = step.source.estimatedSize;
  const nounRecord = step.recordType ?? fallbackRecordType;
  const countText =
    typeof liveCount === "number"
      ? `${liveCount.toLocaleString()} ${countNoun(nounRecord, liveCount)}`
      : "...";

  const isSelected =
    stepSelection !== undefined &&
    (stepSelection.selectedIds?.has(step.id) ?? stepSelection.selectedId === step.id);
  const inSubtree =
    !isSelected && (stepSelection?.highlightedIds.has(step.id) ?? false);
  const focusState = isSelected ? "self" : inSubtree ? "subtree" : undefined;

  const statusBadge = showDetails ? stepStatusBadge(step.source) : null;
  const paramEntries = showDetails ? extractStepParamEntries(step.source) : [];
  const paramSummary = summarizeEntries(paramEntries);
  const errorDetail = showDetails ? stepErrorDetail(step.source) : null;

  const toggleSelect = (event: React.MouseEvent<HTMLButtonElement>) => {
    if (stepSelection === undefined) return;
    const metaKey = event.metaKey || event.ctrlKey;
    const shiftKey = event.shiftKey;
    if (metaKey || shiftKey) {
      stepSelection.onSelect(step.id, { metaKey, shiftKey });
    } else {
      stepSelection.onSelect(step.id);
    }
  };

  const badgeLabel = operator !== "" ? operatorBadge(operator) : "";
  const hasNamedCombine =
    operator !== "" &&
    step.displayName.trim() !== "" &&
    step.displayName.trim().toLowerCase() !== badgeLabel.toLowerCase();

  const mainBody =
    operator !== "" ? (
      <div className="flex min-w-0 flex-col items-center gap-1 text-center">
        <div className="flex items-center justify-center gap-1.5">
          <VennIcon operator={operator} width={28} />
          <span className="rounded bg-muted px-1.5 py-0.5 text-xs font-semibold leading-none text-muted-foreground">
            {badgeLabel}
          </span>
        </div>
        <span className="text-xs font-semibold tabular-nums text-primary">
          {countText}
        </span>
        {hasNamedCombine && (
          <span
            className="w-full truncate text-xs leading-tight text-muted-foreground"
            title={title}
          >
            {step.displayName}
          </span>
        )}
      </div>
    ) : (
      <div className="flex min-w-0 flex-col items-center gap-1.5 text-center">
        <div className="flex w-full min-w-0 items-start justify-center gap-1.5">
          {step.kind === "transform" && (
            <span aria-hidden className="mt-0.5 shrink-0">
              <TransformIcon width={16} />
            </span>
          )}
          <span
            className="line-clamp-2 min-w-0 break-words text-xs font-semibold leading-snug text-foreground"
            title={title}
          >
            {step.displayName}
          </span>
        </div>
        <span className="text-xs font-semibold tabular-nums text-primary">
          {countText}
        </span>
      </div>
    );

  return (
    <div
      data-testid={`horizontal-step-${step.id}`}
      data-mark={mark}
      {...(focusState !== undefined && { "data-focused": focusState })}
      className={cn(
        "flex min-h-[5.25rem] w-56 min-w-0 shrink-0 flex-col justify-center gap-1.5 overflow-hidden rounded-lg border border-border px-3.5 py-2.5 shadow-2xs transition-colors",
        step.kind === "search" ? "bg-muted/35" : "bg-card",
        MARK_BORDER[mark],
        isSelected && "border-primary ring-2 ring-primary/40",
        inSubtree && "border-primary/50 bg-primary/5",
      )}
    >
      {stepSelection !== undefined ? (
        <button
          type="button"
          aria-label={step.displayName}
          aria-pressed={isSelected}
          onClick={toggleSelect}
          className="w-full min-w-0 rounded text-center transition-colors hover:opacity-85 focus-visible:outline-2 focus-visible:outline-primary"
          title={isSelected ? "Click to clear selection" : "Click to focus step"}
        >
          {mainBody}
        </button>
      ) : (
        mainBody
      )}

      {(paramSummary !== null || statusBadge !== null || errorDetail !== null) && (
        <div className="flex min-w-0 flex-col gap-1 border-t border-border/50 pt-1.5 text-xs">
          {statusBadge !== null && (
            <span
              className={cn(
                "w-fit max-w-full truncate rounded px-1.5 py-0.5 text-xs font-medium",
                statusBadge.tone === "error"
                  ? "bg-destructive/10 text-destructive"
                  : "bg-warning/15 text-warning",
              )}
            >
              {statusBadge.label}
            </span>
          )}
          {paramSummary !== null && (
            <button
              type="button"
              aria-expanded={expanded}
              onClick={() => setExpanded(!expanded)}
              className="w-full min-w-0 text-left text-xs text-muted-foreground transition-colors hover:text-foreground"
            >
              {expanded ? (
                <dl className="min-w-0 space-y-0.5 border-l border-border/70 pl-2">
                  {paramEntries.map((entry) => (
                    <div key={entry.key} className="flex min-w-0 gap-1">
                      <dt className="shrink-0 font-medium text-foreground/75">
                        {entry.label}:
                      </dt>
                      <dd className="min-w-0 break-words">{entry.value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <span className="block truncate">{paramSummary}</span>
              )}
            </button>
          )}
          {errorDetail !== null && (
            <p className="line-clamp-2 break-words text-xs text-destructive">
              {errorDetail}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
