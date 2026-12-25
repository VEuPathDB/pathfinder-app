"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Dna, ExternalLink } from "lucide-react";
import { useState, type ReactElement } from "react";
import type { GenomeFeature } from "@strategist/shared/generated/types/GenomeFeature";
import type { GenomeRegion } from "@strategist/shared/generated/types/GenomeRegion";
import type { GenomeSequence } from "@strategist/shared/generated/types/GenomeSequence";
import { getStepGenomeViewQueryOptions } from "@strategist/shared/generated/hooks/useGetStepGenomeView";

import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";

import { GenomeRegionDialog } from "./GenomeRegionDialog";
import { GenomeSequenceRow } from "./GenomeSequenceRow";
import {
  GenomeViewError,
  GenomeViewLimit,
  GenomeViewLoading,
  GenomeViewPager,
  GenomeViewUnsupported,
} from "./GenomeViewParts";

type SortCol = "sourceId" | "organism" | "chromosome" | "featureCount" | "length";

const PAGINATE_AFTER = 100;
const GENOME_PAGE_SIZE = 50;

function compareSequences(
  a: GenomeSequence,
  b: GenomeSequence,
  col: SortCol,
  dir: "asc" | "desc",
): number {
  const mul = dir === "asc" ? 1 : -1;
  if (col === "featureCount" || col === "length") {
    return (a[col] - b[col]) * mul;
  }
  return a[col].localeCompare(b[col], undefined, { numeric: true }) * mul;
}

