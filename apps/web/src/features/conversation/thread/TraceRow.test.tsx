/**
 * @vitest-environment jsdom
 */
import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import type { TraceRowStatus } from "@veupathdb/assistant-client";

import { TraceRow } from "./TraceRow";
import type { TraceRowView } from "./traceTypes";

function row(patch: Partial<TraceRowView>): TraceRowView {
  return {
    key: "call_1",
    toolCallId: "call_1",
    toolName: "preview_study_subset",
    action: "Previewed samples",
    result: "6 of 12 Sample",
    status: "ok",
    input: { entityId: "ENT_8151325d" },
    output: { count: 6 },
    errorText: null,
    ...patch,
  };
}

function label(name: string): string {
  return name === "preview_study_subset" ? "Preview samples" : name;
}

const GLYPHS: readonly (readonly [TraceRowStatus, string])[] = [
  ["running", "animate-spin"],
  ["ok", "text-success"],
  ["empty", "text-warning"],
  ["warn", "text-warning"],
  ["error", "text-destructive"],
  ["corrected", "text-foreground/75"],
  ["denied", "text-muted-foreground"],
  ["awaiting-approval", "text-warning"],
  ["stopped", "text-muted-foreground"],
];

describe("TraceRow", () => {
  it.each(GLYPHS)("draws the %s status with its own glyph class", (status, css) => {
    render(<TraceRow row={row({ status })} nameFor={label} />);
    expect(screen.getByTestId("trace-row-status")).toHaveClass(css);
    expect(screen.getByTestId("trace-row")).toHaveTextContent("Preview samples");
  });

  it.each(GLYPHS)("names the %s status on the glyph", (status) => {
    render(<TraceRow row={row({ status })} nameFor={label} />);
    expect(screen.getByTestId("trace-row-status")).toHaveAttribute(
      "data-status",
      status,
    );
  });

  it("shares the solid yellow warning triangle for empty and warn and gives other statuses distinct glyphs", () => {
    const seen = GLYPHS.map(([status]) => {
      render(<TraceRow row={row({ status })} nameFor={label} />);
      const glyph = screen.getAllByTestId("trace-row-status").at(-1);
      return [
        status,
        glyph?.getAttribute("data-icon") ?? glyph?.getAttribute("class") ?? "",
      ] as const;
    });
    const byStatus = new Map(seen);
    expect(byStatus.get("empty")).toBe("warning-sign");
    expect(byStatus.get("empty")).toBe(byStatus.get("warn"));
    const uniqueNonEmpty = seen
      .filter(([status]) => status !== "empty")
      .map(([, id]) => id);
    expect(new Set(uniqueNonEmpty).size).toBe(GLYPHS.length - 1);
  });

  it("draws a call its turn left open with a still glyph", () => {
    render(<TraceRow row={row({ status: "stopped" })} nameFor={label} />);
    expect(screen.getByTestId("trace-row-status")).not.toHaveClass("animate-spin");
  });

  it("reads the word its turn left the call with, when the call wrote none", () => {
    render(
      <TraceRow
        row={row({ status: "stopped", action: null, result: null })}

        nameFor={label}
      />,
    );
    expect(screen.getByTestId("trace-row-summary")).toHaveTextContent("Not finished");
  });

  it("reads the verb, then the call's action and its result", () => {
    render(<TraceRow row={row({})} nameFor={label} />);
    const line = screen.getByTestId("trace-row");
    expect(line).toHaveTextContent("Preview samples");
    expect(within(line).getByTestId("trace-row-summary").textContent).toBe(
      "Previewed samples, 6 of 12 Sample",
    );
  });

  it("reads the action alone when the call returned no result", () => {
    render(<TraceRow row={row({ result: null })} nameFor={label} />);
    expect(screen.getByTestId("trace-row-summary").textContent).toBe(
      "Previewed samples",
    );
  });

  it("draws no summary element for a call that wrote no line", () => {
    render(<TraceRow row={row({ action: null, result: null })} nameFor={label} />);
    expect(screen.queryAllByTestId("trace-row-summary")).toHaveLength(0);
  });

  it("draws no summary element for a line that came through empty", () => {
    render(<TraceRow row={row({ action: "", result: "" })} nameFor={label} />);
    expect(screen.queryAllByTestId("trace-row-summary")).toHaveLength(0);
    expect(screen.getByTestId("trace-row")).toHaveTextContent("Preview samples");
  });

  it("reads the error text in place of the summary when the call failed", () => {
    render(
      <TraceRow
        row={row({
          status: "error",
          action: null,
          result: null,
          errorText: "WDK rejected the search",
        })}

        nameFor={label}
      />,
    );
    expect(screen.getByTestId("trace-row-summary")).toHaveTextContent(
      "WDK rejected the search",
    );
  });

  it("reads why a corrected call was handed back, in place of its summary", () => {
    render(
      <TraceRow
        row={row({
          status: "corrected",
          action: null,
          result: null,
          errorText: "dataset records cannot be counted by genome_assembly",
        })}

        nameFor={label}
      />,
    );
    expect(screen.getByTestId("trace-row-summary")).toHaveTextContent(
      "dataset records cannot be counted by genome_assembly",
    );
    expect(screen.getByTestId("trace-row-status")).not.toHaveClass("text-destructive");
  });

  it("reads a retry's validation errors as a sentence, not as JSON", () => {
    render(
      <TraceRow
        row={row({
          status: "corrected",
          action: null,
          result: null,
          errorText:
            '[{"type":"string_too_short","loc":["reply"],"msg":"String should have at least 20 characters","input":"[mock] Two"}]',
        })}

        nameFor={label}
      />,
    );
    expect(screen.getByTestId("trace-row-summary")).toHaveTextContent(
      "1 validation error: reply: String should have at least 20 characters",
    );
  });

  it("clips a long error to a word boundary and ends it in three periods", () => {
    const long = "alpha ".repeat(40).trim();
    render(
      <TraceRow
        row={row({ status: "error", action: null, result: null, errorText: long })}

        nameFor={label}
      />,
    );
    const text = screen.getByTestId("trace-row-summary").textContent;
    expect(text).toBe(`${"alpha ".repeat(20).trim()}...`);
    expect(text.length).toBe(122);
  });

  it("holds the call's own input and output", () => {
    const view = render(<TraceRow row={row({})} nameFor={label} />);
    expect(view.getAllByTestId("trace-row-raw")).toHaveLength(1);
    const raw = view.getByTestId("trace-row-raw");
    expect(raw).toHaveTextContent("entityId");
    expect(raw).toHaveTextContent("ENT_8151325d");
    expect(raw).toHaveTextContent("count");
  });

  it("keeps the tool call part testid the thread has always carried", () => {
    render(<TraceRow row={row({})} nameFor={label} />);
    const part = screen.getByTestId("tool-call-part");
    expect(part.querySelectorAll('[data-testid="trace-row"]')).toHaveLength(1);
  });
});
