// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import type * as MemoriesApi from "@/lib/api/memories";

const toastError = vi.fn();
vi.mock("sonner", () => ({ toast: { error: (m: string) => toastError(m) } }));

vi.mock("@/lib/api/memories", async (importOriginal) => {
  const actual = await importOriginal<typeof MemoriesApi>();
  return {
    ...actual,
    listMemories: vi.fn(),
    searchMemories: vi.fn(),
    createMemory: vi.fn(),
    editMemory: vi.fn(),
    deleteMemory: vi.fn(),
    getMemorySetting: vi.fn(async () => ({ enabled: true })),
    putMemorySetting: vi.fn(),
  };
});

import { appQueryClientWrapper } from "@/app/components/__fixtures__/appQueryClient";
import { APIError } from "@/lib/api/http";
import {
  createMemory,
  deleteMemory,
  editMemory,
  listMemories,
} from "@/lib/api/memories";
import type { MemoryItem, MemoryListResponse } from "@strategist/shared";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";
import { MemorySettings } from "./MemorySettings";

const mockedList = vi.mocked(listMemories);
const mockedCreate = vi.mocked(createMemory);
const mockedEdit = vi.mocked(editMemory);
const mockedDelete = vi.mocked(deleteMemory);

function item(name: string, kind: MemoryItem["value"]["kind"]): MemoryItem {
  return {
    key: `k-${name}`,
    value: {
      kind,
      name,
      summary: `${name} summary`,
      tags: [],
      content: {},
      autoRetrieve: true,
      createdAt: "2026-09-24T10:00:00Z",
    },
  };
}

function notFound(key: string): APIError {
  const detail = `Memory ${key} not found`;
  return new APIError(detail, {
    status: 404,
    statusText: "Not Found",
    url: `http://localhost:3000/api/v1/memories/${key}`,
    data: {
      type: "/errors/NOT_FOUND",
      title: "Not found",
      status: 404,
      detail,
      code: "NOT_FOUND",
    },
  });
}

function emptyList(): MemoryListResponse {
  return {
    geneSetNotes: [],
    strategies: [],
    preferences: [],
    knowledge: [],
    cases: [],
    pageSize: 50,
    offset: 0,
    hasMore: false,
    hasMoreByKind: {},
  };
}

beforeEach(() => {
  mockedList.mockReset();
  mockedCreate.mockReset();
  mockedEdit.mockReset();
  mockedDelete.mockReset();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useMemoryFocusStore.getState().clearFocus();
});

function renderWith(list: MemoryListResponse, siteId?: string): void {
  mockedList.mockResolvedValue(list);
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  qc.setQueryData(["memories", "list", "all"], list);
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
  }
  render(<MemorySettings siteId={siteId} />, { wrapper: Wrapper });
}

