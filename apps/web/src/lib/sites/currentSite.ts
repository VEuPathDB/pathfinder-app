import type { SiteResponse } from "@strategist/shared";

import { hostingSite } from "./hostingSite";

export function currentSiteId(
  sites: SiteResponse[],
  origin: string | null,
  configuredSite: string,
): string {
  const host = origin === null ? undefined : hostingSite(sites, origin);
  return host?.id ?? configuredSite;
}

export function resolveSite(
  sites: readonly SiteResponse[],
  origin: string | null,
  fallbackSiteId: string,
): SiteResponse | null {
  if (origin !== null && origin !== "") {
    const hosted = hostingSite(sites, origin);
    if (hosted !== undefined) return hosted;
  }
  return sites.find((site) => site.id === fallbackSiteId) ?? null;
}
