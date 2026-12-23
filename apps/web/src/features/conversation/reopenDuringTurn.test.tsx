/**
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

/** A thread of this test's own, so no other test's tail can reach its log. */
let conversationId = "";

vi.mock("next/navigation", () => ({
  redirect: vi.fn(),
  useParams: () => ({ siteId: "plasmodb" }),
  usePathname: () => `/conversation/${conversationId}`,
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("./rail/RightRail", () => ({ RightRail: () => null }));

import { server } from "../../../vitest.msw-setup";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { createTestWrapper } from "@/lib/query/testing";
import { useSessionStore } from "@/state/useSessionStore";

import { ChatView } from "./ChatView";

const CONVERSATIONS = "http://localhost:3000/strategist/api/v1/conversations";
const CURSOR = 220744;

const STRATEGY = {
  name: "kinase strategy",
  siteId: "plasmodb",
  steps: [],
  rootStepId: null,
  recordType: null,
  isSaved: false,
  createdAt: "2026-09-12T00:00:00Z",
  updatedAt: "2026-09-12T00:00:00Z",
};

const PROMPT = {
  type: "user-message",
  message: {
    id: "11111111-1111-4111-8111-111111111111",
    role: "user",
    parts: [{ type: "text", text: "build a kinase strategy" }],
  },
};

const TURN = [
  { type: "start", messageId: "22222222-2222-4222-8222-222222222222" },
  { type: "start-step" },
  {
    type: "tool-input-available",
    toolCallId: "call_1",
    toolName: "set_criterion",
    input: { criterionId: "c1" },
  },
  { type: "tool-output-available", toolCallId: "call_1", output: { ok: true } },
  {
    type: "data-work-lines",
    id: "work-lines",
    data: {
      lines: [
        {
          action: "Set a criterion",
          result: "c1",
          reason: "to answer the request",
          status: "ok",
          callIds: ["call_1"],
        },
      ],
    },
  },
  { type: "finish-step" },
  { type: "finish", finishReason: "stop" },
];

function tailBody(): string {
  const frames = TURN.map(
    (chunk, index) =>
      `id: ${String(CURSOR + index + 1)}\ndata: ${JSON.stringify(chunk)}\n\n`,
  );
  return `${frames.join("")}id: ${String(CURSOR + TURN.length + 1)}\ndata: [DONE]\n\n`;
}

function serveThread(snapshotChunks: unknown[], turnAlive = true): string[] {
  const tails: string[] = [];
  const base = `${CONVERSATIONS}/${conversationId}`;
  server.use(
    http.get(base, () => HttpResponse.json({ ...STRATEGY, id: conversationId })),
    http.get(`${base}/events/snapshot`, () =>
      HttpResponse.json({ chunks: snapshotChunks, cursor: CURSOR }),
    ),
    // A tail another test's thread left running answers nothing and is not read.
    http.get(`${CONVERSATIONS}/:id/events`, ({ request, params }) => {
      if (params["id"] !== conversationId) {
        return new HttpResponse(null, { status: 204 });
      }
      tails.push(new URL(request.url).search);
      if (!turnAlive) return new HttpResponse(null, { status: 204 });
      return new HttpResponse(tailBody(), {
        headers: { "content-type": "text/event-stream" },
      });
    }),
  );
  return tails;
}

function renderThread(): void {
  const { queryClient, Wrapper } = createTestWrapper();
  queryClient.setQueryData(
    authStatusOptions(useSessionStore.getState().selectedSite).queryKey,
    { signedIn: true },
  );
  render(<ChatView conversationId={conversationId} resumable />, { wrapper: Wrapper });
}

beforeEach(() => {
  conversationId = crypto.randomUUID();
});

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("a thread reopened while its turn runs", () => {
  it("tails from the snapshot's cursor and draws what the turn has logged", async () => {
    const tails = serveThread([PROMPT]);

    renderThread();

    await waitFor(() => {
      expect(tails).toEqual([`?after=${String(CURSOR)}`]);
    });
    expect(await screen.findByText("build a kinase strategy")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("work-line-text")).toHaveTextContent("Set a criterion");
    });
  });

  it("keeps the snapshot when the tail reports the turn wrote nothing", async () => {
    const tails = serveThread([PROMPT], false);

    renderThread();

    await waitFor(() => {
      expect(tails).toEqual([`?after=${String(CURSOR)}`]);
    });
    expect(await screen.findByText("build a kinase strategy")).toBeInTheDocument();
    expect(screen.queryByTestId("work-group")).toBeNull();
  });

  it("opens no tail on a thread whose last turn ended", async () => {
    const tails = serveThread([
      PROMPT,
      { type: "start", messageId: "22222222-2222-4222-8222-222222222222" },
      { type: "finish", finishReason: "stop" },
      { type: "done" },
    ]);

    renderThread();

    expect(await screen.findByText("build a kinase strategy")).toBeInTheDocument();
    expect(tails).toEqual([]);
  });

  it("keeps an answered consult closed while reattaching and resolves to its recap", async () => {
    const CONSULT_MSG_ID = "22222222-2222-4222-8222-222222222222";
    const CALL_ID = "call_consult_1";
    const QUESTION = "Which organisms should I include?";
    const ANSWER = "Plasmodium falciparum 3D7";
    const TURN1 = [
      PROMPT,
      { type: "start", messageId: CONSULT_MSG_ID },
      { type: "start-step" },
      { type: "tool-input-start", toolCallId: CALL_ID, toolName: "consult_user" },
      {
        type: "tool-input-available",
        toolCallId: CALL_ID,
        toolName: "consult_user",
        input: {
          questions: [
            {
              id: "org",
              kind: "single_choice",
              prompt: QUESTION,
              options: [{ label: ANSWER }],
              allowNotes: false,
            },
          ],
        },
      },
      { type: "tool-approval-request", approvalId: CALL_ID, toolCallId: CALL_ID },
      { type: "finish-step" },
      { type: "finish", finishReason: "other" },
      { type: "done" },
    ];
    let releaseTail = () => {};
    const tailReady = new Promise<void>((resolve) => {
      releaseTail = resolve;
    });
    const RESUMED_FRAMES = [
      { type: "start", messageId: CONSULT_MSG_ID },
      {
        type: "data-tool-approval",
        id: CALL_ID,
        data: { toolCallId: CALL_ID, approvalId: CALL_ID, approved: true },
      },
      { type: "tool-input-start", toolCallId: CALL_ID, toolName: "consult_user" },
      {
        type: "tool-input-available",
        toolCallId: CALL_ID,
        toolName: "consult_user",
        input: {
          questions: [
            {
              id: "org",
              kind: "single_choice",
              prompt: QUESTION,
              options: [{ label: ANSWER }],
              allowNotes: false,
            },
          ],
        },
      },
      {
        type: "tool-output-available",
        toolCallId: CALL_ID,
        output: [
          { questionId: "org", prompt: QUESTION, chosenLabels: [ANSWER], note: "" },
        ],
      },
      { type: "finish", finishReason: "stop" },
    ]
      .map(
        (chunk, idx) =>
          `id: ${String(CURSOR + idx + 1)}\ndata: ${JSON.stringify(chunk)}\n\n`,
      )
      .join("")
      .concat(`id: ${String(CURSOR + 20)}\ndata: [DONE]\n\n`);

    const base = `${CONVERSATIONS}/${conversationId}`;
    server.use(
      http.get(base, () => HttpResponse.json({ ...STRATEGY, id: conversationId })),
      http.get(`${base}/events/snapshot`, () =>
        HttpResponse.json({
          chunks: TURN1,
          cursor: CURSOR,
          openMessage: { messageId: CONSULT_MSG_ID, after: 1 },
        }),
      ),
      http.get(`${CONVERSATIONS}/:id/events`, async ({ params }) => {
        if (params["id"] !== conversationId) {
          return new HttpResponse(null, { status: 204 });
        }
        await tailReady;
        const turn1Frames = TURN1.slice(1, -1)
          .map(
            (chunk, idx) =>
              `id: ${String(idx + 2)}\ndata: ${JSON.stringify(chunk)}\n\n`,
          )
          .join("");
        return new HttpResponse(turn1Frames + RESUMED_FRAMES, {
          headers: { "content-type": "text/event-stream" },
        });
      }),
    );

    renderThread();

    expect(await screen.findByText("build a kinase strategy")).toBeInTheDocument();
    expect(screen.queryByTestId("consult-carousel")).toBeNull();

    releaseTail();

    expect(await screen.findByTestId("consult-recap")).toHaveTextContent(ANSWER);
    expect(screen.queryByTestId("consult-carousel")).toBeNull();
  });

  it("refetches the snapshot when the tail answers 204 after a consult turn finished in flight", async () => {
    const CONSULT_MSG_ID = "22222222-2222-4222-8222-222222222222";
    const CALL_ID = "call_consult_204";
    const QUESTION = "Which stages should be compared?";
    const ANSWER = "Egg vs Miracidia";
    const TURN1 = [
      PROMPT,
      { type: "start", messageId: CONSULT_MSG_ID },
      { type: "start-step" },
      { type: "tool-input-start", toolCallId: CALL_ID, toolName: "consult_user" },
      {
        type: "tool-input-available",
        toolCallId: CALL_ID,
        toolName: "consult_user",
        input: {
          questions: [
            {
              id: "stage",
              kind: "single_choice",
              prompt: QUESTION,
              options: [{ label: ANSWER }],
              allowNotes: false,
            },
          ],
        },
      },
      { type: "tool-approval-request", approvalId: CALL_ID, toolCallId: CALL_ID },
      { type: "finish-step" },
      { type: "finish", finishReason: "other" },
      { type: "done" },
    ];
    const TURN2 = [
      { type: "start", messageId: CONSULT_MSG_ID },
      {
        type: "data-tool-approval",
        id: CALL_ID,
        data: { toolCallId: CALL_ID, approvalId: CALL_ID, approved: true },
      },
      { type: "tool-input-start", toolCallId: CALL_ID, toolName: "consult_user" },
      {
        type: "tool-input-available",
        toolCallId: CALL_ID,
        toolName: "consult_user",
        input: {
          questions: [
            {
              id: "stage",
              kind: "single_choice",
              prompt: QUESTION,
              options: [{ label: ANSWER }],
              allowNotes: false,
            },
          ],
        },
      },
      {
        type: "tool-output-available",
        toolCallId: CALL_ID,
        output: [
          { questionId: "stage", prompt: QUESTION, chosenLabels: [ANSWER], note: "" },
        ],
      },
      { type: "finish", finishReason: "stop" },
      { type: "done" },
    ];
    let snapshotCalls = 0;
    const base = `${CONVERSATIONS}/${conversationId}`;
    server.use(
      http.get(base, () => HttpResponse.json({ ...STRATEGY, id: conversationId })),
      http.get(`${base}/events/snapshot`, () => {
        snapshotCalls += 1;
        if (snapshotCalls === 1) {
          return HttpResponse.json({
            chunks: TURN1,
            cursor: CURSOR,
            openMessage: { messageId: CONSULT_MSG_ID, after: 1 },
          });
        }
        return HttpResponse.json({
          chunks: [...TURN1, ...TURN2],
          cursor: CURSOR + 50,
        });
      }),
      http.get(
        `${CONVERSATIONS}/:id/events`,
        () => new HttpResponse(null, { status: 204 }),
      ),
    );

    renderThread();

    expect(await screen.findByTestId("consult-recap")).toHaveTextContent(ANSWER);
    expect(screen.queryByTestId("consult-carousel")).toBeNull();
    expect(snapshotCalls).toBe(2);
  });
});
