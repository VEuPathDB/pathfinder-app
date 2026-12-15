/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Thinking, Thought } from "./ThinkingLine";
import { currentSeconds } from "./statusClock";

const SUMMARY = "**Calculating expected overlap**\n\nThe two lists share 41 genes.";

afterEach(() => {
  vi.useRealTimers();
});

describe("Thinking", () => {
  it("shows the thinking icon and label, and the seconds once the turn goes quiet", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    render(<Thinking since={currentSeconds()} />);
    const line = screen.getByTestId("thinking-line");
    const early = line.textContent;

    act(() => {
      vi.advanceTimersByTime(12_000);
    });

    expect([
      early,
      line.textContent,
      line.querySelectorAll("[data-testid='thinking-icon']").length,
    ]).toEqual(["Thinking...", "Thinking, 12s", 1]);
  });
});

describe("Thought", () => {
  it("marks a finished thought with the thinking icon and defaults collapsed", () => {
    render(<Thought texts={[SUMMARY]} />);

    const thought = screen.getByTestId("thought");
    const button = screen.getByRole("button");
    expect([
      button.textContent,
      button.getAttribute("aria-expanded"),
      thought.querySelectorAll("[data-testid='thinking-icon']").length,
      screen.queryAllByTestId("thinking-body").length,
    ]).toEqual(["Calculating expected overlap", "false", 1, 0]);
  });

  it("opens a finished summary as markdown on click and folds it on second click", async () => {
    render(<Thought texts={[SUMMARY]} />);
    const toggle = screen.getByRole("button", { name: /Calculating expected overlap/ });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");

    await userEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    await screen.findByText("The two lists share 41 genes.");
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      /^The two lists share 41 genes\.$/,
    );

    await userEvent.click(toggle);
    expect([
      toggle.getAttribute("aria-expanded"),
      screen.queryAllByTestId("thinking-body"),
    ]).toEqual(["false", []]);
  });

  it("names thinking with no title by its first sentence and renders it whole when opened", async () => {
    render(<Thought texts={["Weighing the filter. It keeps blood stages."]} />);

    const toggle = screen.getByRole("button");
    expect(toggle.textContent).toBe("Weighing the filter.");

    await userEvent.click(toggle);
    expect(screen.getByTestId("thinking-body").textContent).toBe(
      "Weighing the filter. It keeps blood stages.",
    );
  });

  it("shows angle-bracket placeholders as written", async () => {
    const text =
      '**Offering rows**\n\nI\'ll keep the labels in the "Set <param> to <value> in <step>" format.';
    render(<Thought texts={[text]} />);

    await userEvent.click(screen.getByRole("button", { name: /Offering rows/ }));
    await screen.findByText(/Set <param> to <value> in <step>/);
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      'I\'ll keep the labels in the "Set <param> to <value> in <step>" format.',
    );
  });

  it("auto-opens when autoOpen is true, collapses when superseded, and preserves manual clicks", async () => {
    const view = render(<Thought texts={[SUMMARY]} autoOpen />);
    const toggle = screen.getByRole("button", { name: /Calculating expected overlap/ });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("thinking-body")).toBeInTheDocument();

    view.rerender(<Thought texts={[SUMMARY]} autoOpen={false} />);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryAllByTestId("thinking-body")).toHaveLength(0);

    await userEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("thinking-body")).toBeInTheDocument();

    view.rerender(<Thought texts={[SUMMARY]} autoOpen={false} />);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
  });
});
