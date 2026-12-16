"use client";

import type { EdaPcaPart } from "@strategist/shared";
import { edaPcaPartSchema } from "@strategist/shared/generated/zod/edaPcaPartSchema";

import { Figure } from "@/features/conversation/thread/Figure";
import { ScatterChart } from "@/lib/components/charts/ScatterChart";
import type { EdaAxisLabel } from "@/lib/components/charts/types";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { StalePartNotice } from "../StalePartNotice";
import { isCurrentWire } from "../currentWire";
import { studyNameFor } from "./analysisStateParts";
import { figureNumberFor } from "./figureNumbers";
import { plotCaption } from "./plotCaptions";
import { hasOwningTask } from "./taskFigures";

const PCA_HEIGHT = 320;

export function DataEdaPca({
  data,
  inlineForTask = false,
}: {
  data: unknown;
  inlineForTask?: boolean;
}) {
  const chat = useChatHelpers();
  const part = isCurrentWire(edaPcaPartSchema, data) ? data : null;
  const [xAxis, yAxis] = part?.axes ?? [];
  if (part === null || xAxis === undefined || yAxis === undefined) {
    return inlineForTask ? null : <StalePartNotice subject="A plot" />;
  }
  if (!inlineForTask && hasOwningTask(chat.messages, part.taskId)) {
    return null;
  }
  return <PcaFigure data={part} xAxis={xAxis} yAxis={yAxis} />;
}

interface PcaFigureProps {
  data: EdaPcaPart;
  xAxis: EdaAxisLabel;
  yAxis: EdaAxisLabel;
}

function PcaFigure({ data, xAxis, yAxis }: PcaFigureProps) {
  const chat = useChatHelpers();
  const study = studyNameFor(chat.messages, data.analysisId);
  const counts = `${data.sampleCount.toLocaleString()} ${data.sampleCount === 1 ? "sample" : "samples"}, ${data.groupCount.toLocaleString()} ${data.groupCount === 1 ? "group" : "groups"}`;

  return (
    <Figure
      testId="data-eda-pca"
      title="Principal component analysis"
      caption={plotCaption(data.caption ?? "", study, counts)}
      exhibit={{ kind: "figure", number: figureNumberFor(chat.messages, data) }}
    >
      <div className="overflow-hidden rounded-md border border-border/60 bg-background">
        <div className="flex flex-wrap items-center justify-between gap-2 bg-muted/40 px-3 py-1.5">
          <span className="text-xs font-medium text-foreground/75">
            {`${xAxis.displayName} vs ${yAxis.displayName}`}
          </span>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80 tabular-nums">
            {counts}
          </span>
        </div>
        <div className="p-3">
          <ScatterChart
            series={data.series.map((group) => ({
              name: group.label,
              x: group.x,
              y: group.y,
              pointIds: group.sampleIds,
            }))}
            xAxis={xAxis}
            yAxis={yAxis}
            height={PCA_HEIGHT}
            testId="eda-pca-scatter"
          />
        </div>
      </div>
    </Figure>
  );
}
