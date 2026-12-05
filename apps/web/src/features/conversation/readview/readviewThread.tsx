import { useChat } from "@ai-sdk/react";
import { AssistantRuntimeProvider, ThreadPrimitive } from "@assistant-ui/react";
import { useAISDKRuntime } from "@assistant-ui/react-ai-sdk";
import { act, fireEvent } from "@testing-library/react";
import { reduceSnapshot } from "@veupathdb/assistant-client";
import type { UIMessage } from "ai";

import { AssistantMessage, UserMessage } from "../content/MessageRenderer";
import { ChatHelpersProvider } from "../runtime/chatHelpersContext";

export function ReadViewThread({ chunks }: { chunks: unknown[] }) {
  const messages: UIMessage[] = reduceSnapshot(chunks);
  const chat = useChat({ id: "conv-1", messages });
  const runtime = useAISDKRuntime(chat);
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chat}>
        <ThreadPrimitive.Root>
          <ThreadPrimitive.Messages components={{ UserMessage, AssistantMessage }} />
        </ThreadPrimitive.Root>
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

const MAX_OPEN_PASSES = 20;

export async function openEverySection(): Promise<void> {
  const opened = new WeakSet<Element>();
  for (let pass = 0; pass < MAX_OPEN_PASSES; pass += 1) {
    const closed = [
      ...document.body.querySelectorAll('[aria-expanded="false"]'),
    ].filter((element) => !opened.has(element));
    if (closed.length === 0) return;
    for (const toggle of closed) {
      opened.add(toggle);
      await act(async () => {
        fireEvent.click(toggle);
      });
    }
  }
}

const BLOCK = new Set([
  "ADDRESS",
  "ARTICLE",
  "ASIDE",
  "BLOCKQUOTE",
  "BR",
  "DD",
  "DETAILS",
  "DIV",
  "DL",
  "DT",
  "FIGCAPTION",
  "FIGURE",
  "FOOTER",
  "FORM",
  "H1",
  "H2",
  "H3",
  "H4",
  "H5",
  "H6",
  "HEADER",
  "HR",
  "LI",
  "OL",
  "P",
  "PRE",
  "SECTION",
  "SUMMARY",
  "TABLE",
  "TR",
  "UL",
]);

const SKIPPED = new Set(["SCRIPT", "STYLE", "SVG", "TEMPLATE", "svg"]);

function hidden(element: Element): boolean {
  return (
    element.getAttribute("aria-hidden") === "true" ||
    element.hasAttribute("hidden") ||
    element.classList.contains("sr-only")
  );
}

function separator(element: Element): string | null {
  const classes = element.classList;
  if (element.tagName === "TR") return " | ";
  if (classes.contains("flex-col")) return "\n";
  if (classes.contains("flex") || classes.contains("inline-flex")) return " | ";
  return null;
}

function buttonText(element: Element, inner: string): string {
  const label = element.getAttribute("aria-label");
  if (inner.trim() !== "") return `[${inner}]`;
  return label === null ? "" : `[${label}]`;
}

function textOf(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? "";
  if (!(node instanceof Element) || SKIPPED.has(node.tagName) || hidden(node))
    return "";
  const pieces = [...node.childNodes].map(textOf);
  const between = separator(node);
  const inner =
    between === null
      ? pieces.join("")
      : pieces.filter((piece) => piece.trim() !== "").join(between);
  const href = node.tagName === "A" ? node.getAttribute("href") : null;
  const shown =
    node.tagName === "BUTTON"
      ? buttonText(node, inner)
      : href === null
        ? inner
        : `${inner} <${href}>`;
  return BLOCK.has(node.tagName) ? `\n${shown}\n` : shown;
}

export function readView(root: Element): string {
  return `${textOf(root)
    .split("\n")
    .map((line) => line.replace(/^[\s|]+|[\s|]+$/g, ""))
    .filter((line) => line !== "")
    .join("\n")}\n`;
}
