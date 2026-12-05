/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";
import type { ResultLine } from "@strategist/shared";

const exported = vi.hoisted(() => ({
  calls: [] as Array<[string, { format: string }]>,
}));

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/0f8fad5b-d9cb-469f-a165-70867728950e",
}));

vi.mock("@strategist/shared/generated/hooks/useExportTheResult", () => ({
  exportTheResult: async (conversationId: string, params: { format: string }) => {
    exported.calls.push([conversationId, params]);
    return {
      url: "https://qa.plasmodb.org/plasmo.qa/service/temporary-results/abc",
      outputFormat: "csv",
      columns: ["primary_key"],
      recordCount: 479,
    };
  },
}));

const download = vi.hoisted(() => ({ urls: [] as string[] }));
vi.mock("../../download", () => ({
  triggerDownload: (url: string) => download.urls.push(url),
}));

import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { ReadOnlyThreadProvider } from "../../readOnlyThread";
import { AssistantMessage, UserMessage } from "../MessageRenderer";
import { chatHelpersFor } from "./threadFixture";

type Content = Exclude<ThreadMessageLike["content"], string>;

const URL =
  "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001/summary:_default";
const REPLY = { type: "text" as const, text: "I kept the secreted proteins." };

function line(data: ResultLine) {
  return { type: "data-result-line" as const, data };
}

function Thread({
  content,
  readOnly = false,
}: {
  content: Content;
  readOnly?: boolean;
}) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ role: "assistant", content }],
    isRunning: false,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chatHelpersFor([])}>
        <ReadOnlyThreadProvider value={readOnly}>
          <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
        </ReadOnlyThreadProvider>
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

const SHOWN = line({ size: "479 genes", siteName: "PlasmoDB", url: URL });

describe("ResultLine", () => {
  it("draws the count, the download and the site link as one line after the reply", () => {
    render(<Thread content={[SHOWN, REPLY]} />);

    const shown = screen.getByTestId("result-line");
    expect(shown).toHaveTextContent("479 genes · Download CSV · Open on PlasmoDB");
    expect(within(shown).queryAllByRole("listitem")).toEqual([]);
    const text = screen.getByText("I kept the secreted proteins.");
    expect(text.compareDocumentPosition(shown)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("opens the result on the site in a new tab", () => {
    render(<Thread content={[REPLY, SHOWN]} />);

    const link = screen.getByRole("link", { name: "Open on PlasmoDB" });
    expect([link.getAttribute("href"), link.getAttribute("target")]).toEqual([
      URL,
      "_blank",
    ]);
  });

  it("downloads the thread's result as the site's CSV with no agent call", async () => {
    render(<Thread content={[REPLY, SHOWN]} />);

    fireEvent.click(screen.getByRole("button", { name: "Download CSV" }));

    await waitFor(() => {
      expect(download.urls).toEqual([
        "https://qa.plasmodb.org/plasmo.qa/service/temporary-results/abc",
      ]);
    });
    expect(exported.calls).toEqual([
      ["0f8fad5b-d9cb-469f-a165-70867728950e", { format: "csv" }],
    ]);
  });

  it("leaves the count out when the site did not count the result", () => {
    render(
      <Thread
        content={[REPLY, line({ size: null, siteName: "PlasmoDB", url: URL })]}
      />,
    );

    expect(screen.getByTestId("result-line")).toHaveTextContent(
      "Download CSV · Open on PlasmoDB",
    );
  });

  it("offers no download on a shared thread", () => {
    render(<Thread content={[REPLY, SHOWN]} readOnly />);

    expect([
      screen.queryAllByRole("button", { name: "Download CSV" }),
      screen.getByTestId("result-line").textContent,
    ]).toEqual([[], "479 genes · Open on PlasmoDB"]);
  });

  it("shows the latest line of the turn", () => {
    render(
      <Thread
        content={[
          REPLY,
          line({ size: "3 genes", siteName: "PlasmoDB", url: URL }),
          line({ size: "1 gene", siteName: "PlasmoDB", url: URL }),
        ]}
      />,
    );

    expect(screen.getByTestId("result-line")).toHaveTextContent("1 gene ·");
  });

  it("draws nothing under a reply with no result line", () => {
    render(<Thread content={[REPLY]} />);

    expect(screen.queryAllByTestId("result-line")).toEqual([]);
  });
});
