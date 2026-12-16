// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const address = vi.hoisted(() => ({ query: "", path: "/conversation" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(address.query),
  usePathname: () => address.path,
}));
vi.mock("@/app/components/SystemReadyGate", () => ({
  SystemReadyGate: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("@/lib/api/productEvents", () => ({ recordProductEvent: vi.fn() }));

vi.mock("@/features/sites/hooks/useSiteTheme", () => ({
  useSiteTheme: () => undefined,
}));
vi.mock("@/app/hooks/useSystemConfig", () => ({
  useSystemConfig: () => ({
    setupRequired: false,
    siteId: "plasmodb",
    siteSignInUrl: "https://muharram.veupathdb.org/eupathdb.amuharram/app/user/login",
    sitePageUrl: "https://muharram.veupathdb.org/eupathdb.amuharram/app/strategist",
    retry: vi.fn(),
  }),
}));
vi.mock("@/app/hooks/useAutoCollapsePanels", () => ({
  useAutoCollapsePanels: () => undefined,
}));
vi.mock("@/app/hooks/useSidebarResize", () => ({
  useSidebarResize: () => ({
    layoutRef: { current: null },
    sidebarWidth: 280,
    isDragging: false,
    startDragging: vi.fn(),
  }),
}));
vi.mock("@/features/sidebar/components/ConversationSidebar", async () => {
  const { SidebarFooter } = await import("@/features/sidebar/components/SidebarFooter");
  return {
    ConversationSidebar: ({
      displayControl,
      offersAudits,
      onOpenSettings,
      showFooter = true,
      onCollapse,
    }: {
      displayControl?: React.ReactNode;
      offersAudits?: boolean;
      onOpenSettings?: () => void;
      showFooter?: boolean;
      onCollapse?: () => void;
    }) => (
      <div data-testid="conversation-sidebar">
        {onCollapse !== undefined && (
          <button
            type="button"
            data-testid="sidebar-collapse-button"
            onClick={onCollapse}
          >
            Collapse conversation sidebar
          </button>
        )}
        {showFooter && (
          <SidebarFooter
            displayControl={displayControl}
            {...(offersAudits !== undefined && { offersAudits })}
            onOpenSettings={onOpenSettings ?? (() => {})}
          />
        )}
      </div>
    ),
  };
});
vi.mock("@/features/settings/components/SettingsPage", () => ({
  SettingsPage: ({ open, tab }: { open: boolean; tab: string }) => (
    <div data-testid="settings-page" data-open={String(open)} data-tab={tab} />
  ),
}));
vi.mock("@/features/help/DataNotice", () => ({
  DataNotice: () => <div data-testid="data-notice" />,
}));

import type { SiteResponse } from "@strategist/shared";

import { sitesOptions } from "@/lib/api/sites";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { strategyQueryOptions } from "@/lib/api/strategy";
import { PHONE_QUERY } from "@/lib/layout/viewport";
import { createTestWrapper } from "@/lib/query/testing";
import { makeStrategy } from "@/lib/types/fixtures";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";
import { useLeftSidebarStore } from "@/state/useRightRailStore";
import { useSessionStore } from "@/state/useSessionStore";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";
import AppShellLayout from "./layout";

beforeEach(() => {
  useSessionStore.setState({ selectedSite: "plasmodb" });
});

function siteRow(over: Partial<SiteResponse>): SiteResponse {
  return {
    id: "plasmodb",
    name: "PlasmoDB",
    displayName: "PlasmoDB (Plasmodium)",
    baseUrl: "https://qa.plasmodb.org/plasmo.qa",
    projectId: "PlasmoDB",
    isPortal: false,
    siteOrigin: "https://qa.plasmodb.org",
    signInUrl: "https://qa.plasmodb.org/plasmo.qa/app/user/login",
    pageUrl: "https://qa.plasmodb.org/plasmo.qa/app/strategist",
    available: true,
    unavailableReason: null,
    offersAudits: false,
    ...over,
  };
}

const AVAILABLE_PLASMODB = siteRow({ id: "plasmodb" });
const AVAILABLE_TOXODB = siteRow({
  id: "toxodb",
  name: "ToxoDB",
  displayName: "ToxoDB (Toxoplasma)",
  baseUrl: "https://qa.toxodb.org/toxo.qa",
  projectId: "ToxoDB",
  siteOrigin: "https://qa.toxodb.org",
  signInUrl: "https://qa.toxodb.org/toxo.qa/app/user/login",
  pageUrl: "https://qa.toxodb.org/toxo.qa/app/strategist",
});
const PORTAL_DOWN = siteRow({
  id: "veupathdb",
  name: "VEuPathDB",
  displayName: "VEuPathDB (All organisms)",
  isPortal: true,
  available: false,
  unavailableReason: "TimeoutError",
  offersAudits: false,
});

function holdUnseededReads() {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<Response>(() => {})),
  );
}

describe("AppShellLayout site", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("mirrors the site it works on into the session store", async () => {
    useSessionStore.setState({ selectedSite: "veupathdb" });
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, {
      signedIn: false,
    });
    queryClient.setQueryData(sitesOptions().queryKey, [AVAILABLE_PLASMODB]);

    render(
      <Wrapper>
        <AppShellLayout>
          <div />
        </AppShellLayout>
      </Wrapper>,
    );

    await waitFor(() =>
      expect(useSessionStore.getState().selectedSite).toBe("plasmodb"),
    );
  });
});

