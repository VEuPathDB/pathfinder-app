/**
 * @vitest-environment jsdom
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";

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
    expect(queryClient.isFetching()).toBe(0);
  });
  return readView(document.body);
}

describe("what a researcher reads", () => {
  it("c1t1 shows the export work line as the site's step id", async () => {
    const view = await readTurn("c1t1");

    expect(view).toContain("Exported step 227479970 as CSV");
    await expect(view).toMatchFileSnapshot("./__readview__/c1t1.txt");
  });

  it("c1t3, a clicked row, compares the two SignalP versions", async () => {
    const view = await readTurn("c1t3");

    expect(view).toContain("Compare SignalP-5.0 with SignalP-6.0");
    await expect(view).toMatchFileSnapshot("./__readview__/c1t3.txt");
  });

  it("c3t1 refuses the cross-site ortholog build on ToxoDB", async () => {
    const view = await readTurn("c3t1");

    expect(view).toContain("ToxoDB");
    await expect(view).toMatchFileSnapshot("./__readview__/c3t1.txt");
  });
});
