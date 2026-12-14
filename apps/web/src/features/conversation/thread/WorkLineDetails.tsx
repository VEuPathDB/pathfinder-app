"use client";

import { AlertTriangle, ArrowRight, Check, CircleSlash, X } from "lucide-react";
import type { ReactElement } from "react";
import { z } from "zod";

import { cn } from "@/lib/utils/cn";

import type { TraceRowView } from "./traceTypes";

const DraftFlagSchema = z.object({
  kind: z.string(),
  severity: z.enum(["warn", "error"]),
  message: z.string(),
});

const ProbeEntrySchema = z
  .object({
    label: z.string(),
    searchDisplayName: z.string().nullable().optional(),
    search_display_name: z.string().nullable().optional(),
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
    searchDisplayName: raw.searchDisplayName ?? raw.search_display_name ?? null,
    parameterSummary: raw.parameterSummary ?? raw.parameter_summary ?? null,
    totalCount: raw.totalCount ?? raw.total_count ?? null,
    readToCap: raw.readToCap ?? raw.read_to_cap ?? false,
    flags: raw.flags ?? [],
    heldAnchors: raw.heldAnchors ?? raw.held_anchors ?? [],
    notHeldAnchors: raw.notHeldAnchors ?? raw.not_held_anchors ?? [],
    error: raw.error ?? null,
  }));

