"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { EdaViz } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { edaViz } from "@/features/eda/api";
import { vizArtifactOptions } from "@/lib/api/edaVizArtifact";
import { toUserMessage } from "@/lib/api/errors";
import { comparisonLine } from "@/lib/eda/comparison";
import { useEdaStore } from "@/state/eda";

import { CellShell } from "./CellShell";
import { ScatterPanel } from "./ScatterPanel";
import { VolcanoPanel } from "./VolcanoPanel";

const VIZ_FAILED = "Could not read the comparison's plot";

export interface VizCellProps {
  siteId: string;
  conversationId: string;
}

/** The chart the analysis produced most recently. */
function latestViz(viz: Record<string, EdaViz>): EdaViz | null {
  const charts = Object.keys(viz);
  const last = charts[charts.length - 1];
  return last === undefined ? null : (viz[last] ?? null);
}

function comparisonTabLabel(entry: EdaViz, index: number): string {
  if (entry.comparison != null) {
    return `${entry.comparison.groupB.join(", ")} vs ${entry.comparison.groupA.join(", ")}`;
  }
  return `Comparison ${index + 1}`;
}

function ArtifactHydrator({
  entry,
  artifactId,
}: {
  entry: EdaViz;
  artifactId: string;
}) {
  const query = useQuery(vizArtifactOptions(artifactId, null));
  const [syncedId, setSyncedId] = useState<string | null>(null);
  if (query.data !== undefined && syncedId !== artifactId) {
    setSyncedId(artifactId);
    const hydrated: EdaViz = {
      ...entry,
      points: query.data.points,
      retainedUpIds: query.data.retainedUpIds,
      retainedDownIds: query.data.retainedDownIds,
    };
    queueMicrotask(() => {
      useEdaStore.getState().applyViz(hydrated);
    });
  }
  if (query.isError) {
    return (
      <p data-testid="eda-viz-error" className="text-xs text-destructive">
        {toUserMessage(query.error, VIZ_FAILED)}
      </p>
    );
  }
  return (
    <div data-testid="eda-viz-loading" className="flex justify-center py-6">
      <Spinner className="size-4" />
    </div>
  );
}

/** The figure of the comparison the analysis holds, read from the site on every
 * mount so an edit made on the site shows. */
export function VizCell({ siteId, conversationId }: VizCellProps) {
  const viz = useEdaStore((s) => s.viz);
  const vizHistory = useEdaStore((s) => s.vizHistory);
  const activeVizIndex = useEdaStore((s) => s.activeVizIndex);
  const selectViz = useEdaStore((s) => s.selectViz);
  const binding = useEdaStore((s) => s.binding);
  const analysis = useEdaStore((s) => s.analysis);
  const revision = analysis?.revision ?? null;
  const activeEntry =
    vizHistory.length > 0
      ? (vizHistory[activeVizIndex] ?? vizHistory[vizHistory.length - 1] ?? null)
      : null;
  const datasetId = binding?.datasetId ?? analysis?.datasetId ?? "";
  const analysisId = binding?.analysisId ?? analysis?.analysisId ?? "";

  const volcano = useQuery({
    queryKey: ["eda", "viz", conversationId, analysisId, revision] as const,
    queryFn: async (): Promise<EdaViz> => {
      const response = await edaViz({ siteId, conversationId, chart: "volcano" });
      const part: EdaViz = { datasetId, analysisId, ...response };
      useEdaStore.getState().applyViz(part);
      return part;
    },
    enabled: datasetId !== "" && analysisId !== "",
    retry: false,
    staleTime: 0,
    meta: { shownInline: true },
  });
  const current = activeEntry ?? latestViz(viz) ?? volcano.data ?? null;

  const switcher =
    vizHistory.length > 1 ? (
      <div data-testid="eda-viz-switcher" className="flex flex-wrap items-center gap-1">
        {vizHistory.map((entry, index) => (
          <Button
            key={`${index}-${entry.artifactId ?? entry.caption ?? entry.chart}`}
            type="button"
            size="xs"
            variant={index === activeVizIndex ? "secondary" : "ghost"}
            aria-pressed={index === activeVizIndex}
            data-testid={`eda-viz-tab-${index}`}
            onClick={() => selectViz(index)}
            className="max-w-60 truncate text-xs"
          >
            {comparisonTabLabel(entry, index)}
          </Button>
        ))}
      </div>
    ) : null;

  return (
    <CellShell
      title="Figure"
      subtitle={current?.comparison != null ? comparisonLine(current.comparison) : null}
      action={switcher}
      testId="eda-viz-cell"
    >
      <VizBody
        payload={current}
        error={volcano.error}
        isFetching={volcano.isFetching}
      />
    </CellShell>
  );
}

function VizBody({
  payload,
  error,
  isFetching,
}: {
  payload: EdaViz | null;
  error: unknown;
  isFetching: boolean;
}) {
  if (error != null) {
    return (
      <p data-testid="eda-viz-error" className="text-xs text-destructive">
        {toUserMessage(error, VIZ_FAILED)}
      </p>
    );
  }
  if (payload === null) {
    return isFetching ? (
      <div data-testid="eda-viz-loading" className="flex justify-center py-4">
        <Spinner className="size-4" />
      </div>
    ) : null;
  }
  if (payload.artifactId != null && payload.points.length === 0) {
    return <ArtifactHydrator entry={payload} artifactId={payload.artifactId} />;
  }
  switch (payload.chart) {
    case "volcano":
      return <VolcanoPanel payload={payload} />;
    case "scatter":
      return <ScatterPanel payload={payload} />;
    case "histogram":
    case "bar":
    case "boxplot":
      return <UnsupportedChartNotice chart={payload.chart} />;
  }
}

function UnsupportedChartNotice({ chart }: { chart: string }) {
  return (
    <p data-testid="eda-viz-unsupported-chart" className="text-xs text-foreground/75">
      {`${chart} plots are not available from this comparison, which returns one point per gene.`}
    </p>
  );
}
