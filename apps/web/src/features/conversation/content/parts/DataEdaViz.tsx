"use client";

import { useState } from "react";
import { ChevronsDownUp, ChevronsUpDown } from "lucide-react";
import type { UIMessage } from "ai";
import type { EdaViz } from "@strategist/shared";
import { edaVizPartSchema } from "@strategist/shared/generated/zod/edaVizPartSchema";

import { Button } from "@/components/ui/button";
import { Figure } from "@/features/conversation/thread/Figure";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { ScatterChart } from "@/lib/components/charts/ScatterChart";
import { VolcanoChart } from "@/lib/components/charts/VolcanoChart";
import type { VolcanoThresholds } from "@/lib/components/charts/types";
import { comparisonLine, sideCounts } from "@/lib/eda/comparison";
import { useEdaStore, useHydrateEdaPart } from "@/state/eda";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { StalePartNotice } from "../StalePartNotice";
import { isCurrentWire } from "../currentWire";
import { analysisSiteLinkFor, studyNameFor } from "./analysisStateParts";
import { ArtifactPlotFrame, scatterSeries, VizReadouts } from "./DataEdaVizDetails";
import { figureNumberFor } from "./figureNumbers";
import { plotCaption } from "./plotCaptions";
import { hasOwningTask } from "./taskFigures";

const COLLAPSED_HEIGHT = 220;
const EXPANDED_HEIGHT = 480;

function messageVizStats(
  messages: readonly UIMessage[],
  data: EdaViz,
): { count: number; isFirst: boolean } {
  for (const message of messages) {
    const vizParts: EdaViz[] = [];
    for (const part of message.parts) {
      if (part.type !== "data-eda.viz" || !("data" in part)) continue;
      vizParts.push(part.data as EdaViz);
    }
    const index = vizParts.findIndex((item) => item === data);
    if (index >= 0) {
      return { count: vizParts.length, isFirst: index === 0 };
    }
  }
  return { count: 1, isFirst: true };
}

export function DataEdaViz({
  data,
  inlineForTask = false,
}: {
  data: unknown;
  inlineForTask?: boolean;
}) {
  const chat = useChatHelpers();
  if (!isCurrentWire(edaVizPartSchema, data)) {
    return inlineForTask ? null : <StalePartNotice subject="A plot" />;
  }
  if (!inlineForTask && hasOwningTask(chat.messages, data.taskId)) {
    return null;
  }
  return <EdaVizFigure data={data} inlineForTask={inlineForTask} />;
}

function thresholdsOf(data: EdaViz): VolcanoThresholds {
  return {
    effectSizeThreshold: data.effectSizeThreshold ?? 1,
    significanceThreshold: data.significanceThreshold ?? 0.05,
    direction: data.effectDirection ?? "upAndDown",
    useAdjustedPValue: data.useAdjustedPValue === true,
  };
}

