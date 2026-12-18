"use client";

import { useQuery } from "@tanstack/react-query";
import { Dna, ExternalLink } from "lucide-react";
import { useState, type ReactElement } from "react";
import type { GenomeLocus } from "@strategist/shared/generated/types/GenomeLocus";
import { getStepGenomeViewQueryOptions } from "@strategist/shared/generated/hooks/useGetStepGenomeView";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { cn } from "@/lib/utils/cn";

export function GenomeViewTab({
  conversationId,
  siteId,
  stepId,
}: {
  conversationId: string;
  siteId: string;
  stepId: number | null;
}): ReactElement {
  const [selectedLocus, setSelectedLocus] = useState<GenomeLocus | null>(null);
  const query = useQuery(
    getStepGenomeViewQueryOptions(conversationId, {
      ...(stepId !== null && { step: stepId }),
    }),
  );

  if (query.isPending) {
    return (
      <div className="flex flex-1 items-center justify-center p-8">
        <Spinner className="size-5" />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div
        data-testid="genome-view-error"
        className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center text-sm text-destructive"
      >
        <p className="font-medium">Could not load genome view.</p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            void query.refetch();
          }}
        >
          Retry
        </Button>
      </div>
    );
  }

  const data = query.data;

  if (!data.supported) {
    return (
      <div
        data-testid="genome-view-unsupported"
        className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center"
      >
        <Dna className="size-7 text-muted-foreground" aria-hidden />
        <p className="text-sm font-medium text-foreground">
          Genome view unavailable for this step
        </p>
        <p className="max-w-md text-xs text-muted-foreground">
          {data.unsupportedReason ??
            "This step's record type does not expose genomic coordinates."}
        </p>
      </div>
    );
  }

  return (
    <div data-testid="genome-view-tab" className="flex min-h-0 flex-1 flex-col bg-card">
      <div className="flex flex-wrap items-center gap-2 border-b border-border/70 px-4 py-2.5">
        <Dna className="size-4 shrink-0 text-primary" aria-hidden />
        <h2 className="min-w-0 truncate text-sm font-semibold text-foreground">
          {data.stepName}
        </h2>
        <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/85 tabular-nums">
          {`${data.mappedLoci.toLocaleString()} mapped across ${data.chromosomes.length} chromosomes`}
        </span>
        {data.wdkUrl != null && data.wdkUrl !== "" && (
          <div className="ml-auto">
            <OpenInSiteLink href={data.wdkUrl} siteId={siteId} opens="strategy" />
          </div>
        )}
      </div>

      {data.truncated && (
        <p className="border-b border-warning/30 bg-warning/10 px-4 py-1.5 text-xs text-warning">
          {`Showing first ${data.sampledRecords.toLocaleString()} of ${data.totalRecords.toLocaleString()} records.`}
        </p>
      )}

      {selectedLocus !== null && (
        <div
          data-testid="genome-locus-detail"
          className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-border/70 bg-muted/30 px-4 py-2 text-xs"
        >
          {selectedLocus.url != null && selectedLocus.url !== "" ? (
            <a
              href={selectedLocus.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-semibold text-primary underline-offset-2 hover:underline"
            >
              <span>{selectedLocus.id}</span>
              <ExternalLink className="size-3" aria-hidden />
            </a>
          ) : (
            <span className="font-semibold text-foreground">{selectedLocus.id}</span>
          )}
          <span className="text-muted-foreground tabular-nums">
            {`${selectedLocus.chromosome}:${selectedLocus.start.toLocaleString()}-${selectedLocus.end.toLocaleString()}${selectedLocus.strand ? ` (${selectedLocus.strand})` : ""}`}
          </span>
          {selectedLocus.product != null && selectedLocus.product !== "" && (
            <span className="truncate text-foreground/80">{selectedLocus.product}</span>
          )}
        </div>
      )}

      <div className="min-h-0 flex-1 space-y-4 overflow-auto p-4">
        {data.chromosomes.map((group) => {
          const maxEnd = Math.max(group.maxEnd, 1);
          return (
            <section
              key={`${group.organism ?? ""}:${group.chromosome}`}
              data-testid={`genome-chr-${group.chromosome}`}
              className="rounded-lg border border-border/70 bg-background p-3"
            >
              <div className="mb-2 flex items-baseline justify-between gap-2 text-xs">
                <h3 className="font-semibold text-foreground">
                  {group.chromosome}
                  {group.organism != null && group.organism !== "" && (
                    <span className="ml-1.5 font-normal text-muted-foreground">
                      {group.organism}
                    </span>
                  )}
                </h3>
                <span className="text-muted-foreground tabular-nums">
                  {`${group.loci.length} ${group.loci.length === 1 ? "locus" : "loci"} · max ${maxEnd.toLocaleString()} bp`}
                </span>
              </div>

              <div className="relative mb-2.5 h-6 w-full overflow-hidden rounded bg-muted/60">
                <div
                  aria-hidden
                  className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-border"
                />
                {group.loci.map((locus) => {
                  const leftPct = Math.max(
                    0,
                    Math.min(99, (locus.start / maxEnd) * 100),
                  );
                  const widthPct = Math.max(
                    0.8,
                    ((locus.end - locus.start) / maxEnd) * 100,
                  );
                  const active = selectedLocus?.id === locus.id;
                  return (
                    <button
                      key={locus.id}
                      type="button"
                      onClick={() => setSelectedLocus(locus)}
                      aria-label={`${locus.id} (${locus.start.toLocaleString()}-${locus.end.toLocaleString()})`}
                      title={`${locus.id}: ${locus.start.toLocaleString()}-${locus.end.toLocaleString()}${locus.product != null && locus.product !== "" ? ` - ${locus.product}` : ""}`}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className={cn(
                        "absolute top-1 bottom-1 rounded-sm transition-opacity hover:opacity-100",
                        locus.strand === "-"
                          ? "bg-warning"
                          : "bg-[hsl(var(--kind-leaf))]",
                        active ? "opacity-100 ring-2 ring-foreground" : "opacity-80",
                      )}
                    />
                  );
                })}
              </div>

              <ul className="flex flex-wrap gap-1.5 text-xs">
                {group.loci.slice(0, 12).map((locus) => (
                  <li key={locus.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedLocus(locus)}
                      className={cn(
                        "rounded border px-2 py-0.5 transition-colors",
                        selectedLocus?.id === locus.id
                          ? "border-primary bg-primary/10 font-medium text-primary"
                          : "border-border/70 text-foreground/85 hover:bg-muted/60",
                      )}
                    >
                      {locus.geneName != null && locus.geneName !== ""
                        ? locus.geneName
                        : locus.id}
                    </button>
                  </li>
                ))}
                {group.loci.length > 12 && (
                  <li className="px-1 py-0.5 text-muted-foreground tabular-nums">
                    {`+${group.loci.length - 12} more`}
                  </li>
                )}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}
