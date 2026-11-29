// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import type { Step } from "@strategist/shared";
import { CompactDisconnectedSection } from "./CompactDisconnectedSection";

const ORPHAN: Step = {
  id: "step_9",
  kind: "search",
  displayName: "Genes by taxon",
  searchName: "GenesByTaxon",
  recordType: "gene",
  parameters: {},
  isFiltered: false,
};

describe("CompactDisconnectedSection", () => {
  it("paints the disconnected frame and header from the warning token", () => {
    render(<CompactDisconnectedSection orphans={[ORPHAN]} />);
    const section = screen.getByTestId("compact-strategy-orphans");
    expect(section).toHaveClass("border-warning/40", "bg-warning/10");
    expect(section.className).not.toContain("amber");
    expect(section.querySelector("header")).toHaveClass("text-warning");
    expect(section.innerHTML).not.toContain("amber");
  });

  it("lists each disconnected step", () => {
    render(<CompactDisconnectedSection orphans={[ORPHAN]} />);
    expect(screen.getByText("1 disconnected")).toBeInTheDocument();
    expect(screen.getByTestId("compact-orphan-row-step_9")).toBeInTheDocument();
  });

  it("removes a disconnected group through the step that reads the rest", () => {
    const removed = vi.fn();
    const consumer: Step = {
      ...ORPHAN,
      id: "step_10",
      kind: "transform",
      searchName: "GenesByOrthologs",
      primaryInputStepId: "step_9",
    };
    render(
      <CompactDisconnectedSection
        orphans={[ORPHAN, consumer]}
        onRemoveOrphans={removed}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Remove all/ }));
    expect(removed).toHaveBeenCalledWith(["step_10"]);
  });
});
