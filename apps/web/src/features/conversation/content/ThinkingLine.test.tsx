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
  it("shows the model's icon and the word, and the seconds once the turn goes quiet", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    render(<Thinking since={currentSeconds()} provider="anthropic" />);
    const line = screen.getByTestId("thinking-line");
    const early = line.textContent;

    act(() => {
      vi.advanceTimersByTime(12_000);
    });

    expect([
      early,
      line.textContent,
      [...line.querySelectorAll("[data-testid]")].map((node) =>
        node.getAttribute("data-provider"),
      ),
    ]).toEqual(["Thinking...", "Thinking, 12s", ["anthropic"]]);
  });
});

describe("Thought", () => {
  it("marks a finished thought with the icon of the model that wrote it", () => {
    render(<Thought texts={[SUMMARY]} provider="openai" />);

    const button = screen.getByRole("button");
    expect([
      button.textContent,
      [...button.querySelectorAll("[data-testid]")].map((node) =>
        node.getAttribute("data-provider"),
      ),
    ]).toEqual(["Calculating expected overlap", ["openai"]]);
  });

  it("draws the title alone when the model is unknown", () => {
    render(<Thought texts={[SUMMARY]} provider={null} />);

    const button = screen.getByRole("button");
    expect([button.textContent, button.querySelectorAll("svg").length]).toEqual([
      "Calculating expected overlap",
      0,
    ]);
  });

  it("folds a finished summary to its title and opens it as markdown", async () => {
    render(<Thought texts={[SUMMARY]} provider={null} />);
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

  it("names thinking with no title by its first sentence and opens it whole", async () => {
    render(
      <Thought
        texts={["Weighing the filter. It keeps blood stages."]}
        provider={null}
      />,
    );

    await userEvent.click(screen.getByRole("button"));

    expect([
      screen.getByRole("button").textContent,
      screen.getByTestId("thinking-body").textContent,
    ]).toEqual(["Weighing the filter.", "Weighing the filter. It keeps blood stages."]);
  });

  it("shows angle-bracket placeholders as written", async () => {
    const text =
      '**Offering rows**\n\nI\'ll keep the labels in the "Set <param> to <value> in <step>" format.';
    render(<Thought texts={[text]} provider={null} />);

    await userEvent.click(screen.getByRole("button", { name: /Offering rows/ }));

    await screen.findByText(/Set <param> to <value> in <step>/);
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      'I\'ll keep the labels in the "Set <param> to <value> in <step>" format.',
    );
  });
});
