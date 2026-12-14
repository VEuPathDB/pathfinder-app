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

const ProbeEntrySchema = z.object({
  label: z.string(),
  searchDisplayName: z.string().nullable().optional(),
  parameterSummary: z.string().nullable().optional(),
  totalCount: z.number().nullable().optional(),
  readToCap: z.boolean().optional(),
  flags: z.array(DraftFlagSchema).optional(),
  heldAnchors: z.array(z.string()).optional(),
  notHeldAnchors: z.array(z.string()).optional(),
  error: z.string().nullable().optional(),
});

const ProbeBatchSchema = z.object({
  probes: z.array(ProbeEntrySchema),
});

const FunnelStepSchema = z.object({
  label: z.string(),
  inputCount: z.number(),
  cumulativeCount: z.number(),
  keptPercent: z.number().nullable().optional(),
  addedCount: z.number().nullable().optional(),
});

const CombineDraftsSchema = z.object({
  label: z.string(),
  operator: z.string(),
  inputCounts: z.array(z.number()),
  combinedCount: z.number(),
  keptPercent: z.number().nullable().optional(),
  addedCount: z.number().nullable().optional(),
  funnel: z.array(FunnelStepSchema).optional(),
  heldAnchors: z.array(z.string()).optional(),
  notHeldAnchors: z.array(z.string()).optional(),
  flags: z.array(DraftFlagSchema).optional(),
});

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
  if ((entry.flags?.length ?? 0) > 0) {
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
    <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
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
      className="mt-1.5 ml-6 flex flex-col gap-1.5 border-l-2 border-border/70 pl-3"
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
        const held = probe.heldAnchors ?? [];
        const notHeld = probe.notHeldAnchors ?? [];
        const flags = probe.flags ?? [];
        return (
          <li
            key={`${probe.label}-${idx}`}
            className="flex flex-col gap-0.5 rounded-md border border-border/60 bg-background/60 px-2.5 py-1.5"
          >
            <div className="flex items-start gap-2">
              <ProbeIcon entry={probe} />
              <div className="min-w-0 flex-1">
                <span className="text-xs font-medium text-foreground">
                  {displayName}
                </span>
                {distinctGoal && (
                  <span className="ml-1.5 text-xs text-foreground/75">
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
              <p className="pl-5 text-xs text-foreground/75">
                {probe.parameterSummary}
              </p>
            )}
            {probe.error != null && probe.error !== "" && (
              <p className="pl-5 text-xs text-destructive">{probe.error}</p>
            )}
            {flags.map((flag, fIdx) => (
              <p
                key={`${flag.kind}-${fIdx}`}
                className={cn(
                  "pl-5 text-xs",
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
  const funnel = combined.funnel ?? [];
  const held = combined.heldAnchors ?? [];
  const notHeld = combined.notHeldAnchors ?? [];
  const flags = combined.flags ?? [];
  return (
    <div
      data-testid="work-line-combine-details"
      className="mt-1.5 ml-6 flex flex-col gap-1.5 rounded-md border border-border/60 bg-background/60 px-2.5 py-2"
    >
      {funnel.length > 0 && (
        <ol className="flex flex-col gap-1">
          {funnel.map((step, idx) => (
            <li
              key={`${step.label}-${idx}`}
              className="flex flex-wrap items-center gap-1.5 text-xs"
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
            "text-xs",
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
