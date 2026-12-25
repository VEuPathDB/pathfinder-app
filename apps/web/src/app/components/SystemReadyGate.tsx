"use client";

import { usePrefetchQuery, useQuery } from "@tanstack/react-query";
import { Suspense, useState } from "react";
import { useInterval } from "usehooks-ts";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { systemConfigQueryOptions } from "@strategist/shared/generated/hooks/useSystemConfig";
import { systemReadyQueryOptions } from "@strategist/shared/generated/hooks/useSystemReady";

import { sitesOptions } from "@/lib/api/sites";
import { BusyWorkerBanner } from "./BusyWorkerBanner";
import { LoadingScreen } from "./LoadingScreen";
import { NewReleaseBanner } from "./NewReleaseBanner";
import { STARTUP_GRACE_MS, StartupScreen, startupStatus } from "./StartupScreen";

export function SystemReadyGate({ children }: { children: React.ReactNode }) {
  const [mountedAt] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  const { data, isError } = useQuery({
    ...systemReadyQueryOptions(),
    retry: false,
    refetchInterval: (query) => (query.state.data?.ready === true ? false : 2000),
  });

  const ready = data?.ready === true;
  // Heartbeat so the grace window can elapse even if a readiness request is
  // stuck in-flight (e.g. the DB is unreachable and the query never resolves).
  useInterval(() => setNow(Date.now()), ready ? null : 1000);

  const app = (
    <>
      <AppShellPrefetch />
      <Suspense fallback={<LoadingScreen />}>{children}</Suspense>
    </>
  );

  if (ready) {
    return (
      <div className="flex h-full flex-col">
        <NewReleaseBanner />
        <div className="min-h-0 flex-1">{app}</div>
      </div>
    );
  }

  const status = startupStatus({
    data,
    isError,
    elapsedMs: now - mountedAt,
    graceMs: STARTUP_GRACE_MS,
  });

  if (status.kind === "busy-worker") {
    return (
      <div className="flex h-full flex-col">
        <BusyWorkerBanner />
        <NewReleaseBanner />
        <div className="min-h-0 flex-1">{app}</div>
      </div>
    );
  }

  return <StartupScreen status={status} />;
}

/** Starts the reads every app shell suspends on while the shell code still loads. */
function AppShellPrefetch() {
  usePrefetchQuery(sitesOptions());
  usePrefetchQuery(listModelsQueryOptions());
  usePrefetchQuery(systemConfigQueryOptions());
  return null;
}
