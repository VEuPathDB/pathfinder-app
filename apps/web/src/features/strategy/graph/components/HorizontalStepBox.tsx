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

const KIND_TOP_BORDER: Record<string, string> = {
  search: "border-t-[hsl(var(--kind-leaf))]",
  combine: "border-t-[hsl(var(--kind-combine))]",
  transform: "border-t-[hsl(var(--kind-transform))]",
};

const MARK_BORDER: Record<StepMark, string> = {
  added: "border-success/50 bg-success/5",
  changed: "border-warning/50 bg-warning/5",
  rewired: "border-primary/45 bg-primary/5",
  kept: "",
};

function StepKindGlyph({ step }: { step: CompactStep }) {
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  if (operator !== "") return <VennIcon operator={operator} width={22} />;
  if (step.kind === "transform") return <TransformIcon width={20} />;
  return (
    <span className="inline-block size-2 rounded-full bg-[hsl(var(--kind-leaf))]" />
  );
}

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

  const headerContent = (
    <div className="flex items-start gap-2">
      <span aria-hidden className="mt-0.5 flex w-6 shrink-0 items-center justify-start">
        <StepKindGlyph step={step} />
      </span>
      <span
        className="line-clamp-2 flex-1 text-left text-xs font-medium leading-snug text-foreground"
        title={title}
      >
        {step.displayName}
      </span>
    </div>
  );

  return (
    <div
      data-testid={`horizontal-step-${step.id}`}
      data-mark={mark}
      {...(focusState !== undefined && { "data-focused": focusState })}
      className={cn(
        "flex w-52 shrink-0 flex-col justify-between gap-2 rounded-lg border border-border border-t-[3px] bg-card p-2.5 shadow-2xs transition-colors",
        KIND_TOP_BORDER[step.kind] ?? KIND_TOP_BORDER["search"],
        MARK_BORDER[mark],
        isSelected && "border-primary ring-2 ring-primary/40",
        inSubtree && "border-primary/50 bg-primary/5",
      )}
    >
      {stepSelection !== undefined ? (
        <button
          type="button"
          aria-pressed={isSelected}
          onClick={(event) => {
            const metaKey = event.metaKey || event.ctrlKey;
            const shiftKey = event.shiftKey;
            if (metaKey || shiftKey) {
              stepSelection.onSelect(step.id, { metaKey, shiftKey });
            } else {
              stepSelection.onSelect(step.id);
            }
          }}
          className="w-full rounded text-left transition-colors hover:text-primary"
          title={isSelected ? "Click to clear selection" : "Click to focus step"}
        >
          {headerContent}
        </button>
      ) : (
        headerContent
      )}

      {(paramSummary !== null || statusBadge !== null || errorDetail !== null) && (
        <div className="flex flex-col gap-1 text-xs">
          {statusBadge !== null && (
            <span
              className={cn(
                "w-fit rounded px-1.5 py-0.5 text-xs font-medium",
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
              className="w-full text-left text-xs text-muted-foreground transition-colors hover:text-foreground"
            >
              {expanded ? (
                <dl className="space-y-0.5 border-l border-border/70 pl-2">
                  {paramEntries.map((entry) => (
                    <div key={entry.key} className="flex gap-1">
                      <dt className="shrink-0 font-medium text-foreground/75">
                        {entry.label}:
                      </dt>
                      <dd className="break-all">{entry.value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <span className="block truncate">{paramSummary}</span>
              )}
            </button>
          )}
          {errorDetail !== null && (
            <p className="line-clamp-2 text-xs text-destructive">{errorDetail}</p>
          )}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 border-t border-border/60 pt-1.5 text-xs">
        <span className="font-semibold tabular-nums text-foreground">{countText}</span>
        {operator !== "" && (
          <span className="rounded bg-muted px-1.5 py-0.5 text-xs font-semibold text-muted-foreground">
            {operatorBadge(operator)}
          </span>
        )}
      </div>
    </div>
  );
}
