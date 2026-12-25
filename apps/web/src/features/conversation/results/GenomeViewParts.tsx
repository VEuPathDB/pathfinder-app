"use client";

import { ChevronLeft, ChevronRight, Dna } from "lucide-react";
import type { ReactElement } from "react";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";

export function GenomeViewLoading(): ReactElement {
  return (
    <div className="flex flex-1 items-center justify-center p-8">
      <Spinner className="size-5" />
    </div>
  );
}

export function GenomeViewError({ onRetry }: { onRetry: () => void }): ReactElement {
  return (
    <div
      data-testid="genome-view-error"
      className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center text-sm text-destructive"
    >
      <p className="font-medium">Could not load genome view.</p>
      <Button type="button" variant="outline" size="sm" onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}

export function GenomeViewUnsupported({
  reason,
}: {
  reason: string | null | undefined;
}): ReactElement {
  return (
    <div
      data-testid="genome-view-unsupported"
      className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center"
    >
      <Dna className="size-7 text-muted-foreground" aria-hidden />
      <p className="text-sm font-medium text-foreground">
        Genome view unavailable for this step
      </p>
      <p className="max-w-md text-xs text-muted-foreground">
        {reason ?? "This step's record type does not expose genomic coordinates."}
      </p>
    </div>
  );
}

export function GenomeViewLimit({
  totalRecords,
  wdkUrl,
  siteId,
}: {
  totalRecords: number;
  wdkUrl: string | null | undefined;
  siteId: string;
}): ReactElement {
  return (
    <div
      data-testid="genome-view-limit"
      className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center"
    >
      <Dna className="size-7 text-muted-foreground" aria-hidden />
      <p className="max-w-md text-sm text-foreground">
        {`This step has ${totalRecords.toLocaleString()} records, which exceeds VEuPathDB's Genome View display limit (10,000 IDs).`}
      </p>
      {wdkUrl != null && wdkUrl !== "" && (
        <OpenInSiteLink href={wdkUrl} siteId={siteId} opens="strategy" />
      )}
    </div>
  );
}

export function GenomeViewPager({
  currentPage,
  pageSize,
  pageCount,
  totalRows,
  onPageChange,
}: {
  currentPage: number;
  pageSize: number;
  pageCount: number;
  totalRows: number;
  onPageChange: (page: number) => void;
}): ReactElement {
  const start = currentPage * pageSize + 1;
  const end = Math.min((currentPage + 1) * pageSize, totalRows);
  return (
    <div
      data-testid="genome-view-pager"
      className="flex shrink-0 items-center justify-between border-t border-border/70 bg-card px-4 py-2 text-xs text-muted-foreground"
    >
      <span className="tabular-nums">
        {`${start.toLocaleString()}-${end.toLocaleString()} of ${totalRows.toLocaleString()} sequences`}
      </span>
      <div className="flex items-center gap-1.5">
        <Button
          type="button"
          variant="outline"
          size="xs"
          disabled={currentPage === 0}
          onClick={() => onPageChange(Math.max(0, currentPage - 1))}
        >
          <ChevronLeft className="size-3.5" aria-hidden />
          Prev
        </Button>
        <Button
          type="button"
          variant="outline"
          size="xs"
          disabled={currentPage >= pageCount - 1}
          onClick={() => onPageChange(Math.min(pageCount - 1, currentPage + 1))}
        >
          Next
          <ChevronRight className="size-3.5" aria-hidden />
        </Button>
      </div>
    </div>
  );
}
