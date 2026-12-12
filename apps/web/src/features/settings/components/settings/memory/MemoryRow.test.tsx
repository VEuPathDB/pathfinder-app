// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import type { MemoryItem } from "@strategist/shared";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";
import { MemoryRow } from "./MemoryRow";

afterEach(() => {
  cleanup();
  useSettingsModalStore.getState().close();
});

const memItem: MemoryItem = {
  key: "k",
  value: {
    kind: "gene_set_note",
    name: "drug_targets",
    summary: "Validated targets",
    tags: ["plasmodb", "phase2"],
    siteId: "plasmodb",
    sourceConversationId: "conv-9",
    content: {},
    autoRetrieve: true,
    createdAt: "2026-09-24T10:00:00Z",
  },
};

describe("MemoryRow", () => {
  it("renders name, summary, tags, site badge, date, and optional kind badge", () => {
    render(
      <MemoryRow
        item={memItem}
        showKind
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleAutoRetrieve={vi.fn()}
      />,
    );
    expect(screen.getByText("drug_targets")).toBeInTheDocument();
    expect(screen.getByText("Validated targets")).toBeInTheDocument();
    expect(screen.getByText("Gene set")).toBeInTheDocument();
    expect(screen.getByText("PlasmoDB")).toBeInTheDocument();
    expect(screen.getByText("Sep 24, 2026")).toBeInTheDocument();
    expect(screen.getByText("phase2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open conversation/i })).toHaveAttribute(
      "href",
      "/conversation/conv-9",
    );
  });

  it("closes Settings modal when Open conversation is clicked", () => {
    useSettingsModalStore.getState().open("memory");
    render(
      <MemoryRow
        item={memItem}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleAutoRetrieve={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("link", { name: /open conversation/i }));
    expect(useSettingsModalStore.getState().isOpen).toBe(false);
  });

  it("fires onEdit when body is clicked", () => {
    const onEdit = vi.fn();
    render(
      <MemoryRow
        item={memItem}
        onEdit={onEdit}
        onDelete={vi.fn()}
        onToggleAutoRetrieve={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByTestId("memory-row-body"));
    expect(onEdit).toHaveBeenCalledWith(memItem);
  });

  it("fires onDelete when delete is clicked", () => {
    const onDelete = vi.fn();
    render(
      <MemoryRow
        item={memItem}
        onEdit={vi.fn()}
        onDelete={onDelete}
        onToggleAutoRetrieve={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByLabelText(/delete drug_targets/i));
    expect(onDelete).toHaveBeenCalledWith(memItem);
  });

  it("toggles auto-retrieve with Active/Paused pill and aria-pressed", () => {
    const onToggle = vi.fn();
    render(
      <MemoryRow
        item={memItem}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleAutoRetrieve={onToggle}
      />,
    );
    const pill = screen.getByRole("button", { name: /toggle auto-retrieve/i });
    expect(pill).toHaveTextContent("Active");
    expect(pill).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(pill);
    expect(onToggle).toHaveBeenCalledWith(memItem, false);
  });

  it("reflects paused auto-retrieve and All sites fallback", () => {
    const offItem: MemoryItem = {
      ...memItem,
      value: {
        ...memItem.value,
        siteId: null,
        sourceConversationId: null,
        autoRetrieve: false,
      },
    };
    render(
      <MemoryRow
        item={offItem}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleAutoRetrieve={vi.fn()}
      />,
    );
    expect(screen.getByText("All sites")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /open conversation/i })).toBeNull();
    const pill = screen.getByRole("button", { name: /toggle auto-retrieve/i });
    expect(pill).toHaveTextContent("Paused");
    expect(pill).toHaveAttribute("aria-pressed", "false");
  });
});
