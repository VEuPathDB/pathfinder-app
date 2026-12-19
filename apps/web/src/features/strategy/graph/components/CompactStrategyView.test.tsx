// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { Strategy } from "@strategist/shared";

import { CompactStrategyView } from "./CompactStrategyView";
import { DatasetUrlProvider } from "./OpenStudyLink";

const SIMPLE_STRATEGY: Strategy = {
  id: "s1",
  name: "Simple",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "step_a",
      kind: "search",
      displayName: "Genes by taxon",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
    },
  ],
  rootStepId: "step_a",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

const COMBINE_STRATEGY: Strategy = {
  id: "s2",
  name: "Combine",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "step_a",
      kind: "search",
      displayName: "Search A",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
    },
    {
      id: "step_b",
      kind: "search",
      displayName: "Search B",
      searchName: "GenesByGoTerm",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
    },
    {
      id: "step_c",
      kind: "combine",
      displayName: "In both",
      searchName: "__combine__",
      recordType: "gene",
      parameters: {},
      operator: "INTERSECT",
      primaryInputStepId: "step_a",
      secondaryInputStepId: "step_b",
      isFiltered: false,
      estimatedSize: 42,
    },
  ],
  rootStepId: "step_c",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("CompactStrategyView (vertical layout)", () => {
  afterEach(() => cleanup());

  it("renders nothing when strategy is null", () => {
    const { container } = render(<CompactStrategyView strategy={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders a vertical step list for a single search", () => {
    render(<CompactStrategyView strategy={SIMPLE_STRATEGY} />);
    const list = screen.getByTestId("compact-strategy-view");
    expect(list.tagName).toBe("OL");
    expect(screen.getByText("Genes by taxon")).toBeTruthy();
  });

  it("names the combine row by the name the server gives it", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    const row = screen.getByTestId("compact-step-row-step_c");
    expect(row).toHaveTextContent("In both");
    expect(row).toHaveTextContent("AND");
    expect(row).not.toHaveTextContent("Intersect");
    expect(row).toHaveTextContent("42");
  });

  it("keeps the full expression on the combine row for hover", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    const row = screen.getByTestId("compact-step-row-step_c");
    expect(within(row).getByTitle("Search A ∩ Search B")).toBeVisible();
  });

  it("gives a combine and a leaf the same glyph column width", () => {
    // The label must start at the same x on every row, or the indentation
    // stops reading as hierarchy.
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    const glyphWidth = (id: string) =>
      screen.getByTestId(`compact-step-row-${id}`).querySelector("[aria-hidden]")
        ?.className;

    expect(glyphWidth("step_c")).toBe(glyphWidth("step_a"));
    expect(glyphWidth("step_c")).toContain("w-6");
  });

  it("left-aligns the glyph in its column", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    const glyph = screen
      .getByTestId("compact-step-row-step_c")
      .querySelector("[aria-hidden]");

    expect(glyph?.className).toContain("justify-start");
  });

  it("renders start input first and nests the incoming branch above the combine checkpoint", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    const children = screen.getByTestId("compact-children-step_c");
    expect(children).toHaveTextContent("Search B");
    expect(
      screen.getAllByTestId(/^compact-step-row-/).map((r) => r.dataset["testid"]),
    ).toEqual([
      "compact-step-row-step_a",
      "compact-step-row-step_b",
      "compact-step-row-step_c",
    ]);
  });

  it("does not label a combine with placeholder operands", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    expect(screen.queryByText(/Combine \(A ∩ B\)/i)).toBe(null);
  });

  it("never surfaces the internal __combine__ sentinel", () => {
    render(<CompactStrategyView strategy={COMBINE_STRATEGY} />);
    expect(screen.queryByText("__combine__")).toBe(null);
  });
});

