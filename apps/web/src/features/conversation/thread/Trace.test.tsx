/**
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { UIMessage } from "ai";
import type { MessagePart } from "@veupathdb/assistant-client";
import type { SiteResponse, WorkLine } from "@strategist/shared";

import { sitesOptions } from "@/lib/api/sites";
import { useSettingsStore } from "@/state/useSettingsStore";

import { RUN, SAMPLE_RUN } from "../__fixtures__/auditReads";
import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { WorkGroup } from "./Trace";

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (select: (s: { message: { id: string } }) => unknown) =>
    select({ message: { id: "m1" } }),
}));

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

const SEARCHED: WorkLine = {
  action: "Searched PlasmoDB: Genes with a signal peptide",
  result: "479 genes",
  reason: "to find secreted candidates",
  status: "ok",
  callIds: ["call_count"],
};

const BUILT: WorkLine = {
  action: "Built the strategy",
  result: null,
  reason: null,
  status: "ok",
  callIds: ["call_build"],
};

function tool(name: string, toolCallId: string, extra: object = {}): MessagePart {
  return {
    type: `tool-${name}`,
    toolCallId,
    state: "output-available",
    input: { wdkStepId: 7 },
    output: { estimatedSize: 479 },
    ...extra,
  };
}

function work(lines: WorkLine[], id = "w1"): MessagePart {
  return { type: "data-work-lines", id, data: { lines } };
}

function chatOf(
  messages: UIMessage[],
  status: ChatHelpers["status"] = "ready",
): ChatHelpers {
  return {
    id: "conv-1",
    messages,
    status,
    error: undefined,
    setMessages: () => {},
    sendMessage: async () => {},
    regenerate: async () => {},
    stop: async () => {},
    addToolResult: async () => {},
    addToolOutput: async () => {},
    addToolApprovalResponse: () => {},
    clearError: () => {},
  };
}

function turn(parts: MessagePart[]): UIMessage {
  return { id: "m1", role: "assistant", parts };
}

const CALLS: MessagePart[] = [
  tool("search_for_searches", "call_find"),
  tool("count_search", "call_count"),
  tool("build_strategy", "call_build"),
];

function show(
  lines: WorkLine[],
  calls: MessagePart[] = CALLS,
  flags: { raw?: boolean } = {},
  status: ChatHelpers["status"] = "ready",
  sites: SiteResponse[] = [],
) {
  useSettingsStore.setState({ showRawToolCalls: flags.raw ?? false });
  const messages = [turn([...calls, work(lines)])];
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(sitesOptions().queryKey, sites);
  return render(
    <QueryClientProvider client={client}>
      <ChatHelpersProvider value={chatOf(messages, status)}>
        <WorkGroup data={{ lines }} />
      </ChatHelpersProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: false });
});

afterEach(() => {
  vi.useRealTimers();
});

function statusOf(): string | null {
  return screen.getByTestId("work-line-status").getAttribute("data-status");
}

describe("a group of a turn's work", () => {
  it("draws each line's action, with its reason beside it, and no fold over the turn", () => {
    show([SEARCHED, BUILT]);

    expect([
      screen.getAllByTestId("work-line-text").map((node) => node.textContent),
      screen.getAllByTestId("work-line-reason").map((node) => node.textContent),
    ]).toEqual([
      ["Searched PlasmoDB: Genes with a signal peptide", "Built the strategy"],
      ["to find secreted candidates"],
    ]);
    expect(screen.getByTestId("work-group")).not.toHaveTextContent(/more step/);
  });

  it("keeps a number in a reason muted beside the action and apart from the result", () => {
    show([{ ...SEARCHED, reason: "Resolve ME49 and 3D7 genome codes" }]);

    const reason = screen.getByTestId("work-line-reason");
    expect([
      reason.textContent,
      reason.className.includes("text-foreground/75"),
      screen.getByTestId("work-line-text").contains(reason),
      screen.getByTestId("work-line-result").textContent,
    ]).toEqual(["Resolve ME49 and 3D7 genome codes", true, false, "479 genes"]);
  });

  it("puts a line's reason on its own muted line under the action", () => {
    show([SEARCHED]);

    const reason = screen.getByTestId("work-line-reason");
    expect([
      screen.getByTestId("work-line-words").textContent,
      screen.getByTestId("work-line-words").contains(reason),
      reason.tagName,
      reason.textContent,
    ]).toEqual([
      "Searched PlasmoDB: Genes with a signal peptide",
      false,
      "P",
      "to find secreted candidates",
    ]);
  });

  it("tucks a line's result under it and draws no result line without one", () => {
    show([SEARCHED, BUILT]);

    expect(
      screen.getAllByTestId("work-line-result").map((node) => node.textContent),
    ).toEqual(["479 genes"]);
  });

  it("marks each line with a status icon", () => {
    show([SEARCHED, BUILT]);

    expect(
      screen
        .getAllByTestId("work-line-status")
        .map((node) => node.querySelector("svg") !== null),
    ).toEqual([true, true]);
  });

  it("draws one line for every call in stream order, with nothing folded", () => {
    const found: WorkLine = {
      ...BUILT,
      action: "Ran a search lookup",
      callIds: ["call_find"],
    };
    show([found, SEARCHED, BUILT]);

    expect([
      screen.getAllByTestId("work-line-text").map((node) => node.textContent),
      screen.queryAllByRole("button", { name: "Details" }),
    ]).toEqual([
      [
        "Ran a search lookup",
        "Searched PlasmoDB: Genes with a signal peptide",
        "Built the strategy",
      ],
      [],
    ]);
  });

  it("offers no way to open a line and shows no JSON while raw tool calls are off", () => {
    const view = show([SEARCHED, BUILT]);

    expect([
      screen.queryAllByRole("button", { name: "Details" }),
      screen.queryAllByTestId("trace-row"),
    ]).toEqual([[], []]);
    expect(view.container.textContent).not.toContain("wdkStepId");
  });

  it("opens a line into its own tool call when raw tool calls are on", async () => {
    show([SEARCHED, BUILT], CALLS, { raw: true });
    const [first] = screen.getAllByTestId("work-line");

    await userEvent.click(
      within(first ?? document.body).getByRole("button", { name: "Details" }),
    );

    expect(
      within(first ?? document.body)
        .getAllByTestId("trace-row")
        .map((node) => node.textContent),
    ).toEqual(["Count a search"]);
    expect(
      within(first ?? document.body).getAllByTestId("trace-row-raw")[0],
    ).toHaveTextContent("wdkStepId");
  });

  it("draws a stored line of an earlier build, with its folded calls, and drops its lookups text", async () => {
    const stored = {
      ...SEARCHED,
      lookups: "looked up 4 searches",
      callIds: ["call_find", "call_count"],
    };
    show([stored], CALLS, { raw: true });

    const toggle = screen.getByRole("button", { name: "Details" });
    const before = [screen.getByTestId("work-line").textContent, toggle.textContent];
    await userEvent.click(toggle);

    expect([
      ...before,
      screen.getAllByTestId("trace-row").map((node) => node.textContent),
    ]).toEqual([
      "Searched PlasmoDB: Genes with a signal peptide479 genes2 callsto find secreted candidates",
      "2 calls",
      ["Find searches", "Count a search"],
    ]);
  });

  it("hints how many calls a line opens to when raw tool calls are on", () => {
    show([SEARCHED, BUILT], CALLS, { raw: true });

    expect(
      screen
        .getAllByRole("button", { name: "Details" })
        .map((node) => node.textContent),
    ).toEqual(["1 call", "1 call"]);
  });

  it("shows a line the ended turn left running as stopped", () => {
    show([{ ...BUILT, status: "running" }]);

    expect(statusOf()).toBe("stopped");
  });

  it("keeps a line running while its background task runs after the turn", () => {
    const testing: WorkLine = {
      ...BUILT,
      action: "Testing a step on controls",
      status: "running",
      callIds: ["call_controls"],
    };
    const started: MessagePart = {
      type: "data-background-task-started",
      data: {
        taskId: "t1",
        toolName: "run_control_tests_on_step",
        estimatedDurationSeconds: 60,
      },
    };
    show(
      [testing],
      [
        tool("run_control_tests_on_step", "call_controls", {
          state: "input-available",
        }),
        started,
      ],
    );

    expect(statusOf()).toBe("running");
    expect(screen.getByTestId("work-line-elapsed")).toBeInTheDocument();
  });

  it("colors a line the researcher declined by its state", () => {
    show([
      { ...BUILT, action: "Removed a step", result: "Declined", status: "declined" },
    ]);

    const mark = screen.getByTestId("work-line-status");
    expect([mark.getAttribute("data-status"), mark.className]).toEqual([
      "declined",
      expect.stringContaining("text-warning"),
    ]);
    expect([
      screen.getByTestId("work-line-text").className,
      screen.getByTestId("work-line-result").textContent,
    ]).toEqual([expect.stringContaining("text-warning"), "Declined"]);
  });

  it("colors a line that did not finish by its state", () => {
    show([
      {
        ...BUILT,
        action: "Built the strategy",
        result: "Did not finish",
        status: "failed",
      },
    ]);

    const mark = screen.getByTestId("work-line-status");
    expect([mark.getAttribute("data-status"), mark.className]).toEqual([
      "failed",
      expect.stringContaining("text-destructive"),
    ]);
    expect([
      screen.getByTestId("work-line-text").className,
      screen.getByTestId("work-line-result").textContent,
    ]).toEqual([expect.stringContaining("text-destructive"), "Did not finish"]);
  });

  it("shows a running line of the live turn with a moving mark and its elapsed time", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    show(
      [{ ...BUILT, action: "Searching PlasmoDB", status: "running" }],
      CALLS,
      {},
      "streaming",
    );

    act(() => {
      vi.advanceTimersByTime(4000);
    });

    const mark = screen.getByTestId("work-line-status");
    expect([
      mark.getAttribute("data-status"),
      mark.querySelector(".animate-spin") !== null,
    ]).toEqual(["running", true]);
    expect(screen.getByTestId("work-line-text")).toHaveTextContent(
      "Searching PlasmoDB",
    );
    expect(screen.getByTestId("work-line-elapsed")).toHaveTextContent("4s");
  });

  it("shows no elapsed time on a line that settled", () => {
    show([BUILT], CALLS, {}, "streaming");

    expect(screen.queryAllByTestId("work-line-elapsed")).toHaveLength(0);
  });

  it("draws nothing for a group with no line", () => {
    const view = show([]);

    expect(view.container).toBeEmptyDOMElement();
  });

  it("links a line that read an audit run to its report", () => {
    const audit = tool("read_audit_run", "call_audit", {
      input: { run_id: RUN },
      output: { answer: SAMPLE_RUN },
    });
    show(
      [{ ...BUILT, action: "Read the audit run", callIds: ["call_audit"] }],
      [audit],
    );

    expect(screen.getByRole("link", { name: "Open the audit report" })).toHaveAttribute(
      "href",
      `/audits/${RUN}`,
    );
  });

  it("opens local searches and the 2-column other-site datasets table under a lookup line", async () => {
    const hostSite: SiteResponse = {
      id: "hostdb",
      name: "HostDB",
      displayName: "HostDB (Hosts)",
      baseUrl: "https://qa.hostdb.org/host.qa/service",
      projectId: "HostDB",
      isPortal: false,
      siteOrigin: "https://qa.hostdb.org",
      signInUrl: "https://qa.hostdb.org/host.qa/app/user/login",
      pageUrl: "https://qa.hostdb.org/host.qa/app/strategist",
      available: true,
      unavailableReason: null,
      offersAudits: false,
    };
    const found = tool("search_for_searches", "call_find", {
      output: [
        {
          name: "GenesWithSignalPeptide",
          displayName: "Predicted Signal Peptide",
          semanticSimilarity: 0.81,
        },
        {
          otherSites: {
            experiments: [
              {
                site: "hostdb",
                datasetId: "DS_9f8e7d",
                line: "Homo sapiens REF | Protein expression | Erythrocyte Phosphoproteome (Lasonder et al.)",
                name: "Erythrocyte Phosphoproteome",
                organism: "Homo sapiens REF",
                assay: "Protein expression",
                attribution: "Lasonder et al.",
              },
              {
                site: "toxodb",
                datasetId: "DS_legacy",
                line: "Toxoplasma gondii ME49 | Protein expression | TAILS peptides (Coffey et al.)",
              },
            ],
          },
        },
      ],
    });
    show(
      [
        {
          ...SEARCHED,
          result: "1 search; 2 related datasets on 2 other sites",
          callIds: ["call_find"],
        },
      ],
      [found],
      {},
      "ready",
      [hostSite],
    );

    await userEvent.click(
      screen.getByRole("button", {
        name: /Searched PlasmoDB: Genes with a signal peptide/,
      }),
    );

    const local = screen.getByTestId("trace-row-local-searches");
    expect(local).toHaveTextContent("Predicted Signal Peptide");
    const otherSites = screen.getByTestId("trace-row-other-sites");
    expect(otherSites).toHaveTextContent("Found 2 related datasets on other sites");
    expect(otherSites).toHaveTextContent("HostDB");
    expect(otherSites).not.toHaveTextContent("HostDB (Hosts)");
    expect(otherSites).toHaveTextContent(
      "Erythrocyte Phosphoproteome (Lasonder et al.)",
    );
    expect(otherSites).toHaveTextContent("TAILS peptides (Coffey et al.)");
    const link = within(otherSites).getByRole("link", {
      name: /Erythrocyte Phosphoproteome/,
    });
    expect(link.className).not.toContain("underline ");
    expect(link.className).toContain("hover:underline");
  });

  it("folds consecutive completed catalog lookups into a container header unless raw mode is on", async () => {
    const calls: MessagePart[] = [
      tool("get_record_types", "c1"),
      tool("search_for_searches", "c2"),
      tool("get_search_overview", "c3"),
      tool("probe_search", "c4"),
    ];
    const lines: WorkLine[] = [
      {
        action: "Read record types",
        result: "24 types",
        reason: null,
        status: "ok",
        callIds: ["c1"],
      },
      {
        action: "Found searches",
        result: "10 searches",
        reason: null,
        status: "ok",
        callIds: ["c2"],
      },
      {
        action: "Read overview",
        result: "3 params",
        reason: null,
        status: "ok",
        callIds: ["c3"],
      },
      {
        action: "Probed SignalP",
        result: "479 genes",
        reason: null,
        status: "ok",
        callIds: ["c4"],
      },
    ];
    show(lines, calls);

    const cluster = screen.getByTestId("catalog-lookup-cluster");
    expect(cluster).toHaveTextContent("Explored available searches");
    expect(cluster).toHaveTextContent("3 lookups");
    expect(screen.getAllByTestId("work-line")).toHaveLength(1);

    await userEvent.click(
      screen.getByRole("button", { name: /Explored available searches/ }),
    );
    expect(screen.getAllByTestId("work-line")).toHaveLength(4);
  });

  it("renders inline probe cards and combine funnel breakdowns under work lines", async () => {
    const calls: MessagePart[] = [
      tool("probe_search", "call_probe", {
        output: {
          probes: [
            {
              label: "secretory proteins",
              searchDisplayName: "Predicted Signal Peptide",
              parameterSummary:
                "Organism: Plasmodium falciparum 3D7 · Version: SignalP-6.0",
              totalCount: 479,
            },
          ],
        },
      }),
      tool("combine_drafts", "call_combine", {
        output: {
          label: "Shortlist",
          operator: "INTERSECT",
          inputCounts: [479, 1626],
          combinedCount: 132,
          funnel: [
            {
              label: "Secretory proteins",
              inputCount: 479,
              cumulativeCount: 479,
            },
            {
              label: "Expressed in merozoites",
              inputCount: 1626,
              cumulativeCount: 132,
              keptPercent: 27.6,
            },
          ],
        },
      }),
    ];
    show(
      [
        {
          action: 'Checked search "Predicted Signal Peptide"',
          result: "479 genes",
          reason: "Profile secretion signal candidates",
          status: "ok",
          callIds: ["call_probe"],
        },
        {
          action: "Intersected Secretory proteins and Expressed in merozoites",
          result: "132 genes",
          reason: "Narrow down to merozoite-stage candidates",
          status: "ok",
          callIds: ["call_combine"],
        },
      ],
      calls,
    );

    const probeCard = screen.getByTestId("work-line-probe-details");
    expect(probeCard).toHaveTextContent("Predicted Signal Peptide");
    expect(probeCard).toHaveTextContent(
      "Organism: Plasmodium falciparum 3D7 · Version: SignalP-6.0",
    );
    expect(probeCard).toHaveTextContent("479 genes");

    expect(screen.queryByTestId("work-line-combine-details")).toBeNull();
    await userEvent.click(
      screen.getByRole("button", {
        name: /Intersected Secretory proteins and Expressed in merozoites/,
      }),
    );
    const combineCard = screen.getByTestId("work-line-combine-details");
    expect(combineCard).toHaveTextContent("Secretory proteins");
    expect(combineCard).toHaveTextContent("132 genes");
    expect(combineCard).toHaveTextContent("27.6% kept");
  });

  it("parses snake_case probe_search and combine_drafts wire payloads", async () => {
    const calls: MessagePart[] = [
      tool("probe_search", "call_probe_snake", {
        output: {
          probes: [
            {
              label: "secretory",
              search_display_name: "Predicted Signal Peptide",
              parameter_summary: "Organism: Plasmodium falciparum 3D7",
              total_count: 479,
              read_to_cap: false,
              held_anchors: ["PF3D7_0304600"],
              not_held_anchors: ["PF3D7_1335900"],
            },
          ],
        },
      }),
      tool("combine_drafts", "call_combine_snake", {
        output: {
          label: "Shortlist",
          operator: "INTERSECT",
          input_counts: [479, 1503],
          combined_count: 130,
          kept_percent: 27.1,
          funnel: [
            {
              label: "Predicted Signal Peptide",
              input_count: 479,
              cumulative_count: 479,
            },
            {
              label: "Transmembrane Domain Count",
              input_count: 1503,
              cumulative_count: 130,
              kept_percent: 27.1,
            },
          ],
        },
      }),
    ];
    show(
      [
        {
          action: 'Checked search "Predicted Signal Peptide"',
          result: "479 genes",
          reason: null,
          status: "ok",
          callIds: ["call_probe_snake"],
        },
        {
          action: "Intersected secretory and membrane",
          result: "130 genes",
          reason: null,
          status: "ok",
          callIds: ["call_combine_snake"],
        },
      ],
      calls,
    );

    const probeCard = screen.getByTestId("work-line-probe-details");
    expect(probeCard).toHaveTextContent("Predicted Signal Peptide");
    expect(probeCard).toHaveTextContent("479 genes");
    expect(probeCard).toHaveTextContent("Included (1): PF3D7_0304600");
    expect(probeCard).toHaveTextContent("Missed (1): PF3D7_1335900");

    expect(screen.queryByTestId("work-line-combine-details")).toBeNull();
    await userEvent.click(
      screen.getByRole("button", { name: /Intersected secretory and membrane/ }),
    );
    const combineCard = screen.getByTestId("work-line-combine-details");
    expect(combineCard).toHaveTextContent("Transmembrane Domain Count");
    expect(combineCard).toHaveTextContent("130 genes");
    expect(combineCard).toHaveTextContent("27.1% kept");
  });

  it("links searches and reference genes to the active genomics site", async () => {
    const plasmo: SiteResponse = {
      id: "plasmodb",
      name: "PlasmoDB",
      displayName: "PlasmoDB (Plasmodium)",
      baseUrl: "https://qa.plasmodb.org/plasmo.qa/service",
      projectId: "PlasmoDB",
      isPortal: false,
      siteOrigin: "https://qa.plasmodb.org",
      signInUrl: "https://qa.plasmodb.org/plasmo.qa/app/user/login",
      pageUrl: "https://qa.plasmodb.org/plasmo.qa/app/strategist",
      available: true,
      unavailableReason: null,
      offersAudits: false,
    };
    const { useSessionStore } = await import("@/state/useSessionStore");
    useSessionStore.setState({ selectedSite: "plasmodb" });

    const calls: MessagePart[] = [
      tool("search_for_searches", "call_find_links", {
        output: [
          {
            name: "GenesWithSignalPeptide",
            displayName: "Predicted Signal Peptide",
            recordType: "transcript",
            relevance: 0.91,
          },
        ],
      }),
      tool("probe_search", "call_probe_links", {
        output: {
          probes: [
            {
              label: "secretory",
              searchName: "GenesWithSignalPeptide",
              searchDisplayName: "Predicted Signal Peptide",
              recordType: "transcript",
              totalCount: 479,
              heldAnchors: ["PF3D7_0304600"],
              notHeldAnchors: ["PF3D7_1335900"],
            },
          ],
        },
      }),
    ];
    show(
      [
        {
          action: "Searched catalog: secretion",
          result: "1 search",
          reason: null,
          status: "ok",
          callIds: ["call_find_links"],
        },
        {
          action: 'Checked search "Predicted Signal Peptide"',
          result: "479 genes",
          reason: null,
          status: "ok",
          callIds: ["call_probe_links"],
        },
      ],
      calls,
      {},
      "ready",
      [plasmo],
    );

    const probeCard = screen.getByTestId("work-line-probe-details");
    expect(
      within(probeCard).getByRole("link", { name: "Predicted Signal Peptide" }),
    ).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/search/transcript/GenesWithSignalPeptide",
    );
    expect(
      within(probeCard).getByRole("link", { name: "PF3D7_0304600" }),
    ).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_0304600",
    );
    expect(
      within(probeCard).getByRole("link", { name: "PF3D7_1335900" }),
    ).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1335900",
    );

    await userEvent.click(
      screen.getByRole("button", { name: /Searched catalog: secretion/ }),
    );
    const localCard = screen.getByTestId("trace-row-local-searches");
    expect(
      within(localCard).getByRole("link", { name: "Predicted Signal Peptide" }),
    ).toHaveAttribute(
      "href",
      "https://qa.plasmodb.org/plasmo.qa/app/search/transcript/GenesWithSignalPeptide",
    );
  });

  it("shows one category icon on ok nodes and one attention icon on flagged nodes", () => {
    show(
      [
        {
          action: "Searched catalog: secretory predictions",
          result: "10 searches",
          reason: null,
          status: "ok",
          callIds: ["call_find"],
        },
        {
          action: "Checked search",
          result: "0 genes",
          reason: null,
          status: "empty",
          callIds: ["call_count"],
        },
      ],
      CALLS,
    );

    const [okStatus, emptyStatus] = screen.getAllByTestId("work-line-status");
    if (okStatus === undefined || emptyStatus === undefined) {
      throw new Error("Expected two work-line-status elements");
    }
    expect(okStatus.getAttribute("data-status")).toBe("ok");
    expect(within(okStatus).queryByRole("img")).toBeNull();
    expect(okStatus.querySelector(".lucide-search")).not.toBeNull();
    expect(okStatus.querySelector(".lucide-check")).toBeNull();

    expect(emptyStatus.getAttribute("data-status")).toBe("empty");
    expect(emptyStatus.querySelector(".lucide-search")).not.toBeNull();
    const badges = screen.getAllByTestId("work-line-status-badge");
    expect(badges).toHaveLength(1);
    expect(badges[0]).toHaveAttribute("aria-label", "No results");
    expect(badges[0]).toHaveClass("text-warning");
  });

  it("renders probe explanation prose and collapses check_strategy by default with warning highlight", async () => {
    const calls: MessagePart[] = [
      tool("probe_search", "call_probe_exp", {
        output: {
          explanation: "Testing known kinase genes as positive controls.",
          probes: [
            {
              label: "kinases",
              searchDisplayName: "Text Search",
              parameterSummary: "Text: kinase",
              totalCount: 120,
              heldAnchors: ["PF3D7_0100100"],
            },
          ],
        },
      }),
      tool("check_strategy", "call_check", {
        output: {
          mismatches: [
            {
              kind: "missing_criterion",
              detail: "Missing transmembrane filter.",
            },
          ],
          strategy: ["1. Text Search (120 genes)"],
        },
      }),
    ];
    show(
      [
        {
          action: 'Checked search "Text Search"',
          result: "120 genes",
          reason: null,
          status: "ok",
          callIds: ["call_probe_exp"],
        },
        {
          action: "Checked the strategy",
          result: "Differs from the request",
          reason: null,
          status: "warn",
          callIds: ["call_check"],
        },
      ],
      calls,
    );

    expect(screen.getByTestId("probe-explanation")).toHaveTextContent(
      "Testing known kinase genes as positive controls.",
    );
    expect(screen.getByTestId("work-line-probe-details")).toHaveTextContent(
      "Checked 1 reference gene across 1 search",
    );

    expect(screen.queryByTestId("work-line-check-details")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Checked the strategy/ }));
    const checkPanel = screen.getByTestId("work-line-check-details");
    expect(checkPanel).toHaveTextContent("Missing transmembrane filter.");
    expect(checkPanel.querySelector(".bg-warning\\/15")).not.toBeNull();
  });

  it("renders a solid red error circle for failed work lines", () => {
    show(
      [
        {
          action: "Read the parameters of a search",
          result:
            'Assistant requested unknown parameter "transmembrane_domain_count" (not on Transmembrane Domain Count)',
          reason: null,
          status: "failed",
          callIds: ["call_bad_param"],
        },
      ],
      [tool("get_parameter_options", "call_bad_param", { output: {} })],
    );

    const badge = screen.getByTestId("work-line-status-badge");
    expect(badge).toHaveAttribute("aria-label", "Failed");
    expect(badge).toHaveClass("text-destructive");
    expect(badge.querySelector("svg.status-error-icon circle")).toHaveAttribute(
      "fill",
      "currentColor",
    );
    expect(badge.querySelector("svg.status-error-icon path")).toHaveAttribute(
      "stroke",
      "hsl(var(--destructive-foreground))",
    );
  });

  it("renders legacy check_strategy pipe lines as a clean table without internal metadata", async () => {
    show(
      [
        {
          action: "Checked the strategy against the request",
          result: "Differs from the request",
          reason: null,
          status: "warn",
          callIds: ["call_check_legacy"],
        },
      ],
      [
        tool("check_strategy", "call_check_legacy", {
          output: {
            mismatches: [
              {
                kind: "value",
                detail: "Check top 30 sorting.",
              },
            ],
            strategy: [
              'd1: Signal peptide predictions | search=GenesWithSignalPeptide | operator=None | inputs=[] | parameters={"organism": ["Plasmodium falciparum 3D7"], "signalp_version": "SignalP-6.0"} | count=479 genes',
              'gene_list_0f5473c2: Top 30 longest | search=GeneByLocusTag | operator=None | inputs=[] | parameters={"ds_gene_ids": "202398400"} | count=30 genes',
              "combine_1: Intersect | search=None | operator=INTERSECT | inputs=['d1', 'gene_list_0f5473c2'] | parameters={} | count=30 genes",
            ],
          },
        }),
      ],
    );

    await userEvent.click(
      screen.getByRole("button", { name: /Checked the strategy against the request/ }),
    );
    const panel = screen.getByTestId("work-line-check-details");
    expect(panel).toHaveTextContent("Signal peptide predictions");
    expect(panel).toHaveTextContent("Plasmodium falciparum 3D7");
    expect(panel).toHaveTextContent("Saved gene set");
    expect(panel).toHaveTextContent("Signal peptide predictions + Top 30 longest");
    expect(panel).toHaveTextContent("479 genes");
    expect(panel).toHaveTextContent("30 genes");
    expect(panel.textContent).not.toContain("operator=None");
    expect(panel.textContent).not.toContain("inputs=[]");
    expect(panel.textContent).not.toContain("ds_gene_ids");
    expect(panel.textContent).not.toContain("202398400");
  });

  it("renders structured check_strategy steps with search display names", async () => {
    show(
      [
        {
          action: "Checked the strategy against the request",
          result: "Matches the request",
          reason: null,
          status: "ok",
          callIds: ["call_check_structured"],
        },
      ],
      [
        tool("check_strategy", "call_check_structured", {
          output: {
            mismatches: [],
            strategy: [],
            steps: [
              {
                label: "3D7 signal peptides",
                kind: "search",
                searchName: "GenesWithSignalPeptide",
                searchDisplayName: "Signal Peptide",
                parameters: { organism: "Plasmodium falciparum 3D7" },
                countText: "479 genes",
              },
            ],
          },
        }),
      ],
    );

    await userEvent.click(
      screen.getByRole("button", { name: /Checked the strategy against the request/ }),
    );
    const panel = screen.getByTestId("work-line-check-details");
    expect(panel).toHaveTextContent("Matches the request");
    expect(panel).toHaveTextContent("3D7 signal peptides");
    expect(panel).toHaveTextContent("Signal Peptide");
    expect(panel).toHaveTextContent("Plasmodium falciparum 3D7");
    expect(panel).toHaveTextContent("479 genes");
  });

  it("caps local search matches at 5 with a show-all toggle and suppresses redundant probe summaries", async () => {
    const matches = Array.from({ length: 7 }, (_, idx) => ({
      name: `Search_${idx + 1}`,
      displayName: `Candidate Search ${idx + 1}`,
      semanticSimilarity: 0.9 - idx * 0.05,
    }));
    const probeOutput = {
      probes: [
        {
          label: "low variation",
          searchDisplayName: "Short Variant Characteristics",
          parameterSummary: "Organism: Plasmodium falciparum 3D7",
          totalCount: 960,
        },
        {
          label: "conserved",
          searchDisplayName: "Orthology Phylogenetic Profile",
          parameterSummary: "Included: 8 genomes",
          totalCount: 5095,
        },
      ],
    };
    show(
      [
        {
          action: "Find candidate searches",
          result: "7 searches",
          reason: null,
          status: "ok",
          callIds: ["call_find"],
        },
        {
          action: "Checked 2 searches",
          result:
            "Short Variant Characteristics: 960, Orthology Phylogenetic Profile: 5,095",
          reason: "Compare cutoffs",
          status: "ok",
          callIds: ["call_probe"],
        },
      ],
      [
        tool("search_for_searches", "call_find", { output: matches }),
        tool("probe_search", "call_probe", { output: probeOutput }),
      ],
    );

    const probeTable = screen.getByTestId("work-line-probe-details");
    expect(probeTable.querySelector(".lucide-check")).toBeNull();
    expect(
      screen.queryByText(
        "Short Variant Characteristics: 960, Orthology Phylogenetic Profile: 5,095",
      ),
    ).toBeNull();

    await userEvent.click(
      screen.getByRole("button", { name: /Find candidate searches/ }),
    );
    const localSection = screen.getByTestId("trace-row-local-searches");
    expect(within(localSection).getAllByRole("listitem")).toHaveLength(5);
    expect(within(localSection).queryByText("Candidate Search 7")).toBeNull();

    await userEvent.click(
      within(localSection).getByRole("button", { name: "Show all 7 searches" }),
    );
    expect(within(localSection).getAllByRole("listitem")).toHaveLength(7);
    expect(within(localSection).getByText("Candidate Search 7")).toBeVisible();

    await userEvent.click(
      within(localSection).getByRole("button", { name: "Show fewer" }),
    );
    expect(within(localSection).getAllByRole("listitem")).toHaveLength(5);
  });

  it("shows paper and page counts on research search work lines and expands their link tables", async () => {
    show(
      [
        {
          action: "Ran a literature search: PIESP2",
          result: null,
          reason: null,
          status: "ok",
          callIds: ["call_lit"],
        },
        {
          action: "Ran a web search: PlasmoDB surface",
          result: null,
          reason: null,
          status: "ok",
          callIds: ["call_web"],
        },
      ],
      [
        tool("research_literature_search", "call_lit", {
          output: {
            query: "PIESP2",
            results: [
              {
                title: "PIESP2 surface antigen",
                year: 2023,
                journal: "mSphere",
                authors: ["Smith A"],
                doi: "10.1128/msphere.001",
              },
            ],
          },
        }),
        tool("research_web_search", "call_web", {
          output: {
            query: "PlasmoDB surface",
            results: [
              {
                title: "PlasmoDB Gene Record",
                url: "https://qa.plasmodb.org/gene",
                snippet: "Surface annotation details.",
              },
            ],
          },
        }),
      ],
    );

    const results = screen.getAllByTestId("work-line-result");
    expect(results.map((node) => node.textContent)).toEqual(["1 paper", "1 result"]);
    expect(screen.queryByTestId("work-line-literature-results")).toBeNull();

    await userEvent.click(
      screen.getByRole("button", { name: /Ran a literature search/ }),
    );
    expect(screen.getByTestId("work-line-literature-results")).toBeVisible();
    expect(
      screen.getByRole("link", { name: "PIESP2 surface antigen" }),
    ).toHaveAttribute("href", "https://doi.org/10.1128/msphere.001");

    await userEvent.click(screen.getByRole("button", { name: /Ran a web search/ }));
    expect(screen.getByTestId("work-line-web-results")).toHaveTextContent(
      "qa.plasmodb.org",
    );
  });

  it("formats named reference genes and highlights only required drops, never the whole row", () => {
    const calls: MessagePart[] = [
      tool("probe_search", "call_probe_ref", {
        output: {
          referenceGenes: [
            { geneId: "PF3D7_0304600", name: "CSP", required: true },
            { geneId: "PF3D7_1335900", name: "TRAP", required: true },
            { geneId: "PF3D7_0209000", name: "AMA1", required: false },
          ],
          probes: [
            {
              label: "panel",
              searchName: "GenesWithSignalPeptide",
              searchDisplayName: "Predicted Signal Peptide",
              recordType: "transcript",
              totalCount: 479,
              heldAnchors: ["PF3D7_0304600"],
              notHeldAnchors: ["PF3D7_1335900", "PF3D7_0209000"],
            },
          ],
        },
      }),
    ];
    show(
      [
        {
          action: 'Checked search "Predicted Signal Peptide"',
          result: "479 genes",
          reason: null,
          status: "ok",
          callIds: ["call_probe_ref"],
        },
      ],
      calls,
    );

    const card = screen.getByTestId("work-line-probe-details");
    expect(card).toHaveTextContent("CSP (PF3D7_0304600)");
    expect(card).toHaveTextContent("TRAP (PF3D7_1335900)");
    expect(card).toHaveTextContent("AMA1 (PF3D7_0209000)");
    const row = card.querySelector("tbody tr");
    expect(row?.className ?? "").not.toContain("bg-warning/10");
  });
});
