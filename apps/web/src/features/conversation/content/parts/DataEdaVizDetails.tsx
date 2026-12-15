"use client";

import { useContext, useState } from "react";
import { QueryClientContext, useQuery } from "@tanstack/react-query";
import { Check, ChevronRight, Copy } from "lucide-react";
import type { EdaViz, SiteResponse } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { vizArtifactOptions } from "@/lib/api/edaVizArtifact";
import { sitesOptions } from "@/lib/api/sites";
import type {
  EdaScatterSeries,
  VolcanoThresholds,
} from "@/lib/components/charts/types";
import {
  VOLCANO_SIDES,
  groupName,
  sideCounts,
  type VolcanoSideKey,
} from "@/lib/eda/comparison";
import { selectedGenes } from "@/lib/eda/volcanoSelection";
import { resolveSite } from "@/lib/sites/currentSite";
import { geneRecordUrl } from "@/lib/sites/siteAppUrl";
import { useEdaStore } from "@/state/eda";
import { useSessionStore } from "@/state/useSessionStore";

import { useSharedAccess } from "../../shared/sharedAccessContext";

const GENE_LIST_LIMIT = 12;

export function ArtifactPlotFrame({
  data,
  artifactId,
  enabled,
  onHydrated,
}: {
  data: EdaViz;
  artifactId: string;
  enabled: boolean;
  onHydrated: (viz: EdaViz) => void;
}) {
  const shared = useSharedAccess();
  const query = useQuery({ ...vizArtifactOptions(artifactId, shared), enabled });
  const [syncedId, setSyncedId] = useState<string | null>(null);
  if (query.data !== undefined && syncedId !== artifactId) {
    setSyncedId(artifactId);
    const hydrated: EdaViz = {
      ...data,
      points: query.data.points,
      retainedUpIds: query.data.retainedUpIds,
      retainedDownIds: query.data.retainedDownIds,
    };
    queueMicrotask(() => {
      onHydrated(hydrated);
      useEdaStore.getState().applyViz(hydrated);
    });
  }
  if (query.isPending) {
    return (
      <div className="flex h-40 items-center justify-center gap-2 text-xs text-foreground/75">
        <Spinner className="size-4" />
        <span>Loading plot points...</span>
      </div>
    );
  }
  if (query.isError) {
    return (
      <p className="py-6 text-center text-xs text-destructive">
        Could not load plot points for this comparison.
      </p>
    );
  }
  return null;
}

export function GeneIdsDisclosure({
  ids,
  side,
  name,
  site,
  analysisUrl,
}: {
  ids: readonly string[];
  side: VolcanoSideKey;
  name: string;
  site: SiteResponse | null;
  analysisUrl: string | null;
}) {
  if (ids.length === 0) return null;
  const listed = ids.slice(0, GENE_LIST_LIMIT);
  const hidden = ids.length - listed.length;
  return (
    <details className="group mt-2 overflow-hidden rounded-md border border-border/60 bg-background">
      <summary className="flex cursor-pointer items-center justify-between gap-2 bg-muted/40 px-3 py-1.5 text-xs font-medium text-foreground [&::marker]:content-none">
        <span className="inline-flex min-w-0 items-center gap-1.5">
          <ChevronRight
            className="size-3.5 shrink-0 text-foreground/75 transition-transform group-open:rotate-90"
            aria-hidden
          />
          <span className="truncate">{`Gene ids higher in ${name} (${ids.length.toLocaleString()})`}</span>
        </span>
        <CopyGeneIds
          ids={ids}
          label={`Copy gene ids higher in ${name}`}
          testId={`eda-viz-copy-gene-ids-${side}`}
        />
      </summary>
      <p
        data-testid={`eda-viz-volcano-genes-${side}`}
        className="px-3 py-2 text-[13px] leading-relaxed text-foreground"
      >
        {listed.map((geneId, index) => {
          const href = geneRecordUrl(geneId, { site, analysisUrl });
          return (
            <span key={geneId}>
              {index > 0 ? ", " : null}
              {href !== null ? (
                <a
                  href={href}
                  target="_blank"
                  rel="noreferrer"
                  className="font-mono text-primary underline-offset-2 hover:underline"
                >
                  {geneId}
                </a>
              ) : (
                <span className="font-mono">{geneId}</span>
              )}
            </span>
          );
        })}
        {hidden > 0 ? (
          <span className="text-foreground/75">{` and ${hidden.toLocaleString()} more`}</span>
        ) : null}
      </p>
    </details>
  );
}

