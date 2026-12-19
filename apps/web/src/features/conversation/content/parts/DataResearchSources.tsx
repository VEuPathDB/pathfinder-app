"use client";

import type { ResearchSourceRef, ResearchSourcesPayload } from "@strategist/shared";
import { ExternalLink } from "lucide-react";
import { useState } from "react";

import { Figure } from "@/features/conversation/thread/Figure";
import { safeTrim } from "@/lib/utils/safeTrim";

const SOURCE_PREVIEW_LIMIT = 5;

function normalizedUrlKey(rawUrl: string | null | undefined): string {
  const trimmed = (rawUrl ?? "").trim();
  if (trimmed === "") return "";
  try {
    const parsed = new URL(trimmed);
    return `${parsed.origin.toLowerCase()}${parsed.pathname.replace(/\/+$/, "")}${parsed.search}`;
  } catch {
    return trimmed.toLowerCase().replace(/\/+$/, "");
  }
}

/** Merge source lists while deduplicating by normalized URL and case-insensitive title. */
export function dedupeResearchSources(
  sources: readonly ResearchSourceRef[],
): ResearchSourceRef[] {
  const seenUrls = new Set<string>();
  const seenTitles = new Set<string>();
  const unique: ResearchSourceRef[] = [];
  for (const source of sources) {
    const urlKey = normalizedUrlKey(source.url);
    const titleKey = (source.title ?? "").trim().toLowerCase();
    if (urlKey !== "" && seenUrls.has(urlKey)) continue;
    if (titleKey !== "" && seenTitles.has(titleKey)) continue;
    if (urlKey !== "") seenUrls.add(urlKey);
    if (titleKey !== "") seenTitles.add(titleKey);
    unique.push(source);
  }
  return unique;
}

function sourceHost(rawUrl: string | null | undefined): string {
  const value = (rawUrl ?? "").trim();
  if (value === "") return "";
  try {
    return new URL(value).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/**
 * The sources behind a turn's literature and web calls, merged and presented in a
 * compact bordered table matching other center-column lookup details.
 */
export function DataResearchSources({ data }: { data: ResearchSourcesPayload }) {
  const [showAll, setShowAll] = useState(false);
  const sources = dedupeResearchSources(data.sources ?? []);
  if (sources.length === 0) return null;
  const visible = showAll ? sources : sources.slice(0, SOURCE_PREVIEW_LIMIT);
  const hasMore = sources.length > SOURCE_PREVIEW_LIMIT;

  return (
    <Figure
      testId="data-research-sources"
      title={`Sources (${sources.length.toLocaleString()})`}
      caption={null}
    >
      <div className="overflow-hidden rounded-md border border-border/60 bg-background">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
              <th scope="col" className="px-3 py-1.5 font-medium">
                Source
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Site
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {visible.map((source, idx) => {
              const url = safeTrim(source.url);
              const trimmedTitle = safeTrim(source.title);
              const title = trimmedTitle === "" ? url : trimmedTitle;
              const host = sourceHost(url);
              return (
                <tr key={source.id || `${url}-${String(idx)}`}>
                  <td className="px-3 py-2 align-top">
                    <div className="flex items-baseline gap-2">
                      <span className="w-4 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
                        {`${idx + 1}.`}
                      </span>
                      <a
                        href={url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="min-w-0 font-medium text-foreground underline-offset-2 hover:text-primary hover:underline"
                      >
                        {title}
                        <ExternalLink
                          className="ml-1 inline size-3 align-baseline opacity-60"
                          aria-hidden
                        />
                      </a>
                    </div>
                  </td>
                  <td className="px-3 py-2 text-right align-top text-xs whitespace-nowrap text-foreground/70">
                    {host}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {hasMore && (
          <button
            type="button"
            onClick={() => setShowAll(!showAll)}
            className="w-full bg-muted/25 px-3 py-1.5 text-left text-xs font-medium text-primary transition-colors hover:bg-muted/50"
          >
            {showAll
              ? "Show fewer"
              : `Show all ${sources.length.toLocaleString()} sources`}
          </button>
        )}
      </div>
    </Figure>
  );
}