function EdaVizFigure({
  data,
  inlineForTask,
}: {
  data: EdaViz;
  inlineForTask: boolean;
}) {
  useHydrateEdaPart({ kind: "viz", data });
  const [hydratedViz, setHydratedViz] = useState<EdaViz | null>(null);
  const storeViz = useEdaStore((s) =>
    data.artifactId == null
      ? undefined
      : s.vizHistory.find((entry) => entry.artifactId === data.artifactId),
  );
  const resolved =
    hydratedViz !== null && hydratedViz.points.length > 0
      ? hydratedViz
      : storeViz !== undefined && storeViz.points.length > 0
        ? storeViz
        : data;
  const thresholds = thresholdsOf(resolved);
  const chat = useChatHelpers();
  const msgStats = messageVizStats(chat.messages, data);
  const secondaryInBatch = !inlineForTask && msgStats.count > 1 && !msgStats.isFirst;
  const [openedBatchPlot, setOpenedBatchPlot] = useState(false);
  const [expanded, setExpanded] = useState(true);
  const plotVisible = !secondaryInBatch || openedBatchPlot;
  const height = expanded ? EXPANDED_HEIGHT : COLLAPSED_HEIGHT;
  const study = studyNameFor(chat.messages, resolved.analysisId);
  const siteLink = analysisSiteLinkFor(chat.messages, resolved.analysisId);
  const upCount =
    resolved.retainedUpIds.length > 0
      ? resolved.retainedUpIds.length
      : (resolved.retainedUpCount ?? 0);
  const downCount =
    resolved.retainedDownIds.length > 0
      ? resolved.retainedDownIds.length
      : (resolved.retainedDownCount ?? 0);
  const retained = `${resolved.retainedPoints.toLocaleString()} of ${resolved.totalPoints.toLocaleString()} genes retained: ${sideCounts(resolved.comparison, resolved.effectDirection ?? "upAndDown", { up: upCount, down: downCount })}`;

  const togglePlot = () => {
    if (!plotVisible) {
      setOpenedBatchPlot(true);
      setExpanded(true);
    } else {
      setExpanded(!expanded);
    }
  };

  return (
    <Figure
      testId="data-eda-viz"
      title={resolved.effectSizeLabel}
      caption={plotCaption(resolved.caption ?? "", study, retained)}
      exhibit={{ kind: "figure", number: figureNumberFor(chat.messages, data) }}
      footer={
        <VizReadouts
          data={resolved}
          thresholds={thresholds}
          analysisUrl={siteLink?.href ?? null}
          siteId={siteLink?.siteId ?? null}
        />
      }
      action={
        siteLink !== null ? (
          <OpenInSiteLink
            href={siteLink.href}
            siteId={siteLink.siteId}
            opens="analysis"
          />
        ) : null
      }
    >
      <div className="overflow-hidden rounded-md border border-border/60 bg-background">
        <div className="flex flex-wrap items-center justify-between gap-2 bg-muted/40 px-3 py-2">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            {resolved.comparison != null ? (
              <p
                data-testid="eda-viz-comparison"
                className="text-xs font-medium text-foreground"
              >
                {comparisonLine(resolved.comparison)}
              </p>
            ) : (
              <span className="text-xs font-medium text-foreground/75">
                {resolved.chart === "volcano" ? "Volcano plot" : "Scatter plot"}
              </span>
            )}
            <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80 tabular-nums">
              {`${resolved.retainedPoints.toLocaleString()} retained`}
            </span>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label={plotVisible && expanded ? "Collapse plot" : "Expand plot"}
            onClick={togglePlot}
          >
            {plotVisible && expanded ? (
              <ChevronsDownUp className="size-3.5" aria-hidden />
            ) : (
              <ChevronsUpDown className="size-3.5" aria-hidden />
            )}
          </Button>
        </div>
        {plotVisible ? (
          <div className="p-3">
            {resolved.artifactId != null && resolved.points.length === 0 ? (
              <ArtifactPlotFrame
                data={resolved}
                artifactId={resolved.artifactId}
                enabled={plotVisible}
                onHydrated={setHydratedViz}
              />
            ) : (
              <VizPlot data={resolved} height={height} thresholds={thresholds} />
            )}
          </div>
        ) : null}
      </div>
    </Figure>
  );
}

interface VizBodyProps {
  data: EdaViz;
  height: number;
  thresholds: VolcanoThresholds;
}

function VizPlot({ data, height, thresholds }: VizBodyProps) {
  if (data.points.length === 0) {
    return (
      <p data-testid="data-eda-viz-empty" className="text-xs text-foreground/75">
        This comparison returned no points.
      </p>
    );
  }
  switch (data.chart) {
    case "volcano":
      return (
        <VolcanoChart
          points={data.points}
          thresholds={thresholds}
          effectSizeLabel={data.effectSizeLabel}
          comparison={data.comparison}
          height={height}
          testId="eda-viz-volcano"
        />
      );
    case "scatter":
      return (
        <ScatterChart
          series={[scatterSeries(data)]}
          xAxis={{ variableId: "effectSize", displayName: data.effectSizeLabel }}
          yAxis={{ variableId: "pValue", displayName: "-log10(p-value)" }}
          height={height}
          testId="eda-viz-scatter"
        />
      );
    case "histogram":
    case "bar":
    case "boxplot":
      return (
        <p
          data-testid="data-eda-viz-unsupported-chart"
          className="text-xs text-foreground/75"
        >
          {`${data.chart} plots are not available from this comparison, which returns one point per gene.`}
        </p>
      );
  }
}