function drawSession(signedIn: boolean) {
  const { queryClient, Wrapper } = createTestWrapper();
  queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, { signedIn });
  queryClient.setQueryData(sitesOptions().queryKey, [AVAILABLE_PLASMODB]);
  return render(
    <Wrapper>
      <AppShellLayout>
        <div data-testid="routed-content" />
      </AppShellLayout>
    </Wrapper>,
  );
}

describe("AppShellLayout for a session the website has not signed in", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    address.query = "";
    vi.unstubAllGlobals();
  });

  it("renders the signed-out notice in place of the content", () => {
    const { container } = drawSession(false);

    expect(screen.getByTestId("signed-out-notice")).toBeVisible();
    expect(screen.getByRole("link", { name: "Sign in to VEuPathDB" })).toHaveAttribute(
      "href",
      "https://muharram.veupathdb.org/eupathdb.amuharram/app/user/login?destination=" +
        encodeURIComponent("/strategist/conversation"),
    );
    expect(screen.queryByTestId("routed-content")).not.toBeInTheDocument();
    expect(container.querySelectorAll("input[type='password']")).toHaveLength(0);
  });

  it("draws the sidebar beside the content once the session is signed in", () => {
    drawSession(true);

    expect(screen.getByTestId("conversation-sidebar")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Help" })).toBeInTheDocument();
    expect(screen.getByTestId("routed-content")).toBeInTheDocument();
    expect(screen.queryByTestId("signed-out-notice")).not.toBeInTheDocument();
    expect(screen.getByTestId("data-notice")).toBeInTheDocument();
  });

  it("closes the conversation list from the backdrop a narrow window draws", async () => {
    const wide = window.innerWidth;
    window.innerWidth = 744;
    drawSession(true);
    act(() => {
      useLeftSidebarStore.getState().setCollapsed(false);
    });

    await userEvent.click(screen.getByRole("button", { name: "Close conversations" }));

    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    useLeftSidebarStore.setState({ collapsed: false });
    window.innerWidth = wide;
  });

  it("puts every rail button in one bottom bar on a phone", () => {
    const wide = window.matchMedia;
    window.matchMedia = (query: string) => ({
      ...wide(query),
      matches: query === PHONE_QUERY,
    });
    drawSession(true);

    const bar = screen.getByRole("navigation", { name: "VEuPathDB Strategist" });
    expect(within(bar).getByRole("button", { name: "Settings" })).toBeVisible();
    window.matchMedia = wide;
  });

  it("draws the same shell when the address asks for the embedded layout", () => {
    address.query = "embedded=true";
    drawSession(true);

    expect(screen.getByTestId("conversation-sidebar")).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Go to conversation" }),
    ).not.toBeInTheDocument();
  });
});

describe("AppShellLayout settings modal", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    act(() => {
      useLeftSidebarStore.setState({ collapsed: false });
      useMemoryFocusStore.getState().clearFocus();
      useSettingsModalStore.setState({ isOpen: false, tab: "model" });
    });
    address.path = "/conversation";
  });

  it("opens from the gear beside Help in the sidebar footer", async () => {
    address.path = "/audits";
    drawSession(true);
    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-open", "false");
    const help = screen.getByRole("link", { name: "Help" });
    const gear = screen.getByRole("button", { name: "Settings" });
    expect(help.nextElementSibling).toBe(gear);

    await userEvent.click(gear);

    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-open", "true");
    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-tab", "model");
  });

  it("keeps one gear on a conversation and moves controls to the top bar when collapsed", async () => {
    address.path = "/audits";
    drawSession(true);

    expect(screen.getAllByRole("button", { name: "Settings" })).toHaveLength(1);

    await userEvent.click(screen.getByTestId("sidebar-collapse-button"));

    await waitFor(() =>
      expect(screen.queryByTestId("conversation-sidebar")).toBeNull(),
    );
    const header = screen.getByTestId("collapsed-shell-header");
    expect(within(header).getByRole("button", { name: "Settings" })).toBeVisible();
    expect(within(header).getByRole("link", { name: "Help" })).toBeVisible();
    expect(within(header).getByRole("button", { name: "Display size" })).toBeVisible();
    expect(screen.getAllByRole("button", { name: "Settings" })).toHaveLength(1);

    await userEvent.click(screen.getByTestId("sidebar-open-button"));
    await waitFor(() =>
      expect(screen.getByTestId("conversation-sidebar")).toBeVisible(),
    );
    expect(screen.queryByTestId("collapsed-shell-header")).toBeNull();
    expect(screen.getAllByRole("button", { name: "Settings" })).toHaveLength(1);
  });

  it("keeps the gear on a conversation route whose site is down", () => {
    address.path = "/conversation";
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, {
      signedIn: true,
    });
    queryClient.setQueryData(sitesOptions().queryKey, [
      siteRow({ available: false, unavailableReason: "TimeoutError" }),
    ]);
    render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );

    expect(screen.getAllByRole("button", { name: "Settings" })).toHaveLength(1);
  });

  it("opens on the tab a caller outside the shell names", () => {
    drawSession(true);

    act(() => useSettingsModalStore.getState().open("keys"));

    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-open", "true");
    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-tab", "keys");
  });

  it("opens on the memory tab while a memory is focused", () => {
    drawSession(true);

    act(() => useMemoryFocusStore.getState().focusMemory("case:9b73", "case"));

    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-open", "true");
    expect(screen.getByTestId("settings-page")).toHaveAttribute("data-tab", "memory");
  });
});

