import { describe, expect, it } from "vitest";

import { rowSwitch } from "./rowSwitch";

describe("rowSwitch", () => {
  it("switches a Build thread to Auto for a question row and says so", () => {
    expect(rowSwitch("build", "ask")).toEqual({
      mode: "auto",
      note: "switches to Auto",
    });
  });

  it.each(["auto", "explore"] as const)(
    "leaves a question row in %s as it is, with no note",
    (mode) => {
      expect(rowSwitch(mode, "ask")).toBeNull();
    },
  );

  it.each(["auto", "explore"] as const)(
    "switches %s to Build for a build row, with no note",
    (mode) => {
      expect(rowSwitch(mode, "build")).toEqual({ mode: "build", note: null });
    },
  );

  it("leaves a Build thread as it is for a build row or a change row", () => {
    expect([rowSwitch("build", "build"), rowSwitch("build", "add_step")]).toEqual([
      null,
      null,
    ]);
  });
});