const ProbeBatchSchema = z.object({
  probes: z.array(ProbeEntrySchema),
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

type ProbeEntry = z.infer<typeof ProbeEntrySchema>;
type CombineResult = z.infer<typeof CombineDraftsSchema>;

function formatProbeCount(total: number | null | undefined, cap?: boolean): string {
  if (typeof total !== "number") return "--";
  const base = total.toLocaleString();
  return cap === true ? `${base}+ genes` : `${base} genes`;
}

function ProbeIcon({ entry }: { entry: ProbeEntry }): ReactElement {
  if (entry.error != null && entry.error !== "") {
    return <X className="mt-0.5 size-3.5 shrink-0 text-destructive" aria-hidden />;
  }
  if (entry.totalCount === 0) {
    return (
      <CircleSlash className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
    );
  }
  if (entry.flags.length > 0) {
    return (
      <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
    );
  }
  return <Check className="mt-0.5 size-3.5 shrink-0 text-success" aria-hidden />;
}

function AnchorSummary({
  held,
  notHeld,
}: {
  held: readonly string[];
  notHeld: readonly string[];
}): ReactElement | null {
  if (held.length === 0 && notHeld.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[13px]">
      {held.length > 0 && (
        <span className="text-success">{`Includes anchors: ${held.join(", ")}`}</span>
      )}
      {notHeld.length > 0 && (
        <span className="text-warning">{`Dropped anchors: ${notHeld.join(", ")}`}</span>
      )}
    </div>
  );
}

function ProbeCard({ probes }: { probes: readonly ProbeEntry[] }): ReactElement {
  return (
    <ul
      data-testid="work-line-probe-details"
      className="mt-2 flex flex-col gap-1.5 pl-6"
    >
      {probes.map((probe, idx) => {
        const displayName =
          probe.searchDisplayName != null && probe.searchDisplayName !== ""
            ? probe.searchDisplayName
            : probe.label;
        const distinctGoal =
          probe.searchDisplayName != null &&
          probe.searchDisplayName !== "" &&
          probe.searchDisplayName !== probe.label;
        const held = probe.heldAnchors;
        const notHeld = probe.notHeldAnchors;
        const flags = probe.flags;
        return (
          <li
            key={`${probe.label}-${idx}`}
            className="flex flex-col gap-0.5 rounded-md border border-border/60 bg-background/60 px-2.5 py-1.5"
          >
            <div className="flex items-start gap-2">
              <ProbeIcon entry={probe} />
              <div className="min-w-0 flex-1">
                <span className="text-[13px] font-medium text-foreground">
                  {displayName}
                </span>
                {distinctGoal && (
                  <span className="ml-1.5 text-[13px] text-foreground/75">
                    {`(${probe.label})`}
                  </span>
                )}
              </div>
              <span
                className={cn(
                  "shrink-0 rounded px-1.5 py-0.5 text-xs font-medium tabular-nums",
                  probe.error != null
                    ? "bg-destructive/10 text-destructive"
                    : "bg-muted text-foreground",
                )}
              >
                {probe.error != null
                  ? "Error"
                  : formatProbeCount(probe.totalCount, probe.readToCap)}
              </span>
            </div>
            {probe.parameterSummary != null && probe.parameterSummary !== "" && (
              <p className="pl-5 text-[13px] text-foreground/75">
                {probe.parameterSummary}
              </p>
            )}
            {probe.error != null && probe.error !== "" && (
              <p className="pl-5 text-[13px] text-destructive">{probe.error}</p>
            )}
            {flags.map((flag, fIdx) => (
              <p
                key={`${flag.kind}-${fIdx}`}
                className={cn(
                  "pl-5 text-[13px]",
                  flag.severity === "error" ? "text-destructive" : "text-warning",
                )}
              >
                {flag.message}
              </p>
            ))}
            {(held.length > 0 || notHeld.length > 0) && (
              <div className="pl-5">
                <AnchorSummary held={held} notHeld={notHeld} />
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function CombineCard({ combined }: { combined: CombineResult }): ReactElement {
  const funnel = combined.funnel;
  const held = combined.heldAnchors;
  const notHeld = combined.notHeldAnchors;
  const flags = combined.flags;
  return (
    <div
      data-testid="work-line-combine-details"
      className="mt-2 ml-6 flex flex-col gap-1.5 rounded-md border border-border/60 bg-background/60 px-2.5 py-2"
    >
      {funnel.length > 0 && (
        <ol className="flex flex-col gap-1">
          {funnel.map((step, idx) => (
            <li
              key={`${step.label}-${idx}`}
              className="flex flex-wrap items-center gap-1.5 text-[13px]"
            >
              <span className="font-medium text-foreground">{step.label}</span>
              <span className="text-foreground/75 tabular-nums">
                {`(${step.inputCount.toLocaleString()})`}
              </span>
              <ArrowRight className="size-3 shrink-0 text-foreground/60" aria-hidden />
              <span className="font-medium text-foreground tabular-nums">
                {`${step.cumulativeCount.toLocaleString()} genes`}
              </span>
              {typeof step.keptPercent === "number" && (
                <span className="text-foreground/75 tabular-nums">
                  {`(${step.keptPercent.toFixed(1)}% kept)`}
                </span>
              )}
              {typeof step.addedCount === "number" && (
                <span className="text-foreground/75 tabular-nums">
                  {`(+${step.addedCount.toLocaleString()})`}
                </span>
              )}
            </li>
          ))}
        </ol>
      )}
      {flags.map((flag, idx) => (
        <p
          key={`${flag.kind}-${idx}`}
          className={cn(
            "text-[13px]",
            flag.severity === "error" ? "text-destructive" : "text-warning",
          )}
        >
          {flag.message}
        </p>
      ))}
      <AnchorSummary held={held} notHeld={notHeld} />
    </div>
  );
}

export function WorkLineDetails({
  rows,
}: {
  rows: readonly TraceRowView[];
}): ReactElement | null {
  for (const row of rows) {
    if (row.toolName === "probe_search") {
      const parsed = ProbeBatchSchema.safeParse(row.output);
      if (parsed.success && parsed.data.probes.length > 0) {
        return <ProbeCard probes={parsed.data.probes} />;
      }
    }
    if (row.toolName === "combine_drafts") {
      const parsed = CombineDraftsSchema.safeParse(row.output);
      if (parsed.success) {
        return <CombineCard combined={parsed.data} />;
      }
    }
  }
  return null;
}
