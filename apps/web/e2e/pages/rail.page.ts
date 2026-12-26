import { type Locator, type Page, expect } from "@playwright/test";

/**
 * Wall clock a build turn needs before the bottom drawer exposes the vertical
 * Strategy panel switcher.
 *
 * The bottom drawer appears once the strategy refetches on
 * `data-graph-snapshot`, so the bound covers the turn's duration plus worker
 * queue time. A budget only costs wall clock when the assertion fails.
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

  /**
   * Wait for the vertical Strategy panel, switching from the bottom drawer
   * once it appears.
   */
  async expectRailPanel() {
    const vertical = this.page.getByTestId("strategy-switch-vertical");
    await expect(async () => {
      if (await vertical.isVisible()) await vertical.click();
      await expect(this.railPanel).toBeVisible({ timeout: 1_000 });
    }).toPass({ timeout: BUILD_TURN_BUDGET_MS });
  }
}
