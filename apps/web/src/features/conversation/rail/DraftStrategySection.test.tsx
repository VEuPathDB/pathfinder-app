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
    expect(section).toHaveTextContent("2 steps");

    const step1 = screen.getByTestId("draft-step-s1");
    expect(step1).toHaveTextContent("Genes by text");
    expect(step1).toHaveTextContent("412 (7.4% of genome)");
    expect(step1).toHaveTextContent(
      "text_expression: kinase · organism: Plasmodium falciparum 3D7",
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
});
