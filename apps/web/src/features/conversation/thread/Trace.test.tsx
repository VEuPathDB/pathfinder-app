/**
 * @vitest-environment jsdom
 */
import { describe, expect, it } from "vitest";
import {
  fireEvent,
  render,
  screen,
  within,
  type RenderResult,
} from "@testing-library/react";

import { Trace, type TraceRunView } from "./Trace";
import type { TraceGroupView, TraceRowView } from "./traceTypes";
import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";

function row(patch: Partial<TraceRowView>): TraceRowView {
  return {
    key: "call_1",
    toolCallId: "call_1",
    toolName: "update_leaf_params",
    summary: "s1 set to GenesByText",
    status: "ok",
    input: {},
    output: null,
    errorText: null,
    ...patch,
  };
}

function group(patch: Partial<TraceGroupView>): TraceGroupView {
  return {
    key: "lead",
    phase: "lead",
    rows: [row({})],
    tokens: 0,
    costUsd: "0",
    state: "completed",
    ...patch,
  };
}

function run(patch: Partial<TraceRunView>): TraceRunView {
  const groups = patch.groups ?? [group({})];
  return {
    groups,
    rowCount: groups.reduce((total, each) => total + each.rows.length, 0),
    running: false,
    ...patch,
  };
}

function element(view: TraceRunView, showUsage = false) {
  return (
    <Trace run={view} showRaw={false} showUsage={showUsage} nameFor={(name) => name} />
  );
}

function draw(view: TraceRunView, showUsage = false) {
  return render(element(view, showUsage));
}

/** The collapsing grid, which carries no testid of its own. */
function rowsBox(view: RenderResult): HTMLElement {
  const box = view.getByTestId("turn-trace").querySelector("div.grid");
  if (!(box instanceof HTMLElement)) throw new Error("the trace drew no rows box");
  return box;
}

/** Whether the rows are furled away, read off the inner wrapper. */
function furl(view: RenderResult): string {
  const inner = rowsBox(view).firstElementChild;
  if (!(inner instanceof HTMLElement)) throw new Error("the rows box is empty");
  return inner.style.visibility;
}

function rowsOf(count: number): TraceRowView[] {
  return Array.from({ length: count }, (_unused, index) =>
    row({ key: `call_${index}`, toolCallId: `call_${index}` }),
  );
}

