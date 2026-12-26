import { z } from "zod";

export const CheckStrategyMismatchSchema = z.object({
  kind: z.string(),
  detail: z.string(),
});

const CheckedStepKindSchema = z.enum(["search", "combine", "gene_list"]);

export const CheckedStepSchema = z
  .object({
    label: z.string(),
    kind: CheckedStepKindSchema.optional(),
    searchName: z.string().nullable().optional(),
    search_name: z.string().nullable().optional(),
    searchDisplayName: z.string().nullable().optional(),
    search_display_name: z.string().nullable().optional(),
    operator: z.string().nullable().optional(),
    inputLabels: z.array(z.string()).optional(),
    input_labels: z.array(z.string()).optional(),
    parameters: z.record(z.string(), z.string()).optional(),
    countText: z.string().optional(),
    count_text: z.string().optional(),
  })
  .transform((raw) => ({
    label: raw.label,
    kind: raw.kind ?? "search",
    searchName: raw.searchName ?? raw.search_name ?? null,
    searchDisplayName: raw.searchDisplayName ?? raw.search_display_name ?? null,
    operator: raw.operator ?? null,
    inputLabels: raw.inputLabels ?? raw.input_labels ?? [],
    parameters: raw.parameters ?? {},
    countText: raw.countText ?? raw.count_text ?? "",
  }));

export const CheckStrategySchema = z.object({
  mismatches: z.array(CheckStrategyMismatchSchema).optional(),
  strategy: z.array(z.string()).optional(),
  steps: z.array(CheckedStepSchema).optional(),
});

export type CheckStrategyMismatch = z.infer<typeof CheckStrategyMismatchSchema>;
export type CheckedStep = z.infer<typeof CheckedStepSchema>;

const LEGACY_STEP_LINE =
  /^([^:]+):\s*(.*?)\s*\|\s*search=(.*?)\s*\|\s*operator=(.*?)\s*\|\s*inputs=(.*?)\s*\|\s*parameters=(\{.*\})\s*\|\s*count=(.*)$/;

function formatLegacyParamValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value
      .map((item) => (typeof item === "string" ? item.trim() : String(item ?? "")))
      .filter((item) => item !== "")
      .join(", ");
  }
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value).trim();
}

function parseLegacyParams(raw: string): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return {};
    }
    const formatted: Record<string, string> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (key === "ds_gene_ids") continue;
      const text = formatLegacyParamValue(value);
      if (text !== "") formatted[key] = text;
    }
    return formatted;
  } catch {
    return {};
  }
}

function parseLegacyInputs(raw: string): string[] {
  const trimmed = raw.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return [];
  const inner = trimmed.slice(1, -1).trim();
  if (inner === "") return [];
  return inner
    .split(",")
    .map((part) => part.trim().replace(/^['"]|['"]$/g, ""))
    .filter((part) => part !== "");
}

export function parseLegacyStrategyLines(lines: readonly string[]): CheckedStep[] {
  const parsed = lines.map((line) => ({
    raw: line,
    match: LEGACY_STEP_LINE.exec(line),
  }));
  const labels = new Map<string, string>();
  for (const item of parsed) {
    if (item.match === null) continue;
    const [, stepId = "", label = ""] = item.match;
    labels.set(stepId.trim(), label.trim());
  }
  return parsed.map(({ raw, match }) => {
    if (match === null) {
      return {
        label: raw,
        kind: "search",
        searchName: null,
        searchDisplayName: null,
        operator: null,
        inputLabels: [],
        parameters: {},
        countText: "",
      };
    }
    const [
      ,
      rawId = "",
      rawLabel = "",
      rawSearch = "",
      rawOperator = "",
      rawInputs = "",
      rawParams = "{}",
      rawCount = "",
    ] = match;
    const stepId = rawId.trim();
    const label = rawLabel.trim();
    const searchName = rawSearch.trim();
    const operator = rawOperator.trim();
    const count = rawCount.trim();
    const countText = count === "None" ? "Not counted" : count;
    if (operator !== "" && operator !== "None") {
      const inputLabels = parseLegacyInputs(rawInputs).map(
        (id) => labels.get(id) ?? id,
      );
      return {
        label,
        kind: "combine",
        searchName: null,
        searchDisplayName: null,
        operator,
        inputLabels,
        parameters: {},
        countText,
      };
    }
    const isGeneList =
      searchName === "GeneByLocusTag" ||
      stepId.startsWith("gene_list_") ||
      rawParams.includes('"ds_gene_ids"');
    if (isGeneList) {
      return {
        label,
        kind: "gene_list",
        searchName: searchName === "None" ? null : searchName,
        searchDisplayName: null,
        operator: null,
        inputLabels: [],
        parameters: {},
        countText,
      };
    }
    return {
      label,
      kind: "search",
      searchName: searchName === "None" ? null : searchName,
      searchDisplayName: null,
      operator: null,
      inputLabels: [],
      parameters: parseLegacyParams(rawParams),
      countText,
    };
  });
}
