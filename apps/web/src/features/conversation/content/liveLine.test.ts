import { describe, expect, it } from "vitest";

import {
  selectLastChange,
  selectStatusLabel,
  selectThoughtLive,
  type LivePart,
} from "./liveLine";

/**
 * A turn that waits for a worker sends no chunks of its own, so the running
 * message says only "Thinking..." while nothing is happening yet. The
 * dispatcher stamps the waiting turn with `data-turn-status {label: "Queued"}`
 * and this selector is what puts that word on screen.
 */

function running(...labels: (string | null)[]) {
  return {
    status: { type: "running" },
    content: labels.map((label) =>
      label === null
        ? { type: "text", text: "hello", status: { type: "complete" } }
        : { type: "data-turn-status", data: { label } },
    ),
  };
}

function ending(...parts: LivePart[]) {
  return { status: { type: "running" }, content: parts };
}

function thinking(state: "running" | "complete"): LivePart {
  return { type: "reasoning", text: "I am reading", status: { type: state } };
}

function workLine(status: "running" | "ok"): LivePart {
  const line = {
    action: "Reading the strategy",
    result: null,
    reason: null,
    status,
    callIds: ["c1"],
  };
  return { type: "data", name: "work-lines", data: { lines: [line] } };
}

describe("selectStatusLabel", () => {
  it("says Queued while the turn waits for a worker", () => {
    expect(selectStatusLabel(running("Queued"))).toBe("Queued");
  });

  it("moves on to the label the worker sends when it starts the turn", () => {
    expect(selectStatusLabel(running("Queued", "Starting the turn"))).toBe(
      "Starting the turn",
    );
  });

  it("keeps the last label a turn reported", () => {
    expect(
      selectStatusLabel(
        running(
          "Queued",
          "Starting the turn",
          "Recalling earlier work and reading the thread",
        ),
      ),
    ).toBe("Recalling earlier work and reading the thread");
  });

  it("falls back to Thinking... when the turn reported no status", () => {
    expect(selectStatusLabel(running(null))).toBe("Thinking...");
  });

  it("withdraws the label an empty one follows", () => {
    expect(selectStatusLabel(running("Queued", "Waiting for PlasmoDB", ""))).toBe(
      "Queued",
    );
  });

  it("also accepts the generic data part shape", () => {
    expect(
      selectStatusLabel({
        status: { type: "running" },
        content: [{ type: "data", name: "turn-status", data: { label: "Queued" } }],
      }),
    ).toBe("Queued");
  });

  it("says nothing for a message that is no longer running", () => {
    expect(
      selectStatusLabel({ ...running("Queued"), status: { type: "complete" } }),
    ).toBe(null);
    expect(selectStatusLabel(undefined)).toBe(null);
  });

  it("leaves Thinking... to the thought that streams last", () => {
    expect([
      selectStatusLabel(ending(thinking("running"))),
      selectStatusLabel(ending(thinking("complete"))),
      selectStatusLabel(
        ending(
          { type: "data-turn-status", data: { label: "Thinking..." } },
          thinking("running"),
        ),
      ),
    ]).toEqual([null, "Thinking...", null]);
  });

  it("keeps a status other than thinking on the status line while a work line runs", () => {
    expect(
      selectStatusLabel(
        ending(workLine("running"), {
          type: "data-turn-status",
          data: { label: "Waiting for PlasmoDB" },
        }),
      ),
    ).toBe("Waiting for PlasmoDB");
  });

  it("keeps a status other than thinking while a thought streams", () => {
    expect([
      selectStatusLabel(
        ending(
          { type: "data-turn-status", data: { label: "Queued" } },
          thinking("running"),
        ),
      ),
      selectStatusLabel(running("Waiting for PlasmoDB", null)),
    ]).toEqual(["Queued", "Waiting for PlasmoDB"]);
  });

  it("steps aside while a work line runs or reply text streams", () => {
    expect([
      selectStatusLabel(ending(workLine("running"))),
      selectStatusLabel(ending(workLine("ok"))),
      selectStatusLabel(
        ending({ type: "text", text: "Here", status: { type: "running" } }),
      ),
      selectStatusLabel(
        ending({ type: "text", text: "Here", status: { type: "complete" } }),
      ),
    ]).toEqual([null, "Thinking...", null, "Thinking..."]);
  });
});

describe("selectThoughtLive", () => {
  it("gives the live line to a thought only while it streams last under no other status", () => {
    expect([
      selectThoughtLive(ending(thinking("running"))),
      selectThoughtLive(ending(thinking("complete"))),
      selectThoughtLive(
        ending(
          { type: "data-turn-status", data: { label: "Queued" } },
          thinking("running"),
        ),
      ),
      selectThoughtLive({
        ...ending(thinking("running")),
        status: { type: "complete" },
      }),
    ]).toEqual([true, false, false, false]);
  });
});

describe("selectLastChange", () => {
  it("changes when a part arrives or the last part changes status, and not while it streams", () => {
    const streaming = ending({
      type: "text",
      text: "Her",
      status: { type: "running" },
    });
    const more = ending({
      type: "text",
      text: "Here are",
      status: { type: "running" },
    });
    const done = ending({
      type: "text",
      text: "Here are",
      status: { type: "complete" },
    });
    const next = ending(done.content[0]!, workLine("running"));
    expect([streaming, more, done, next].map((m) => selectLastChange(m))).toEqual([
      "1:running",
      "1:running",
      "1:complete",
      "2:",
    ]);
  });
});
