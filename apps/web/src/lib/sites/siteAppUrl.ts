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

export function siteDatasetUrl(site: SiteResponse, datasetId: string): string {
  return siteAppUrl(site, `/app/record/dataset/${encodeURIComponent(datasetId)}`);
}

const APP_BASE_RE = /^(https?:\/\/.+?)\/app(?:\/|$)/;

/** Gene record page URL built from either the active site or a thread's analysis URL. */
export function geneRecordUrl(
  geneId: string,
  opts: { site?: SiteResponse | null; analysisUrl?: string | null },
): string | null {
  if (opts.site != null) return siteGeneUrl(opts.site, geneId);
  if (opts.analysisUrl != null) {
    const match = APP_BASE_RE.exec(opts.analysisUrl);
    if (match?.[1] !== undefined && !match[1].includes("orthomcl")) {
      return `${match[1]}/app/record/gene/${encodeURIComponent(geneId)}`;
    }
  }
  return null;
}
