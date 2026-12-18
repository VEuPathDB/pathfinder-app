/**
 * Credit conversion helpers: 50 credits = $1 USD (1,000 credits = $20 USD).
 * Credits are displayed as rounded integers across user-facing surfaces.
 */
export const CREDITS_PER_USD = 50;

const integerFmt = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
});

export function usdToCredits(usd: number): number {
  if (!Number.isFinite(usd) || usd <= 0) return 0;
  return Math.round(usd * CREDITS_PER_USD);
}

export function remainingCredits(usedUsd: number, limitUsd: number): number {
  return Math.max(0, usdToCredits(limitUsd) - usdToCredits(usedUsd));
}

export function formatCreditsCount(credits: number): string {
  const rounded = !Number.isFinite(credits) || credits <= 0 ? 0 : Math.round(credits);
  return `${integerFmt.format(rounded)} ${rounded === 1 ? "credit" : "credits"}`;
}

export function formatCredits(usd: number): string {
  return formatCreditsCount(usdToCredits(usd));
}

export function formatCreditRate(usdPerMTok: number): string {
  const credits = usdToCredits(usdPerMTok);
  return `${integerFmt.format(credits)} ${credits === 1 ? "credit" : "credits"}`;
}

export function formatResetDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}
