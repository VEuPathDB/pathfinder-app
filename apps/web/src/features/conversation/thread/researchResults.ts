import { z } from "zod";

import { countNoun } from "@/lib/utils/countNoun";

import type { TraceRowView } from "./traceTypes";

const PaperSchema = z.object({
  title: z.string(),
  year: z.number().nullable().optional(),
  journal: z.string().nullable().optional(),
  authors: z.array(z.string()).optional(),
  doi: z.string().nullable().optional(),
  pmid: z.string().nullable().optional(),
  pmcid: z.string().nullable().optional(),
  url: z.string().nullable().optional(),
  abstract: z.string().optional(),
});

const SourceStatusSchema = z.object({
  source: z.string(),
  results: z.number().optional(),
  error: z.string().nullable().optional(),
});

const LiteratureSearchSchema = z.object({
  query: z.string().optional(),
  results: z.array(PaperSchema).optional(),
  sourcesStatus: z.array(SourceStatusSchema).optional(),
  sources_status: z.array(SourceStatusSchema).optional(),
});

const WebResultSchema = z.object({
  title: z.string(),
  url: z.string().nullable().optional(),
  snippet: z.string().optional(),
});

const WebSearchSchema = z.object({
  query: z.string().optional(),
  results: z.array(WebResultSchema).optional(),
  error: z.string().nullable().optional(),
});

const PaperSectionSchema = z.object({
  heading: z.string(),
});

const ReadPaperSchema = z.object({
  identifier: z.string().optional(),
  status: z.enum([
    "full_text",
    "abstract_only",
    "paywalled",
    "publisher_blocked",
    "not_found",
  ]),
  source: z.string().optional(),
  title: z.string().optional(),
  year: z.number().nullable().optional(),
  journal: z.string().nullable().optional(),
  authors: z.array(z.string()).optional(),
  doi: z.string().nullable().optional(),
  pmid: z.string().nullable().optional(),
  pmcid: z.string().nullable().optional(),
  url: z.string().nullable().optional(),
  sections: z.array(PaperSectionSchema).optional(),
  error: z.string().nullable().optional(),
});

export interface LiteraturePaper {
  title: string;
  url: string | null;
  authorsText: string;
  journal: string;
  year: number | null;
  identifier: string | null;
}

export interface WebResultPage {
  title: string;
  url: string | null;
  host: string;
  snippet: string;
}

export type PaperStatus = z.infer<typeof ReadPaperSchema>["status"];

export interface ReadPaperSummary {
  title: string;
  url: string | null;
  status: PaperStatus;
  statusLabel: string;
  journal: string;
  year: number | null;
  sectionHeadings: string[];
  error: string | null;
}

export type ParsedResearchResults =
  | { kind: "literature"; papers: LiteraturePaper[]; silentSources: string[] }
  | { kind: "web"; pages: WebResultPage[]; error: string | null }
  | { kind: "paper"; paper: ReadPaperSummary };

const PAPER_STATUS_LABELS: Record<PaperStatus, string> = {
  full_text: "Full text",
  abstract_only: "Abstract only",
  paywalled: "Paywalled",
  publisher_blocked: "Publisher blocked",
  not_found: "Not found",
};

function unwrapOutput(output: unknown): unknown {
  if (typeof output !== "string") return output;
  try {
    return JSON.parse(output) as unknown;
  } catch {
    return null;
  }
}

function paperUrl(fields: {
  url?: string | null | undefined;
  doi?: string | null | undefined;
  pmcid?: string | null | undefined;
  pmid?: string | null | undefined;
}): string | null {
  if (fields.url != null && fields.url.trim() !== "") return fields.url.trim();
  if (fields.doi != null && fields.doi.trim() !== "") {
    return `https://doi.org/${fields.doi.trim()}`;
  }
  if (fields.pmcid != null && fields.pmcid.trim() !== "") {
    return `https://pmc.ncbi.nlm.nih.gov/articles/${fields.pmcid.trim()}/`;
  }
  if (fields.pmid != null && fields.pmid.trim() !== "") {
    return `https://pubmed.ncbi.nlm.nih.gov/${fields.pmid.trim()}/`;
  }
  return null;
}

function paperIdentifier(fields: {
  doi?: string | null | undefined;
  pmcid?: string | null | undefined;
  pmid?: string | null | undefined;
}): string | null {
  if (fields.doi != null && fields.doi.trim() !== "") return fields.doi.trim();
  if (fields.pmcid != null && fields.pmcid.trim() !== "") return fields.pmcid.trim();
  if (fields.pmid != null && fields.pmid.trim() !== "") return fields.pmid.trim();
  return null;
}

function formatAuthors(authors: readonly string[] | undefined): string {
  if (authors === undefined || authors.length === 0) return "";
  const first = authors[0] ?? "";
  return authors.length === 1 ? first : `${first} et al.`;
}

export function urlHost(rawUrl: string | null): string {
  if (rawUrl === null || rawUrl.trim() === "") return "";
  try {
    return new URL(rawUrl).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

export function parseResearchResults(
  rows: readonly TraceRowView[],
): ParsedResearchResults | null {
  for (const row of rows) {
    const raw = unwrapOutput(row.output);
    if (row.toolName === "research_literature_search") {
      const parsed = LiteratureSearchSchema.safeParse(raw);
      if (!parsed.success) continue;
      const statuses = parsed.data.sourcesStatus ?? parsed.data.sources_status ?? [];
      return {
        kind: "literature",
        papers: (parsed.data.results ?? []).map((p) => ({
          title: p.title,
          url: paperUrl(p),
          authorsText: formatAuthors(p.authors),
          journal: (p.journal ?? "").trim(),
          year: p.year ?? null,
          identifier: paperIdentifier(p),
        })),
        silentSources: statuses
          .filter((s) => s.error != null && s.error !== "")
          .map((s) => s.source),
      };
    }
    if (row.toolName === "research_web_search") {
      const parsed = WebSearchSchema.safeParse(raw);
      if (!parsed.success) continue;
      return {
        kind: "web",
        pages: (parsed.data.results ?? []).map((item) => {
          const url =
            item.url != null && item.url.trim() !== "" ? item.url.trim() : null;
          const title = item.title.trim();
          return {
            title: title !== "" ? title : (url ?? "Untitled result"),
            url,
            host: urlHost(url),
            snippet: (item.snippet ?? "").trim(),
          };
        }),
        error: parsed.data.error ?? null,
      };
    }
    if (row.toolName === "research_read_paper") {
      const parsed = ReadPaperSchema.safeParse(raw);
      if (!parsed.success) continue;
      const d = parsed.data;
      return {
        kind: "paper",
        paper: {
          title: (d.title ?? "").trim() || (d.identifier ?? "").trim() || "Paper",
          url: paperUrl(d),
          status: d.status,
          statusLabel: PAPER_STATUS_LABELS[d.status],
          journal: (d.journal ?? "").trim(),
          year: d.year ?? null,
          sectionHeadings: (d.sections ?? [])
            .map((s) => s.heading.trim())
            .filter((h) => h !== ""),
          error: d.error ?? null,
        },
      };
    }
  }
  return null;
}

export function formatResearchBadge(parsed: ParsedResearchResults): string {
  switch (parsed.kind) {
    case "literature":
      return `${parsed.papers.length} ${countNoun("paper", parsed.papers.length)}`;
    case "web":
      return `${parsed.pages.length} ${countNoun("result", parsed.pages.length)}`;
    case "paper":
      return parsed.paper.statusLabel;
  }
}
