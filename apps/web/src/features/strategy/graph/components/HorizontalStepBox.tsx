"use client";

import type { StepMark } from "@strategist/shared";
import { useState } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { StepSelection } from "@/features/strategy/graph/components/CompactRows";
import { OpenStudyLink } from "@/features/strategy/graph/components/OpenStudyLink";
import { TransformIcon } from "@/features/strategy/graph/components/TransformIcon";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import type { CompactStep } from "@/features/strategy/graph/utils/compactLayout";
import {
  combineOperatorLabel,
  extractStepEdaDatasetId,
  extractStepParamEntries,
  stepErrorDetail,
  stepStatusBadge,
  summarizeEntries,
} from "@/features/strategy/graph/utils/compactRowDetails";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";
import { safeTrim } from "@/lib/utils/safeTrim";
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
  const [flyoverOpen, setFlyoverOpen] = useState(false);
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  const safeDisplayName = safeTrim(step.displayName);
  const title =
    operator === ""
      ? safeDisplayName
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
  const edaDatasetId = showDetails ? extractStepEdaDatasetId(step.source) : null;
  const errorDetail = showDetails ? stepErrorDetail(step.source) : null;
  const hasFlyover =
    paramEntries.length > 0 || errorDetail !== null || edaDatasetId !== null;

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
    safeDisplayName !== "" &&
    safeDisplayName.toLowerCase() !== badgeLabel.toLowerCase();

  const mainBody =
    operator !== "" ? (
      <div className="flex min-w-0 flex-col items-center gap-1 text-center">
        <div className="flex items-center justify-center gap-1.5">
          <VennIcon operator={operator} width={28} />
          <span className="rounded bg-muted px-1.5 py-0.5 text-xs leading-none font-semibold text-muted-foreground">
            {badgeLabel}
          </span>
        </div>
        <span className="text-xs font-semibold text-primary tabular-nums">
          {countText}
        </span>
        {hasNamedCombine && (
          <span
            className="w-full truncate text-xs leading-tight text-muted-foreground"
            title={title}
          >
            {safeDisplayName}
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
            className="line-clamp-2 min-w-0 break-words text-xs leading-snug font-semibold text-foreground"
            title={title}
          >
            {safeDisplayName}
          </span>
        </div>
        <span className="text-xs font-semibold text-primary tabular-nums">
          {countText}
        </span>
      </div>
    );

  return (
    <>
      <div
        data-testid={`horizontal-step-${step.id}`}
        data-mark={mark}
        {...(focusState !== undefined && { "data-focused": focusState })}
        className={cn(
          "flex h-[5.75rem] w-56 min-w-0 shrink-0 flex-col justify-center gap-1.5 overflow-hidden rounded-lg border border-border bg-card px-3.5 py-2 shadow-2xs transition-colors",
          MARK_BORDER[mark],
          isSelected && "border-primary ring-2 ring-primary/40",
          inSubtree && "border-primary/50 bg-primary/5",
        )}
      >
        {stepSelection !== undefined ? (
          <button
            type="button"
            aria-label={safeDisplayName || badgeLabel}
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

        {(paramSummary !== null ||
          statusBadge !== null ||
          errorDetail !== null ||
          edaDatasetId !== null) && (
          <div className="flex min-w-0 items-center justify-center gap-1.5 border-t border-border/50 pt-1 text-xs">
            {statusBadge !== null && (
              <span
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
            {hasFlyover && (
              <button
                type="button"
                data-testid={`horizontal-step-details-${step.id}`}
                onClick={() => setFlyoverOpen(true)}
                className="min-w-0 truncate text-left text-xs text-muted-foreground underline-offset-2 transition-colors hover:text-foreground hover:underline"
                title="View step details"
              >
                {paramSummary ?? (errorDetail !== null ? "View error" : "View study")}
              </button>
            )}
          </div>
        )}
      </div>

      {hasFlyover && (
        <Dialog open={flyoverOpen} onOpenChange={setFlyoverOpen}>
          <DialogContent className="max-w-lg">
            <DialogHeader>
              <DialogTitle className="pr-6 text-base leading-snug">
                {title || safeDisplayName || badgeLabel}
              </DialogTitle>
              <DialogDescription className="tabular-nums">
                {countText}
                {statusBadge !== null ? ` · ${statusBadge.label}` : ""}
              </DialogDescription>
            </DialogHeader>
            {errorDetail !== null && (
              <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                {errorDetail}
              </p>
            )}
            <OpenStudyLink datasetId={edaDatasetId} />
            {paramEntries.length > 0 && (
              <dl className="grid max-h-[55vh] grid-cols-[minmax(8rem,auto)_1fr] gap-x-4 gap-y-2.5 overflow-auto text-sm">
                {paramEntries.map((entry) => (
                  <div key={entry.key} className="contents">
                    <dt className="font-medium text-foreground/80">{entry.label}</dt>
                    <dd className="min-w-0 break-words text-foreground">
                      {entry.value}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
