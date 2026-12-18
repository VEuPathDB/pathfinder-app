"use client";

import type { SiteResponse } from "@strategist/shared";
import { AlertTriangle, ExternalLink, X } from "lucide-react";
import type { ReactElement } from "react";

import { siteSearchUrl } from "@/lib/sites/siteAppUrl";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";

import { AnchorSummary } from "./ReferenceGenes";
import type { ProbeEntry } from "./workLineDetailsSchemas";

function formatProbeCount(total: number | null | undefined, cap?: boolean): string {
  if (typeof total !== "number") return "--";
  const base = total.toLocaleString();
  return cap === true ? `${base}+ genes` : `${base} genes`;
}

function controlSummaryLine(probes: readonly ProbeEntry[]): string | null {
  const included = new Set<string>();
  const dropped = new Set<string>();
  for (const probe of probes) {
    for (const id of probe.heldAnchors) included.add(id);
    for (const id of probe.notHeldAnchors) dropped.add(id);
  }
  const total = new Set([...included, ...dropped]).size;
  if (total === 0) return null;
  const parts: string[] = [];
  if (included.size > 0) parts.push(`${included.size} included`);
  if (dropped.size > 0) parts.push(`${dropped.size} dropped`);
  return `Checked ${total} reference ${countNoun("gene", total)} as controls: ${parts.join(", ")}`;
}

function ProbeCountPill({ entry }: { entry: ProbeEntry }): ReactElement {
  if (entry.error != null && entry.error !== "") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-destructive/15 px-2 py-0.5 text-xs font-medium text-destructive tabular-nums">
        <X className="size-3 shrink-0" aria-hidden />
        <span>Error</span>
      </span>
    );
  }
  const isEmpty = entry.totalCount === 0;
  const hasFlags = entry.flags.length > 0;
  const toneClass =
    isEmpty || hasFlags ? "bg-warning/15 text-warning" : "bg-muted text-foreground";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums",
        toneClass,
      )}
    >
      {(isEmpty || hasFlags) && (
        <AlertTriangle className="size-3 shrink-0" aria-hidden />
      )}
      <span>{formatProbeCount(entry.totalCount, entry.readToCap)}</span>
    </span>
  );
}

export function ProbeDetailsTable({
  probes,
  explanation,
  activeSite,
}: {
  probes: readonly ProbeEntry[];
  explanation?: string | null;
  activeSite?: SiteResponse | null | undefined;
}): ReactElement {
  const controls = controlSummaryLine(probes);
  return (
    <div className="space-y-2">
      {explanation != null && explanation !== "" && (
        <p
          data-testid="probe-explanation"
          className="text-sm leading-relaxed text-foreground/90"
        >
          {explanation}
        </p>
      )}
      <div
        data-testid="work-line-probe-details"
        className="overflow-hidden rounded-md border border-border/60 bg-background"
      >
        {controls !== null && (
          <div className="bg-muted/25 px-3 py-1.5 text-xs text-foreground/80">
            {controls}
          </div>
        )}
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
              <th scope="col" className="px-3 py-1.5 font-medium">
                Search
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Result
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {probes.map((probe, idx) => {
              const displayName =
                probe.searchDisplayName != null && probe.searchDisplayName !== ""
                  ? probe.searchDisplayName
                  : probe.label;
              const distinctGoal =
                probe.searchDisplayName != null &&
                probe.searchDisplayName !== "" &&
                probe.searchDisplayName !== probe.label;
              const flags = probe.flags;
              const searchUrl =
                activeSite !== undefined &&
                activeSite !== null &&
                probe.searchName != null &&
                probe.searchName !== ""
                  ? siteSearchUrl(activeSite, probe.recordType, probe.searchName)
                  : null;
              const rowWarn =
                probe.totalCount === 0 ||
                flags.some((flag) => flag.severity === "warn") ||
                probe.notHeldAnchors.length > 0;
              return (
                <tr
                  key={`${probe.label}-${idx}`}
                  className={cn(rowWarn && "bg-warning/10")}
                >
                  <td className="px-3 py-2 align-top">
                    <div>
                      {searchUrl === null ? (
                        <span className="font-medium text-foreground">
                          {displayName}
                        </span>
                      ) : (
                        <a
                          href={searchUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="font-medium text-foreground underline-offset-2 hover:text-primary hover:underline"
                        >
                          {displayName}
                          <ExternalLink
                            className="ml-1 inline size-3 align-baseline opacity-60"
                            aria-hidden
                          />
                        </a>
                      )}
                      {distinctGoal && (
                        <span className="ml-1.5 text-foreground/75">
                          {`(${probe.label})`}
                        </span>
                      )}
                    </div>
                    {probe.parameterSummary != null &&
                      probe.parameterSummary !== "" && (
                        <p className="mt-0.5 text-xs text-foreground/75">
                          {probe.parameterSummary}
                        </p>
                      )}
                    {probe.error != null && probe.error !== "" && (
                      <p className="mt-1 flex items-start gap-1.5 text-xs text-destructive">
                        <X className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                        <span>{probe.error}</span>
                      </p>
                    )}
                    {flags.map((flag, fIdx) => (
                      <p
                        key={`${flag.kind}-${fIdx}`}
                        className={cn(
                          "mt-1 flex items-start gap-1.5 rounded border px-2 py-1 text-xs",
                          flag.severity === "error"
                            ? "border-destructive/30 bg-destructive/10 text-destructive"
                            : "border-warning/30 bg-warning/15 text-warning",
                        )}
                      >
                        <AlertTriangle
                          className="mt-0.5 size-3.5 shrink-0"
                          aria-hidden
                        />
                        <span>{flag.message}</span>
                      </p>
                    ))}
                    <AnchorSummary
                      held={probe.heldAnchors}
                      notHeld={probe.notHeldAnchors}
                      activeSite={activeSite}
                    />
                  </td>
                  <td className="px-3 py-2 text-right align-top whitespace-nowrap">
                    <ProbeCountPill entry={probe} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
