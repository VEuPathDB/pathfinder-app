import type { SiteResponse } from "@strategist/shared";
import { z } from "zod";

import { siteAppUrl } from "@/lib/sites/siteAppUrl";

const experimentSchema = z.object({
  site: z.string(),
  datasetId: z.string(),
  line: z.string(),
  name: z.string().optional(),
  organism: z.string().optional(),
  assay: z.string().optional(),
  attribution: z.string().optional(),
});

export type OtherSiteExperiment = z.infer<typeof experimentSchema>;

const localSearchSchema = z.object({
  name: z.string(),
  displayName: z.string(),
  description: z.string().optional(),
  recordType: z.string().optional(),
  relevance: z.number().optional(),
  semanticSimilarity: z.number().optional(),
  decisionProbability: z.number().optional(),
});

export interface LocalSearchMatch {
  name: string;
  displayName: string;
  description: string;
  recordType: string;
}

const otherSitesEntrySchema = z.object({
  otherSites: z.object({ experiments: z.array(experimentSchema) }),
});

const answerSchema = z.array(z.unknown());

export function otherSiteExperiments(output: unknown): OtherSiteExperiment[] {
  const answer = answerSchema.safeParse(output);
  if (!answer.success) return [];
  for (const entry of answer.data) {
    const parsed = otherSitesEntrySchema.safeParse(entry);
    if (parsed.success) return parsed.data.otherSites.experiments;
  }
  return [];
}

export function localSearchMatches(output: unknown): LocalSearchMatch[] {
  const answer = answerSchema.safeParse(output);
  if (!answer.success) return [];
  const raw: z.infer<typeof localSearchSchema>[] = [];
  const seen = new Set<string>();
  for (const entry of answer.data) {
    const parsed = localSearchSchema.safeParse(entry);
    if (!parsed.success || seen.has(parsed.data.name)) continue;
    seen.add(parsed.data.name);
    raw.push(parsed.data);
  }
  const hasScoring = raw.some(
    (item) =>
      item.relevance !== undefined ||
      item.semanticSimilarity !== undefined ||
      item.decisionProbability !== undefined,
  );
  const shown = hasScoring
    ? raw.filter(
        (item) =>
          item.relevance !== undefined ||
          item.semanticSimilarity !== undefined ||
          item.decisionProbability !== undefined,
      )
    : raw;
  return shown.map((item) => ({
    name: item.name,
    displayName: item.displayName,
    description: item.description ?? "",
    recordType: item.recordType ?? "transcript",
  }));
}

export function parseDatasetDisplay(experiment: OtherSiteExperiment): {
  title: string;
  subtitle: string;
} {
  const name = experiment.name?.trim() ?? "";
  if (name !== "") {
    const attr = experiment.attribution?.trim() ?? "";
    const title = attr !== "" ? `${name} (${attr})` : name;
    const subtitle = [experiment.organism?.trim() ?? "", experiment.assay?.trim() ?? ""]
      .filter((part) => part !== "")
      .join(" | ");
    return { title, subtitle };
  }
  const parts = experiment.line
    .split(" | ")
    .map((part) => part.trim())
    .filter((part) => part !== "");
  if (parts.length >= 3) {
    return {
      title: parts.slice(2).join(" | "),
      subtitle: parts.slice(0, 2).join(" | "),
    };
  }
  const [first, second] = parts;
  if (parts.length === 2 && first !== undefined && second !== undefined) {
    return {
      title: second,
      subtitle: first,
    };
  }
  return { title: experiment.line, subtitle: "" };
}

export function placeExperiment(
  experiment: OtherSiteExperiment,
  sites: readonly SiteResponse[],
): { siteName: string; recordUrl: string | null } {
  const site = sites.find((candidate) => candidate.id === experiment.site);
  if (site === undefined) return { siteName: experiment.site, recordUrl: null };
  return {
    siteName: site.name,
    recordUrl: siteAppUrl(
      site,
      `/app/record/dataset/${encodeURIComponent(experiment.datasetId)}`,
    ),
  };
}
