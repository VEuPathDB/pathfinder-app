"use client";

import { ChevronRight } from "lucide-react";
import type { EdaDistributionSeries, EdaSubsetPreview } from "@strategist/shared";

import { HistogramChart } from "@/lib/components/charts/HistogramChart";
import { Figure } from "@/features/conversation/thread/Figure";

import { safeTrim } from "@/lib/utils/safeTrim";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { studyNameFor } from "./analysisStateParts";
import { entityCountCaption } from "./entityCounts";
import { figureNumberFor } from "./figureNumbers";
import { plotCaption } from "./plotCaptions";

// The chart's grid reserves 64px for its axes, so the plot area is the
// height minus that; 220 matches the collapsed volcano.
const HISTOGRAM_HEIGHT = 220;
const READOUT = "text-xs text-foreground/75";
const MULTIVALUED_NOTE =
  "one record can carry several values, so these counts do not add up to the subset size";

function distributionTitle(
  series: EdaDistributionSeries,
  entityCounts: EdaSubsetPreview["entityCounts"],
): string {
  const display = safeTrim(series.variableDisplayName);
  const raw = display.length > 0 ? display : safeTrim(series.variableId);
  if (/[A-Z]/.test(raw)) return raw;
  const cleaned = raw.replace(/_/g, " ").replace(/\s+/g, " ").trim();
  const entity = (entityCounts[0]?.entityDisplayName ?? "").trim();
  if (entity.length > 0 && !cleaned.toLowerCase().startsWith(entity.toLowerCase())) {
    return `${entity} ${cleaned}`;
  }
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function DataEdaSubsetPreview({ data }: { data: EdaSubsetPreview }) {
  const chat = useChatHelpers();
  const note = data.distributionNote ?? "";
  const series = data.distribution;
  const counts = entityCountCaption(data.entityCounts);
  const study = studyNameFor(chat.messages, data.analysisId);
  const title = series !== null ? distributionTitle(series, data.entityCounts) : null;
  const base =
    series !== null
      ? `${counts}, ${series.numVarValues.toLocaleString()} values`
      : counts;

  return (
    <Figure
      testId="data-eda-subset-preview"
      title={title}
      caption={plotCaption(data.caption ?? "", study, base)}
      exhibit={{ kind: "figure", number: figureNumberFor(chat.messages, data) }}
      footer={
        <div className="text-xs">
          {series !== null ? <DistributionReadouts series={series} /> : null}
          {note.length > 0 ? (
            <p data-testid="data-eda-subset-note" className={`mt-1.5 ${READOUT}`}>
              {note}
            </p>
          ) : null}
        </div>
      }
    >
      {series !== null && title !== null ? (
        <Distribution series={series} name={title} />
      ) : null}
    </Figure>
  );
}

function Distribution({
  series,
  name,
}: {
  series: EdaDistributionSeries;
  name: string;
}) {
  return (
    <div className="mt-2 overflow-hidden rounded-md border border-border/60 bg-background p-3">
      <HistogramChart
        series={[{ name, labels: series.labels, values: series.values }]}
        barMode="stack"
        valueLabel="Records"
        height={HISTOGRAM_HEIGHT}
        testId="data-eda-subset-histogram"
        ariaLabel={`${name} distribution over the subset`}
      />
    </div>
  );
}

/** The bin counts behind a disclosure, and the science that changes an
 * interpretation: how many records carry a value, and whether the bars can
 * add up at all. */
function DistributionReadouts({ series }: { series: EdaDistributionSeries }) {
  const missing = series.numMissingCases > 0;
  const coverage = (
    <p data-testid="data-eda-subset-coverage" className={`mt-1.5 ${READOUT}`}>
      {`${String(series.numVarValues)} of ${String(series.subsetSize)} records have a value`}
      {missing ? `, ${String(series.numMissingCases)} missing` : ""}
    </p>
  );

  return (
    <>
      <details className="group mt-2 overflow-hidden rounded-md border border-border/60 bg-background">
        <summary className="flex cursor-pointer items-center gap-1.5 bg-muted/40 px-3 py-1.5 text-xs font-medium text-foreground [&::marker]:content-none">
          <ChevronRight
            className="size-3.5 shrink-0 text-foreground/75 transition-transform group-open:rotate-90"
            aria-hidden
          />
          Bin counts
        </summary>
        <div className="px-3 py-2">
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-foreground tabular-nums">
            {series.labels.map((label, index) => (
              <li key={label} data-testid={`data-eda-subset-bin-${String(index)}`}>
                {`${label} ${(series.values[index] ?? 0).toLocaleString()}`}
              </li>
            ))}
          </ul>
          {missing ? null : coverage}
        </div>
      </details>
      {missing ? coverage : null}
      {series.isMultiValued ? (
        <p data-testid="data-eda-subset-multivalued" className={`mt-1.5 ${READOUT}`}>
          {MULTIVALUED_NOTE}
        </p>
      ) : null}
    </>
  );
}
