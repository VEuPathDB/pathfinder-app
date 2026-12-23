/**
 * @vitest-environment jsdom
 */
import { AssistantRuntimeProvider, useLocalRuntime } from "@assistant-ui/react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/features/conversation/openStrategy/OpenWdkStrategyDialog", () => ({
  OpenWdkStrategyDialog: ({
    open,
    siteId,
  }: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    siteId: string;
  }) =>
    open ? <div data-testid="open-wdk-strategy-dialog" data-site={siteId} /> : null,
}));

import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { createTestWrapper } from "@/lib/query/testing";
import { useSessionStore } from "@/state/useSessionStore";

import { server } from "../../../vitest.msw-setup";
import { ChatEmptyState } from "./ChatEmptyState";
import suggestedQuestions from "./data/suggestedQuestions.json";

function EmptyThread({ children }: { children: ReactNode }) {
  const runtime = useLocalRuntime({
    async run() {
      return { content: [] };
    },
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>{children}</AssistantRuntimeProvider>
  );
}

describe("ChatEmptyState", () => {
  beforeEach(() => {
    useSessionStore.getState().setSelectedSite("plasmodb");
  });

  afterEach(() => cleanup());

  it("names the site in the heading and strategy builder's sentence", () => {
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
    );

    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "PlasmoDB Strategist",
    );
    expect(screen.getByTestId("chat-empty-blurb").textContent).toBe(
      "Build and refine multi-step PlasmoDB search strategies with guided " +
        "parameter selection and validation.",
    );
  });

  it("offers between one and four suggestions on every site of the bank", () => {
    const outOfRange = Object.entries(suggestedQuestions)
      .filter(([, prompts]) => prompts.length === 0 || prompts.length > 4)
      .map(([siteId, prompts]) => `${siteId}:${prompts.length}`);

    expect(outOfRange).toEqual([]);
  });

  it("offers every suggestion of the selected site", () => {
    useSessionStore.getState().setSelectedSite("orthomcl");
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
    );

    for (const prompt of suggestedQuestions.orthomcl) {
      expect(screen.getByRole("button", { name: prompt })).toBeInTheDocument();
    }
    expect(suggestedQuestions.orthomcl).toContain(
      "List ortholog groups with exactly one protein from every apicomplexan genome.",
    );
  });

  it("stacks the suggestions in one column until the thread is wide enough for two", () => {
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
    );

    const suggestions = screen.getByTestId("chat-suggestions");
    expect(suggestions).toHaveClass("flex-col", "@xl:grid", "@xl:grid-cols-2");
    expect(suggestions.parentElement).toHaveClass("@container");
  });

  it("takes the thread column's width and sets no width of its own", () => {
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
    );

    expect(
      screen
        .getByTestId("chat-suggestions")
        .className.split(" ")
        .filter((name) => name.startsWith("max-w-")),
    ).toEqual([]);
  });

  it("offers Open a VEuPathDB strategy on the welcome screen for the default assistant", async () => {
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
    );

    const button = screen.getByTestId("open-wdk-strategy-button");
    expect(button).toHaveTextContent("Open a VEuPathDB strategy");
    expect(screen.queryByTestId("open-wdk-strategy-dialog")).toBeNull();

    await userEvent.click(button);

    expect(screen.getByTestId("open-wdk-strategy-dialog")).toHaveAttribute(
      "data-site",
      "plasmodb",
    );
  });

  it("hides Open a VEuPathDB strategy for non-default assistants", () => {
    render(
      <EmptyThread>
        <ChatEmptyState assistantId="help" />
      </EmptyThread>,
    );

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "PlasmoDB Strategist",
    );
    expect(screen.queryByTestId("open-wdk-strategy-button")).toBeNull();
  });

  function renderWithQuota(payers: Record<string, "user" | "deployment" | "none">) {
    server.use(
      http.get("http://localhost:3000/strategist/api/v1/me/quota", () =>
        HttpResponse.json({
          usedUsd: "1.25",
          limitUsd: "10.00",
          totalTokens: 50000,
          percent: 12.5,
          resetsAt: "2026-12-01T00:00:00Z",
          ownKeyUsd: "0",
          ownKeyTokens: 0,
          ownKeyProviders: [],
        }),
      ),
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
    queryClient.setQueryData(authStatusOptions("plasmodb").queryKey, {
      signedIn: true,
    });
    return render(
      <EmptyThread>
        <ChatEmptyState assistantId="strategist" />
      </EmptyThread>,
      { wrapper: Wrapper },
    );
  }

  it("shows monthly credits remaining and reset date below the blurb", async () => {
    renderWithQuota({ openai: "deployment" });
    const credits = await screen.findByTestId("empty-state-credits");
    expect(credits).toHaveTextContent(
      "437 credits remaining this month · Resets Dec 1",
    );
    const blurb = screen.getByTestId("chat-empty-blurb");
    expect(
      blurb.compareDocumentPosition(credits) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows creditless unlimited billing below the blurb on the researcher's key", async () => {
    renderWithQuota({ openai: "user" });
    const credits = await screen.findByTestId("empty-state-credits");
    expect(credits).toHaveTextContent("Using your own API key · Unlimited");
    const blurb = screen.getByTestId("chat-empty-blurb");
    expect(
      blurb.compareDocumentPosition(credits) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });
});
