/**
 * A two-search UNION build triggered from a follow-up row: both searches feed
 * the combine, and every stored node is a row of the rail.
 */

import { test, expect } from "../fixtures/test";
import { prompt } from "../fixtures/arcs";
import { COMBINE_SEARCH_NAME } from "../fixtures/ast";
import { LAYOUTS } from "../fixtures/arc-layouts";
import { expectBuild } from "../fixtures/build-checks";
import { readNodes, siteOrganism } from "../fixtures/site-reads";
import { buildOn, combineWith } from "../fixtures/strategy-builds";
import { replayBudget } from "../fixtures/wire";

test.describe("Execution phase", { tag: "@turn" }, () => {
  test("a UNION follow-up row feeds both searches into its combine and lists every node", async ({
    chatPage,
    railPage,
    apiClient,
    page,
    siteId,
  }) => {
    const id = await buildOn(
      chatPage,
      siteId,
      prompt("single-build", `Find all ${siteOrganism(siteId)} genes.`),
    );
    await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleBuild);

    const row = page.getByRole("button", {
      name: /Add the genes of the same organism/,
    });
    await expect(row).toBeEnabled({ timeout: replayBudget(15_000, 60_000) });
    await chatPage.answerCard(() => row.click());
    await expect(chatPage.assistantMessages).toHaveCount(2, {
      timeout: replayBudget(45_000, 240_000),
    });
    await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleUnion);

    const nodes = await readNodes(apiClient, id);
    const combine = combineWith(nodes, "UNION");
    const leafIds = nodes
      .filter((node) => node.searchName !== COMBINE_SEARCH_NAME)
      .map((node) => node.id)
      .sort();
    expect([combine.primaryInput?.id, combine.secondaryInput?.id].sort()).toEqual(
      leafIds,
    );

    await railPage.expectRailPanel();
    await expect(railPage.railStepRows).toHaveCount(LAYOUTS.singleUnion.steps);
    for (const node of nodes) {
      await expect(railPage.railStepRow(node.id ?? "")).toBeVisible();
    }
  });
});
