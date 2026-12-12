"use client";

import type { Step, StepMark } from "@strategist/shared";

import { CompactRowKebab } from "@/features/strategy/graph/components/CompactRowKebab";
import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import type { CompactStep } from "@/features/strategy/graph/utils/compactLayout";
import { cn } from "@/lib/utils/cn";
import { operatorBadge } from "@/lib/utils/operatorBadge";

const KIND_DOT: Record<string, string> = {
  search: "bg-[hsl(var(--kind-leaf))]",
  combine: "bg-[hsl(var(--kind-combine))]",
  transform: "bg-[hsl(var(--kind-transform))]",
};

export interface StepRowProps extends RowActions {
  step: CompactStep;
  mark?: StepMark;
  showDetails?: boolean;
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

type StepParameters = NonNullable<Step["parameters"]>;
type ParameterValue = StepParameters[string];

function truncateText(text: string, maxLength = 36): string {
  return text.length > maxLength ? `${text.slice(0, maxLength - 3)}...` : text;
}

function formatParamValue(param: ParameterValue): string | null {
  switch (param.type) {
    case "input-step":
      return null;
    case "string":
    case "single-pick-vocabulary":
    case "timestamp":
      return param.value.trim() === "" ? null : truncateText(param.value.trim());
    case "number":
      return param.value == null ? null : String(param.value);
    case "date":
      return param.value == null || param.value.trim() === ""
        ? null
        : param.value.trim();
    case "number-range":
    case "date-range":
      if (param.min == null && param.max == null) return null;
      return `${param.min ?? ""}..${param.max ?? ""}`;
    case "multi-pick-vocabulary": {
      const values = param.values ?? [];
      if (values.length === 0) return null;
      if (values.length <= 2) return truncateText(values.join(", "));
      return `${truncateText(values.slice(0, 2).join(", "), 24)} +${values.length - 2}`;
    }
    case "filter": {
      const count = param.filters?.length ?? 0;
      if (count === 0) return null;
      return `${count} ${count === 1 ? "filter" : "filters"}`;
    }
    case "held":
      return param.wire.trim() === "" ? null : truncateText(param.wire.trim());
    case "input-dataset":
      return param.datasetId.trim() === "" ? null : `dataset ${param.datasetId.trim()}`;
  }
}

function formatStepParameters(parameters: Step["parameters"]): string | null {
  if (parameters == null) return null;
  const items: string[] = [];
  for (const [key, value] of Object.entries(parameters)) {
    const formatted = formatParamValue(value);
    if (formatted !== null) items.push(`${key}: ${formatted}`);
  }
  if (items.length === 0) return null;
  const shown = items.slice(0, 3);
  const rest = items.length - shown.length;
  return rest > 0 ? `${shown.join(" · ")} · +${rest} more` : shown.join(" · ");
}

function stepStatusBadge(step: Step): { label: string; tone: "error" | "warn" } | null {
  if (step.wdkPushError != null && step.wdkPushError !== "") {
    return { label: "Error", tone: "error" };
  }
  if (step.validation?.isValid === false || step.status === "invalid") {
    return { label: "Invalid", tone: "error" };
  }
  if (step.status === "draft") {
    return { label: "Draft", tone: "warn" };
  }
  return null;
}

function stepErrorDetail(step: Step): string | null {
  if (step.wdkPushError != null && step.wdkPushError !== "") {
    return step.wdkPushError;
  }
  if (step.validation?.isValid === false && step.validation.errors != null) {
    const { general = [], byKey = {} } = step.validation.errors;
    const messages = [
      ...general,
      ...Object.entries(byKey).flatMap(([key, list]) =>
        list.map((msg) => `${key}: ${msg}`),
      ),
    ];
    if (messages.length > 0) return messages.join("; ");
  }
  return null;
}

export function CompactStepRow({
  step,
  mark = "kept",
  showDetails = false,
  onSaveStep,
  onInsertSavedAt,
}: StepRowProps) {
  return (
    <div
      data-mark={mark}
      className={cn("flex items-center gap-1 rounded-md", MARK_ROW[mark])}
    >
      <StepRowLabel step={step} showDetails={showDetails} />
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

function StepRowLabel({
  step,
  showDetails,
}: {
  step: CompactStep;
  showDetails: boolean;
}) {
  const liveCount = step.source.estimatedSize;
  const operator = step.kind === "combine" ? (step.operator ?? "") : "";
  const label = step.displayName;
  const title =
    operator === ""
      ? step.displayName
      : combineOperatorLabel(operator, step.operandNames);
  const statusBadge = showDetails ? stepStatusBadge(step.source) : null;
  const paramSummary = showDetails
    ? formatStepParameters(step.source.parameters)
    : null;
  const errorDetail = showDetails ? stepErrorDetail(step.source) : null;

  return (
    <div
      data-testid={`compact-step-row-${step.id}`}
      className="flex w-full min-w-0 flex-col gap-0.5 rounded-md px-1.5 py-1 text-left text-sm"
    >
      <div className="flex w-full items-center gap-1.5">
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
        {operator !== "" && (
          <span
            aria-hidden
            className="shrink-0 rounded bg-muted px-1 py-0.5 text-[10px] font-semibold leading-none text-muted-foreground"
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
        <span className="text-xs tabular-nums text-muted-foreground">
          {typeof liveCount === "number" ? liveCount.toLocaleString() : "..."}
        </span>
      </div>
      {(paramSummary !== null || errorDetail !== null) && (
        <div className="flex flex-col gap-0.5 pl-6">
          {paramSummary !== null && (
            <p
              data-testid={`compact-step-params-${step.id}`}
              className="truncate text-xs text-muted-foreground"
              title={paramSummary}
            >
              {paramSummary}
            </p>
          )}
          {errorDetail !== null && (
            <p
              data-testid={`compact-step-error-${step.id}`}
              className="text-xs text-destructive"
            >
              {errorDetail}
            </p>
          )}
        </div>
      )}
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
