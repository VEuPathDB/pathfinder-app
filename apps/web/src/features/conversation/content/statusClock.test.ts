import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  currentSeconds,
  formatElapsed,
  getNowSeconds,
  statusLineWith,
  subscribe,
} from "./statusClock";

const BASE_MS = Date.parse("2026-09-01T12:00:00.000Z");
const BASE_SECONDS = Math.floor(BASE_MS / 1000);

const attached: (() => void)[] = [];

function attach(listener: () => void): () => void {
  const unsubscribe = subscribe(listener);
  attached.push(unsubscribe);
  return unsubscribe;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(BASE_MS);
});

afterEach(() => {
  while (attached.length > 0) attached.pop()?.();
  vi.useRealTimers();
});

describe("the shared status clock", () => {
  it("reads the wall clock in whole seconds", () => {
    expect(currentSeconds()).toBe(BASE_SECONDS);
  });

  it("catches up to the wall clock when the first listener arrives", () => {
    vi.setSystemTime(BASE_MS + 600_000);
    attach(() => {});
    expect(getNowSeconds()).toBe(BASE_SECONDS + 600);
  });

  it("advances one second per tick while a listener is attached", () => {
    attach(() => {});
    vi.advanceTimersByTime(3000);
    expect(getNowSeconds()).toBe(BASE_SECONDS + 3);
  });

  it("notifies every listener on each tick from a single interval", () => {
    const first = vi.fn();
    const second = vi.fn();
    attach(first);
    attach(second);
    expect(vi.getTimerCount()).toBe(1);
    vi.advanceTimersByTime(2000);
    expect(first).toHaveBeenCalledTimes(2);
    expect(second).toHaveBeenCalledTimes(2);
  });

  it("stops the interval when the last listener leaves", () => {
    const stopFirst = attach(() => {});
    attach(() => {});
    stopFirst();
    expect(vi.getTimerCount()).toBe(1);
    attached.pop()?.();
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("formatElapsed", () => {
  it("writes seconds under a minute", () => {
    expect(formatElapsed(0)).toBe("0s");
    expect(formatElapsed(45)).toBe("45s");
  });

  it("writes minutes and seconds above a minute", () => {
    expect(formatElapsed(60)).toBe("1m 0s");
    expect(formatElapsed(160)).toBe("2m 40s");
  });

  it("writes ASCII only", () => {
    expect(formatElapsed(160)).not.toMatch(/[^\x20-\x7e]/);
  });
});

describe("statusLineWith", () => {
  it("leaves the label alone while the turn is still sending parts", () => {
    expect(statusLineWith("Planning...", 0)).toBe("Planning...");
    expect(statusLineWith("Planning...", 9)).toBe("Planning...");
  });

  it("appends the elapsed time once the turn goes quiet", () => {
    expect(statusLineWith("Planning...", 10)).toBe("Planning, 10s");
    expect(statusLineWith("Planning...", 160)).toBe("Planning, 2m 40s");
  });

  it("appends to a label that carries no trailing dots", () => {
    expect(statusLineWith("Queued", 160)).toBe("Queued, 2m 40s");
  });
});
