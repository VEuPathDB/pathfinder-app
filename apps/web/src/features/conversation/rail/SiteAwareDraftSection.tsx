"use client";

import type { DraftSnapshot } from "@strategist/shared";
import { QueryClientContext, useQuery, type QueryClient } from "@tanstack/react-query";
import { use } from "react";

import { SiteDatasetUrlProvider } from "@/features/strategy/graph/components/OpenStudyLink";
import { sitesOptions } from "@/lib/api/sites";
import { siteAppUrl } from "@/lib/sites/siteAppUrl";

import { DraftStrategySection } from "./DraftStrategySection";

export function SiteAwareDraftSection({
  siteId,
  snapshot,
  isStreaming,
}: {
  siteId: string;
  snapshot: DraftSnapshot;
  isStreaming: boolean;
}) {
  const queryClient = use(QueryClientContext);
  if (queryClient === undefined) {
    return <DraftStrategySection snapshot={snapshot} isStreaming={isStreaming} />;
  }
  return (
    <DraftSectionWithSites
      queryClient={queryClient}
      siteId={siteId}
      snapshot={snapshot}
      isStreaming={isStreaming}
    />
  );
}

function DraftSectionWithSites({
  queryClient,
  siteId,
  snapshot,
  isStreaming,
}: {
  queryClient: QueryClient;
  siteId: string;
  snapshot: DraftSnapshot;
  isStreaming: boolean;
}) {
  const { data: sites = [] } = useQuery(sitesOptions(), queryClient);
  const currentSite = sites.find((candidate) => candidate.id === siteId);
  const geneUrl =
    currentSite === undefined
      ? undefined
      : (geneId: string) =>
          siteAppUrl(currentSite, `/app/record/gene/${encodeURIComponent(geneId)}`);
  return (
    <SiteDatasetUrlProvider siteId={siteId}>
      <DraftStrategySection
        snapshot={snapshot}
        isStreaming={isStreaming}
        {...(geneUrl !== undefined && { geneUrl })}
      />
    </SiteDatasetUrlProvider>
  );
}
