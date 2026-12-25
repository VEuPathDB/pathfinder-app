import { queryOptions } from "@tanstack/react-query";
import type { SiteResponse } from "@strategist/shared";
import { siteResponseSchema } from "@strategist/shared/generated/zod/siteResponseSchema";
import { z } from "zod";

import { requestJson } from "./http";

const SiteListSchema = z.array(siteResponseSchema);

export async function listSites(): Promise<SiteResponse[]> {
  return await requestJson(SiteListSchema, "/api/v1/sites");
}

// The api retries a degraded site on the same interval, so a recovered site
// clears its warning without a reload.
export const SITE_AVAILABILITY_INTERVAL_MS = 60_000;

export function sitesOptions() {
  return queryOptions({
    queryKey: ["sites"] as const,
    queryFn: listSites,
    staleTime: SITE_AVAILABILITY_INTERVAL_MS,
    refetchInterval: (query) =>
      query.state.data?.some((site) => !site.available) === true
        ? SITE_AVAILABILITY_INTERVAL_MS
        : false,
  });
}