describe("AppShellLayout once the website login is signed in", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("mounts the routed content with no wait", async () => {
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, {
      signedIn: true,
    });
    queryClient.setQueryData(sitesOptions().queryKey, [AVAILABLE_PLASMODB]);
    render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );
    await act(async () => {});

    expect(screen.getByTestId("routed-content")).toBeInTheDocument();
  });
});

describe("AppShellLayout framed by the website page", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("posts its path to the website page while the signed-out notice shows", async () => {
    const postMessage = vi.fn();
    vi.stubGlobal("parent", {
      location: { origin: window.location.origin },
      postMessage,
    });

    drawSession(false);
    await act(async () => {});

    expect(screen.getByTestId("signed-out-notice")).toBeVisible();
    expect(postMessage.mock.calls).toEqual([
      [{ type: "strategist:location", path: "/conversation" }, window.location.origin],
    ]);
  });
});

describe("AppShellLayout on a site that does not answer", () => {
  afterEach(() => {
    cleanup();
  });

  function draw(siteId: string) {
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions(siteId).queryKey, { signedIn: true });
    queryClient.setQueryData(
      sitesOptions().queryKey,
      [PORTAL_DOWN, AVAILABLE_PLASMODB].map((row) =>
        row.id === siteId ? { ...row, siteOrigin: window.location.origin } : row,
      ),
    );
    return render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );
  }

  it("keeps the sidebar controls and replaces the content with the notice", () => {
    draw("veupathdb");

    expect(screen.getByTestId("conversation-sidebar")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Help" })).toBeInTheDocument();
    expect(screen.getByText("Couldn't reach VEuPathDB")).toBeInTheDocument();
    expect(screen.getByTestId("site-unavailable-notice")).toBeInTheDocument();
    expect(screen.queryByTestId("routed-content")).not.toBeInTheDocument();
  });

  it("draws no notice on a site that answers", () => {
    draw("plasmodb");

    expect(screen.queryByTestId("site-unavailable-notice")).not.toBeInTheDocument();
    expect(screen.getByTestId("routed-content")).toBeInTheDocument();
  });
});

const SITE_UNAVAILABLE = {
  type: "/errors/SITE_UNAVAILABLE",
  title: "Cannot reach the site",
  status: 503,
  detail: "Could not connect to plasmodb (ReadTimeout).",
  code: "SITE_UNAVAILABLE",
};

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** Answers the sign-in status with each response in turn and leaves every other read pending. */
function authStatusAnswers(...answers: Array<() => Response>) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string) => {
      if (!input.includes("/api/v1/veupathdb/auth/status")) {
        return new Promise<Response>(() => {});
      }
      const answer = answers[Math.min(calls.length, answers.length - 1)]!;
      calls.push(input);
      return Promise.resolve(answer());
    }),
  );
  return calls;
}

/** Renders inside an awaited act, so React flushes the render the answer resumes. */
async function drawWithoutStatus() {
  const { queryClient, Wrapper } = createTestWrapper();
  queryClient.setQueryData(sitesOptions().queryKey, [AVAILABLE_PLASMODB]);
  await act(async () => {
    render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );
  });
  return queryClient;
}

