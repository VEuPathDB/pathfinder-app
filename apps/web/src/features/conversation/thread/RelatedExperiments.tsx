"use client";

import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import type { ReactElement } from "react";

import { sitesOptions } from "@/lib/api/sites";
import { hostingSite } from "@/lib/sites/hostingSite";

import {
  parseDatasetDisplay,
  placeExperiment,
  type LocalSearchMatch,
  type OtherSiteExperiment,
} from "./otherSites";

export function RelatedExperiments({
  localSearches = [],
  experiments = [],
  currentSiteName,
}: {
  localSearches?: readonly LocalSearchMatch[];
  experiments: readonly OtherSiteExperiment[];
  currentSiteName?: string | null;
}): ReactElement | null {
  const { data: sites = [] } = useQuery(sitesOptions());
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const siteLabel =
    currentSiteName ??
    (origin !== "" ? (hostingSite(sites, origin)?.name ?? null) : null);
  if (localSearches.length === 0 && experiments.length === 0) return null;
  return (
    <div data-testid="search-lookup-results" className="mt-2 space-y-3 pl-6">
      {localSearches.length > 0 && (
        <section data-testid="trace-row-local-searches">
          <h4 className="text-xs font-semibold text-foreground/80">
            {siteLabel !== null && siteLabel !== ""
              ? `${siteLabel} searches (${localSearches.length})`
              : `Matching searches (${localSearches.length})`}
          </h4>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-[13px] text-foreground/90">
            {localSearches.map((match) => (
              <li key={match.name}>{match.displayName}</li>
            ))}
          </ol>
        </section>
      )}
      {experiments.length > 0 && (
        <section data-testid="trace-row-other-sites">
          <h4 className="text-xs font-semibold text-foreground/80">
            {`Datasets on other sites (${experiments.length})`}
          </h4>
          <p className="mt-0.5 text-xs text-foreground/70">
            For reference or orthology comparison; these datasets run on their own
            VEuPathDB site.
          </p>
          <div className="mt-1.5 overflow-hidden rounded-md border border-border/60">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead>
                <tr className="bg-muted/40 text-xs font-medium text-foreground/70">
                  <th scope="col" className="px-2.5 py-1.5 font-medium">
                    Site
                  </th>
                  <th scope="col" className="px-2.5 py-1.5 font-medium">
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
                      <td className="px-2.5 py-1.5 align-top font-medium whitespace-nowrap text-foreground">
                        {siteName}
                      </td>
                      <td className="px-2.5 py-1.5 align-top">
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
