/**
 * @vitest-environment jsdom
 */
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { UIMessage } from "ai";
import type { QuotaResponse } from "@strategist/shared/generated/types/QuotaResponse";

import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { createTestWrapper } from "@/lib/query/testing";
import { useSessionStore } from "@/state/useSessionStore";

import { server } from "../../../../vitest.msw-setup";
import { ChatHelpersProvider } from "../runtime/chatHelpersContext";
import type { ChatHelpers } from "../runtime/chatHelpersContext";
import { SpendRing, ringTone } from "./SpendRing";

const zone = vi.hoisted(() => {
  const held = process.env["TZ"];
  process.env["TZ"] = "America/New_York";
  return held;
});

vi.mock("next/navigation", () => ({
  usePathname: () => "/conversation/test-conversation",
  useSearchParams: () => new URLSearchParams(),
}));

afterAll(() => {
  if (zone === undefined) delete process.env["TZ"];
  else process.env["TZ"] = zone;
});

const QUOTA: QuotaResponse = {
  usedUsd: "1.25",
  limitUsd: "10.00",
  totalTokens: 123456,
  percent: 12.5,
  resetsAt: "2026-12-01T00:00:00Z",
  ownKeyUsd: "0",
  ownKeyTokens: 0,
  ownKeyProviders: [],
};

const USAGE: UIMessage[] = [
  {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "data-lead-usage",
        data: { tokens: 3000, costUsd: "0.03", modelId: "openai:gpt" },
      },
    ],
  },
];

const quotaReads: string[] = [];

beforeEach(() => {
  quotaReads.length = 0;
});