describe("a strategy whose branches are themselves combines", () => {
  // (A u B) n (C u D): the root's second input is a combine, so a layout that
  // draws it as one row hides C and D entirely.
  const search = (id: string, displayName: string) => ({
    id,
    kind: "search" as const,
    displayName,
    searchName: "GenesByTaxon",
    recordType: "gene",
    parameters: {},
    isFiltered: false,
  });
  const combine = (
    id: string,
    operator: string,
    primaryInputStepId: string,
    secondaryInputStepId: string,
  ) => ({
    id,
    kind: "combine" as const,
    displayName: "__combine__",
    searchName: "__combine__",
    recordType: "gene",
    parameters: {},
    operator,
    primaryInputStepId,
    secondaryInputStepId,
    isFiltered: false,
  });

  const NESTED: Strategy = {
    id: "s3",
    name: "Nested",
    siteId: "plasmodb",
    recordType: "gene",
    steps: [
      search("step_a", "A"),
      search("step_b", "B"),
      search("step_c", "C"),
      search("step_d", "D"),
      combine("step_ab", "UNION", "step_a", "step_b"),
      combine("step_cd", "UNION", "step_c", "step_d"),
      combine("step_root", "INTERSECT", "step_ab", "step_cd"),
    ],
    rootStepId: "step_root",
    isSaved: false,
  } as Strategy;

  function renderNestedExpanded() {
    const view = render(<CompactStrategyView strategy={NESTED} />);
    for (const button of screen.queryAllByRole("button", { name: /Nested branch/ })) {
      fireEvent.click(button);
    }
    return view;
  }

  // An li inside an li with no list between is invalid HTML and makes React
  // fail hydration. jsdom accepts it, so only an explicit query catches it.
  // A child ol is the legitimate way to nest, so the selector is a direct one.
  it("puts no list item directly inside another list item", () => {
    const { container } = renderNestedExpanded();

    expect(container.querySelectorAll("li > li")).toHaveLength(0);
  });

  it("separates a nested list from its parent item with an ol", () => {
    const { container } = renderNestedExpanded();

    for (const item of container.querySelectorAll("li li")) {
      expect(item.parentElement?.tagName).toBe("OL");
    }
  });

  it("makes every child of a list an li", () => {
    const { container } = renderNestedExpanded();

    for (const list of container.querySelectorAll("ol")) {
      for (const child of list.children) {
        expect(child.tagName).toBe("LI");
      }
    }
  });

  it("gives each step exactly one list item when nested branches are expanded", () => {
    const { container } = renderNestedExpanded();

    expect(container.querySelectorAll("li")).toHaveLength(7);
  });

  it("collapses unnamed multi-step nested branches by default", () => {
    render(<CompactStrategyView strategy={NESTED} />);
    expect(screen.getByTestId("nested-substrategy-container")).toHaveTextContent(
      "Nested branch",
    );
    expect(screen.queryByTestId("compact-step-row-step_c")).toBeNull();
    expect(screen.queryByTestId("compact-step-row-step_d")).toBeNull();
  });

  it("shows every step chronologically from earliest input to root when expanded", () => {
    renderNestedExpanded();

    expect(
      screen.getAllByTestId(/^compact-step-row-/).map((r) => r.dataset["testid"]),
    ).toEqual([
      "compact-step-row-step_a",
      "compact-step-row-step_b",
      "compact-step-row-step_ab",
      "compact-step-row-step_c",
      "compact-step-row-step_d",
      "compact-step-row-step_cd",
      "compact-step-row-step_root",
    ]);
  });

  it("indents compound secondary inputs beneath the root when expanded", () => {
    renderNestedExpanded();
    const children = screen.getByTestId("compact-children-step_root");
    expect(within(children).getByTestId("compact-step-row-step_cd")).toBeVisible();
    expect(screen.getByTestId("compact-step-row-step_ab")).toBeVisible();
  });

  it("nests a branch's incoming input inside the branch combine when expanded", () => {
    renderNestedExpanded();
    const rootChildren = screen.getByTestId("compact-children-step_root");
    expect(within(rootChildren).getByTestId("compact-step-row-step_c")).toBeVisible();
    const cdChildren = screen.getByTestId("compact-children-step_cd");
    expect(within(cdChildren).getByTestId("compact-step-row-step_d")).toBeVisible();
  });

  it("puts the root last as the final combined checkpoint", () => {
    render(<CompactStrategyView strategy={NESTED} />);
    const rows = screen.getAllByTestId(/^compact-step-row-/);
    expect(rows.at(-1)?.getAttribute("data-testid")).toBe("compact-step-row-step_root");
  });

  it("keeps each combine's expression available on hover when expanded", () => {
    renderNestedExpanded();
    expect(screen.getByTitle("A ∪ B")).toBeVisible();
    expect(screen.getByTitle("C ∪ D")).toBeVisible();
    expect(screen.getByTitle("(A ∪ B) ∩ (C ∪ D)")).toBeVisible();
  });

  it("renders no step twice when expanded", () => {
    renderNestedExpanded();
    expect(screen.getAllByTestId(/^compact-step-row-/)).toHaveLength(7);
  });
});

