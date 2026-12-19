"use client";

import type { ReactElement } from "react";
import type { GenomeFeature } from "@strategist/shared/generated/types/GenomeFeature";
import type { GenomeRegion } from "@strategist/shared/generated/types/GenomeRegion";
import type { GenomeSequence } from "@strategist/shared/generated/types/GenomeSequence";

import { cn } from "@/lib/utils/cn";

export function GenomeSequenceRow({
  sequence,
  selectedFeatureId,
  onSelectFeature,
  onSelectCluster,
}: {
  sequence: GenomeSequence;
  selectedFeatureId: string | null;
  onSelectFeature: (feature: GenomeFeature) => void;
  onSelectCluster: (sequence: GenomeSequence, region: GenomeRegion) => void;
}): ReactElement {
  return (
    <tr
      data-testid={`genome-chr-${sequence.chromosome}`}
      className="even:bg-muted/10 hover:bg-muted/25"
    >
      <td className="px-3 py-2 align-middle whitespace-nowrap">
        {sequence.url != null && sequence.url !== "" ? (
          <a
            href={sequence.url}
            target="_blank"
            rel="noreferrer"
            className="font-medium text-primary underline-offset-2 hover:underline"
          >
            {sequence.sourceId}
          </a>
        ) : (
          sequence.sourceId
        )}
      </td>
      <td className="px-3 py-2 align-middle text-muted-foreground italic">
        {sequence.organism || "-"}
      </td>
      <td className="px-3 py-2 align-middle whitespace-nowrap tabular-nums">
        {sequence.chromosome}
      </td>
      <td className="px-3 py-2 text-right align-middle font-medium whitespace-nowrap tabular-nums">
        {sequence.featureCount.toLocaleString()}
      </td>
      <td className="px-3 py-2 text-right align-middle text-muted-foreground whitespace-nowrap tabular-nums">
        {sequence.length.toLocaleString()}
      </td>
      <td className="px-3 py-2 align-middle">
        <div className="relative h-6 w-full overflow-visible">
          <div
            aria-hidden
            title={`${sequence.sourceId}, length: ${sequence.length.toLocaleString()} bp`}
            style={{ width: `max(${sequence.percentLength}%, 2px)` }}
            className="absolute top-[9.5px] h-[5px] rounded-xs bg-muted-foreground"
          />
          {sequence.regions.map((region) => {
            const isCluster = region.featureCount > 1;
            const single = region.features[0];
            const active =
              !isCluster &&
              selectedFeatureId !== null &&
              selectedFeatureId === single?.sourceId;
            return (
              <button
                key={region.id}
                type="button"
                onClick={() => {
                  if (isCluster) {
                    onSelectCluster(sequence, region);
                  } else if (single !== undefined) {
                    onSelectFeature(single);
                  }
                }}
                title={
                  isCluster
                    ? `${region.start.toLocaleString()}-${region.end.toLocaleString()} (${region.featureCount} genes). Click to inspect region.`
                    : `${single?.sourceId ?? ""}: ${region.start.toLocaleString()}-${region.end.toLocaleString()}${single?.description != null && single.description !== "" ? ` - ${single.description}` : ""}`
                }
                aria-label={
                  isCluster
                    ? `${region.featureCount} genes in ${sequence.chromosome}:${region.start}-${region.end}`
                    : `${single?.sourceId ?? sequence.chromosome} (${region.start}-${region.end})`
                }
                style={{
                  left: `${Math.max(0, Math.min(99.5, region.percentStart))}%`,
                  width: `max(${region.percentLength}%, 3px)`,
                }}
                className={cn(
                  "absolute h-[8px] border-l border-background transition-transform hover:z-10 hover:scale-y-125",
                  region.isForward ? "top-0" : "bottom-0",
                  region.isForward
                    ? isCluster
                      ? "bg-[#93C5FD]"
                      : "bg-[#2563EB]"
                    : isCluster
                      ? "bg-[#FCA5A5]"
                      : "bg-[#DC2626]",
                  active && "z-10 ring-1 ring-foreground",
                )}
              />
            );
          })}
        </div>
      </td>
    </tr>
  );
}
