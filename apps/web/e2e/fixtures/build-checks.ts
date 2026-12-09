/**
 * What every build shows, asserted against what the site answers: the stored
 * layout, the change line's result count, the rail's step list and the
 * evidence card. The counts are read from the site at run time.
 */

import { type Locator, type Page, expect } from "@playwright/test";

import type { ApiClient } from "./api-client";
import { type Layout, layoutOf } from "./arc-layouts";
import { printed, siteCounts, type SiteCounts, storedNodes } from "./site-reads";
import { replayBudget } from "./wire";
import { RailPage } from "../pages/rail.page";

const LAYOUT_BUDGET_MS = replayBudget(20_000, 60_000);

/** The change lines that state `genes` as the strategy's result. */
export function resultFigure(page: Page, genes: number): Locator {
  return page.locator(`[data-testid="strategy-change-line"][data-count="${genes}"]`);
}

/**
 * Open any Details toggles under one reply's work lines. Work lines mount
 * directly in the stream; raw tool call rows render only when raw tool calls
 * are enabled and Details is expanded.
 */
export async function openTrace(reply: Locator): Promise<void> {
  await expect(reply.getByTestId("work-line")).not.toHaveCount(0, {
    timeout: replayBudget(20_000, 30_000),
  });
  const closed = reply.locator('button[aria-label="Details"][aria-expanded="false"]');
  await closed.evaluateAll((buttons) => {
    for (const button of buttons) (button as HTMLButtonElement).click();
  });
  await expect(closed).toHaveCount(0);
}

/** Work-line action labels in one reply whose text matches `label`. */
export function traceRows(reply: Locator, label: string): Locator {
  return reply.getByTestId("work-line-text").filter({ hasText: label });
}

/**
 * Wait until the stored tree has `layout`, then assert the figure, the rail and
 * the root row read the count the site answers for it. Returns those counts.
 */
export async function expectBuild(
  page: Page,
  api: ApiClient,
  conversationId: string,
  siteId: string,
  layout: Layout,
): Promise<SiteCounts> {
  await expect
    .poll(async () => layoutOf(await storedNodes(api, conversationId)), {
      timeout: LAYOUT_BUDGET_MS,
    })
    .toEqual(layout);
  const counts = await siteCounts(api, conversationId, siteId);

  await expect(resultFigure(page, counts.root)).not.toHaveCount(0);

  const graph = new RailPage(page);
  await graph.expectRailPanel();
  await expect(graph.railHeadline).toContainText(printed(counts.root));
  await expect(graph.railStepRows).toHaveCount(layout.steps);
  await expect(graph.railPanel).toContainText(printed(counts.root));
  return counts;
}

/** The evidence card of a check that states the root count, and no verdict. */
export async function expectEvidence(page: Page, rootCount: number): Promise<Locator> {
  const card = page.getByTestId("data-evidence-card").filter({
    has: page.getByTestId("evidence-steps").filter({ hasText: printed(rootCount) }),
  });
  await expect(card).not.toHaveCount(0, { timeout: replayBudget(20_000, 60_000) });
  await expect(card.getByTestId("evidence-verdict")).toHaveCount(0);
  return card;
}

/** The card lists the site's checks, and the site answered every one without a failure. */
export async function expectNoCheckFailed(card: Locator): Promise<void> {
  const results = card.getByTestId("evidence-check").locator("td:nth-child(2)");
  await expect(results).not.toHaveCount(0);
  for (const result of await results.allTextContents())
    expect(result.trim()).not.toMatch(/^(Failed|No answer from the site)$/);
}

/**
 * The check's controls caveat as the ledger words it: the positives returned
 * when one is missed, the negatives returned when one comes back.
 */
export function controlsCaveat(
  recovered: number,
  positives: number,
  admitted: number,
  negatives: number,
): string {
  return [
    ...(recovered < positives
      ? [`${recovered} of ${positives} positive controls returned`]
      : []),
    ...(admitted > 0 ? [`${admitted} of ${negatives} negative controls returned`] : []),
  ].join("; ");
}

/** The gene ids an evidence card's sampled-gene table lists, one per body row. */
export async function sampledGeneIds(card: Locator): Promise<string[]> {
  return card
    .getByTestId("evidence-sampled-genes")
    .locator("tbody tr")
    .evaluateAll((rows) =>
      rows.map((row) => row.querySelector("td")?.textContent.trim() ?? ""),
    );
}