/** Copies every selected gene id, comma separated. The label flips to a
 * check for a moment so the click answers itself. */
function CopyGeneIds({
  ids,
  label,
  testId,
}: {
  ids: readonly string[];
  label: string;
  testId: string;
}) {
  const [copied, setCopied] = useState(false);
  const copy = (event: React.MouseEvent) => {
    // A summary click toggles the disclosure; copying must not.
    event.preventDefault();
    event.stopPropagation();
    void navigator.clipboard.writeText(ids.join(", "));
    setCopied(true);
    window.setTimeout(() => {
      setCopied(false);
    }, 1500);
  };
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-xs"
      aria-label={label}
      data-testid={testId}
      onClick={copy}
    >
      {copied ? (
        <Check className="size-3.5" aria-hidden />
      ) : (
        <Copy className="size-3.5" aria-hidden />
      )}
    </Button>
  );
}

/** One scatter series in volcano coordinates. Points without a finite positive p-value are omitted. */
export function scatterSeries(data: EdaViz): EdaScatterSeries {
  const x: number[] = [];
  const y: number[] = [];
  const pointIds: string[] = [];
  for (const point of data.points) {
    const pValue = point.pValue;
    if (pValue === null || !Number.isFinite(pValue) || pValue <= 0) continue;
    x.push(point.effectSize);
    y.push(-Math.log10(pValue));
    pointIds.push(point.pointId);
  }
  return { name: "Genes", x, y, pointIds };
}

/** Summary readouts and gene-ID disclosures rendered below a plot caption. */
export function VizReadouts({
  data,
  thresholds,
  analysisUrl,
  siteId,
}: {
  data: EdaViz;
  thresholds: VolcanoThresholds;
  analysisUrl: string | null;
  siteId: string | null;
}) {
  if (data.points.length === 0 && data.artifactId == null) return null;
  switch (data.chart) {
    case "volcano":
      return (
        <VolcanoReadouts
          data={data}
          thresholds={thresholds}
          analysisUrl={analysisUrl}
          siteId={siteId}
        />
      );
    case "scatter":
      return data.points.length === 0 ? null : (
        <p
          data-testid="eda-viz-scatter-count"
          className="mt-1 text-xs text-foreground/75"
        >
          {`${scatterSeries(data).x.length.toLocaleString()} of ${data.totalPoints.toLocaleString()} points plotted`}
        </p>
      );
    case "histogram":
    case "bar":
    case "boxplot":
      return null;
  }
}

function VolcanoReadouts({
  data,
  thresholds,
  analysisUrl,
  siteId,
}: {
  data: EdaViz;
  thresholds: VolcanoThresholds;
  analysisUrl: string | null;
  siteId: string | null;
}) {
  const queryClient = useContext(QueryClientContext);
  const sites =
    queryClient?.getQueryData<SiteResponse[]>(sitesOptions().queryKey) ?? [];
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const activeSite =
    sites.length > 0 ? resolveSite(sites, origin, siteId ?? selectedSite) : null;
  const genes = selectedGenes(data, thresholds);
  const loadedIds = data.points.length > 0 || data.artifactId == null;
  const upCount = loadedIds ? genes.up.length : (data.retainedUpCount ?? 0);
  const downCount = loadedIds ? genes.down.length : (data.retainedDownCount ?? 0);
  const count = loadedIds ? genes.selected.length : upCount + downCount;

  return (
    <>
      <p
        data-testid="eda-viz-volcano-selection"
        className="mt-1.5 text-xs text-foreground/75"
      >
        {`${count.toLocaleString()} ${count === 1 ? "gene" : "genes"} selected at these thresholds: ${sideCounts(data.comparison, thresholds.direction, { up: upCount, down: downCount })}`}
      </p>
      {VOLCANO_SIDES.map((side) => (
        <GeneIdsDisclosure
          key={side.key}
          ids={genes[side.key]}
          side={side.key}
          name={groupName(data.comparison, side.group)}
          site={activeSite}
          analysisUrl={analysisUrl}
        />
      ))}
    </>
  );
}
