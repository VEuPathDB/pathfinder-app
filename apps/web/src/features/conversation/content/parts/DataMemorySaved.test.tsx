// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";

import type * as MemoriesApi from "@/lib/api/memories";

vi.mock("@/lib/api/memories", async (importOriginal) => {
  const actual = await importOriginal<typeof MemoriesApi>();
  return {
    ...actual,
    deleteMemory: vi.fn(),
  };
});

import type { SavedMemoryEvent } from "@strategist/shared";
import { deleteMemory } from "@/lib/api/memories";
import { createTestWrapper } from "@/lib/query/testing";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";

import { ReadOnlyThreadProvider } from "../../readOnlyThread";
import { DataMemorySaved } from "./DataMemorySaved";

const mockedDelete = vi.mocked(deleteMemory);

const SAVED: SavedMemoryEvent = {
  key: "pref:default-organism",
  kind: "preference",
  name: "Default organism",
  summary: "Use Plasmodium falciparum 3D7 unless specified",
  action: "saved",
  siteId: "plasmodb",
};

beforeEach(() => {
  mockedDelete.mockReset();
});

afterEach(() => {
  cleanup();
  useMemoryFocusStore.getState().clearFocus();
});

describe("DataMemorySaved", () => {
  it("renders saved label, kind badge, name, and summary", () => {
    const { Wrapper } = createTestWrapper();
    render(<DataMemorySaved data={SAVED} />, { wrapper: Wrapper });

    const card = screen.getByTestId("data-memory-saved");
    expect(card).toHaveTextContent("Saved to memory");
    expect(card).toHaveTextContent("Preference");
    expect(card).toHaveTextContent("Default organism");
    expect(card).toHaveTextContent("Use Plasmodium falciparum 3D7 unless specified");
  });

  it("renders updated and forgotten copy appropriately", () => {
    const { Wrapper } = createTestWrapper();
    render(
      <DataMemorySaved data={{ ...SAVED, kind: "knowledge", action: "forgotten" }} />,
      { wrapper: Wrapper },
    );

    const card = screen.getByTestId("data-memory-saved");
    expect(card).toHaveTextContent("Removed from memory");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Manage" })).toBeNull();
  });

  it("focuses the memory in Settings when Manage is clicked", () => {
    const { Wrapper } = createTestWrapper();
    render(<DataMemorySaved data={SAVED} />, { wrapper: Wrapper });

    fireEvent.click(screen.getByRole("button", { name: "Manage" }));
    expect(useMemoryFocusStore.getState().focused).toEqual({
      key: "pref:default-organism",
      kind: "preference",
    });
  });

  it("deletes the memory and invalidates queries when Undo is clicked", async () => {
    mockedDelete.mockResolvedValue(undefined);
    const { Wrapper, queryClient } = createTestWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    render(<DataMemorySaved data={SAVED} />, { wrapper: Wrapper });

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("pref:default-organism", "preference");
    });
    expect(await screen.findByRole("button", { name: "Undone" })).toBeDisabled();
    expect(screen.getByTestId("data-memory-saved")).toHaveTextContent(
      "Removed from memory",
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["memories"] });
  });

  it("surfaces inline error if Undo fails", async () => {
    mockedDelete.mockRejectedValue(new Error("permission denied"));
    const { Wrapper } = createTestWrapper();
    render(<DataMemorySaved data={SAVED} />, { wrapper: Wrapper });

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("permission denied");
  });

  it("hides Undo and Manage in read-only shared threads", () => {
    const { Wrapper } = createTestWrapper();
    render(
      <ReadOnlyThreadProvider value>
        <DataMemorySaved data={SAVED} />
      </ReadOnlyThreadProvider>,
      { wrapper: Wrapper },
    );

    expect(screen.getByTestId("data-memory-saved")).toHaveTextContent(
      "Saved to memory",
    );
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Manage" })).toBeNull();
  });

  it("renders stale notice on legacy invalid payload", () => {
    const { Wrapper } = createTestWrapper();
    render(<DataMemorySaved data={{ invalid: true }} />, { wrapper: Wrapper });

    expect(screen.getByTestId("stale-part-notice")).toHaveTextContent(
      "Memory update from an earlier version of Strategist can't be shown.",
    );
  });
});
