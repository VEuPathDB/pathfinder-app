import { describe, expect, it } from "vitest";

import { formatResearchBadge, parseResearchResults } from "./researchResults";
import type { TraceRowView } from "./traceTypes";

function row(toolName: string, output: unknown): TraceRowView {
  return {
    key: `row-${toolName}`,
    toolCallId: `call-${toolName}`,
    toolName,
    status: "ok",
    action: "Ran",
    result: null,
    input: {},
    output,
    errorText: null,
  };
}

describe("parseResearchResults", () => {
  it("parses literature search results from JSON text and falls back to DOI links", () => {
    const parsed = parseResearchResults([
      row(
        "research_literature_search",
        JSON.stringify({
          query: "Plasmodium falciparum PIESP2",
          results: [
            {
              title: "PIESP2 on the infected erythrocyte surface",
              year: 2023,
              journal: "mSphere",
              authors: ["Alice Smith", "Bob Jones"],
              doi: "10.1128/msphere.001",
            },
            {
              title: "Direct PMC record",
              pmcid: "PMC10581088",
            },
          ],
          sources_status: [{ source: "openalex", results: 0, error: "timeout" }],
        }),
      ),
    ]);

    expect(parsed).toEqual({
      kind: "literature",
      papers: [
        {
          title: "PIESP2 on the infected erythrocyte surface",
          url: "https://doi.org/10.1128/msphere.001",
          authorsText: "Alice Smith et al.",
          journal: "mSphere",
          year: 2023,
          identifier: "10.1128/msphere.001",
        },
        {
          title: "Direct PMC record",
          url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC10581088/",
          authorsText: "",
          journal: "",
          year: null,
          identifier: "PMC10581088",
        },
      ],
      silentSources: ["openalex"],
    });
    expect(parsed !== null ? formatResearchBadge(parsed) : "").toBe("2 papers");
  });

  it("parses web search results and extracts clean hosts", () => {
    const parsed = parseResearchResults([
      row("research_web_search", {
        query: "VEuPathDB strategy",
        results: [
          {
            title: "PlasmoDB help",
            url: "https://www.example.org/plasmo/app/help",
            snippet: "Search genes by signal peptide.",
          },
        ],
      }),
    ]);

    expect(parsed).toEqual({
      kind: "web",
      pages: [
        {
          title: "PlasmoDB help",
          url: "https://www.example.org/plasmo/app/help",
          host: "example.org",
          snippet: "Search genes by signal peptide.",
        },
      ],
      error: null,
    });
    expect(parsed !== null ? formatResearchBadge(parsed) : "").toBe("1 result");
  });

  it("parses read paper access state and section headings", () => {
    const parsed = parseResearchResults([
      row("research_read_paper", {
        identifier: "10.1128/spectrum.03820-22",
        status: "abstract_only",
        title: "Gametocyte isolates RNA-seq",
        journal: "Microbiol Spectr",
        year: 2023,
        doi: "10.1128/spectrum.03820-22",
        sections: [{ heading: "Abstract" }, { heading: "Methods" }],
      }),
    ]);

    expect(parsed).toEqual({
      kind: "paper",
      paper: {
        title: "Gametocyte isolates RNA-seq",
        url: "https://doi.org/10.1128/spectrum.03820-22",
        status: "abstract_only",
        statusLabel: "Abstract only",
        journal: "Microbiol Spectr",
        year: 2023,
        sectionHeadings: ["Abstract", "Methods"],
        error: null,
      },
    });
    expect(parsed !== null ? formatResearchBadge(parsed) : "").toBe("Abstract only");
  });
});
