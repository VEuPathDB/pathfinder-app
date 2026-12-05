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
  it("shows a moving mark and the seconds while the model thinks", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    render(<Thinking since={currentSeconds()} />);

    act(() => {
      vi.advanceTimersByTime(3000);
    });

    const line = screen.getByTestId("thinking-line");
    expect([line.textContent, screen.getByTestId("thinking-mark").className]).toEqual([
      "✻Thinking...3s",
      expect.stringContaining("animate-pulse"),
    ]);
  });
});

describe("Thought", () => {
  it("folds a finished summary to its title and opens it as markdown", async () => {
    render(<Thought texts={[SUMMARY]} />);
    const toggle = screen.getByRole("button", { name: /Calculating expected overlap/ });
    expect([
      toggle.getAttribute("aria-expanded"),
      screen.queryAllByTestId("thinking-body"),
    ]).toEqual(["false", []]);

    await userEvent.click(toggle);

    await screen.findByText("The two lists share 41 genes.");
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      /^The two lists share 41 genes\.$/,
    );
  });

  it("names thinking with no title Thought and opens it whole", async () => {
    render(<Thought texts={["Weighing the filter."]} />);

    await userEvent.click(screen.getByRole("button"));

    expect([
      screen.getByRole("button").textContent,
      screen.getByTestId("thinking-body").textContent,
    ]).toEqual(["✻Thought", "Weighing the filter."]);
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
});
