import { describe, expect, it } from "vitest";

import {
  CREDITS_PER_USD,
  formatCreditRate,
  formatCredits,
  formatCreditsCount,
  formatResetDate,
  remainingCredits,
  usdToCredits,
} from "./credits";

describe("credits conversion", () => {
  it("converts $20 USD to 1,000 integer credits", () => {
    expect(CREDITS_PER_USD).toBe(50);
    expect(usdToCredits(20)).toBe(1000);
    expect(usdToCredits(1)).toBe(50);
    expect(usdToCredits(0.03)).toBe(2);
    expect(usdToCredits(0)).toBe(0);
    expect(usdToCredits(-5)).toBe(0);
  });

  it("computes clamped remaining credits and formats reset dates in UTC", () => {
    expect(remainingCredits(1.25, 10)).toBe(437);
    expect(remainingCredits(12, 10)).toBe(0);
    expect(formatResetDate("2026-12-01T00:00:00Z")).toBe("Dec 1");
  });

  it("formats singular and plural integer credit labels", () => {
    expect(formatCredits(0)).toBe("0 credits");
    expect(formatCredits(0.02)).toBe("1 credit");
    expect(formatCredits(1.25)).toBe("63 credits");
    expect(formatCredits(20)).toBe("1,000 credits");
    expect(formatCreditsCount(1)).toBe("1 credit");
    expect(formatCreditsCount(1250)).toBe("1,250 credits");
  });

  it("formats per-MTok model rates as integer credits", () => {
    expect(formatCreditRate(3)).toBe("150 credits");
    expect(formatCreditRate(0.02)).toBe("1 credit");
    expect(formatCreditRate(0)).toBe("0 credits");
  });
});
