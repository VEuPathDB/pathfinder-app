"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState, type ReactElement } from "react";

import { Button } from "@/components/ui/button";

const GRID_COLUMNS = 4;
const ROWS_PER_PAGE = 10;
const GRID_PAGE_SIZE = ROWS_PER_PAGE * GRID_COLUMNS;

export function GeneIdGrid({
  records,
}: {
  records: readonly { recordId: string; url: string }[];
}): ReactElement {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(records.length / GRID_PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const shown = records.slice(current * GRID_PAGE_SIZE, (current + 1) * GRID_PAGE_SIZE);
  const first = current * GRID_PAGE_SIZE + 1;
  const last = Math.min((current + 1) * GRID_PAGE_SIZE, records.length);

  return (
    <div>
      <div className="rounded-md border border-border/60 bg-background">
        <div className="rounded-t-md bg-muted/40 px-3 py-1.5 text-xs font-medium text-foreground/75">
          Genes
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 px-3 py-2 text-sm sm:grid-cols-3 md:grid-cols-4">
          {shown.map((record) => (
            <div key={record.recordId} className="truncate">
              <a
                href={record.url}
                target="_blank"
                rel="noreferrer"
                className="whitespace-nowrap text-primary underline-offset-2 hover:underline"
              >
                {record.recordId}
              </a>
            </div>
          ))}
        </div>
      </div>
      {pages > 1 && (
        <div
          data-testid="listed-pager"
          className="mt-1 flex items-center justify-end gap-1 text-xs text-muted-foreground"
        >
          <span className="tabular-nums">
            {`${first.toLocaleString()}-${last.toLocaleString()} of ${records.length.toLocaleString()}`}
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label="Previous page"
            onClick={() => setPage(current - 1)}
            disabled={current === 0}
          >
            <ChevronLeft className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label="Next page"
            onClick={() => setPage(current + 1)}
            disabled={current >= pages - 1}
          >
            <ChevronRight className="size-3.5" aria-hidden />
          </Button>
        </div>
      )}
    </div>
  );
}
