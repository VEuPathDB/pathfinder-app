/**
 * @vitest-environment jsdom
 */
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { SiteResponse } from "@strategist/shared";
import { toast } from "sonner";

import {
  appQueryClientWrapper,
  appTestQueryClient,
} from "@/app/components/__fixtures__/appQueryClient";

import { sitesOptions } from "@/lib/api/sites";
import { createSuspenseWrapper } from "@/lib/query/testing";
import { chatUrl } from "@/lib/routes";

const routerPushMock = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: routerPushMock }),
  usePathname: () => "/conversation",
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@strategist/shared/generated/hooks/useOpenStrategy", () => ({
  openStrategy: vi.fn(() => Promise.resolve({ conversationId: "conv-9" })),
}));

import { openStrategy } from "@strategist/shared/generated/hooks/useOpenStrategy";
import { OpenWdkStrategyDialog } from "./OpenWdkStrategyDialog";

const mockOpenStrategy = vi.mocked(openStrategy);

const LISTED = [
  {
    wdkStrategyId: 214626640,
    name: "secreted proteins",
    estimatedSize: 1043,
    isSaved: true,
    lastModified: "2026-09-14T17:31:02",
    recordType: "TranscriptRecordClasses.TranscriptRecordClass",
    stepCount: 3,
    nameOfFirstStep: "Genes with Signal Peptide",
    description: "Secreted vaccine candidates",
    isValid: true,
  },
  {
    wdkStrategyId: 214626001,
    name: "Unnamed Search Strategy",
    estimatedSize: null,
    isSaved: false,
    lastModified: "2026-09-10T08:00:00",
    recordType: "TranscriptRecordClasses.TranscriptRecordClass",
    stepCount: 2,
    nameOfFirstStep: "gametocyte markers",
    description: "",
    isValid: true,
  },
];

let answer: unknown[] = LISTED;
const reads: string[] = [];
const server = setupServer(
  http.get(
    "http://localhost:3000/strategist/api/v1/sites/plasmodb/strategies",
    ({ request }) => {
      reads.push(request.url);
      return HttpResponse.json(answer);
    },
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  answer = LISTED;
  reads.length = 0;
  routerPushMock.mockClear();
  mockOpenStrategy.mockClear();
});
afterAll(() => server.close());

function site(id: string, name: string, baseUrl: string): SiteResponse {
  return {
    id,
    name,
    displayName: name,
    baseUrl,
    projectId: name,
    isPortal: false,
    siteOrigin: new URL(baseUrl).origin,
    signInUrl: `${baseUrl.replace(/\/service$/, "")}/app/user/login`,
    pageUrl: `${baseUrl.replace(/\/service$/, "")}/app/strategist`,
    available: true,
    unavailableReason: null,
    offersAudits: false,
  };
}

const SITES: SiteResponse[] = [
  site("plasmodb", "PlasmoDB", "https://qa.plasmodb.org/plasmo.qa/service"),
  site("toxodb", "ToxoDB", "https://qa.toxodb.org/toxo.qa/service"),
];

function renderDialog(open = true, siteId = "plasmodb") {
  const { queryClient, Wrapper } = createSuspenseWrapper();
  queryClient.setQueryData(sitesOptions().queryKey, SITES);
  return render(
    <Wrapper>
      <OpenWdkStrategyDialog open={open} onOpenChange={() => {}} siteId={siteId} />
    </Wrapper>,
  );
}

