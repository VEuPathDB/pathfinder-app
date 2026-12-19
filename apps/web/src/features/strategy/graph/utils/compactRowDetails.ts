import type { Step } from "@strategist/shared";

import { humanizeParamKey } from "@/lib/utils/humanizeParamKey";

const HIDDEN_STEP_PARAM_KEYS = new Set(["eda_dataset_id", "eda_analysis_spec"]);

type StepParameters = NonNullable<Step["parameters"]>;
type ParameterValue = StepParameters[string];

export interface ParamEntry {
  key: string;
  label: string;
  value: string;
}

function truncateText(text: string, maxLength = 36): string {
  return text.length > maxLength ? `${text.slice(0, maxLength - 3)}...` : text;
}

function formatParamValue(param: ParameterValue): string | null {
  switch (param.type) {
    case "input-step":
      return null;
    case "string":
    case "single-pick-vocabulary":
    case "timestamp": {
      if (typeof param.value !== "string") return null;
      const trimmed = param.value.trim();
      return trimmed === "" ? null : truncateText(trimmed);
    }
    case "number":
      return param.value == null ? null : String(param.value);
    case "date": {
      if (typeof param.value !== "string") return null;
      const trimmed = param.value.trim();
      return trimmed === "" ? null : trimmed;
    }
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
    case "held": {
      if (typeof param.wire !== "string") return null;
      const trimmed = param.wire.trim();
      return trimmed === "" ? null : truncateText(trimmed);
    }
    case "input-dataset": {
      if (typeof param.datasetId !== "string") return null;
      const trimmed = param.datasetId.trim();
      return trimmed === "" ? null : `dataset ${trimmed}`;
    }
  }
}

function extractParamEntries(parameters: Step["parameters"]): ParamEntry[] {
  if (parameters == null) return [];
  const items: ParamEntry[] = [];
  for (const [key, raw] of Object.entries(parameters)) {
    if (HIDDEN_STEP_PARAM_KEYS.has(key)) continue;
    const formatted = formatParamValue(raw);
    if (formatted !== null) {
      items.push({ key, label: humanizeParamKey(key), value: formatted });
    }
  }
  return items;
}

export function extractStepEdaDatasetId(step: Step): string | null {
  const raw = step.parameters?.["eda_dataset_id"];
  if (raw?.type !== "string" || typeof raw.value !== "string") {
    return null;
  }
  const trimmed = raw.value.trim();
  return trimmed === "" ? null : trimmed;
}

export function extractStepParamEntries(step: Step): ParamEntry[] {
  if (step.shownParameters != null) {
    return step.shownParameters.map((entry, idx) => ({
      key: `${entry.name}-${idx}`,
      label: entry.name,
      value: entry.value,
    }));
  }
  if (step.rationale?.kind === "analysis") {
    return [{ key: "analysis", label: "Analysis", value: step.rationale.reason }];
  }
  return extractParamEntries(step.parameters);
}

export function summarizeEntries(entries: readonly ParamEntry[]): string | null {
  if (entries.length === 0) return null;
  const shown = entries.slice(0, 2).map((e) => `${e.label}: ${e.value}`);
  const rest = entries.length - shown.length;
  return rest > 0 ? `${shown.join(" · ")} · +${rest}` : shown.join(" · ");
}

export function stepStatusBadge(
  step: Step,
): { label: string; tone: "error" | "warn" } | null {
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

export function stepErrorDetail(step: Step): string | null {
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

export function combineOperatorLabel(
  operator: string,
  operands?: [string, string],
): string {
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
