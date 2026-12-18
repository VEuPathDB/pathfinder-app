"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Table2,
} from "lucide-react";
import { useState, type ReactElement } from "react";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { stepResultsOptions } from "@/lib/api/stepResults";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";

const PAGE_SIZE = 50;

export function GeneResultsTab({
  conversationId,
  siteId,
  stepId,
}: {
  conversationId: string;
  siteId: string;
  stepId: number | null;
}): ReactElement {
  const [offset, setOffset] = useState(0);
  const [sortBy, setSortBy] = useState<string | undefined>(undefined);
  const [sortDir, setSortDir] = useState<"ASC" | "DESC">("ASC");
  const [lastStep, setLastStep] = useState<number | null>(stepId);

  if (lastStep !== stepId) {
    setLastStep(stepId);
    setOffset(0);
    setSortBy(undefined);
    setSortDir("ASC");
  }

  const query = useQuery(
    stepResultsOptions(conversationId, {
      ...(stepId !== null && { step: stepId }),
      offset,
      limit: PAGE_SIZE,
      ...(sortBy !== undefined && { sortBy, sortDir }),
    }),
  );

  function toggleSort(colName: string) {
    setOffset(0);
    if (sortBy === colName) {
      setSortDir(sortDir === "ASC" ? "DESC" : "ASC");
    } else {
      setSortBy(colName);
      setSortDir("ASC");
    }
  }

  if (query.isPending) {
    return (
      <div className="flex flex-1 items-center justify-center p-8">
        <Spinner className="size-5" />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div
        data-testid="gene-results-error"
        className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center text-sm text-destructive"
      >
        <p className="font-medium">Could not load step results.</p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            void query.refetch();
          }}
        >
          Retry
        </Button>
      </div>
    );
  }

  const data = query.data;
  const rows = data.rows;
  const total = data.total;
  const idColumn = data.columns[0]?.name;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = Math.min(offset + rows.length, total);

  return (
    <div
      data-testid="gene-results-tab"
      className="flex min-h-0 flex-1 flex-col bg-card"
    >
      <div className="flex flex-wrap items-center gap-2 border-b border-border/70 px-4 py-2.5">
        <Table2 className="size-4 shrink-0 text-primary" aria-hidden />
        <h2 className="min-w-0 truncate text-sm font-semibold text-foreground">
          {data.stepName}
        </h2>
        <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/85 tabular-nums">
          {total.toLocaleString()} records
        </span>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <a
            href={data.exportCsvUrl}
            className="inline-flex h-7 items-center gap-1 rounded-md border border-border px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-muted"
          >
            <Download className="size-3.5" aria-hidden />
            <span>Download CSV</span>
          </a>
          {data.wdkUrl != null && data.wdkUrl !== "" && (
            <OpenInSiteLink href={data.wdkUrl} siteId={siteId} opens="strategy" />
          )}
        </div>
      </div>

      {rows.length === 0 ? (
        <div className="flex flex-1 items-center justify-center p-8 text-sm text-muted-foreground">
          No records returned for this step.
        </div>
      ) : (
        <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-muted/90 backdrop-blur">
              <tr className="border-b border-border text-foreground/80">
                {data.columns.map((col) => {
                  const isSorted = sortBy === col.name;
                  return (
                    <th
                      key={col.name}
                      scope="col"
                      className="px-3 py-2 font-medium whitespace-nowrap"
                    >
                      {col.isSortable ? (
                        <button
                          type="button"
                          onClick={() => toggleSort(col.name)}
                          className="inline-flex items-center gap-1 hover:text-foreground"
                        >
                          <span>{col.displayName}</span>
                          {isSorted &&
                            (sortDir === "ASC" ? (
                              <ArrowUp className="size-3" aria-hidden />
                            ) : (
                              <ArrowDown className="size-3" aria-hidden />
                            ))}
                        </button>
                      ) : (
                        col.displayName
                      )}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {rows.map((row) => (
                <tr key={row.id} className="hover:bg-muted/30">
                  {data.columns.map((col) => {
                    const value = row.cells[col.name] ?? "";
                    const isIdCol = col.name === idColumn;
                    return (
                      <td
                        key={col.name}
                        className="max-w-xs truncate px-3 py-2 align-top text-foreground"
                        title={value}
                      >
                        {isIdCol && row.url != null && row.url !== "" ? (
                          <a
                            href={row.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 font-medium text-primary underline-offset-2 hover:underline"
                          >
                            <span>{value || row.id}</span>
                            <ExternalLink className="size-3 opacity-70" aria-hidden />
                          </a>
                        ) : (
                          value || "-"
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex shrink-0 items-center justify-between border-t border-border/70 px-4 py-2 text-xs text-muted-foreground">
          <span className="tabular-nums">
            {`${rangeStart.toLocaleString()}-${rangeEnd.toLocaleString()} of ${total.toLocaleString()}`}
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="xs"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              <ChevronLeft className="size-3.5" aria-hidden />
              Prev
            </Button>
            <Button
              type="button"
              variant="outline"
              size="xs"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Next
              <ChevronRight className="size-3.5" aria-hidden />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