function renderRing({
  quota = {},
  signedIn = true,
  messages = USAGE,
  payers = { openai: "deployment" },
}: {
  quota?: Partial<QuotaResponse>;
  signedIn?: boolean;
  messages?: UIMessage[];
  payers?: Record<string, "user" | "deployment" | "none">;
} = {}) {
  server.use(
    http.get("http://localhost:3000/strategist/api/v1/me/quota", ({ request }) => {
      quotaReads.push(request.url);
      return HttpResponse.json({ ...QUOTA, ...quota });
    }),
    http.get("http://localhost:3000/strategist/api/v1/me/provider-keys", () =>
      HttpResponse.json({ enabled: true, keys: [], payers }),
    ),
    http.get("http://localhost:3000/strategist/api/v1/models", () =>
      HttpResponse.json({
        models: [
          {
            id: "openai:gpt",
            name: "GPT",
            provider: "openai",
            modelName: "gpt",
            rank: "standard",
            deploymentMayPay: true,
            enabled: true,
            supportsReasoning: true,
          },
        ],
        defaultProvider: "openai",
        defaultTier: "default",
        phaseDefaults: { explore: "openai:gpt" },
      }),
    ),
    http.get("http://localhost:3000/strategist/api/v1/tiers", () =>
      HttpResponse.json({
        presets: {
          strategist: {
            openai: {
              default: {
                roles: {
                  explore: { modelId: "openai:gpt", reasoningEffort: "medium" },
                },
              },
            },
          },
        },
        ownKeyPresets: {
          strategist: {
            openai: {
              default: {
                roles: {
                  explore: { modelId: "openai:gpt", reasoningEffort: "medium" },
                },
              },
            },
          },
        },
      }),
    ),
  );
  const { queryClient, Wrapper } = createTestWrapper();
  queryClient.setQueryData(
    authStatusOptions(useSessionStore.getState().selectedSite).queryKey,
    { signedIn },
  );
  const chat: ChatHelpers = {
    id: "test-conversation",
    messages,
    status: "ready",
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
  return render(
    <ChatHelpersProvider value={chat}>
      <SpendRing />
    </ChatHelpersProvider>,
    { wrapper: Wrapper },
  );
}

async function openFigures(): Promise<HTMLElement> {
  await userEvent.hover(await screen.findByTestId("spend-ring"));
  return await screen.findByRole("tooltip");
}

describe("ringTone", () => {
  it.each([
    [0.5, "text-muted-foreground"],
    [0.8, "text-warning"],
    [1, "text-destructive"],
  ])("tones %s as %s", (share, tone) => {
    expect(ringTone(share)).toBe(tone);
  });
});

describe("SpendRing", () => {
  it("fills to the share of the monthly allowance spent", async () => {
    renderRing();
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveAccessibleName(
        "Monthly usage 13% (437 credits remaining)",
      ),
    );
    expect(screen.getByTestId("spend-ring")).toHaveTextContent(
      "13% · 437 credits remaining",
    );
    expect(screen.getByTestId("spend-ring")).toHaveClass("text-muted-foreground");
  });

  it("turns amber at 80 percent of the allowance", async () => {
    renderRing({ quota: { usedUsd: "8.50" } });
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveTextContent("85%"),
    );
    expect(screen.getByTestId("spend-ring")).toHaveClass("text-warning");
  });

  it("turns red and stays full past the allowance", async () => {
    renderRing({ quota: { usedUsd: "12.00" } });
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveTextContent("100%"),
    );
    expect(screen.getByTestId("spend-ring")).toHaveClass("text-destructive");
  });

  it("states this conversation and this month in its tooltip", async () => {
    renderRing();
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveTextContent("13%"),
    );
    const figures = await openFigures();
    expect(within(figures).getByTestId("spend-conversation")).toHaveTextContent(
      "This conversation3K tokens, 2 credits",
    );
    expect(within(figures).getByTestId("spend-month")).toHaveTextContent(
      "This month63 credits of 500 credits",
    );
    expect(within(figures).getByTestId("spend-resets")).toHaveTextContent(
      "ResetsDec 1",
    );
    expect(figures).not.toHaveTextContent("On your keys");
  });

  it("shows unlimited token usage on the researcher's own keys without credits", async () => {
    renderRing({
      payers: { openai: "user" },
      quota: {
        ownKeyUsd: "3.40",
        ownKeyTokens: 1_200_000,
        ownKeyProviders: ["openai"],
      },
    });
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveTextContent("Your key"),
    );
    const figures = await openFigures();
    expect(within(figures).getByTestId("spend-conversation")).toHaveTextContent(
      "This conversation3K tokens",
    );
    expect(within(figures).getByTestId("spend-own-key-unlimited")).toHaveTextContent(
      "BillingUnlimited (your key)",
    );
    expect(figures).not.toHaveTextContent("credit");
    expect(figures).not.toHaveTextContent("$");
  });

  it("adds token-only own-key usage alongside deployment credits", async () => {
    renderRing({
      quota: {
        ownKeyUsd: "3.40",
        ownKeyTokens: 1_200_000,
        ownKeyProviders: ["anthropic"],
      },
    });
    await waitFor(() =>
      expect(screen.getByTestId("spend-ring")).toHaveTextContent("13%"),
    );
    const figures = await openFigures();
    expect(within(figures).getByTestId("spend-own-keys")).toHaveTextContent(
      "On your keys1.2M tokens (unlimited)",
    );
  });

  it("opens its figures on a touch tap", async () => {
    renderRing();
    const ring = await screen.findByTestId("spend-ring");

    await userEvent.pointer({ keys: "[TouchA]", target: ring });

    expect(await screen.findByRole("tooltip")).toHaveTextContent("This month");
  });

  it("is a keyboard reachable button", async () => {
    renderRing();
    const ring = await screen.findByTestId("spend-ring");
    expect(ring.tagName).toBe("BUTTON");

    await userEvent.tab();
    expect(ring).toHaveFocus();
  });

  it("shows the conversation total alone while signed out", async () => {
    renderRing({ signedIn: false });
    const figures = await openFigures();
    expect(within(figures).getByTestId("spend-conversation")).toHaveTextContent(
      "3K tokens, 2 credits",
    );
    expect(within(figures).queryByTestId("spend-month")).toBeNull();
    expect(screen.getByTestId("spend-ring")).toHaveAccessibleName(
      "This conversation's usage",
    );
    expect(quotaReads).toEqual([]);
  });

  it("renders nothing with no usage and no allowance", () => {
    const { container } = renderRing({ signedIn: false, messages: [] });
    expect(container.childElementCount).toBe(0);
  });
});