export function GenomeViewTab({
  conversationId,
  siteId,
  stepId,
}: {
  conversationId: string;
  siteId: string;
  stepId: number | null;
}): ReactElement {
  const [sortCol, setSortCol] = useState<SortCol>("featureCount");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [showEmpty, setShowEmpty] = useState(false);
  const [page, setPage] = useState(0);
  const [prevStepId, setPrevStepId] = useState(stepId);
  const [selectedFeature, setSelectedFeature] = useState<GenomeFeature | null>(null);
  const [activeCluster, setActiveCluster] = useState<{
    sequence: GenomeSequence;
    region: GenomeRegion;
  } | null>(null);

  if (prevStepId !== stepId) {
    setPrevStepId(stepId);
    setPage(0);
    setSelectedFeature(null);
    setActiveCluster(null);
  }

  const query = useQuery({
    ...getStepGenomeViewQueryOptions(conversationId, {
      ...(stepId !== null && { step: stepId }),
    }),
    meta: { shownInline: true },
  });

  function toggleSort(col: SortCol) {
    setPage(0);
    if (sortCol === col) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortCol(col);
      setSortDir(col === "featureCount" || col === "length" ? "desc" : "asc");
    }
  }

  function sortIcon(col: SortCol) {
    if (sortCol !== col) return null;
    return sortDir === "asc" ? (
      <ArrowUp className="size-3 shrink-0" aria-hidden />
    ) : (
      <ArrowDown className="size-3 shrink-0" aria-hidden />
    );
  }

  if (query.isPending) return <GenomeViewLoading />;
  if (query.isError) return <GenomeViewError onRetry={() => void query.refetch()} />;

  const data = query.data;
  if (!data.supported) {
    return <GenomeViewUnsupported reason={data.unsupportedReason} />;
  }
  if (data.displayLimitExceeded === true) {
    return (
      <GenomeViewLimit
        totalRecords={data.totalRecords}
        wdkUrl={data.wdkUrl}
        siteId={siteId}
      />
    );
  }

  const allSequences = data.sequences ?? [];
  const filtered = showEmpty
    ? allSequences
    : allSequences.filter((seq) => seq.featureCount > 0);
  const rows = [...filtered].sort((a, b) => compareSequences(a, b, sortCol, sortDir));
  const paginated = rows.length > PAGINATE_AFTER;
  const pageCount = paginated ? Math.ceil(rows.length / GENOME_PAGE_SIZE) : 1;
  const currentPage = Math.min(page, Math.max(0, pageCount - 1));
  const visibleRows = paginated
    ? rows.slice(currentPage * GENOME_PAGE_SIZE, (currentPage + 1) * GENOME_PAGE_SIZE)
    : rows;
  const nonEmptyCount = allSequences.filter((seq) => seq.featureCount > 0).length;

  const sortHeader = (col: SortCol, label: string, alignRight = false) => (
    <button
      type="button"
      onClick={() => toggleSort(col)}
      className={
        alignRight
          ? "inline-flex items-center justify-end gap-1 whitespace-nowrap"
          : "inline-flex items-center gap-1 whitespace-nowrap"
      }
    >
      <span>{label}</span>
      {sortIcon(col)}
    </button>
  );

  return (
    <div data-testid="genome-view-tab" className="flex min-h-0 flex-1 flex-col bg-card">
      <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-y border-border/70 bg-muted/20 px-4 py-2 text-xs">
        <div className="flex min-w-0 items-center gap-2">
          <Dna className="size-4 shrink-0 text-primary" aria-hidden />
          <h2 className="truncate text-sm font-semibold text-foreground">
            {data.stepName}
          </h2>
          <span className="rounded-full bg-muted px-2 py-0.5 font-medium text-foreground/85 tabular-nums">
            {`${data.mappedLoci.toLocaleString()} mapped across ${nonEmptyCount} sequences`}
          </span>
        </div>

        <div className="flex items-center gap-3 text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="inline-block h-2 w-5 bg-[#2563EB]" />
            <span>Forward (+)</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="inline-block h-2 w-5 bg-[#DC2626]" />
            <span>Reverse (-)</span>
          </span>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-1.5 text-muted-foreground">
          <input
            type="checkbox"
            checked={showEmpty}
            onChange={(event) => {
              setPage(0);
              setShowEmpty(event.target.checked);
            }}
            className="size-3.5 accent-primary"
          />
          <span>Show empty chromosomes</span>
        </label>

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

      {selectedFeature !== null && (
        <div
          data-testid="genome-locus-detail"
          className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-border/70 bg-muted/30 px-4 py-2 text-xs"
        >
          {selectedFeature.url != null && selectedFeature.url !== "" ? (
            <a
              href={selectedFeature.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-semibold text-primary underline-offset-2 hover:underline"
            >
              <span>{selectedFeature.sourceId}</span>
              <ExternalLink className="size-3" aria-hidden />
            </a>
          ) : (
            <span className="font-semibold text-foreground">
              {selectedFeature.sourceId}
            </span>
          )}
          <span className="text-muted-foreground tabular-nums">
            {`${selectedFeature.sequenceId}:${selectedFeature.start.toLocaleString()}-${selectedFeature.end.toLocaleString()} (${selectedFeature.isForward ? "+" : "-"})`}
          </span>
          {selectedFeature.description !== "" && (
            <span className="truncate text-foreground/85">
              {selectedFeature.description}
            </span>
          )}
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="sticky top-0 z-10 border-b border-border bg-muted/95 text-foreground/85 backdrop-blur">
            <tr>
              <th className="w-[12%] px-3 py-2 font-semibold whitespace-nowrap">
                {sortHeader("sourceId", "Sequence")}
              </th>
              <th className="w-[14%] px-3 py-2 font-semibold whitespace-nowrap">
                {sortHeader("organism", "Organism")}
              </th>
              <th className="w-[6%] px-3 py-2 font-semibold whitespace-nowrap">
                {sortHeader("chromosome", "Chr")}
              </th>
              <th className="w-[6%] px-3 py-2 text-right font-semibold whitespace-nowrap">
                {sortHeader("featureCount", "#Genes", true)}
              </th>
              <th className="w-[8%] px-3 py-2 text-right font-semibold whitespace-nowrap">
                {sortHeader("length", "Length", true)}
              </th>
              <th className="w-[54%] px-3 py-2 font-semibold whitespace-nowrap">
                Gene Locations
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60">
            {visibleRows.map((seq) => (
              <GenomeSequenceRow
                key={`${seq.organism}:${seq.sourceId}`}
                sequence={seq}
                selectedFeatureId={selectedFeature?.sourceId ?? null}
                onSelectFeature={setSelectedFeature}
                onSelectCluster={(sequence, region) =>
                  setActiveCluster({ sequence, region })
                }
              />
            ))}
          </tbody>
        </table>
      </div>

      {paginated && (
        <GenomeViewPager
          currentPage={currentPage}
          pageSize={GENOME_PAGE_SIZE}
          pageCount={pageCount}
          totalRows={rows.length}
          onPageChange={setPage}
        />
      )}

      <GenomeRegionDialog
        sequence={activeCluster?.sequence ?? null}
        region={activeCluster?.region ?? null}
        open={activeCluster !== null}
        onOpenChange={(open) => {
          if (!open) setActiveCluster(null);
        }}
      />
    </div>
  );
}
