/**
 * @vitest-environment jsdom
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ResearchResultsTable } from "./ResearchResultsTable";

describe("ResearchResultsTable", () => {
  it("renders numbered literature papers with links, metadata, and show-all toggle", async () => {
    const papers = Array.from({ length: 6 }, (_, i) => ({
      title: `Paper ${i + 1}`,
      url: `https://doi.org/10.1000/${i + 1}`,
      authorsText: "Smith A et al.",
      journal: "J Biol",
      year: 2020 + i,
      identifier: `10.1000/${i + 1}`,
    }));

    render(
      <ResearchResultsTable
        results={{ kind: "literature", papers, silentSources: [] }}
      />,
    );

    const table = screen.getByTestId("work-line-literature-results");
    expect(table).toHaveTextContent("Paper 1");
    expect(table).not.toHaveTextContent("Paper 6");
    expect(screen.getByRole("link", { name: "Paper 1" })).toHaveAttribute(
      "href",
      "https://doi.org/10.1000/1",
    );

    await userEvent.click(screen.getByRole("button", { name: "Show all 6 papers" }));
    expect(screen.getByTestId("work-line-literature-results")).toHaveTextContent(
      "Paper 6",
    );
  });

  it("renders web results with host and read-paper sections", () => {
    render(
      <>
        <ResearchResultsTable
          results={{
            kind: "web",
            pages: [
              {
                title: "PlasmoDB Guide",
                url: "https://qa.plasmodb.org/help",
                host: "qa.plasmodb.org",
                snippet: "Guide text",
              },
            ],
            error: null,
          }}
        />
        <ResearchResultsTable
          results={{
            kind: "paper",
            paper: {
              title: "Vaccine study",
              url: "https://doi.org/10.1/2",
              status: "full_text",
              statusLabel: "Full text",
              journal: "Nature",
              year: 2024,
              sectionHeadings: ["Introduction", "Methods"],
              error: null,
            },
          }}
        />
      </>,
    );

    const web = screen.getByTestId("work-line-web-results");
    expect(web).toHaveTextContent("qa.plasmodb.org");
    expect(screen.getByRole("link", { name: "PlasmoDB Guide" })).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/help",
    );

    const paper = screen.getByTestId("work-line-paper-result");
    expect(paper).toHaveTextContent("Full text");
    expect(paper).toHaveTextContent("Sections: Introduction, Methods");
  });
});