describe("Trace", () => {
  it("sets no outer margin, so the message container owns the rhythm", () => {
    const view = draw(run({}));
    expect(view.getByTestId("turn-trace").className).toBe("");
  });

  it("counts one step in the singular", () => {
    draw(run({ groups: [group({ rows: rowsOf(1) })] }));
    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent("1 step");
  });

  it("counts seven steps in the plural", () => {
    draw(run({ groups: [group({ rows: rowsOf(7) })] }));
    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent("7 steps");
  });

  it("says Working... while a call is still running", () => {
    const rows = [
      ...rowsOf(6),
      row({ key: "call_7", toolCallId: "call_7", status: "running" }),
    ];
    draw(run({ groups: [group({ rows })], running: true }));
    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent("Working...");
  });

  it("counts the steps of a run its turn stopped, and never says Working...", () => {
    const rows = [
      ...rowsOf(6),
      row({ key: "call_7", toolCallId: "call_7", status: "stopped", summary: null }),
    ];
    const view = draw(
      run({
        groups: [group({ rows })],
      }),
    );
    expect(view.getByTestId("turn-trace-summary")).toHaveTextContent("7 steps");
    expect(view.getByTestId("turn-trace-toggle")).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("says Waiting for you while no call runs and one waits on the user", () => {
    const rows = [
      ...rowsOf(6),
      row({ key: "call_7", toolCallId: "call_7", status: "awaiting-approval" }),
    ];
    draw(run({ groups: [group({ rows })], running: true }));
    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent(
      "Waiting for you",
    );
  });

  it("holds the toggle, the summary and the rows under one testid", () => {
    const view = draw(
      run({ groups: [group({ rows: [row({ status: "running" })] })], running: true }),
    );
    const trace = view.getByTestId("turn-trace");
    expect(within(trace).getByTestId("turn-trace-toggle")).toBeInTheDocument();
    expect(within(trace).getByTestId("turn-trace-summary")).toHaveTextContent(
      "Working...",
    );
    expect(within(trace).getAllByTestId("trace-row")).toHaveLength(1);
  });

  it("starts open mid-run and closed when it mounts settled", () => {
    const open = draw(run({ running: true }));
    expect(rowsBox(open).style.gridTemplateRows).toBe("1fr");
    open.unmount();

    const settled = draw(run({ running: false }));
    expect(rowsBox(settled).style.gridTemplateRows).toBe("0fr");
  });

  it("stays open when the run settles under it", () => {
    const view = draw(run({ running: true }));
    expect(rowsBox(view).style.gridTemplateRows).toBe("1fr");

    view.rerender(element(run({ running: false })));
    expect(rowsBox(view).style.gridTemplateRows).toBe("1fr");
  });

  it("stays closed by the reader even when a new run starts", () => {
    const view = draw(run({ running: true }));
    fireEvent.click(view.getByTestId("turn-trace-toggle"));
    expect(rowsBox(view).style.gridTemplateRows).toBe("0fr");

    view.rerender(element(run({ running: true, rowCount: 3 })));
    expect(rowsBox(view).style.gridTemplateRows).toBe("0fr");
  });

  it("lets the reader close a running trace and open a settled one", () => {
    const open = draw(run({ running: true }));
    fireEvent.click(open.getByTestId("turn-trace-toggle"));
    expect(rowsBox(open).style.gridTemplateRows).toBe("0fr");
    open.unmount();

    const settled = draw(run({ running: false }));
    fireEvent.click(settled.getByTestId("turn-trace-toggle"));
    expect(rowsBox(settled).style.gridTemplateRows).toBe("1fr");
  });

  it("keeps the rows on screen until the collapse has finished", () => {
    const view = draw(run({ running: true }));
    expect(furl(view)).toBe("visible");

    fireEvent.click(view.getByTestId("turn-trace-toggle"));
    expect(furl(view)).toBe("visible");

    fireEvent.transitionEnd(rowsBox(view));
    expect(furl(view)).toBe("hidden");
  });

  it("puts the rows back on screen the moment the reader opens it", () => {
    const view = draw(run({ running: false }));
    expect(furl(view)).toBe("hidden");

    fireEvent.click(view.getByTestId("turn-trace-toggle"));
    expect(furl(view)).toBe("visible");
  });

  it("leaves the rows alone when the opening transition ends", () => {
    const view = draw(run({ running: false }));
    fireEvent.click(view.getByTestId("turn-trace-toggle"));
    fireEvent.transitionEnd(rowsBox(view));
    expect(furl(view)).toBe("visible");
  });

  it("draws its rows under no heading", () => {
    const view = draw(run({}));
    expect(view.queryAllByTestId("trace-group-label")).toHaveLength(0);
    expect(view.getAllByTestId("trace-row")).toHaveLength(1);
  });

  it("prints the turn's model and totals on the summary row when the flag is on", () => {
    const view = render(
      <Trace
        run={run({})}
        showRaw={false}
        showUsage
        nameFor={(name) => name}
        usage={{ model: DEFAULT_MODEL.modelName, tokens: 54100, costUsd: "0.0171" }}
      />,
    );
    const line = view.getByTestId("trace-usage");
    expect(line).toHaveTextContent(`${DEFAULT_MODEL.modelName} - 54.1K, $0.02`);
    expect(line).toHaveAttribute("title", "This turn");
    expect(view.getByTestId("turn-trace-toggle").contains(line)).toBe(true);
  });

  it("prints no turn usage when the dev flag is off", () => {
    const view = render(
      <Trace
        run={run({})}
        showRaw={false}
        showUsage={false}
        nameFor={(name) => name}
        usage={{ model: DEFAULT_MODEL.modelName, tokens: 54100, costUsd: "0.0171" }}
      />,
    );
    expect(view.queryAllByTestId("trace-usage")).toHaveLength(0);
  });

  it("prints no turn usage when the run carries none", () => {
    const view = draw(run({}), true);
    expect(view.queryAllByTestId("trace-usage")).toHaveLength(0);
  });

  it("puts the approval the run is waiting on after the last row", () => {
    const view = render(
      <Trace
        run={run({})}
        showRaw={false}
        showUsage={false}
        nameFor={(name) => name}
        approval={<div data-testid="approval-slot">approve me</div>}
      />,
    );
    const slot = view.getByTestId("approval-slot");
    const rows = view.getAllByTestId("trace-row");
    const lastRow = rows[rows.length - 1];
    if (lastRow === undefined) throw new Error("the trace drew no row");
    expect(
      lastRow.compareDocumentPosition(slot) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeGreaterThan(0);
  });
});
