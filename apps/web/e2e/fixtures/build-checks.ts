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
  const activityToggle = reply.getByTestId("activity-trace-toggle");
  if (
    (await activityToggle.count()) > 0 &&
    (await activityToggle.getAttribute("aria-expanded")) === "false"
  ) {
    await activityToggle.click();
  }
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
