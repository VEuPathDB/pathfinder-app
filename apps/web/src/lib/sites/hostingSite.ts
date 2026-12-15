import type { SiteResponse } from "@strategist/shared";

export function hostingSite(
  sites: readonly SiteResponse[],
  origin: string,
): SiteResponse | undefined {
  return sites.find((site) => site.siteOrigin === origin);
}
