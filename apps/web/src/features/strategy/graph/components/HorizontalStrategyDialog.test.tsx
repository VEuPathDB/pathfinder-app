// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { Strategy } from "@strategist/shared";

import { HorizontalStrategyDialog } from "./HorizontalStrategyDialog";

const NESTED_AND_TRANSFORM: Strategy = {
  id: "s-horiz",
  name: "Secreted kinases with orthologs",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "step_start",
      kind: "search",
      displayName: "Genes by taxon",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 5000,
    },
    {
      id: "step_sp",
      kind: "search",
      displayName: "Signal peptide",
      searchName: "GenesWithSignalPeptide",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 420,
    },
    {
      id: "step_tm",
      kind: "search",
      displayName: "Transmembrane domain",
      searchName: "GenesByTmCount",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 900,
    },
    {
      id: "step_branch",
      kind: "combine",
      displayName: "Union branch",
      searchName: "__combine__",
      recordType: "gene",
      operator: "UNION",
      primaryInputStepId: "step_sp",
      secondaryInputStepId: "step_tm",
      parameters: {},
      isFiltered: false,
      estimatedSize: 1100,
    },
    {
      id: "step_comb",
      kind: "combine",
      displayName: "Secreted set",
      searchName: "__combine__",
      recordType: "gene",
      expandedName: "Export signals",
      operator: "INTERSECT",
      primaryInputStepId: "step_start",
      secondaryInputStepId: "step_branch",
      parameters: {},
      isFiltered: false,
      estimatedSize: 140,
    },
    {
      id: "step_orth",
      kind: "transform",
      displayName: "Ortholog transform",
      searchName: "GenesByOrthologs",
      recordType: "gene",
      primaryInputStepId: "step_comb",
      parameters: {},
      isFiltered: false,
      estimatedSize: 92,
    },
  ],
  rootStepId: "step_orth",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("HorizontalStrategyDialog", () => {
  afterEach(() => cleanup());

  it("renders single-search, combine, nested substrategy, and transform left-to-right", () => {
    render(
      <HorizontalStrategyDialog
        open
        onOpenChange={vi.fn()}
        strategy={NESTED_AND_TRANSFORM}
        siteId="plasmodb"
      />,
    );

    expect(screen.getByText("Secreted kinases with orthologs")).toBeVisible();
    expect(screen.getByText("92 genes across 6 steps")).toBeVisible();

    const pipeline = screen.getByTestId("horizontal-strategy-pipeline");
    const startBox = within(pipeline).getByTestId("horizontal-step-step_start");
    expect(startBox).toHaveTextContent("5,000 genes");
    expect(startBox).toHaveClass("overflow-hidden");
    expect(startBox).not.toHaveClass("border-t-[3px]");
    expect(within(pipeline).getByText("Export signals")).toBeVisible();
    expect(within(pipeline).getByTestId("horizontal-step-step_sp")).toBeVisible();
    expect(within(pipeline).getByTestId("horizontal-step-step_tm")).toBeVisible();
    expect(
      within(pipeline).getByTestId("horizontal-step-step_branch"),
    ).toHaveTextContent("OR");
    expect(within(pipeline).getAllByText("OR")).toHaveLength(1);
    expect(within(pipeline).getByTestId("horizontal-step-step_comb")).toHaveTextContent(
      "AND",
    );
    expect(within(pipeline).getAllByText("AND")).toHaveLength(1);
    expect(within(pipeline).getByTestId("horizontal-step-step_comb")).toHaveTextContent(
      "140 genes",
    );
    expect(within(pipeline).getByTestId("horizontal-step-step_orth")).toHaveTextContent(
      "92 genes",
    );
    expect(within(pipeline).getByText("Step 1")).toBeVisible();
    expect(within(pipeline).getByText("Step 2")).toBeVisible();
    expect(within(pipeline).getByText("Step 3")).toBeVisible();
    expect(within(pipeline).queryByText("Add a step")).toBeNull();
  });

  it("selects a step when clicked inside the horizontal diagram", () => {
    const onSelect = vi.fn();
    render(
      <HorizontalStrategyDialog
        open
        onOpenChange={vi.fn()}
        strategy={NESTED_AND_TRANSFORM}
        siteId="plasmodb"
        stepSelection={{
          selectedId: "step_comb",
          highlightedIds: new Set(["step_comb"]),
          onSelect,
        }}
      />,
    );

    const combBox = screen.getByTestId("horizontal-step-step_comb");
    expect(combBox).toHaveAttribute("data-focused", "self");

    const startBox = screen.getByTestId("horizontal-step-step_start");
    fireEvent.click(within(startBox).getByRole("button", { name: /Genes by taxon/ }));
    expect(onSelect).toHaveBeenCalledWith("step_start");
  });
});
