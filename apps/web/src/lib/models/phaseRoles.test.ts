import { describe, expect, it } from "vitest";
import {
  PHASE_LABELS,
  PICKABLE_ROLE_DESCRIPTIONS,
  isPickableRole,
  promptRole,
  phaseDescription,
  phaseLabel,
} from "./phaseRoles";

const INTERNAL = /\b(EDA|WDK|FRAME|BUILD|VERIFY|Frame|Ledger|Lead|sub-agent)\b/;

describe("phase role metadata", () => {
  it("labels every role the tiers carry", () => {
    expect(PHASE_LABELS).toEqual({
      explore: "Assistant",
      auditor: "Auditing",
      audit_review: "Reviewing",
    });
  });

  it("describes the one role a researcher picks a model for", () => {
    expect(PICKABLE_ROLE_DESCRIPTIONS).toEqual({
      explore: "Talks with you, works your question through and builds the strategy.",
    });
    expect(phaseDescription("explore")).toBe(
      "Talks with you, works your question through and builds the strategy.",
    );
    expect(isPickableRole("explore")).toBe(true);
    expect(isPickableRole("lead")).toBe(false);
  });

  it("names the role whose model reads each assistant's messages", () => {
    expect([
      promptRole("strategist"),
      promptRole("audit"),
      promptRole("helper"),
    ]).toEqual(["explore", "auditor", "helper"]);
  });

  it("labels the audit roles and offers no pick for them", () => {
    expect(phaseLabel("auditor")).toBe("Auditing");
    expect(phaseLabel("audit_review")).toBe("Reviewing");
    expect(isPickableRole("auditor")).toBe(false);
    expect(isPickableRole("audit_review")).toBe(false);
  });

  it("falls back to the role name for a label", () => {
    expect(phaseLabel("curation")).toBe("curation");
  });

  it("names no internal word in a label or a description", () => {
    for (const text of [
      ...Object.values(PHASE_LABELS),
      ...Object.values(PICKABLE_ROLE_DESCRIPTIONS),
    ]) {
      expect(INTERNAL.test(text), text).toBe(false);
    }
  });
});
