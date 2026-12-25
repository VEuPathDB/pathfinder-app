/**
 * @vitest-environment jsdom
 */
import type { Strategy } from "@strategist/shared";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { HorizontalPipeline } from "./HorizontalPipeline";

const NESTED_STRATEGY: Strategy = {
  id: "s-h",
  name: "Nested Horizontal",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "a",
      kind: "search",
      displayName: "Step A",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 1000,
    },
    {
      id: "b",
      kind: "search",
      displayName: "Step B",
      searchName: "GenesByText",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 200,
    },
    {
      id: "c",
      kind: "search",
      displayName: "Step C",
      searchName: "GenesWithSignalPeptide",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 300,
    },
    {
      id: "bc",
      kind: "combine",
      displayName: "B union C",
      searchName: "__combine__",
      recordType: "gene",
      parameters: {},
      operator: "UNION",
      primaryInputStepId: "b",
      secondaryInputStepId: "c",
      isFiltered: false,
      estimatedSize: 450,
    },
    {
      id: "root",
      kind: "combine",
      displayName: "Final",
      searchName: "__combine__",
      recordType: "gene",
      parameters: {},
      expandedName: "Secretory cues",
      operator: "INTERSECT",
      primaryInputStepId: "a",
      secondaryInputStepId: "bc",
      isFiltered: false,
      estimatedSize: 90,
    },
  ],
  rootStepId: "root",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("HorizontalPipeline", () => {
  afterEach(cleanup);

  it("collapses nested branches by default, expands inline, and draws SVG arrow connectors", async () => {
    const { container } = render(<HorizontalPipeline strategy={NESTED_STRATEGY} />);

    const pipeline = screen.getByTestId("horizontal-strategy-pipeline");
    expect(pipeline).toHaveTextContent("Secretory cues");
    expect(pipeline).not.toHaveTextContent("Step B");
    expect(container.querySelectorAll("svg polygon")).toHaveLength(2);

    const toggle = screen.getByTestId("horizontal-nested-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggle);
    const expanded = await screen.findByTestId("horizontal-nested-expanded");
    expect(expanded).toHaveTextContent("Step B");
    expect(expanded).toHaveTextContent("Step C");

    fireEvent.click(screen.getByTestId("horizontal-nested-toggle"));
    await waitFor(() => {
      expect(screen.queryByTestId("horizontal-nested-expanded")).toBeNull();
    });
  });

  it("uses the record type noun on nested branches instead of hardcoding genes", () => {
    const compoundStrategy: Strategy = {
      ...NESTED_STRATEGY,
      recordType: "compound",
      steps: NESTED_STRATEGY.steps.map((s) => ({ ...s, recordType: "compound" })),
    };
    render(<HorizontalPipeline strategy={compoundStrategy} />);
    expect(screen.getByTestId("horizontal-nested-toggle")).toHaveTextContent(
      "450 compounds",
    );
  });
});
