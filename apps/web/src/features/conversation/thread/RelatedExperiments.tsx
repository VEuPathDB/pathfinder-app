"use client";

import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useState, type ReactElement } from "react";

import { sitesOptions } from "@/lib/api/sites";
import { resolveSite } from "@/lib/sites/currentSite";
import { siteSearchUrl } from "@/lib/sites/siteAppUrl";
import { countNoun } from "@/lib/utils/countNoun";
import { useSessionStore } from "@/state/useSessionStore";

import {
  parseDatasetDisplay,
  placeExperiment,
  type LocalSearchMatch,
  type OtherSiteExperiment,
} from "./otherSites";

const LOCAL_PREVIEW_LIMIT = 5;

export function RelatedExperiments({
  localSearches = [],
  experiments = [],
  currentSiteName,
}: {
  localSearches?: readonly LocalSearchMatch[];
  experiments: readonly OtherSiteExperiment[];
  currentSiteName?: string | null;
}): ReactElement | null {
  const [showAllLocal, setShowAllLocal] = useState(false);
  const { data: sites = [] } = useQuery(sitesOptions());
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const activeSite = resolveSite(sites, origin, selectedSite);
  const portalPageUrl = sites.find((s) => s.isPortal)?.pageUrl;
  const portalConversationUrl =
    portalPageUrl != null && portalPageUrl !== ""
      ? `${portalPageUrl.replace(/\/$/, "")}/conversation`
      : null;
  const siteLabel = currentSiteName ?? activeSite?.name ?? null;
  if (localSearches.length === 0 && experiments.length === 0) return null;

  const visibleLocal = showAllLocal
    ? localSearches
    : localSearches.slice(0, LOCAL_PREVIEW_LIMIT);
  const hasMoreLocal = localSearches.length > LOCAL_PREVIEW_LIMIT;

  return (
    <div data-testid="search-lookup-results" className="space-y-3">
      {localSearches.length > 0 && (
        <section
          data-testid="trace-row-local-searches"
          className="overflow-hidden rounded-md border border-border/60 bg-background"
        >
          <h4 className="bg-muted/40 px-3 py-1.5 text-xs font-medium text-foreground/75">
            {siteLabel !== null && siteLabel !== ""
              ? `Found ${localSearches.length} relevant ${siteLabel} ${countNoun("search", localSearches.length)}`
              : `Found ${localSearches.length} relevant ${countNoun("search", localSearches.length)}`}
          </h4>
          <ol className="divide-y divide-border/50 text-sm text-foreground">
            {visibleLocal.map((match, idx) => (
              <li key={match.name} className="flex items-baseline gap-2.5 px-3 py-1.5">
                <span className="w-5 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
                  {`${idx + 1}.`}
                </span>
                <span className="min-w-0 flex-1">
                  {activeSite === null ? (
                    match.displayName
                  ) : (
                    <a
                      href={siteSearchUrl(activeSite, match.recordType, match.name)}
                      target="_blank"
                      rel="noreferrer"
                      className="text-foreground underline-offset-2 hover:text-primary hover:underline"
                    >
                      {match.displayName}
                      <ExternalLink
                        className="ml-1 inline size-3 align-baseline opacity-60"
                        aria-hidden
                      />
                    </a>
                  )}
                </span>
              </li>
            ))}
          </ol>
          {hasMoreLocal && (
            <button
              type="button"
              onClick={() => setShowAllLocal(!showAllLocal)}
              className="w-full bg-muted/25 px-3 py-1.5 text-left text-xs font-medium text-primary transition-colors hover:bg-muted/50"
            >
              {showAllLocal
                ? "Show fewer"
                : `Show all ${localSearches.length} searches`}
            </button>
          )}
        </section>
      )}
      {experiments.length > 0 && (
        <section data-testid="trace-row-other-sites">
          <div className="overflow-hidden rounded-md border border-border/60 bg-background">
            <div className="bg-muted/40 px-3 py-1.5">
              <h4 className="text-xs font-medium text-foreground/75">
                {`Found ${experiments.length} related ${countNoun("dataset", experiments.length)} on other sites`}
              </h4>
              <p className="mt-0.5 text-xs text-foreground/75">
                To take advantage of similar datasets across sites, start a conversation
                in{" "}
                {portalConversationUrl !== null ? (
                  <a
                    href={portalConversationUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-primary underline underline-offset-2 hover:text-primary/80"
                  >
                    VEuPathDB Strategist
                    <ExternalLink
                      className="ml-0.5 inline size-3 align-baseline"
                      aria-hidden
                    />
                  </a>
                ) : (
                  <span className="font-medium">VEuPathDB Strategist</span>
                )}
                .
              </p>
            </div>
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="bg-muted/25 text-xs font-medium text-foreground/75">
                  <th scope="col" className="px-3 py-1.5 font-medium">
                    Site
                  </th>
                  <th scope="col" className="px-3 py-1.5 font-medium">
                    Dataset
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {experiments.map((experiment) => {
                  const { siteName, recordUrl } = placeExperiment(experiment, sites);
                  const { title, subtitle } = parseDatasetDisplay(experiment);
                  return (
                    <tr key={experiment.datasetId}>
                      <td className="px-3 py-2 align-top font-medium whitespace-nowrap text-foreground">
                        {siteName}
                      </td>
                      <td className="px-3 py-2 align-top">
                        {recordUrl === null ? (
                          <span className="font-medium text-foreground">{title}</span>
                        ) : (
                          <a
                            href={recordUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="font-medium text-foreground underline-offset-2 hover:text-primary hover:underline"
                          >
                            {title}
                            <ExternalLink
                              className="ml-1 inline size-3 align-baseline opacity-60"
                              aria-hidden
                            />
                          </a>
                        )}
                        {subtitle !== "" && (
                          <div className="mt-0.5 text-xs text-foreground/70">
                            {subtitle}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