describe("disconnected steps", () => {
  afterEach(() => cleanup());

  const detached: Strategy = {
    ...COMBINE_STRATEGY,
    steps: [...COMBINE_STRATEGY.steps, { ...SIMPLE_STRATEGY.steps[0]!, id: "step_x" }],
  };

  it("offers no way to remove them when no removal is given", () => {
    render(<CompactStrategyView strategy={detached} />);
    expect(screen.getByTestId("compact-strategy-orphans")).toHaveTextContent(
      "1 disconnected",
    );
    expect(screen.queryByRole("button", { name: /Remove all/ })).toBeNull();
  });

  it("removes every one of them through the removal it is given", () => {
    const removed = vi.fn();
    render(<CompactStrategyView strategy={detached} onRemoveOrphans={removed} />);
    fireEvent.click(screen.getByRole("button", { name: /Remove all/ }));
    expect(removed).toHaveBeenCalledWith(["step_x"]);
  });
});

describe("CompactStrategyView of an unreadable strategy", () => {
  it("names the strategy unreadable instead of building", () => {
    render(
      <CompactStrategyView
        strategy={{
          ...SIMPLE_STRATEGY,
          steps: [],
          strategyUnreadable: "root: one step twice",
        }}
      />,
    );

    expect(screen.getByTestId("compact-strategy-unreadable").textContent).toBe(
      "This strategy could not be read: root: one step twice",
    );
  });
});

