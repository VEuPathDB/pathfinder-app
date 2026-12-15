/**
 * @vitest-environment jsdom
 */
import { describe, it, expect } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

import { DataResearchSources, dedupeResearchSources } from "./DataResearchSources";

const SOURCES = {
  query: "plasmodium falciparum kinome",
  sources: [
    {
      id: "lit_000000000001",
      url: "https://doi.org/10.1126/science.1188191",
      title: "A Plant-Like Kinase in Plasmodium falciparum",
    },
    {
      id: "lit_000000000002",
      url: "https://pubmed.ncbi.nlm.nih.gov/12345678/",
      title: "",
    },
  ],
};

describe("DataResearchSources", () => {
  it("renders a bordered table linking each source with its site host", () => {
    render(<DataResearchSources data={SOURCES} />);
    const card = screen.getByTestId("data-research-sources");
    const rows = within(card).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]!).getByRole("link")).toHaveAttribute(
      "href",
      "https://doi.org/10.1126/science.1188191",
    );
    expect(rows[0]).toHaveTextContent("A Plant-Like Kinase in Plasmodium falciparum");
    expect(rows[0]).toHaveTextContent("doi.org");
    expect(rows[1]).toHaveTextContent("https://pubmed.ncbi.nlm.nih.gov/12345678/");
    expect(rows[1]).toHaveTextContent("pubmed.ncbi.nlm.nih.gov");
  });

  it("titles the table with the deduplicated source count and no undefined caption", () => {
    const duped = {
      query: "",
      sources: [
        ...SOURCES.sources,
        {
          id: "lit_000000000003",
          url: "https://doi.org/10.1126/science.1188191/",
          title: "Duplicate URL",
        },
        {
          id: "lit_000000000004",
          url: "https://example.org/dup-title",
          title: "a plant-like kinase in plasmodium falciparum",
        },
      ],
    };
    render(<DataResearchSources data={duped} />);
    expect(screen.getByText("Sources (2)").tagName).toBe("FIGCAPTION");
    expect(screen.queryByTestId("figure-caption")).toBe(null);
    expect(dedupeResearchSources(duped.sources)).toHaveLength(2);
  });

  it("caps initial rows at 5 and expands on Show all", () => {
    const seven = {
      query: "vaccine antigens",
      sources: Array.from({ length: 7 }, (_, i) => ({
        id: `s${i + 1}`,
        url: `https://example.org/paper-${i + 1}`,
        title: `Paper ${i + 1}`,
      })),
    };
    render(<DataResearchSources data={seven} />);
    const card = screen.getByTestId("data-research-sources");
    expect(within(card).getAllByRole("row").slice(1)).toHaveLength(5);

    fireEvent.click(within(card).getByRole("button", { name: "Show all 7 sources" }));
    expect(within(card).getAllByRole("row").slice(1)).toHaveLength(7);

    fireEvent.click(within(card).getByRole("button", { name: "Show fewer" }));
    expect(within(card).getAllByRole("row").slice(1)).toHaveLength(5);
  });

  it("renders nothing when the call cited nothing", () => {
    const { container } = render(
      <DataResearchSources data={{ query: "kinases", sources: [] }} />,
    );
    expect(container.innerHTML).toBe("");
  });

  it("renders nothing when the tool sent no sources at all", () => {
    const { container } = render(<DataResearchSources data={{ query: "kinases" }} />);
    expect(container.innerHTML).toBe("");
  });
});
