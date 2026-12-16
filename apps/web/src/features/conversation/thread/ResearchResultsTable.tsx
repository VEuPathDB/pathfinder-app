"use client";

import { ExternalLink } from "lucide-react";
import { useState, type ReactElement } from "react";

import type {
  LiteraturePaper,
  ParsedResearchResults,
  ReadPaperSummary,
  WebResultPage,
} from "./researchResults";

const PREVIEW_LIMIT = 5;

function LinkedTitle({
  url,
  title,
}: {
  url: string | null;
  title: string;
}): ReactElement {
  if (url === null) {
    return <span className="font-medium text-foreground">{title}</span>;
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer noopener"
      className="font-medium text-foreground underline-offset-2 hover:text-primary hover:underline"
    >
      {title}
      <ExternalLink
        className="ml-1 inline size-3 align-baseline opacity-60"
        aria-hidden
      />
    </a>
  );
}

function ShowMoreRow({
  total,
  noun,
  showAll,
  onToggle,
}: {
  total: number;
  noun: string;
  showAll: boolean;
  onToggle: () => void;
}): ReactElement | null {
  if (total <= PREVIEW_LIMIT) return null;
  return (
    <button
      type="button"
      onClick={onToggle}
      className="w-full bg-muted/25 px-3 py-1.5 text-left text-xs font-medium text-primary transition-colors hover:bg-muted/50"
    >
      {showAll ? "Show fewer" : `Show all ${total.toLocaleString()} ${noun}`}
    </button>
  );
}

function LiteratureTable({
  papers,
  silentSources,
}: {
  papers: readonly LiteraturePaper[];
  silentSources: readonly string[];
}): ReactElement {
  const [showAll, setShowAll] = useState(false);
  if (papers.length === 0) {
    return (
      <div
        data-testid="work-line-research-empty"
        className="rounded-md border border-border/60 bg-background px-3 py-2 text-xs text-muted-foreground"
      >
        <p>No matching papers found.</p>
        {silentSources.length > 0 && (
          <p className="mt-0.5">{`Unavailable sources: ${silentSources.join(", ")}`}</p>
        )}
      </div>
    );
  }
  const visible = showAll ? papers : papers.slice(0, PREVIEW_LIMIT);
  return (
    <div
      data-testid="work-line-literature-results"
      className="overflow-hidden rounded-md border border-border/60 bg-background"
    >
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
            <th scope="col" className="px-3 py-1.5 font-medium">
              Paper
            </th>
            <th scope="col" className="px-3 py-1.5 text-right font-medium">
              Year
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/50">
          {visible.map((paper, idx) => {
            const meta = [paper.authorsText, paper.journal]
              .filter((part) => part !== "")
              .join(" · ");
            return (
              <tr key={`${paper.url ?? paper.title}-${String(idx)}`}>
                <td className="px-3 py-2 align-top">
                  <div className="flex items-baseline gap-2">
                    <span className="w-4 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
                      {`${idx + 1}.`}
                    </span>
                    <div className="min-w-0">
                      <LinkedTitle url={paper.url} title={paper.title} />
                      {meta !== "" && (
                        <p className="mt-0.5 text-xs text-foreground/70">{meta}</p>
                      )}
                    </div>
                  </div>
                </td>
                <td className="px-3 py-2 text-right align-top text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                  {paper.year !== null ? String(paper.year) : "--"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <ShowMoreRow
        total={papers.length}
        noun="papers"
        showAll={showAll}
        onToggle={() => setShowAll(!showAll)}
      />
    </div>
  );
}

function WebTable({ pages }: { pages: readonly WebResultPage[] }): ReactElement {
  const [showAll, setShowAll] = useState(false);
  if (pages.length === 0) {
    return (
      <div
        data-testid="work-line-research-empty"
        className="rounded-md border border-border/60 bg-background px-3 py-2 text-xs text-muted-foreground"
      >
        No matching web pages found.
      </div>
    );
  }
  const visible = showAll ? pages : pages.slice(0, PREVIEW_LIMIT);
  return (
    <div
      data-testid="work-line-web-results"
      className="overflow-hidden rounded-md border border-border/60 bg-background"
    >
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
            <th scope="col" className="px-3 py-1.5 font-medium">
              Result
            </th>
            <th scope="col" className="px-3 py-1.5 text-right font-medium">
              Site
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/50">
          {visible.map((page, idx) => (
            <tr key={`${page.url ?? page.title}-${String(idx)}`}>
              <td className="px-3 py-2 align-top">
                <div className="flex items-baseline gap-2">
                  <span className="w-4 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
                    {`${idx + 1}.`}
                  </span>
                  <div className="min-w-0">
                    <LinkedTitle url={page.url} title={page.title} />
                    {page.snippet !== "" && (
                      <p className="mt-0.5 line-clamp-2 text-xs text-foreground/70">
                        {page.snippet}
                      </p>
                    )}
                  </div>
                </div>
              </td>
              <td className="px-3 py-2 text-right align-top text-xs whitespace-nowrap text-foreground/70">
                {page.host || "--"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <ShowMoreRow
        total={pages.length}
        noun="results"
        showAll={showAll}
        onToggle={() => setShowAll(!showAll)}
      />
    </div>
  );
}

function PaperSummaryCard({ paper }: { paper: ReadPaperSummary }): ReactElement {
  const details = [
    paper.journal,
    paper.year !== null ? String(paper.year) : "",
    paper.sectionHeadings.length > 0
      ? `Sections: ${paper.sectionHeadings.join(", ")}`
      : "",
  ].filter((part) => part !== "");
  return (
    <div
      data-testid="work-line-paper-result"
      className="rounded-md border border-border/60 bg-background px-3 py-2 text-sm"
    >
      <div className="flex items-baseline justify-between gap-2">
        <div className="min-w-0">
          <LinkedTitle url={paper.url} title={paper.title} />
        </div>
        <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground">
          {paper.statusLabel}
        </span>
      </div>
      {details.length > 0 && (
        <p className="mt-1 text-xs text-foreground/70">{details.join(" · ")}</p>
      )}
      {paper.error !== null && paper.error !== "" && (
        <p className="mt-1 text-xs text-destructive">{paper.error}</p>
      )}
    </div>
  );
}

export function ResearchResultsTable({
  results,
}: {
  results: ParsedResearchResults;
}): ReactElement {
  switch (results.kind) {
    case "literature":
      return (
        <LiteratureTable
          papers={results.papers}
          silentSources={results.silentSources}
        />
      );
    case "web":
      return <WebTable pages={results.pages} />;
    case "paper":
      return <PaperSummaryCard paper={results.paper} />;
  }
}