describe("CompactStrategyView step details", () => {
  afterEach(() => cleanup());

  const DETAILED: Strategy = {
    ...SIMPLE_STRATEGY,
    steps: [
      {
        id: "step_a",
        kind: "search",
        displayName: "Genes by fold change",
        searchName: "GenesByFoldChange",
        recordType: "gene",
        parameters: {
          maxPValue: { type: "number", value: 0.05 },
          organism: { type: "single-pick-vocabulary", value: "P. falciparum 3D7" },
          inputStep: { type: "input-step", stepId: "0" },
        },
        isFiltered: false,
        estimatedSize: 128,
        status: "draft",
        wdkPushError: "Parameter out of range",
      },
      {
        id: "step_b",
        kind: "search",
        displayName: "Genes by GO term",
        searchName: "GenesByGoTerm",
        recordType: "gene",
        parameters: {},
        isFiltered: false,
        estimatedSize: 14,
        validation: {
          level: "step",
          isValid: false,
          errors: { general: ["Missing GO term"] },
        },
      },
    ],
    rootStepId: "step_a",
  };

  it("hides parameter and status details by default", () => {
    render(<CompactStrategyView strategy={DETAILED} />);
    expect(
      within(screen.getByTestId("compact-step-row-step_a")).getByText(/^[\d,.]+$/),
    ).toHaveTextContent("128");
    expect(screen.queryByTestId("compact-step-params-step_a")).toBeNull();
    expect(screen.queryByTestId("compact-step-status-step_a")).toBeNull();
    expect(screen.queryByTestId("compact-step-error-step_a")).toBeNull();
  });

  it("renders parameter summary, status, and error details when showDetails is true", () => {
    render(<CompactStrategyView strategy={DETAILED} showDetails />);

    const rowA = screen.getByTestId("compact-step-row-step_a");
    expect(within(rowA).getByTestId("compact-step-params-step_a")).toHaveTextContent(
      "Max pvalue: 0.05 · Organism: P. falciparum 3D7",
    );
    expect(within(rowA).getByTestId("compact-step-status-step_a")).toHaveTextContent(
      "Error",
    );
    expect(within(rowA).getByTestId("compact-step-error-step_a")).toHaveTextContent(
      "Parameter out of range",
    );
    expect(within(rowA).getByText(/^[\d,.]+$/).textContent).toBe("128");
  });

  it("renders Invalid badge and validation errors for invalid steps", () => {
    render(
      <CompactStrategyView
        strategy={{ ...DETAILED, rootStepId: "step_b" }}
        showDetails
      />,
    );

    const rowB = screen.getByTestId("compact-step-row-step_b");
    expect(within(rowB).getByTestId("compact-step-status-step_b")).toHaveTextContent(
      "Invalid",
    );
    expect(within(rowB).getByTestId("compact-step-error-step_b")).toHaveTextContent(
      "Missing GO term",
    );
  });

  it("prefers shownParameters and hides internal eda_* fallback keys", () => {
    const WITH_SHOWN: Strategy = {
      ...SIMPLE_STRATEGY,
      steps: [
        {
          id: "step_shown",
          kind: "search",
          displayName: "Genes by gene list",
          searchName: "GenesByGeneList",
          recordType: "gene",
          parameters: {
            gene_list_dataset: {
              type: "single-pick-vocabulary",
              value: "raw_internal_id",
            },
          },
          shownParameters: [
            { name: "Organism", value: "Plasmodium falciparum 3D7" },
            { name: "Gene list dataset", value: "RBC membrane HT motif" },
          ],
          isFiltered: false,
          estimatedSize: 316,
        },
        {
          id: "step_eda_legacy",
          kind: "search",
          displayName: "Genes that differ",
          searchName: "GenesByEdaSubset_DS_abc",
          recordType: "gene",
          parameters: {
            eda_dataset_id: { type: "string", value: "DS_abc" },
            eda_analysis_spec: { type: "string", value: '{"studyId":"DS_abc"}' },
          },
          isFiltered: false,
          estimatedSize: 42,
        },
      ],
      rootStepId: "step_shown",
    };

    render(<CompactStrategyView strategy={WITH_SHOWN} showDetails />);

    const shownRow = screen.getByTestId("compact-step-row-step_shown");
    expect(
      within(shownRow).getByTestId("compact-step-params-step_shown"),
    ).toHaveTextContent(
      "Organism: Plasmodium falciparum 3D7 · Gene list dataset: RBC membrane HT motif",
    );
    expect(shownRow).not.toHaveTextContent("raw_internal_id");

    render(
      <DatasetUrlProvider
        datasetUrl={(datasetId) =>
          `https://qa.plasmodb.org/plasmo.qa/app/record/dataset/${datasetId}`
        }
      >
        <CompactStrategyView
          strategy={{ ...WITH_SHOWN, rootStepId: "step_eda_legacy" }}
          showDetails
        />
      </DatasetUrlProvider>,
    );
    expect(screen.queryByTestId("compact-step-params-step_eda_legacy")).toBeNull();
    const studyLink = screen.getByRole("link", { name: "Open study" });
    expect(studyLink).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/dataset/DS_abc",
    );
    expect(studyLink).toHaveAttribute("target", "_blank");
  });

  it("marks the selected step and its highlighted substrategy steps", () => {
    const COMBINE: Strategy = {
      ...SIMPLE_STRATEGY,
      steps: [
        {
          id: "s1",
          kind: "search",
          displayName: "Search A",
          searchName: "GenesByTaxon",
          recordType: "gene",
          parameters: {},
          isFiltered: false,
          estimatedSize: 100,
        },
        {
          id: "s2",
          kind: "search",
          displayName: "Search B",
          searchName: "GenesByText",
          recordType: "gene",
          parameters: {},
          isFiltered: false,
          estimatedSize: 50,
        },
        {
          id: "c1",
          kind: "combine",
          displayName: "Combined",
          searchName: "__combine__",
          recordType: "gene",
          operator: "INTERSECT",
          primaryInputStepId: "s1",
          secondaryInputStepId: "s2",
          parameters: {},
          isFiltered: false,
          estimatedSize: 12,
        },
      ],
      rootStepId: "c1",
    };

    const onSelect = vi.fn();
    render(
      <CompactStrategyView
        strategy={COMBINE}
        stepSelection={{
          selectedId: "c1",
          highlightedIds: new Set(["c1", "s1", "s2"]),
          onSelect,
        }}
      />,
    );

    expect(
      screen.getByTestId("compact-step-row-c1").closest("[data-focused]"),
    ).toHaveAttribute("data-focused", "self");
    expect(
      screen.getByTestId("compact-step-row-s1").closest("[data-focused]"),
    ).toHaveAttribute("data-focused", "subtree");
    expect(
      screen.getByTestId("compact-step-row-s2").closest("[data-focused]"),
    ).toHaveAttribute("data-focused", "subtree");

    fireEvent.click(screen.getByTestId("compact-step-select-s1"));
    expect(onSelect).toHaveBeenCalledWith("s1");
  });

  it("renders a named non-saved nested substrategy container", () => {
    const NESTED: Strategy = {
      ...SIMPLE_STRATEGY,
      id: "s-nested",
      name: "Nested",
      recordType: "transcript",
      steps: [
        {
          id: "m",
          kind: "search",
          displayName: "Taxon",
          searchName: "GenesByTaxon",
          recordType: "transcript",
          parameters: {},
          isFiltered: false,
          estimatedSize: 5000,
        },
        {
          id: "s1",
          kind: "search",
          displayName: "PEXEL",
          searchName: "GenesByText",
          recordType: "transcript",
          parameters: {},
          isFiltered: false,
          estimatedSize: 200,
        },
        {
          id: "s2",
          kind: "search",
          displayName: "SignalP",
          searchName: "GenesWithSignalPeptide",
          recordType: "transcript",
          parameters: {},
          isFiltered: false,
          estimatedSize: 400,
        },
        {
          id: "u1",
          kind: "combine",
          displayName: "Union",
          searchName: "__combine__",
          recordType: "transcript",
          operator: "UNION",
          primaryInputStepId: "s1",
          secondaryInputStepId: "s2",
          parameters: {},
          isFiltered: false,
          estimatedSize: 500,
        },
        {
          id: "root",
          kind: "combine",
          displayName: "Intersect",
          searchName: "__combine__",
          recordType: "transcript",
          expandedName: "Export signals",
          operator: "INTERSECT",
          primaryInputStepId: "m",
          secondaryInputStepId: "u1",
          parameters: {},
          isFiltered: false,
          estimatedSize: 120,
        },
      ],
      rootStepId: "root",
    };

    render(<CompactStrategyView strategy={NESTED} />);
    const container = screen.getByTestId("nested-substrategy-container");
    expect(container).toHaveTextContent("Export signals");
    expect(within(container).queryByText("SignalP")).toBeNull();

    const toggle = within(container).getByRole("button", { name: /Export signals/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(container).getByText("SignalP")).toBeVisible();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(container).queryByText("SignalP")).toBeNull();
  });
});
