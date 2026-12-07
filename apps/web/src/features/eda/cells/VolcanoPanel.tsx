"use client";

import type { EdaViz } from "@strategist/shared";

import { VolcanoChart } from "@/lib/components/charts/VolcanoChart";
import { sideCounts, volcanoCutSentence } from "@/lib/eda/comparison";
import { selectedGenes } from "@/lib/eda/volcanoSelection";
import { useEdaStore } from "@/state/eda";

import {
  formatEffectSize,
  formatPValue,
  pointsById,
  READOUT_LIMIT,
} from "./vizReadout";

const CHART_HEIGHT = 260;

export function VolcanoPanel({ payload }: { payload: EdaViz }) {
  const thresholds = useEdaStore((s) => s.volcanoThresholds);
  const points = payload.points;
  const genes = selectedGenes(payload, thresholds);
  const selected = genes.selected;
  const byId = pointsById(points);
  const listed = selected.slice(0, READOUT_LIMIT);

  return (
    <div className="space-y-3">
      <p data-testid="eda-volcano-cut" className="text-xs text-muted-foreground">
        {volcanoCutSentence(thresholds, payload.comparison)}
      </p>
      <div className="flex flex-col gap-3 lg:flex-row">
        <div className="min-w-0 flex-1">
          <VolcanoChart
            points={points}
            thresholds={thresholds}
            effectSizeLabel={payload.effectSizeLabel}
            comparison={payload.comparison}
            height={CHART_HEIGHT}
            testId="eda-viz-volcano"
          />
        </div>
        <div className="w-full shrink-0 lg:w-80">
          <p
            data-testid="eda-volcano-selection"
            className="text-xs text-muted-foreground"
          >
            {`${selected.length.toLocaleString()} ${selected.length === 1 ? "gene" : "genes"} selected (${sideCounts(payload.comparison, thresholds.direction, { up: genes.up.length, down: genes.down.length })}), ${payload.retainedPoints.toLocaleString()} of ${payload.totalPoints.toLocaleString()} retained by the comparison`}
          </p>
          <table className="mt-2 w-full text-left text-[0.6875rem]">
            <thead className="text-muted-foreground">
              <tr>
                <th className="font-normal">Gene</th>
                <th className="font-normal">Effect</th>
                <th className="font-normal">p</th>
              </tr>
            </thead>
            <tbody>
              {listed.map((pointId) => {
                const point = byId.get(pointId);
                return (
                  <tr key={pointId} data-testid={`eda-volcano-gene-${pointId}`}>
                    <td className="pr-2 font-mono">{pointId}</td>
                    <td className="pr-2">
                      {point === undefined ? "" : formatEffectSize(point.effectSize)}
                    </td>
                    <td>{point === undefined ? "" : formatPValue(point.pValue)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {selected.length > READOUT_LIMIT ? (
            <p
              data-testid="eda-volcano-readout-cap"
              className="mt-1 text-[0.6875rem] text-muted-foreground"
            >
              {`The first ${READOUT_LIMIT.toLocaleString()} of ${selected.length.toLocaleString()} selected genes are listed.`}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
