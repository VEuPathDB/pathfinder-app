// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import type { MemoryItem } from "@strategist/shared";
import { MemoryEditor } from "./MemoryEditor";

afterEach(() => {
  cleanup();
});

const item: MemoryItem = {
  key: "k1",
  value: {
    kind: "knowledge",
    name: "My note",
    summary: "A short summary",
    tags: ["tagA", "tagB"],
    content: { foo: 1 },
    autoRetrieve: true,
    createdAt: new Date().toISOString(),
  },
};

describe("MemoryEditor", () => {
  it("initializes inputs from item.value with collapsed JSON disclosure", () => {
    render(<MemoryEditor open item={item} onSave={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByLabelText(/^name$/i)).toHaveValue("My note");
    expect(screen.getByLabelText(/^summary$/i)).toHaveValue("A short summary");
    expect(screen.getByLabelText(/^tags/i)).toHaveValue("tagA, tagB");
    expect(screen.getByLabelText(/auto-retrieve/i)).toBeChecked();
    expect(
      screen.getByText("Advanced details (JSON)").closest("details"),
    ).not.toHaveAttribute("open");
  });

  it("disables Save when name or summary is blank or JSON content is invalid", () => {
    render(<MemoryEditor open item={item} onSave={vi.fn()} onCancel={vi.fn()} />);
    const save = screen.getByRole("button", { name: /^save$/i });
    expect(save).toBeEnabled();

    fireEvent.change(screen.getByLabelText(/^name$/i), { target: { value: "   " } });
    expect(save).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "My note" },
    });
    fireEvent.change(screen.getByLabelText(/^content/i), {
      target: { value: "not json {" },
    });
    expect(save).toBeDisabled();
    expect(
      screen.getByText("Advanced details (JSON)").closest("details"),
    ).toHaveAttribute("open");
  });

  it("calls onSave with the edited MemoryEditRequest", () => {
    const onSave = vi.fn();
    render(<MemoryEditor open item={item} onSave={onSave} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Updated" },
    });
    fireEvent.change(screen.getByLabelText(/^tags/i), {
      target: { value: "x, y" },
    });
    fireEvent.change(screen.getByLabelText(/^content/i), {
      target: { value: '{"bar": 2}' },
    });
    fireEvent.click(screen.getByLabelText(/auto-retrieve/i));
    fireEvent.click(screen.getByRole("button", { name: /^save$/i }));
    expect(onSave).toHaveBeenCalledWith({
      name: "Updated",
      summary: "A short summary",
      tags: ["x", "y"],
      content: { bar: 2 },
      autoRetrieve: false,
    });
  });

  it("creates a new memory with selected kind and site scope", () => {
    const onCreate = vi.fn();
    render(
      <MemoryEditor
        open
        item={null}
        siteId="plasmodb"
        onCreate={onCreate}
        onCancel={vi.fn()}
      />,
    );
    fireEvent.change(screen.getByLabelText(/^kind$/i), {
      target: { value: "knowledge" },
    });
    fireEvent.change(screen.getByLabelText(/^site scope$/i), {
      target: { value: "all" },
    });
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Pf3D7 reference" },
    });
    fireEvent.change(screen.getByLabelText(/^summary$/i), {
      target: { value: "Use Pf3D7 genome build" },
    });
    fireEvent.click(screen.getByRole("button", { name: /save memory/i }));
    expect(onCreate).toHaveBeenCalledWith({
      kind: "knowledge",
      name: "Pf3D7 reference",
      summary: "Use Pf3D7 genome build",
      tags: [],
      content: {},
      autoRetrieve: true,
      siteId: null,
    });
  });

  it("disables submit and cancel while saving", () => {
    render(
      <MemoryEditor open item={item} isSaving onSave={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(screen.getByRole("button", { name: /saving/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /cancel/i })).toBeDisabled();
  });

  it("calls onCancel when cancel is clicked", () => {
    const onCancel = vi.fn();
    render(<MemoryEditor open item={item} onSave={vi.fn()} onCancel={onCancel} />);
    fireEvent.click(screen.getByRole("button", { name: /cancel/i }));
    expect(onCancel).toHaveBeenCalled();
  });

  it("does not render when open is false", () => {
    const { container } = render(
      <MemoryEditor open={false} item={item} onSave={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(container.textContent).toBe("");
  });
});
