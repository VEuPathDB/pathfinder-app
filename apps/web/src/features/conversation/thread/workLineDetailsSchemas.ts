import { z } from "zod";

import type { TraceRowView } from "./traceTypes";

const DraftFlagSchema = z.object({
  kind: z.string(),
  severity: z.enum(["warn", "error"]),
  message: z.string(),
});

const ProbeEntrySchema = z
  .object({
    label: z.string(),
    searchName: z.string().nullable().optional(),
    search_name: z.string().nullable().optional(),
    searchDisplayName: z.string().nullable().optional(),
    search_display_name: z.string().nullable().optional(),
    recordType: z.string().optional(),
    record_type: z.string().optional(),
    parameterSummary: z.string().nullable().optional(),
    parameter_summary: z.string().nullable().optional(),
    totalCount: z.number().nullable().optional(),
    total_count: z.number().nullable().optional(),
    readToCap: z.boolean().optional(),
    read_to_cap: z.boolean().optional(),
    flags: z.array(DraftFlagSchema).optional(),
    heldAnchors: z.array(z.string()).optional(),
    held_anchors: z.array(z.string()).optional(),
    notHeldAnchors: z.array(z.string()).optional(),
    not_held_anchors: z.array(z.string()).optional(),
    error: z.string().nullable().optional(),
  })
  .transform((raw) => ({
    label: raw.label,
    searchName: raw.searchName ?? raw.search_name ?? null,
    searchDisplayName: raw.searchDisplayName ?? raw.search_display_name ?? null,
    recordType: raw.recordType ?? raw.record_type ?? "transcript",
    parameterSummary: raw.parameterSummary ?? raw.parameter_summary ?? null,
    totalCount: raw.totalCount ?? raw.total_count ?? null,
    readToCap: raw.readToCap ?? raw.read_to_cap ?? false,
    flags: raw.flags ?? [],
    heldAnchors: raw.heldAnchors ?? raw.held_anchors ?? [],
    notHeldAnchors: raw.notHeldAnchors ?? raw.not_held_anchors ?? [],
    error: raw.error ?? null,
  }));

const ReferenceGeneSchema = z
  .object({
    geneId: z.string().optional(),
    gene_id: z.string().optional(),
    name: z.string().nullable().optional(),
    role: z.string().nullable().optional(),
    required: z.boolean().optional(),
  })
  .transform((raw) => {
    const trimmedName = raw.name?.trim() ?? "";
    const trimmedRole = raw.role?.trim() ?? "";
    return {
      geneId: (raw.geneId ?? raw.gene_id ?? "").trim(),
      name: trimmedName !== "" ? trimmedName : null,
      role: trimmedRole !== "" ? trimmedRole : null,
      required: raw.required ?? false,
    };
  });

const ProbeBatchSchema = z.object({
  probes: z.array(ProbeEntrySchema),
  referenceGenes: z.array(ReferenceGeneSchema).optional(),
  reference_genes: z.array(ReferenceGeneSchema).optional(),
  explanation: z.string().nullable().optional(),
});

const CheckStrategyMismatchSchema = z.object({
  kind: z.string(),
  detail: z.string(),
});

const CheckStrategySchema = z.object({
  mismatches: z.array(CheckStrategyMismatchSchema).optional(),
  strategy: z.array(z.string()).optional(),
});

const FunnelStepSchema = z
  .object({
    label: z.string(),
    inputCount: z.number().optional(),
    input_count: z.number().optional(),
    cumulativeCount: z.number().optional(),
    cumulative_count: z.number().optional(),
    keptPercent: z.number().nullable().optional(),
    kept_percent: z.number().nullable().optional(),
    addedCount: z.number().nullable().optional(),
    added_count: z.number().nullable().optional(),
  })
  .transform((raw) => ({
    label: raw.label,
    inputCount: raw.inputCount ?? raw.input_count ?? 0,
    cumulativeCount: raw.cumulativeCount ?? raw.cumulative_count ?? 0,
    keptPercent: raw.keptPercent ?? raw.kept_percent ?? null,
    addedCount: raw.addedCount ?? raw.added_count ?? null,
  }));

const CombineDraftsSchema = z
  .object({
    label: z.string(),
    operator: z.string(),
    inputCounts: z.array(z.number()).optional(),
    input_counts: z.array(z.number()).optional(),
    combinedCount: z.number().optional(),
    combined_count: z.number().optional(),
    keptPercent: z.number().nullable().optional(),
    kept_percent: z.number().nullable().optional(),
    addedCount: z.number().nullable().optional(),
    added_count: z.number().nullable().optional(),
    funnel: z.array(FunnelStepSchema).optional(),
    heldAnchors: z.array(z.string()).optional(),
    held_anchors: z.array(z.string()).optional(),
    notHeldAnchors: z.array(z.string()).optional(),
    not_held_anchors: z.array(z.string()).optional(),
    flags: z.array(DraftFlagSchema).optional(),
  })
  .transform((raw) => ({
    label: raw.label,
    operator: raw.operator,
    inputCounts: raw.inputCounts ?? raw.input_counts ?? [],
    combinedCount: raw.combinedCount ?? raw.combined_count ?? 0,
    keptPercent: raw.keptPercent ?? raw.kept_percent ?? null,
    addedCount: raw.addedCount ?? raw.added_count ?? null,
    funnel: raw.funnel ?? [],
    heldAnchors: raw.heldAnchors ?? raw.held_anchors ?? [],
    notHeldAnchors: raw.notHeldAnchors ?? raw.not_held_anchors ?? [],
    flags: raw.flags ?? [],
  }));

export type ProbeEntry = z.infer<typeof ProbeEntrySchema>;
export type ReferenceGeneMeta = z.infer<typeof ReferenceGeneSchema>;
export type FunnelStep = z.infer<typeof FunnelStepSchema>;
export type CombineResult = z.infer<typeof CombineDraftsSchema>;
export type CheckStrategyMismatch = z.infer<typeof CheckStrategyMismatchSchema>;

export type ParsedWorkLineDetails =
  | {
      kind: "probes";
      probes: ProbeEntry[];
      referenceGenes: ReferenceGeneMeta[];
      explanation: string | null;
    }
  | { kind: "combine"; combined: CombineResult }
  | { kind: "check"; mismatches: CheckStrategyMismatch[]; strategy: string[] };

export function parseWorkLineDetails(
  rows: readonly TraceRowView[],
): ParsedWorkLineDetails | null {
  for (const row of rows) {
    if (row.toolName === "probe_search") {
      const parsed = ProbeBatchSchema.safeParse(row.output);
      if (parsed.success && parsed.data.probes.length > 0) {
        const explanation = parsed.data.explanation?.trim() ?? "";
        const referenceGenes = (
          parsed.data.referenceGenes ??
          parsed.data.reference_genes ??
          []
        ).filter((ref) => ref.geneId !== "");
        return {
          kind: "probes",
          probes: parsed.data.probes,
          referenceGenes,
          explanation: explanation !== "" ? explanation : null,
        };
      }
    }
    if (row.toolName === "combine_drafts") {
      const parsed = CombineDraftsSchema.safeParse(row.output);
      if (parsed.success) {
        return { kind: "combine", combined: parsed.data };
      }
    }
    if (row.toolName === "check_strategy") {
      const parsed = CheckStrategySchema.safeParse(row.output);
      if (parsed.success) {
        return {
          kind: "check",
          mismatches: parsed.data.mismatches ?? [],
          strategy: parsed.data.strategy ?? [],
        };
      }
    }
  }
  return null;
}
