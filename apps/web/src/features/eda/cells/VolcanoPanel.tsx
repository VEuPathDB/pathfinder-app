"use client";

import { useContext, useState } from "react";
import { QueryClientContext } from "@tanstack/react-query";
import { Check, Copy } from "lucide-react";
import type { EdaViz, SiteResponse } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import { sitesOptions } from "@/lib/api/sites";
import { VolcanoChart } from "@/lib/components/charts/VolcanoChart";
import { groupName, sideCounts, volcanoCutSentence } from "@/lib/eda/comparison";
import { selectedGenes } from "@/lib/eda/volcanoSelection";
import { resolveSite } from "@/lib/sites/currentSite";
import { geneRecordUrl } from "@/lib/sites/siteAppUrl";
import { useEdaStore } from "@/state/eda";
import { useSessionStore } from "@/state/useSessionStore";

import {
  formatEffectSize,
  formatPValue,
  pointsById,
  READOUT_LIMIT,
} from "./vizReadout";

const CHART_HEIGHT = 320;
type SideFilter = "all" | "up" | "down";

export function VolcanoPanel({ payload }: { payload: EdaViz }) {
  const thresholds = useEdaStore((s) => s.volcanoThresholds);
  const analysisUrl = useEdaStore((s) => s.analysis?.analysisUrl ?? null);
  const siteId = useEdaStore((s) => s.analysis?.siteId ?? null);
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const queryClient = useContext(QueryClientContext);
  const sites =
    queryClient?.getQueryData<SiteResponse[]>(sitesOptions().queryKey) ?? [];
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const activeSite =
    sites.length > 0 ? resolveSite(sites, origin, siteId ?? selectedSite) : null;

  const [sideFilter, setSideFilter] = useState<SideFilter>("all");
  const [copied, setCopied] = useState(false);

  const points = payload.points;
  const genes = selectedGenes(payload, thresholds);
  const selected = genes.selected;
  const filtered =
    sideFilter === "up" ? genes.up : sideFilter === "down" ? genes.down : selected;
  const byId = pointsById(points);
  const listed = filtered.slice(0, READOUT_LIMIT);
  const groupB = groupName(payload.comparison, "B");
  const groupA = groupName(payload.comparison, "A");

  const copyIds = () => {
    void navigator.clipboard.writeText(filtered.join(", "));
    setCopied(true);
    window.setTimeout(() => {
      setCopied(false);
    }, 1500);
  };

  return (
    <div className="space-y-3">
      <p data-testid="eda-volcano-cut" className="text-xs text-foreground/75">
        {volcanoCutSentence(thresholds, payload.comparison)}
      </p>
      <div className="flex flex-col gap-4 lg:flex-row">
        <div className="min-w-0 flex-1 rounded-md border border-border/60 bg-background p-3">
          <VolcanoChart
            points={points}
            thresholds={thresholds}
            effectSizeLabel={payload.effectSizeLabel}
            comparison={payload.comparison}
            height={CHART_HEIGHT}
            testId="eda-viz-volcano"
          />
        </div>
        <div className="w-full shrink-0 space-y-2.5 lg:w-96">
          <p data-testid="eda-volcano-selection" className="text-xs text-foreground/75">
            {`${selected.length.toLocaleString()} ${selected.length === 1 ? "gene" : "genes"} selected (${sideCounts(payload.comparison, thresholds.direction, { up: genes.up.length, down: genes.down.length })}), ${payload.retainedPoints.toLocaleString()} of ${payload.totalPoints.toLocaleString()} retained by the comparison`}
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1">
              {(
                [
                  { id: "all", label: `All (${selected.length.toLocaleString()})` },
                  ...(thresholds.direction !== "downOnly"
                    ? [
                        {
                          id: "up" as const,
                          label: `Higher in ${groupB} (${genes.up.length.toLocaleString()})`,
                        },
                      ]
                    : []),
                  ...(thresholds.direction !== "upOnly"
                    ? [
                        {
                          id: "down" as const,
                          label: `Higher in ${groupA} (${genes.down.length.toLocaleString()})`,
                        },
                      ]
                    : []),
                ] as const
              ).map((tab) => (
                <Button
                  key={tab.id}
                  type="button"
                  size="xs"
                  variant={sideFilter === tab.id ? "secondary" : "ghost"}
                  aria-pressed={sideFilter === tab.id}
                  onClick={() => setSideFilter(tab.id)}
                  className="max-w-44 truncate text-xs"
                >
                  {tab.label}
                </Button>
              ))}
            </div>
            <Button
              type="button"
              size="xs"
              variant="outline"
              aria-label="Copy selected gene ids"
              data-testid="eda-volcano-copy"
              disabled={filtered.length === 0}
              onClick={copyIds}
              className="gap-1.5 text-xs"
            >
              {copied ? (
                <Check className="size-3.5" aria-hidden />
              ) : (
                <Copy className="size-3.5" aria-hidden />
              )}
              <span>{copied ? "Copied" : "Copy IDs"}</span>
            </Button>
          </div>
          <div className="overflow-hidden rounded-md border border-border/60 bg-background">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-b border-border/50 bg-muted/40 text-xs text-foreground/75">
                <tr>
                  <th className="px-2.5 py-1.5 font-medium">Gene</th>
                  <th className="px-2.5 py-1.5 text-right font-medium">Effect</th>
                  <th className="px-2.5 py-1.5 text-right font-medium">
                    {thresholds.useAdjustedPValue === true ? "adj. p" : "p"}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50 tabular-nums">
                {listed.map((pointId) => {
                  const point = byId.get(pointId);
                  const href = geneRecordUrl(pointId, {
                    site: activeSite,
                    analysisUrl,
                  });
                  return (
                    <tr key={pointId} data-testid={`eda-volcano-gene-${pointId}`}>
                      <td className="px-2.5 py-1.5 font-mono">
                        {href !== null ? (
                          <a
                            href={href}
                            target="_blank"
                            rel="noreferrer"
                            className="text-primary underline-offset-2 hover:underline"
                          >
                            {pointId}
                          </a>
                        ) : (
                          pointId
                        )}
                      </td>
                      <td className="px-2.5 py-1.5 text-right">
                        {point === undefined ? "" : formatEffectSize(point.effectSize)}
                      </td>
                      <td className="px-2.5 py-1.5 text-right">
                        {point === undefined
                          ? ""
                          : formatPValue(
                              thresholds.useAdjustedPValue === true
                                ? (point.adjustedPValue ?? null)
                                : point.pValue,
                            )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {filtered.length > READOUT_LIMIT ? (
            <p
              data-testid="eda-volcano-readout-cap"
              className="text-xs text-foreground/75"
            >
              {`The first ${READOUT_LIMIT.toLocaleString()} of ${filtered.length.toLocaleString()} selected genes are listed.`}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
