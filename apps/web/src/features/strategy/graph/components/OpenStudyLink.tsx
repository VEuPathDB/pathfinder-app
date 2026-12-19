"use client";

import { QueryClientContext, useQuery, type QueryClient } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { createContext, use, type ReactNode } from "react";

import { sitesOptions } from "@/lib/api/sites";
import { siteDatasetUrl } from "@/lib/sites/siteAppUrl";

export type DatasetUrlFn = (datasetId: string) => string | undefined;

const DatasetUrlContext = createContext<DatasetUrlFn | undefined>(undefined);

export function DatasetUrlProvider({
  datasetUrl,
  children,
}: {
  datasetUrl?: DatasetUrlFn;
  children: ReactNode;
}) {
  return <DatasetUrlContext value={datasetUrl}>{children}</DatasetUrlContext>;
}

function QueriedDatasetUrlProvider({
  queryClient,
  siteId,
  children,
}: {
  queryClient: QueryClient;
  siteId: string;
  children: ReactNode;
}) {
  const { data: sites = [] } = useQuery(sitesOptions(), queryClient);
  const currentSite = sites.find((candidate) => candidate.id === siteId);
  const datasetUrl =
    currentSite === undefined
      ? undefined
      : (datasetId: string) => siteDatasetUrl(currentSite, datasetId);
  return (
    <DatasetUrlProvider {...(datasetUrl !== undefined && { datasetUrl })}>
      {children}
    </DatasetUrlProvider>
  );
}

export function SiteDatasetUrlProvider({
  siteId,
  children,
}: {
  siteId?: string;
  children: ReactNode;
}) {
  const queryClient = use(QueryClientContext);
  if (queryClient === undefined || siteId === undefined || siteId === "") {
    return children;
  }
  return (
    <QueriedDatasetUrlProvider queryClient={queryClient} siteId={siteId}>
      {children}
    </QueriedDatasetUrlProvider>
  );
}

export function OpenStudyLink({
  datasetId,
  datasetUrl,
  className,
}: {
  datasetId: string | null;
  datasetUrl?: DatasetUrlFn;
  className?: string;
}) {
  const fromContext = use(DatasetUrlContext);
  const resolver = datasetUrl ?? fromContext;
  if (datasetId === null || resolver === undefined) return null;
  const href = resolver(datasetId);
  if (href === undefined || href === "") return null;
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      data-testid="open-study-link"
      className={
        className ??
        "inline-flex w-fit items-center gap-1 text-xs font-medium text-primary underline-offset-2 hover:underline"
      }
    >
      <span>Open study</span>
      <ExternalLink className="size-3 shrink-0" aria-hidden />
    </a>
  );
}
