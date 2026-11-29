/**
 * One strategy's life: a five-node build over three searches that the rail
 * lists, then a variant comparison and a count question in the conversation.
 */

import { test, expect } from "../fixtures/test";
import { prompt } from "../fixtures/arcs";
import { COMBINE_SEARCH_NAME } from "../fixtures/ast";
import { GO_TERM, layoutOf } from "../fixtures/arc-layouts";
import { expectBuild } from "../fixtures/build-checks";
import { readNodes, siteOrganism, storedNodes } from "../fixtures/site-reads";
import { signInAsWdkAccount } from "../fixtures/website-login";
import {
  buildOn,
  combineWith,
  expectCountAnswered,
  nodeById,
  nodeBySearch,
} from "../fixtures/strategy-builds";

const TEXT_SEARCH = "GenesByText";

test.describe("Comprehensive strategy lifecycle", { tag: "@turn" }, () => {
  test("build five nodes -> rail lists them -> variants -> count", async ({
    page,
    chatPage,
    railPage,
    siteId,
  }) => {
    const api = page.context().request;
    await signInAsWdkAccount(page.context());

    const id = await buildOn(
      chatPage,
      siteId,
      prompt(
        "combined",
        `Build a ${siteOrganism(siteId)} strategy that combines a product-text search, a GO term search for structural constituent of ribosome and the organism's genes.`,
      ),
    );
    await expect
      .poll(async () => (await storedNodes(api, id)).length, { timeout: 60_000 })
      .toBe(5);
    const built = await readNodes(api, id);
    await expectBuild(page, api, id, siteId, layoutOf(built));
    expect(layoutOf(built).operators).toEqual(["INTERSECT", "UNION"]);
    const union = combineWith(built, "UNION");
    const intersect = combineWith(built, "INTERSECT");
    const textLeaf = nodeBySearch(built, TEXT_SEARCH);
    const goLeaf = nodeBySearch(built, GO_TERM);
    expect([union.primaryInput?.id, union.secondaryInput?.id].sort()).toEqual(
      [textLeaf.id, goLeaf.id].sort(),
    );
    const inputs = [intersect.primaryInput?.id, intersect.secondaryInput?.id];
    expect(inputs).toContain(union.id);
    const lastLeafId = inputs.find((input) => input !== union.id) ?? "";
    expect(nodeById(built, lastLeafId).searchName).not.toBe(COMBINE_SEARCH_NAME);

    await railPage.expectRailPanel();
    await expect(railPage.railStepRows).toHaveCount(5);

    await chatPage.sendAndSettle(
      prompt("variants", "Compare search variants for the text search step."),
    );
    await chatPage.expectVariantComparison();

    await expectCountAnswered(chatPage, api, id, siteId);
  });
});
