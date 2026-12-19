/**
 * @vitest-environment jsdom
 */
import type { Strategy } from "@strategist/shared";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useRightRailStore } from "@/state/useRightRailStore";

import { StrategyBottomDrawer } from "./StrategyBottomDrawer";

const STRATEGY: Strategy = {
  id: "s-d",
  name: "Surface proteins",
  siteId: "plasmodb",
  recordType: "gene",
  steps: [
    {
      id: "s1",
      kind: "search",
      displayName: "Genes by taxon",
      searchName: "GenesByTaxon",
      recordType: "gene",
      parameters: {},
      isFiltered: false,
      estimatedSize: 512,
    },
  ],
  rootStepId: "s1",
  isSaved: false,
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("StrategyBottomDrawer", () => {
  beforeEach(() => {
    useRightRailStore.setState({ openPanel: null, autoOpenedConversation: null });
  });
  afterEach(cleanup);

  it("opens by default, toggles collapsed, resizes, and switches to vertical view", () => {
    const onSelect = vi.fn();
    render(
      <StrategyBottomDrawer
        strategy={STRATEGY}
        conversationId="conv-d"
        stepSelection={{
          selectedId: null,
          highlightedIds: new Set(),
          onSelect,
        }}
      />,
    );

    const toggle = screen.getByTestId("strategy-bottom-drawer-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Surface proteins");
    expect(toggle).toHaveTextContent("1 strategy step");
    expect(toggle).toHaveTextContent("512 genes");
    expect(screen.getByTestId("strategy-drawer-resize-handle")).toHaveAttribute(
      "aria-orientation",
      "horizontal",
    );

    const pipeline = screen.getByTestId("horizontal-strategy-pipeline");
    expect(pipeline).toHaveTextContent("Genes by taxon");

    fireEvent.click(screen.getByRole("button", { name: /Genes by taxon/ }));
    expect(onSelect).toHaveBeenCalled();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByTestId("horizontal-strategy-pipeline")).toBeNull();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(screen.getByTestId("strategy-switch-vertical"));
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });
});
