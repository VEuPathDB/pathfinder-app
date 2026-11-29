import { type Locator, type Page, expect } from "@playwright/test";

import { ROUTE_TIMEOUT_MS } from "./navigation";

/**
 * Wall clock a build turn needs before the rail can list its steps.
 *
 * The rail panel appears on the `data-graph-snapshot` chunk, so the bound is
 * the turn's own duration plus the time it waits for a free worker slot.
 * Measured build turns run 12 s to 30 s across sites, and a turn queued behind
 * another adds about as much again. A budget only costs wall clock when the
 * assertion fails.
 */
const BUILD_TURN_BUDGET_MS = 180_000;

/** Page object for the rail's Strategy panel on `/conversation/[id]`. */
export class RailPage {
  constructor(private page: Page) {}

  /** The vertical step list panel rendered in the right rail. */
  get railPanel(): Locator {
    return this.page.getByTestId("rail-strategy-panel");
  }

  /** Every step row inside the compact view in the rail. */
  get railStepRows(): Locator {
    return this.page
      .getByTestId("compact-strategy-view")
      .locator("[data-testid^='compact-step-row-']");
  }

  /** A specific step row in the rail by step id. */
  railStepRow(stepId: string): Locator {
    return this.page.getByTestId(`compact-step-row-${stepId}`);
  }

  /** The result count and its noun at the top of the rail panel. */
  get railHeadline(): Locator {
    return this.page.getByTestId("strategy-headline");
  }

  /** Bring the rail's Strategy panel on screen, with steps or without. */
  async showRailStrategy() {
    // The rail mounts with the conversation, so a page still rendering is not
    // read as one whose panel is already open.
    await expect(this.page.getByTestId("message-composer")).toBeVisible({
      timeout: ROUTE_TIMEOUT_MS,
    });
    const open = this.page.getByRole("button", { name: "Open Strategy", exact: true });
    if ((await open.count()) > 0) {
      await open.click();
    }
  }

  /** The Strategy panel's heading when the conversation holds no strategy. */
  get railEmptyHeading(): Locator {
    return this.page.getByText("No strategy built yet", { exact: true });
  }

  /**
   * Wait for the rail's Strategy panel, opening it when it is closed. The rail
   * does not open itself when it would float over the thread.
   */
  async expectRailPanel() {
    const open = this.page.getByRole("button", { name: "Open Strategy", exact: true });
    await expect(async () => {
      if (await open.isVisible()) await open.click();
      await expect(this.railPanel).toBeVisible({ timeout: 1_000 });
    }).toPass({ timeout: BUILD_TURN_BUDGET_MS });
  }
}
