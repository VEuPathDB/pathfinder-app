"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState, type ReactElement, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

export interface ExhibitColumn {
  head: string;
  /** Numbers sit at the right of the column and share one digit width. */
  numeric?: boolean;
}

export interface ExhibitRow {
  key: string;
  /** One cell per column, in the columns' order. */
  cells: readonly ReactNode[];
  testId?: string;
}

export interface ExhibitNote {
  key: string;
  label: string;
  body: ReactNode;
}

interface ExhibitTableProps<T = unknown> {
  columns: readonly ExhibitColumn[];
  rows?: readonly ExhibitRow[];
  items?: readonly T[];
  renderRow?: (item: T, index: number) => ExhibitRow;
  /** Read under the table, the way a paper's table notes are. */
  notes?: readonly ExhibitNote[];
  testId?: string;
  pageSize?: number;
}

const HEAD = "border-b border-border px-3 py-2 text-xs font-medium text-foreground/75";
const CELL = "px-3 py-2 align-baseline text-sm text-foreground";

function align(column: ExhibitColumn): string {
  return column.numeric === true ? "text-right tabular-nums" : "text-left";
}

/** A table in the reading flow of a paper: rules above the head, under it and
 * under the body, no rules between columns, and the numbers in the body font. */
export function ExhibitTable<T = unknown>({
  columns,
  rows = [],
  items,
  renderRow,
  notes = [],
  testId,
  pageSize,
}: ExhibitTableProps<T>): ReactElement {
  const [page, setPage] = useState(0);
  const total =
    items !== undefined && renderRow !== undefined ? items.length : rows.length;
  const size = pageSize ?? total;
  const pages = Math.max(1, Math.ceil(total / Math.max(size, 1)));
  const current = Math.min(page, pages - 1);
  const start = current * size;
  const end = (current + 1) * size;
  const shown =
    items !== undefined && renderRow !== undefined
      ? (pageSize === undefined ? items : items.slice(start, end)).map((item, i) =>
          renderRow(item, (pageSize === undefined ? 0 : start) + i),
        )
      : pageSize === undefined
        ? rows
        : rows.slice(start, end);
  return (
    <div>
      <div
        role="region"
        aria-label={`Table: ${columns.map((column) => column.head).join(", ")}`}
        tabIndex={0}
        className="overflow-x-auto rounded-md border border-border/60 bg-background"
      >
        <table
          data-testid={testId}
          className="mx-auto w-full border-collapse border-t border-b border-border text-sm"
        >
          <thead className="bg-muted/40">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.head}
                  scope="col"
                  className={`${HEAD} ${align(column)}`}
                >
                  {column.head}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {shown.map((row) => (
              <tr key={row.key} data-testid={row.testId}>
                {columns.map((column, index) => (
                  <td key={column.head} className={`${CELL} ${align(column)}`}>
                    {row.cells[index]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 ? (
        <div
          data-testid="exhibit-pager"
          className="mt-1 flex items-center justify-end gap-1 text-xs text-muted-foreground"
        >
          <span className="tabular-nums">
            {(start + 1).toLocaleString()}-{Math.min(end, total).toLocaleString()} of{" "}
            {total.toLocaleString()}
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label="Previous page"
            disabled={current === 0}
            onClick={() => setPage(current - 1)}
          >
            <ChevronLeft aria-hidden />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label="Next page"
            disabled={current === pages - 1}
            onClick={() => setPage(current + 1)}
          >
            <ChevronRight aria-hidden />
          </Button>
        </div>
      ) : null}
      {notes.length > 0 ? (
        <dl className="mt-2 space-y-0.5 text-xs leading-relaxed">
          {notes.map((note) => (
            <div key={note.key} className="flex gap-1.5">
              <dt className="shrink-0 text-foreground/75">{note.label}</dt>
              <dd className="min-w-0 text-foreground">{note.body}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </div>
  );
}
