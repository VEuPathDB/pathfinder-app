// @vitest-environment jsdom
import type { DraftSnapshot } from "@strategist/shared";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { DraftStrategySection } from "./DraftStrategySection";

const SNAPSHOT: DraftSnapshot = {
  activeHandle: "s2",
  committed: false,
  steps: [
    {
      handle: "s1",
      kind: "leaf",
      label: "Genes by text",
      searchName: "GenesByText",
      recordType: "transcript",
      totalCount: 412,
      genomePercent: 7.4,
      parameters: {
        text_expression: "kinase",
        organism: "Plasmodium falciparum 3D7",
      },
      flags: [
        {
          kind: "multi_organism_spread",
          severity: "warn",
          message: "Matches span 3 organisms",
        },
      ],
      sampleGenes: [
        {
          geneId: "PF3D7_0206800",
          geneName: "PKA-C",
          product: "cAMP-dependent protein kinase catalytic subunit",
          organism: "Plasmodium falciparum 3D7",
        },
      ],
    },
    {
      handle: "s2",
      kind: "combine",
      label: "Kinases in gametocytes",
      operator: "INTERSECT",
      leftHandle: "s1",
      rightHandle: "s3",
      totalCount: 0,
      flags: [
        {
          kind: "empty_result",
          severity: "error",
          message: "Combine returns 0 genes",
        },
      ],
    },
  ],
};

describe("DraftStrategySection", () => {
  afterEach(() => cleanup());

  it("renders Draft and Checking badges while streaming", () => {
    render(<DraftStrategySection snapshot={SNAPSHOT} isStreaming />);

    const section = screen.getByTestId("draft-strategy-section");
    expect(section).toHaveTextContent("Draft");
    expect(section).toHaveTextContent("Checking");
    expect(section).toHaveTextContent("1 strategy step");

    const step1 = screen.getByTestId("draft-step-s1");
    expect(step1).toHaveTextContent("Genes by text");
    expect(step1).toHaveTextContent("412");
    expect(step1).toHaveTextContent("7.4% of genome");
    expect(step1).toHaveTextContent(
      "Text expression: kinase · Organism: Plasmodium falciparum 3D7",
    );
  });

  it("hides Checking badge when idle", () => {
    render(<DraftStrategySection snapshot={SNAPSHOT} />);

    const section = screen.getByTestId("draft-strategy-section");
    expect(section).toHaveTextContent("Draft");
    expect(within(section).queryByText("Checking")).toBeNull();
  });

  it("highlights the active step handle", () => {
    render(<DraftStrategySection snapshot={SNAPSHOT} />);
    expect(screen.getByTestId("draft-step-s2").className).toContain(
      "border-primary/40",
    );
    expect(screen.getByTestId("draft-step-s1").className).not.toContain(
      "border-primary/40",
    );
  });

  it("renders warning and error flags", () => {
    render(<DraftStrategySection snapshot={SNAPSHOT} />);
    expect(screen.getByTestId("draft-flag-multi_organism_spread")).toHaveTextContent(
      "Matches span 3 organisms",
    );
    expect(screen.getByTestId("draft-flag-empty_result")).toHaveTextContent(
      "Combine returns 0 genes",
    );
  });

  it("expands sample genes on click", async () => {
    render(<DraftStrategySection snapshot={SNAPSHOT} />);
    const step1 = screen.getByTestId("draft-step-s1");
    expect(within(step1).queryByText("PF3D7_0206800")).toBeNull();

    await userEvent.click(within(step1).getByRole("button", { name: /Sample genes/ }));

    expect(within(step1).getByText("PF3D7_0206800")).toBeVisible();
    expect(within(step1).getByText(/PKA-C/)).toBeVisible();
    expect(
      within(step1).getByText(/cAMP-dependent protein kinase catalytic subunit/),
    ).toBeVisible();
  });

  it("returns nothing when snapshot has no steps", () => {
    const { container } = render(
      <DraftStrategySection snapshot={{ steps: [], committed: false }} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("separates candidate strategy combines, tested searches with status badges, and alternative combinations", async () => {
    const WORKSPACE_SNAPSHOT: DraftSnapshot = {
      activeHandle: "c1",
      committed: false,
      steps: [
        {
          handle: "d1",
          kind: "leaf",
          label: "Secretory proteins",
          searchDisplayName: "Predicted Signal Peptide",
          totalCount: 479,
          parameters: { organism: "raw_org" },
          parameterSummary: "Organism: Plasmodium falciparum 3D7",
          sampleGenes: [{ geneId: "PF3D7_0423800", geneName: "CyRPA" }],
        },
        {
          handle: "d2",
          kind: "leaf",
          label: "TM domains",
          searchDisplayName: "Transmembrane Domain Count",
          totalCount: 1107,
        },
        {
          handle: "d_alt",
          kind: "leaf",
          label: "Alternative probe",
          totalCount: 912,
        },
        {
          handle: "c1",
          kind: "combine",
          label: "Shortlist",
          operator: "INTERSECT",
          inputHandles: ["d1", "d2"],
          totalCount: 132,
          keptPercent: 27.6,
        },
        {
          handle: "c_alt",
          kind: "combine",
          label: "Other merge",
          operator: "UNION",
          inputHandles: ["d1", "d_alt"],
          totalCount: 1200,
        },
      ],
    };
    render(
      <DraftStrategySection
        snapshot={WORKSPACE_SNAPSHOT}
        geneUrl={(id) => `https://qa.plasmodb.org/plasmo.qa/app/record/gene/${id}`}
      />,
    );

    const candidate = screen.getByTestId("draft-candidate-strategy");
    const activeCombine = within(candidate).getByTestId("draft-step-c1");
    expect(activeCombine).toHaveTextContent("Intersect");
    expect(activeCombine).toHaveTextContent("Secretory proteins + TM domains");
    expect(activeCombine).toHaveTextContent("27.6% kept");

    const tested = screen.getByTestId("draft-tested-searches");
    expect(within(tested).getByTestId("draft-step-d1")).toHaveTextContent(
      "Predicted Signal Peptide",
    );
    expect(within(tested).getByTestId("draft-step-d1")).toHaveTextContent(
      "Organism: Plasmodium falciparum 3D7",
    );
    expect(within(tested).getByTestId("draft-step-d1")).toHaveTextContent(
      "In strategy",
    );
    expect(within(tested).getByTestId("draft-step-d1")).not.toHaveTextContent(
      "raw_org",
    );
    expect(within(tested).getByTestId("draft-step-d_alt")).toHaveTextContent(
      "Set aside",
    );

    const altGroup = screen.getByTestId("draft-explored-group");
    expect(within(altGroup).queryByTestId("draft-step-c_alt")).toBeNull();
    await userEvent.click(
      within(altGroup).getByRole("button", { name: /Other combinations tried \(1\)/ }),
    );
    expect(within(altGroup).getByTestId("draft-step-c_alt")).toBeVisible();

    await userEvent.click(
      within(screen.getByTestId("draft-step-d1")).getByRole("button", {
        name: /Sample genes/,
      }),
    );
    const link = within(screen.getByTestId("draft-step-d1")).getByRole("link", {
      name: "PF3D7_0423800",
    });
    expect(link).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0423800",
    );
  });
});
