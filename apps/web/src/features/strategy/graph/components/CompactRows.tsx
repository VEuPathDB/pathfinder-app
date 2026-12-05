"use client";

import type { StepMark } from "@strategist/shared";

import { CompactRowKebab } from "@/features/strategy/graph/components/CompactRowKebab";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import type { CompactStep } from "@/features/strategy/graph/utils/compactLayout";
import { operatorLabel } from "@/features/strategy/operators";
import { cn } from "@/lib/utils/cn";

const KIND_DOT: Record<string, string> = {
  search: "bg-[hsl(var(--kind-leaf))]",
  combine: "bg-[hsl(var(--kind-combine))]",
  transform: "bg-[hsl(var(--kind-transform))]",
};

export interface StepRowProps extends RowActions {
  step: CompactStep;
  isPrivate?: boolean;
  mark?: StepMark;
}

const MARK_ROW: Record<StepMark, string> = {
  added: "bg-success/10 ring-1 ring-success/40",
  changed: "bg-warning/10 ring-1 ring-warning/40",
  rewired: "",
  kept: "",
};

export interface RowActions {
  onSaveStep?: (stepId: string) => void;
  onInsertSavedAt?: (stepId: string) => void;
}

export function PrivateListMark({ stepId }: { stepId: string }) {
  return (
    <span
      data-testid={`compact-step-private-${stepId}`}
      className="shrink-0 rounded-full border border-border px-1.5 text-[10px] text-muted-foreground"
    >
      Private list
    </span>
  );
}

export function CompactStepRow({
  step,
  isPrivate = false,
  mark = "kept",
  onSaveStep,
  onInsertSavedAt,
}: StepRowProps) {
  return (
    <div
      data-mark={mark}
      className={cn("flex items-center gap-1 rounded-md", MARK_ROW[mark])}
    >
      <StepRowLabel step={step} isPrivate={isPrivate} />
      {(onSaveStep != null || onInsertSavedAt != null) && (
        <CompactRowKebab
          stepId={step.id}
          {...(onSaveStep !== undefined && { onSaveStep })}
          {...(onInsertSavedAt !== undefined && { onInsertSavedAt })}
        />
      )}
    </div>
  );
}

function StepRowLabel({ step, isPrivate }: { step: CompactStep; isPrivate: boolean }) {
  const liveCount = step.source.estimatedSize;
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  // The inputs are listed directly beneath, so the row names the operation and
  // keeps the full expression for the tooltip.
  const label = operator === "" ? step.displayName : operatorLabel(operator);
  const title =
    operator === ""
      ? step.displayName
      : combineOperatorLabel(operator, step.operandNames);
  return (
    <div
      data-testid={`compact-step-row-${step.id}`}
      className="flex w-full items-center gap-1.5 rounded-md px-1.5 py-1 text-left text-sm"
    >
      {/* One fixed-width column so every label starts at the same x and the
          indentation is what reads as hierarchy. */}
      <span aria-hidden className="flex w-4 shrink-0 items-center justify-start">
        {operator === "" ? (
          <span
            className={cn(
              "inline-block size-2 rounded-full",
              KIND_DOT[step.kind] ?? "bg-muted",
            )}
          />
        ) : (
          <VennIcon operator={operator} width={16} />
        )}
      </span>
      <span
        className="flex-1 truncate text-xs font-medium text-foreground"
        title={title}
      >
        {label}
      </span>
      {isPrivate && <PrivateListMark stepId={step.id} />}
      <span className="text-xs tabular-nums text-muted-foreground">
        {typeof liveCount === "number" ? liveCount.toLocaleString() : "..."}
      </span>
    </div>
  );
}

function combineOperatorLabel(operator: string, operands?: [string, string]): string {
  const [a, b] = operands ?? ["A", "B"];
  switch (operator) {
    case "INTERSECT":
      return `${a} ∩ ${b}`;
    case "UNION":
      return `${a} ∪ ${b}`;
    case "MINUS":
      return `${a} - ${b}`;
    case "RMINUS":
      return `${b} - ${a}`;
    case "LONLY":
      return `${a} only`;
    case "RONLY":
      return `${b} only`;
    case "COLOCATE":
      return `${a} near ${b}`;
    default:
      return operator;
  }
}
