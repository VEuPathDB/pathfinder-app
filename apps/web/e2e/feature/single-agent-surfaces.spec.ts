/**
 * Single-agent UI surfaces: Explore readings to Build with work lines, turn
 * summary, follow-up rows, usage/raw-call toggles, exports, memory writes, and
 * 1024 px layout accessibility. Only the model is mocked.
 */

import { AxeBuilder } from "@axe-core/playwright";
import type { MemoryListResponse } from "@strategist/shared/generated/types/MemoryListResponse";

import { test, expect } from "../fixtures/test";
import { prompt } from "../fixtures/arcs";
import { LAYOUTS } from "../fixtures/arc-layouts";
import { expectBuild, openTrace } from "../fixtures/build-checks";
import { siteOrganism } from "../fixtures/site-reads";
import { buildOn } from "../fixtures/strategy-builds";
import { replayBudget } from "../fixtures/wire";

test.describe("Single-agent UI surfaces", { tag: "@turn" }, () => {
  test("Explore proposes readings, and Build shows work lines, summary facts, and follow-up rows", async ({
    chatPage,
    apiClient,
    page,
    siteId,
  }) => {
    const organism = siteOrganism(siteId);
    await chatPage.startOn(siteId);

    await chatPage.sendAndSettle(
      prompt("explore", `Which ${organism} genes have a predicted signal peptide?`),
    );
    await expect(page.getByTestId("explore-mark")).toHaveCount(0);
    await expect(page.getByTestId("follow-up-count")).toHaveCount(0);
    await expect(page.getByTestId("follow-up-arrow")).toHaveCount(1);

    await chatPage.sendAndSettle(prompt("single-build", `Find all ${organism} genes.`));
    const id = chatPage.lastStrategyId ?? "";
    const counts = await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleBuild);

    const reply = chatPage.replyCounting(counts.root);
    await expect(reply.getByTestId("work-line")).toHaveCount(2);
    await expect(reply.getByTestId("strategy-change-line")).toHaveCount(1);
    await expect(reply.getByRole("link", { name: "Download CSV" })).toHaveCount(1);
    const keepRow = reply.getByRole("button", {
      name: /Keep those of the same organism/,
    });
    await expect(keepRow).toBeEnabled();
    await expect(
      reply.getByRole("button", { name: /Add the genes of the same organism/ }),
    ).toBeEnabled();

    const rowChatRequestPromise = page.waitForRequest(
      (req) => /\/api\/v1\/chat$/.test(req.url()) && req.method() === "POST",
    );
    await chatPage.answerCard(() => keepRow.click());
    const rowChatBody = (await rowChatRequestPromise).postDataJSON() as {
      rowId?: unknown;
    };
    expect(typeof rowChatBody.rowId === "string" && rowChatBody.rowId.length > 0).toBe(
      true,
    );
    await expect(chatPage.assistantMessages).toHaveCount(3);
    await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleIntersect);
    await expect(page.getByTestId("strategy-change-line")).toHaveCount(2);
  });

  test("Advanced settings toggle token usage and raw tool call rows on a build reply", async ({
    chatPage,
    settingsPage,
    apiClient,
    page,
    siteId,
  }) => {
    const id = await buildOn(
      chatPage,
      siteId,
      prompt("single-build", `Find all ${siteOrganism(siteId)} genes.`),
    );
    const counts = await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleBuild);
    const reply = chatPage.replyCounting(counts.root);

    await expect(reply.getByTestId("trace-usage")).toHaveCount(0);
    const footer = page.getByTestId("spend-ring");
    await expect(footer).toBeVisible();

    await settingsPage.open();
    await settingsPage.openTab("Advanced");
    await page
      .getByRole("dialog", { name: "Settings", exact: true })
      .getByRole("switch", { name: "Show token usage" })
      .setChecked(true);
    await settingsPage.close();
    await expect(reply.getByTestId("trace-usage")).toHaveCount(1, {
      timeout: replayBudget(20_000, 60_000),
    });
    await expect(footer).toBeVisible();

    await settingsPage.open();
    await settingsPage.openTab("Advanced");
    await page
      .getByRole("dialog", { name: "Settings", exact: true })
      .getByRole("switch", { name: "Show token usage" })
      .setChecked(false);
    await settingsPage.close();
    await expect(reply.getByTestId("trace-usage")).toHaveCount(0);
    await expect(footer).toBeVisible();

    await settingsPage.open();
    await settingsPage.openTab("Advanced");
    await page
      .getByRole("dialog", { name: "Settings", exact: true })
      .getByRole("switch", { name: "Show raw tool calls" })
      .setChecked(true);
    await settingsPage.close();

    await openTrace(reply);
    await expect(reply.getByTestId("trace-row")).toHaveCount(2);
    await expect(reply.getByRole("button", { name: "Raw", exact: true })).toHaveCount(
      2,
    );

    const buildCall = reply.getByTestId("tool-call-part").filter({
      has: page.getByTestId("trace-row").filter({ hasText: "Build the strategy" }),
    });
    await expect(buildCall).toHaveCount(1);
    const toggle = buildCall.getByRole("button", { name: "Raw", exact: true });
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    const raw = buildCall.getByTestId("trace-row-raw");
    await expect(raw.getByRole("heading", { name: "Parameters" })).toHaveCount(1);
    await expect(raw.getByRole("heading", { name: "Result" })).toHaveCount(1);
  });

  test("Export renders a CSV download and Remember persists a preference", async ({
    chatPage,
    apiClient,
    page,
    siteId,
  }) => {
    const id = await buildOn(
      chatPage,
      siteId,
      prompt("single-export", `Find all ${siteOrganism(siteId)} genes.`),
    );
    await expectBuild(page, apiClient, id, siteId, LAYOUTS.singleBuild);
    await expect(page.getByRole("link", { name: "Download CSV" })).toHaveCount(1, {
      timeout: replayBudget(20_000, 60_000),
    });

    await chatPage.sendAndSettle(
      prompt("remember", "Remember that I work with P. falciparum 3D7."),
    );
    const rememberReply = chatPage.assistantReply(/preference is kept/i);
    await expect(rememberReply.getByTestId("data-memory-saved")).toContainText(
      "Saved to memory",
    );
    await expect(rememberReply.getByTestId("work-line-text")).toContainText([
      /memory/i,
      "Checked the strategy against the request",
    ]);

    await expect
      .poll(
        async () => {
          const resp = await apiClient.get("api/v1/memories");
          expect(resp.status()).toBe(200);
          const body = (await resp.json()) as MemoryListResponse;
          return body.preferences.some(
            (item) => item.value.name === "Default organism",
          );
        },
        { timeout: replayBudget(15_000, 30_000) },
      )
      .toBe(true);
  });
});

test.describe("Workspace layout and accessibility", () => {
  test("fits 1024 px without horizontal overflow or serious a11y violations", async ({
    chatPage,
    page,
  }) => {
    await page.setViewportSize({ width: 1024, height: 768 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await chatPage.goto();

    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth <= document.documentElement.clientWidth,
    );
    expect(overflow).toBe(true);
    await expect(chatPage.composer).toBeVisible();
    await expect(chatPage.sendButton).toBeVisible();
    await expect(page.getByTestId("spend-ring")).toBeVisible();

    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa"])
      .analyze();
    const seriousAndCritical = result.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
    expect(seriousAndCritical).toEqual([]);
  });
});
