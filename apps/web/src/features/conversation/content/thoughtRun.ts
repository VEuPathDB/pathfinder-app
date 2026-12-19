import type {
  ThreadAssistantMessagePart,
  ThreadUserMessagePart,
} from "@assistant-ui/react";
import type { UIMessage } from "ai";

import { isWithdrawnText } from "@/lib/conversations/withdrawnText";

import { linesOf } from "../thread/workLines";
import { noRender } from "./coreDataParts";
import { dataPartRenderers } from "./dataPartRegistry";
import { toolPartDrawsNothing } from "./parts/ToolApprovalControls";

type Part = ThreadAssistantMessagePart | ThreadUserMessagePart;

function nonEmptyText(value: unknown): boolean {
  return typeof value === "string" && value.trim() !== "";
}

export function drawsNothing(part: Part, messages: UIMessage[]): boolean {
  switch (part.type) {
    case "text":
      return !nonEmptyText(part.text) || isWithdrawnText(part.providerMetadata);
    case "reasoning":
      return !nonEmptyText(part.text);
    case "tool-call":
      return toolPartDrawsNothing(messages, part.toolName, part.toolCallId);
    case "data":
      return part.name === "work-lines"
        ? linesOf(part.data).length === 0
        : dataPartRenderers[part.name] === noRender;
    case "audio":
    case "file":
    case "generative-ui":
    case "image":
    case "source":
      return false;
  }
}

function settledThought(part: Part, at: number, running: number): string | null {
  return part.type === "reasoning" && nonEmptyText(part.text) && at !== running
    ? part.text
    : null;
}

export function thoughtRun(
  parts: readonly Part[],
  index: number,
  running: number,
  quiet: (part: Part) => boolean,
): string[] | null {
  const entries = parts.map((part, at) => ({ part, at }));
  const own = entries[index];
  const ownText = own === undefined ? null : settledThought(own.part, index, running);
  if (ownText === null) return null;
  for (const { part, at } of entries.slice(0, index).reverse()) {
    if (settledThought(part, at, running) !== null) return null;
    if (!quiet(part)) break;
  }
  const texts = [ownText];
  for (const { part, at } of entries.slice(index + 1)) {
    const later = settledThought(part, at, running);
    if (later !== null) texts.push(later);
    else if (!quiet(part)) break;
  }
  return texts;
}

/** True when no later non-empty reasoning part exists after this contiguous run. */
export function isLatestThoughtRun(
  parts: readonly Part[],
  index: number,
  quiet: (part: Part) => boolean,
): boolean {
  let end = index;
  for (let at = index + 1; at < parts.length; at += 1) {
    const part = parts[at];
    if (part === undefined) continue;
    if (part.type === "reasoning" && nonEmptyText(part.text)) {
      end = at;
    } else if (!quiet(part)) {
      break;
    }
  }
  for (let at = end + 1; at < parts.length; at += 1) {
    const part = parts[at];
    if (part?.type === "reasoning" && nonEmptyText(part.text)) return false;
  }
  return true;
}