describe("MemorySettings", () => {
  it("renders five MemorySection accordions", () => {
    renderWith(emptyList());
    expect(screen.getByRole("button", { name: /Gene sets/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Strategies/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Preferences/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Knowledge/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Cases/i })).toBeInTheDocument();
  });

  it("deletes via the in-app confirmation dialog", async () => {
    mockedDelete.mockResolvedValue(undefined);
    renderWith({
      ...emptyList(),
      geneSetNotes: [item("drug_targets", "gene_set_note")],
    });
    fireEvent.click(screen.getByRole("button", { name: /Gene sets/i }));
    fireEvent.click(screen.getByLabelText(/delete drug_targets/i));

    const dialog = screen.getByRole("dialog", { name: /delete memory/i });
    expect(dialog).toHaveTextContent("drug_targets");
    fireEvent.click(within(dialog).getByRole("button", { name: /^delete$/i }));

    await waitFor(() => {
      expect(mockedDelete).toHaveBeenCalledWith("k-drug_targets", "gene_set_note");
    });
  });

  it("skips delete when the confirmation dialog is cancelled", () => {
    renderWith({
      ...emptyList(),
      geneSetNotes: [item("drug_targets", "gene_set_note")],
    });
    fireEvent.click(screen.getByRole("button", { name: /Gene sets/i }));
    fireEvent.click(screen.getByLabelText(/delete drug_targets/i));

    const dialog = screen.getByRole("dialog", { name: /delete memory/i });
    fireEvent.click(within(dialog).getByRole("button", { name: /cancel/i }));
    expect(mockedDelete).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog", { name: /delete memory/i })).toBeNull();
  });

  it("adds a new memory via Add memory dialog", async () => {
    mockedCreate.mockResolvedValue(item("Pf3D7 reference", "preference"));
    renderWith(emptyList(), "plasmodb");
    fireEvent.click(screen.getByRole("button", { name: /add memory/i }));

    const dialog = screen.getByRole("dialog", { name: /add memory/i });
    fireEvent.change(within(dialog).getByLabelText(/^name$/i), {
      target: { value: "Pf3D7 reference" },
    });
    fireEvent.change(within(dialog).getByLabelText(/^summary$/i), {
      target: { value: "Use 3D7 reference genome" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: /save memory/i }));

    await waitFor(() => {
      expect(mockedCreate).toHaveBeenCalledWith({
        kind: "preference",
        name: "Pf3D7 reference",
        summary: "Use 3D7 reference genome",
        tags: [],
        content: {},
        autoRetrieve: true,
        siteId: "plasmodb",
      });
    });
  });

  it("filters list queries by active site toggle", async () => {
    renderWith(emptyList(), "plasmodb");
    fireEvent.click(screen.getByRole("button", { name: "PlasmoDB" }));
    await waitFor(() => {
      expect(mockedList).toHaveBeenCalledWith({
        limit: 50,
        offset: 0,
        siteId: "plasmodb",
      });
    });
  });

  it("shows error state on failed list", async () => {
    mockedList.mockRejectedValue(new Error("boom"));
    render(<MemorySettings />);
    await waitFor(() => {
      expect(screen.getByText(/Failed to load/i)).toBeInTheDocument();
    });
  });

  it("reports a failed list once, with no toast", async () => {
    mockedList.mockRejectedValue(new Error("memory list failed"));
    render(<MemorySettings />, { wrapper: appQueryClientWrapper() });
    expect(
      await screen.findByText("Failed to load memories: memory list failed"),
    ).toBeVisible();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("calls editMemory on Active/Paused pill toggle", async () => {
    const k = item("my_knowledge", "knowledge");
    mockedEdit.mockResolvedValue(k);
    renderWith({ ...emptyList(), knowledge: [k] });
    fireEvent.click(screen.getByRole("button", { name: /Knowledge/i }));
    fireEvent.click(screen.getByRole("button", { name: /toggle auto-retrieve/i }));
    await waitFor(() => {
      expect(mockedEdit).toHaveBeenCalledWith("k-my_knowledge", "knowledge", {
        autoRetrieve: false,
      });
    });
  });

  it("opens editor on row click and saves edits", async () => {
    const k = item("my_knowledge", "knowledge");
    mockedEdit.mockResolvedValue(k);
    renderWith({ ...emptyList(), knowledge: [k] });
    fireEvent.click(screen.getByRole("button", { name: /Knowledge/i }));
    fireEvent.click(screen.getByTestId("memory-row-body"));
    expect(screen.getByRole("dialog", { name: /edit memory/i })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Updated" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
    await waitFor(() => {
      expect(mockedEdit).toHaveBeenCalled();
    });
    const [, kind, body] = mockedEdit.mock.calls[0] ?? [];
    expect(kind).toBe("knowledge");
    expect(body?.name).toBe("Updated");
  });

  it("requests next page per kind when section Load more is clicked", async () => {
    renderWith({
      ...emptyList(),
      geneSetNotes: [item("first_page", "gene_set_note")],
      hasMoreByKind: { gene_set_note: true },
    });
    fireEvent.click(screen.getByRole("button", { name: /Gene sets/i }));
    mockedList.mockResolvedValueOnce({
      ...emptyList(),
      geneSetNotes: [item("second_page", "gene_set_note")],
      hasMoreByKind: { gene_set_note: false },
    });
    fireEvent.click(screen.getByRole("button", { name: /load more gene sets/i }));
    await waitFor(() => {
      expect(mockedList).toHaveBeenCalledWith({
        limit: 50,
        offset: 1,
        kind: "gene_set_note",
        siteId: undefined,
      });
    });
    expect(await screen.findByText("second_page")).toBeInTheDocument();
  });

  it("says why a failed edit did not save", async () => {
    const k = item("my_knowledge", "knowledge");
    mockedEdit.mockRejectedValue(notFound("k-my_knowledge"));
    renderWith({ ...emptyList(), knowledge: [k] });
    fireEvent.click(screen.getByRole("button", { name: /Knowledge/i }));
    fireEvent.click(screen.getByTestId("memory-row-body"));
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Updated" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^save$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      'Could not save "my_knowledge": Memory k-my_knowledge not found',
    );
    expect(screen.getByLabelText(/^name$/i)).toHaveValue("Updated");
  });

  it("says why a failed delete kept the memory", async () => {
    mockedDelete.mockRejectedValue(notFound("k-drug_targets"));
    renderWith({
      ...emptyList(),
      geneSetNotes: [item("drug_targets", "gene_set_note")],
    });
    fireEvent.click(screen.getByRole("button", { name: /Gene sets/i }));
    fireEvent.click(screen.getByLabelText(/delete drug_targets/i));
    const dialog = screen.getByRole("dialog", { name: /delete memory/i });
    fireEvent.click(within(dialog).getByRole("button", { name: /^delete$/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      'Could not delete "drug_targets": Memory k-drug_targets not found',
    );
  });

  it("says why a failed auto-retrieve toggle did not change", async () => {
    mockedEdit.mockRejectedValue(notFound("k-my_knowledge"));
    renderWith({ ...emptyList(), knowledge: [item("my_knowledge", "knowledge")] });
    fireEvent.click(screen.getByRole("button", { name: /Knowledge/i }));
    fireEvent.click(screen.getByRole("button", { name: /toggle auto-retrieve/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      'Could not change auto-retrieve for "my_knowledge": Memory k-my_knowledge not found',
    );
  });

  it("hides Load more when hasMoreByKind is false", () => {
    renderWith(emptyList());
    const toggle = screen.getByRole("button", { name: /Gene sets/i });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("No items.")).toBeVisible();
    expect(screen.queryByRole("button", { name: /load more/i })).toBeNull();
  });

  it("opens the section of a focused memory and marks its row", () => {
    useMemoryFocusStore.getState().focusMemory("k-kinase_hunt", "case");
    renderWith({
      ...emptyList(),
      cases: [item("kinase_hunt", "case"), item("vaccine_antigens", "case")],
      knowledge: [item("my_knowledge", "knowledge")],
    });
    expect(screen.getByRole("button", { name: /Cases/i })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByRole("button", { name: /Knowledge/i })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    const rows = screen.getAllByTestId("memory-row-body");
    expect(rows.map((row) => row.getAttribute("aria-current"))).toEqual(["true", null]);
  });
});