describe("the VEuPathDB strategy import dialog", () => {
  it("offers strategies with record type and step count and omits unknown sizes", async () => {
    renderDialog();

    const first = await screen.findByTestId("open-wdk-strategy-pick-214626640");
    expect(first).toHaveTextContent("secreted proteins");
    expect(first).toHaveTextContent("1,043 results");
    expect(first).toHaveTextContent("Genes");
    expect(first).toHaveTextContent("3 strategy steps");
    expect(first).toHaveTextContent("Saved");

    const rows = screen.getAllByTestId(/^open-wdk-strategy-pick-/);
    expect(rows.map((row) => row.getAttribute("data-testid"))).toEqual([
      "open-wdk-strategy-pick-214626640",
      "open-wdk-strategy-pick-214626001",
    ]);

    const secondEl = screen.getByTestId("open-wdk-strategy-pick-214626001");
    expect(secondEl).toHaveTextContent("gametocyte markers");
    expect(secondEl).toHaveTextContent("2 strategy steps");
    expect(within(secondEl).queryByText(/size unknown/i)).toBeNull();
    expect(within(secondEl).queryByText(/Saved/)).toBeNull();
    expect([...new Set(reads)]).toEqual([
      "http://localhost:3000/strategist/api/v1/sites/plasmodb/strategies",
    ]);
  });

  it("asks for no listing while the dialog is closed", async () => {
    renderDialog(false);

    await waitFor(() =>
      expect(screen.queryByTestId("open-wdk-strategy-dialog")).toBeNull(),
    );
    expect(reads).toEqual([]);
  });

  it("opens the strategy the researcher picks from the list", async () => {
    renderDialog();

    await userEvent.click(
      await screen.findByTestId("open-wdk-strategy-pick-214626001"),
    );
    await userEvent.click(screen.getByTestId("open-wdk-strategy-confirm"));

    await waitFor(() =>
      expect(mockOpenStrategy.mock.calls).toEqual([
        [{ siteId: "plasmodb", wdkStrategyId: 214626001 }],
      ]),
    );
    expect(routerPushMock.mock.calls).toEqual([[chatUrl("conv-9")]]);
  });

  it("narrows the list by query and Saved filter", async () => {
    renderDialog();
    await screen.findByTestId("open-wdk-strategy-pick-214626640");

    await userEvent.type(screen.getByTestId("open-wdk-strategy-filter"), "gametocyte");

    expect(screen.queryByTestId("open-wdk-strategy-pick-214626640")).toBeNull();
    expect(screen.getByTestId("open-wdk-strategy-pick-214626001")).toBeInTheDocument();

    await userEvent.clear(screen.getByTestId("open-wdk-strategy-filter"));
    await userEvent.click(screen.getByRole("button", { name: "Saved (1)" }));

    expect(screen.getByTestId("open-wdk-strategy-pick-214626640")).toBeInTheDocument();
    expect(screen.queryByTestId("open-wdk-strategy-pick-214626001")).toBeNull();
  });

  it("still takes a pasted link when the account holds no strategy", async () => {
    answer = [];
    renderDialog();

    expect(await screen.findByText("No strategies on PlasmoDB yet.")).toBeVisible();

    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    await userEvent.type(
      screen.getByTestId("open-wdk-strategy-input"),
      "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/214626640",
    );
    await userEvent.click(screen.getByTestId("open-wdk-strategy-confirm"));

    await waitFor(() =>
      expect(mockOpenStrategy.mock.calls).toEqual([
        [{ siteId: "plasmodb", wdkStrategyId: 214626640 }],
      ]),
    );
  });

  it("shows an example link on the site the researcher works on", async () => {
    renderDialog(true, "toxodb");

    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    expect(await screen.findByTestId("open-wdk-strategy-input")).toHaveAttribute(
      "placeholder",
      "https://qa.toxodb.org/toxo.qa/app/workspace/strategies/214626640",
    );
  });

  it("refuses a link another site serves and names that site", async () => {
    renderDialog();
    await screen.findByTestId("open-wdk-strategy-pick-214626640");

    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    await userEvent.type(
      screen.getByTestId("open-wdk-strategy-input"),
      "https://qa.toxodb.org/toxo.qa/app/workspace/strategies/330528343",
    );

    expect(screen.getByTestId("open-wdk-strategy-notice")).toHaveTextContent(
      "That link names a ToxoDB strategy. Open it on the ToxoDB website.",
    );
    expect(screen.getByTestId("open-wdk-strategy-confirm")).toBeDisabled();
    expect(mockOpenStrategy.mock.calls).toEqual([]);
  });

  it("refuses a link from a host this deployment does not serve", async () => {
    renderDialog();
    await screen.findByTestId("open-wdk-strategy-pick-214626640");

    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    await userEvent.type(
      screen.getByTestId("open-wdk-strategy-input"),
      "https://q2.plasmodb.org/plasmo.qa/app/workspace/strategies/7",
    );

    expect(screen.getByTestId("open-wdk-strategy-notice")).toHaveTextContent(
      "Strategist has no site at q2.plasmodb.org.",
    );
    expect(screen.getByTestId("open-wdk-strategy-confirm")).toBeDisabled();
  });

  it("draws no notice for a link this site serves", async () => {
    renderDialog();
    await screen.findByTestId("open-wdk-strategy-pick-214626640");

    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    await userEvent.type(
      screen.getByTestId("open-wdk-strategy-input"),
      "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/214626640",
    );

    expect(screen.queryByTestId("open-wdk-strategy-notice")).toBeNull();
    expect(screen.getByTestId("open-wdk-strategy-confirm")).toBeEnabled();
  });

  it("says so when the listing cannot be read, and keeps the paste path", async () => {
    server.use(
      http.get(
        "http://localhost:3000/strategist/api/v1/sites/plasmodb/strategies",
        () => HttpResponse.json({ detail: "no" }, { status: 503 }),
      ),
    );
    renderDialog();

    expect(
      await screen.findByText("Your PlasmoDB strategies could not be read: no"),
    ).toBeVisible();
    await userEvent.click(screen.getByRole("tab", { name: "Paste link or ID" }));
    expect(screen.getByTestId("open-wdk-strategy-input")).toBeEnabled();
  });

  it("reports a failed listing once, with no toast", async () => {
    server.use(
      http.get(
        "http://localhost:3000/strategist/api/v1/sites/plasmodb/strategies",
        () => HttpResponse.json({ detail: "strategy listing failed" }, { status: 500 }),
      ),
    );
    const client = appTestQueryClient();
    client.setQueryData(sitesOptions().queryKey, SITES);
    render(<OpenWdkStrategyDialog open onOpenChange={() => {}} siteId="plasmodb" />, {
      wrapper: appQueryClientWrapper(client),
    });

    const line = "Your PlasmoDB strategies could not be read: strategy listing failed";
    expect(await screen.findByText(line)).toBeVisible();
    expect(screen.getAllByText(line)).toHaveLength(1);
    expect(vi.mocked(toast.error)).not.toHaveBeenCalled();
  });

  it("constrains dialog width and keeps long strategy descriptions truncatable", async () => {
    const longDescription =
      "Rank P. falciparum 3D7 genes by evidence of secretory/surface/plasma membrane localization, blood/sexual stage expression and low variant burden. The low-variation cutoff is exploratory.";
    answer = [
      {
        wdkStrategyId: 999001,
        name: "Plasmodium falciparum Vaccine Candidate Prioritization",
        recordType: "transcript",
        stepCount: 12,
        nameOfFirstStep: "SignalP",
        description: longDescription,
        isSaved: true,
        isValid: true,
        estimatedSize: 128,
        lastModified: "2026-04-01T12:00:00Z",
      },
    ];
    renderDialog();

    const rowButton = await screen.findByTestId("open-wdk-strategy-pick-999001");
    const dialog = screen.getByTestId("open-wdk-strategy-dialog");
    expect(dialog.className).toContain("overflow-hidden");
    expect(dialog.className).toContain("flex-col");
    expect(rowButton.className).toContain("min-w-0");
    expect(screen.getByText(longDescription).className).toContain("min-w-0");
    expect(screen.getByText(longDescription).className).toContain("truncate");
  });
});
