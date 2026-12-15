import type { SiteResponse } from "@strategist/shared";

export function siteAppUrl(site: SiteResponse, path: string): string {
  return `${site.baseUrl.replace(/\/service$/, "")}${path}`;
}

export function siteSearchUrl(
  site: SiteResponse,
  recordType: string,
  searchName: string,
): string {
  return siteAppUrl(
    site,
    `/app/search/${encodeURIComponent(recordType)}/${encodeURIComponent(searchName)}`,
  );
}

export function siteGeneUrl(site: SiteResponse, geneId: string): string | null {
  if (site.id === "orthomcl") return null;
  return siteAppUrl(site, `/app/record/gene/${encodeURIComponent(geneId)}`);
}
