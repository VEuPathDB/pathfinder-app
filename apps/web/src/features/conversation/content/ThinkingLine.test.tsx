/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReasoningMessagePartProps } from "@assistant-ui/react";

import { ThinkingLine } from "./ThinkingLine";

const SUMMARY = "**Calculating expected overlap**\n\nThe two lists share 41 genes.";

function part(
  text: string,
  status: ReasoningMessagePartProps["status"],
): ReasoningMessagePartProps {
  return { type: "reasoning", text, status };
}

afterEach(() => {
  vi.useRealTimers();
});

describe("ThinkingLine", () => {
  it("shows a moving mark and the seconds while the model thinks", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    render(<ThinkingLine {...part("", { type: "running" })} />);

    act(() => {
      vi.advanceTimersByTime(3000);
    });

    const line = screen.getByTestId("thinking-line");
    expect([line.textContent, screen.getByTestId("thinking-mark").className]).toEqual([
      "✻Thinking...3s",
      expect.stringContaining("animate-pulse"),
    ]);
  });

  it("folds a finished summary to its title and opens it as markdown", async () => {
    render(<ThinkingLine {...part(SUMMARY, { type: "complete" })} />);
    const toggle = screen.getByRole("button", { name: /Calculating expected overlap/ });
    expect([
      toggle.getAttribute("aria-expanded"),
      screen.queryAllByTestId("thinking-body"),
    ]).toEqual(["false", []]);

    await userEvent.click(toggle);

    await screen.findByText("The two lists share 41 genes.");
    expect(
      screen.getByTestId("thinking-body").querySelector("[data-streamdown='strong']")
        ?.textContent,
    ).toBe("Calculating expected overlap");
  });

  it("reads the same after it streamed live as after a reload", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    const live = render(
      <ThinkingLine {...part("Weighing the filter.", { type: "running" })} />,
    );
    act(() => {
      vi.advanceTimersByTime(5000);
    });
    live.rerender(
      <ThinkingLine {...part("Weighing the filter.", { type: "complete" })} />,
    );
    const streamed = screen.getByRole("button").textContent;
    live.unmount();

    render(<ThinkingLine {...part("Weighing the filter.", { type: "complete" })} />);

    expect([streamed, screen.getByRole("button").textContent]).toEqual([
      "✻Thought",
      "✻Thought",
    ]);
  });

  it("shows angle-bracket placeholders as written", async () => {
    const text =
      '**Offering rows**\n\nI\'ll keep the labels in the "Set <param> to <value> in <step>" format.';
    render(<ThinkingLine {...part(text, { type: "complete" })} />);

    await userEvent.click(screen.getByRole("button", { name: /Offering rows/ }));

    await screen.findByText(/Set <param> to <value> in <step>/);
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      'I\'ll keep the labels in the "Set <param> to <value> in <step>" format.',
    );
  });

  it("draws nothing for a finished part with no text", () => {
    const { container } = render(<ThinkingLine {...part("", { type: "complete" })} />);

    expect(container).toBeEmptyDOMElement();
  });
});