describe("AppShellLayout when the sign-in status is refused", () => {
  afterEach(cleanup);

  it("shows the site notice inside the shell for a 503 SITE_UNAVAILABLE", async () => {
    authStatusAnswers(() => json(SITE_UNAVAILABLE, 503));

    await drawWithoutStatus();

    expect(await screen.findByTestId("site-unavailable-notice")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Help" })).toBeInTheDocument();
    expect(screen.getByTestId("conversation-sidebar")).toBeInTheDocument();
    expect(screen.queryByTestId("routed-content")).not.toBeInTheDocument();
    expect(screen.queryByText("Application error")).not.toBeInTheDocument();
  });

  it("keeps the application error for a 500", async () => {
    authStatusAnswers(() =>
      json({ title: "Internal Server Error", status: 500, detail: "boom" }, 500),
    );

    await drawWithoutStatus();

    expect(await screen.findByText("Application error")).toBeInTheDocument();
    expect(screen.queryByTestId("site-unavailable-notice")).not.toBeInTheDocument();
  });

  it("opens the app once a later sign-in status read answers", async () => {
    const calls = authStatusAnswers(
      () => json(SITE_UNAVAILABLE, 503),
      () => json({ signedIn: true }, 200),
    );
    const queryClient = await drawWithoutStatus();
    expect(await screen.findByTestId("site-unavailable-notice")).toBeInTheDocument();

    await act(() =>
      queryClient.refetchQueries({ queryKey: authStatusOptions("plasmodb").queryKey }),
    );

    expect(calls).toHaveLength(2);
    expect(await screen.findByTestId("routed-content")).toBeInTheDocument();
    expect(screen.queryByTestId("site-unavailable-notice")).not.toBeInTheDocument();
  });
});

describe("AppShellLayout on a site's own website", () => {
  beforeEach(holdUnseededReads);
  afterEach(() => {
    cleanup();
    address.path = "/conversation";
    vi.unstubAllGlobals();
  });

  const PORTAL = { ...PORTAL_DOWN, available: true, unavailableReason: null };

  function drawOn(
    hosted: SiteResponse,
    conversation: { id: string; siteId: string } | null,
  ) {
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions(hosted.id).queryKey, {
      signedIn: true,
    });
    queryClient.setQueryData(sitesOptions().queryKey, [
      { ...hosted, siteOrigin: window.location.origin },
      AVAILABLE_TOXODB,
    ]);
    if (conversation !== null) {
      address.path = `/conversation/${conversation.id}`;
      queryClient.setQueryData(
        strategyQueryOptions(conversation.id).queryKey,
        makeStrategy(conversation),
      );
    }
    return render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );
  }

  it("works on a component site and offers no site", async () => {
    drawOn(AVAILABLE_PLASMODB, null);

    expect(await screen.findByTestId("routed-content")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Switch site" })).toBe(null);
    await waitFor(() =>
      expect(useSessionStore.getState().selectedSite).toBe("plasmodb"),
    );
  });

  it("works on the portal on the portal's website and offers no site", async () => {
    drawOn(PORTAL, null);

    expect(await screen.findByTestId("routed-content")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Switch site" })).toBe(null);
    await waitFor(() =>
      expect(useSessionStore.getState().selectedSite).toBe("veupathdb"),
    );
  });

  it("sends a conversation of another site to that site's website", async () => {
    drawOn(AVAILABLE_PLASMODB, { id: "c-toxo", siteId: "toxodb" });

    expect(
      await screen.findByText("This conversation is on ToxoDB (Toxoplasma)."),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Open it on ToxoDB" })).toHaveAttribute(
      "href",
      "https://qa.toxodb.org/toxo.qa/app/strategist/conversation/c-toxo",
    );
    expect(screen.queryByTestId("routed-content")).toBe(null);
  });

  it("stays the portal and shows the notice for a conversation of another site", async () => {
    drawOn(PORTAL, { id: "c-toxo", siteId: "toxodb" });

    expect(
      await screen.findByText("This conversation is on ToxoDB (Toxoplasma)."),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Open it on ToxoDB" })).toHaveAttribute(
      "href",
      "https://qa.toxodb.org/toxo.qa/app/strategist/conversation/c-toxo",
    );
    expect(screen.queryByTestId("routed-content")).toBe(null);
    await waitFor(() =>
      expect(useSessionStore.getState().selectedSite).toBe("veupathdb"),
    );
  });

  it("works on the configured site on a host no site names", async () => {
    useSessionStore.setState({ selectedSite: "toxodb" });
    const { queryClient, Wrapper } = createTestWrapper();
    queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, {
      signedIn: true,
    });
    queryClient.setQueryData(sitesOptions().queryKey, [
      AVAILABLE_PLASMODB,
      AVAILABLE_TOXODB,
    ]);
    render(
      <Wrapper>
        <AppShellLayout>
          <div data-testid="routed-content" />
        </AppShellLayout>
      </Wrapper>,
    );

    expect(await screen.findByTestId("routed-content")).toBeInTheDocument();
    await waitFor(() =>
      expect(useSessionStore.getState().selectedSite).toBe("plasmodb"),
    );
  });
});
