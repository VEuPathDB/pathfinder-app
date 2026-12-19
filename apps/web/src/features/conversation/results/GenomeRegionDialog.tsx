"use client";

import { ExternalLink } from "lucide-react";
import type { ReactElement } from "react";
import type { GenomeRegion } from "@strategist/shared/generated/types/GenomeRegion";
import type { GenomeSequence } from "@strategist/shared/generated/types/GenomeSequence";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export function GenomeRegionDialog({
  sequence,
  region,
  open,
  onOpenChange,
}: {
  sequence: GenomeSequence | null;
  region: GenomeRegion | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}): ReactElement {
  const span = region !== null ? Math.max(1, region.end - region.start) : 1;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle className="text-base">
            {sequence !== null && region !== null
              ? `${sequence.chromosome}: ${region.start.toLocaleString()}-${region.end.toLocaleString()}`
              : "Cluster region"}
          </DialogTitle>
          <DialogDescription>
            {region !== null
              ? `${region.featureCount.toLocaleString()} genes on the ${region.isForward ? "forward (+)" : "reverse (-)"} strand`
              : ""}
          </DialogDescription>
        </DialogHeader>
        {region !== null && (
          <div className="space-y-4">
            <div className="rounded-md border border-border/70 bg-muted/20 p-3">
              <div className="mb-1 flex justify-between text-xs text-muted-foreground tabular-nums">
                <span>{`${region.start.toLocaleString()} bp`}</span>
                <span>{`${region.end.toLocaleString()} bp`}</span>
              </div>
              <div className="relative h-6 w-full overflow-visible rounded bg-background/60">
                <div
                  aria-hidden
                  className="absolute inset-x-0 top-[9.5px] h-[5px] rounded-xs bg-muted-foreground"
                />
                {region.features.map((feat) => {
                  const leftPct = Math.max(
                    0,
                    Math.min(99, ((feat.start - region.start) / span) * 100),
                  );
                  const widthPct = Math.max(
                    1.2,
                    ((feat.end - feat.start) / span) * 100,
                  );
                  return (
                    <div
                      key={feat.sourceId}
                      title={`${feat.sourceId}: ${feat.start.toLocaleString()}-${feat.end.toLocaleString()}${feat.description != null && feat.description !== "" ? ` - ${feat.description}` : ""}`}
                      style={{
                        left: `${leftPct}%`,
                        width: `max(${widthPct}%, 3px)`,
                      }}
                      className={
                        feat.isForward
                          ? "absolute top-0 h-[8px] border-l border-background bg-[#2563EB]"
                          : "absolute bottom-0 h-[8px] border-l border-background bg-[#DC2626]"
                      }
                    />
                  );
                })}
              </div>
            </div>

            <div className="max-h-[45vh] overflow-auto rounded-md border border-border/70">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-muted/95 text-foreground/80">
                  <tr className="border-b border-border">
                    <th className="px-3 py-2 font-semibold">Gene</th>
                    <th className="px-3 py-2 font-semibold">Location</th>
                    <th className="px-3 py-2 font-semibold">Description</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {region.features.map((feat) => (
                    <tr key={feat.sourceId} className="hover:bg-muted/30">
                      <td className="px-3 py-2 font-medium whitespace-nowrap">
                        {feat.url != null && feat.url !== "" ? (
                          <a
                            href={feat.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-primary underline-offset-2 hover:underline"
                          >
                            <span>{feat.sourceId}</span>
                            <ExternalLink className="size-3 opacity-70" aria-hidden />
                          </a>
                        ) : (
                          feat.sourceId
                        )}
                      </td>
                      <td className="px-3 py-2 text-muted-foreground whitespace-nowrap tabular-nums">
                        {`${feat.start.toLocaleString()}-${feat.end.toLocaleString()} (${feat.isForward ? "+" : "-"})`}
                      </td>
                      <td className="px-3 py-2 text-foreground/90">
                        {feat.description != null && feat.description !== ""
                          ? feat.description
                          : "-"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
