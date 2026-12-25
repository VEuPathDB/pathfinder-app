/**
 * @vitest-environment jsdom
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { SiteResponse } from "@strategist/shared";

import { server } from "../../../../vitest.msw-setup";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
  useSearchParams: () => new URLSearchParams(),
}));

import { createTestWrapper } from "@/lib/query/testing";

import { ReadViewThread, openEverySection, readView } from "./readviewThread";

function qaSite(
  id: string,
  name: string,
  displayName: string,
  host: string,
  path: string,
): SiteResponse {
  return {
    id,
    name,
    displayName,
    baseUrl: `https://${host}/${path}/service`,
    projectId: name,
    isPortal: false,
    siteOrigin: `https://${host}`,
    signInUrl: `https://${host}/${path}/app/user/login`,
    pageUrl: `https://${host}/${path}/app/strategist`,
    available: true,
    unavailableReason: null,
    offersAudits: false,
  };
}

const SITES: SiteResponse[] = [
  qaSite(
    "plasmodb",
    "PlasmoDB",
    "PlasmoDB (Plasmodium)",
    "qa.plasmodb.org",
    "plasmo.qa",
  ),
  qaSite("toxodb", "ToxoDB", "ToxoDB (Toxoplasma)", "qa.toxodb.org", "toxo.qa"),
];

beforeEach(() => {
  server.use(http.get("*/api/v1/sites", () => HttpResponse.json(SITES)));
});

function chunksOf(turn: string): unknown[] {
  return readFileSync(resolve(__dirname, `fixtures/${turn}.jsonl`), "utf8")
    .trim()
    .split("\n")
    .map((line): unknown => JSON.parse(line));
}

async function readTurn(turn: string): Promise<string> {
  const { queryClient, Wrapper } = createTestWrapper();
  render(<ReadViewThread chunks={chunksOf(turn)} />, { wrapper: Wrapper });
  await waitFor(() => {
    expect(document.body.textContent).not.toBe("");
  });
  await openEverySection();
  await waitFor(() => {
    const bodies = [...document.body.querySelectorAll('[data-testid="thinking-body"]')];
    expect(bodies.every((body) => body.textContent.trim() !== "")).toBe(true);
    expect(queryClient.isFetching()).toBe(0);
  });
  return readView(document.body);
}

describe("what a researcher reads", () => {
  it("c1t1 builds the strategy and shows the change it made", async () => {
    const view = await readTurn("c1t1");

    expect(view).toContain("Built the strategy");
    await expect(view).toMatchFileSnapshot("./__readview__/c1t1.txt");
  });

  it("c1t3 compares the two SignalP versions", async () => {
    const view = await readTurn("c1t3");

    expect(view).toContain("Compare SignalP-5.0 with SignalP-6.0");
    await expect(view).toMatchFileSnapshot("./__readview__/c1t3.txt");
  });

  it("c3t1 builds the cross-site ortholog strategy on ToxoDB", async () => {
    const view = await readTurn("c3t1");

    expect(view).toContain("ToxoDB");
    await expect(view).toMatchFileSnapshot("./__readview__/c3t1.txt");
  });
});
