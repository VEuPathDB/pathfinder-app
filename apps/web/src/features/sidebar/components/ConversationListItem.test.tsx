// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ConversationResponse } from "@strategist/shared/generated/types/ConversationResponse";

import type { ConversationItem } from "./conversationSidebarTypes";

import { chatUrl } from "@/lib/routes";
import { ConversationListItem } from "./ConversationListItem";

function makeItem(): ConversationItem {
  return {
    id: "c1",
    title: "Kinase strategy",
    updatedAt: "2026-01-01T00:00:00Z",
    siteId: "plasmodb",
    assistantId: "strategist",
    isDismissed: false,
    isSaved: false,
    stepCount: 1,
    parentConversationId: null,
    parentMessageId: null,
    chat: { id: "c1", name: "Kinase strategy" } as ConversationResponse,
  };
}

const noop = (): void => {};

function renderItem(over: Partial<Parameters<typeof ConversationListItem>[0]> = {}) {
  return render(
    <ConversationListItem
      item={makeItem()}
      isActive={false}
      isRenaming={false}
      renameValue=""
      onRenameValueChange={noop}
      onCommitRename={noop}
      onCancelRename={noop}
      onStartRename={noop}
      onStartDelete={noop}
      onToggleSaved={noop}
      {...over}
    />,
  );
}

describe("ConversationListItem duplicate action", () => {
  afterEach(cleanup);

  it("invokes onDuplicate once with the full conversation item", async () => {
    const onDuplicate = vi.fn();
    renderItem({ onDuplicate });

    await userEvent.click(
      screen.getByRole("button", { name: /conversation actions/i }),
    );
    await userEvent.click(
      await screen.findByRole("menuitem", { name: /^duplicate$/i }),
    );

    // The handler receives the exact item it should copy - id, title, site and
    // saved-state all flow through so the duplicate targets the right row.
    expect(onDuplicate.mock.calls).toEqual([[makeItem()]]);
  });

  it("offers Rename / Mark as saved / Delete but no Duplicate when unwired", async () => {
    renderItem();

    await userEvent.click(
      screen.getByRole("button", { name: /conversation actions/i }),
    );
    const labels = (await screen.findAllByRole("menuitem")).map((el) =>
      el.textContent.trim(),
    );
    expect(labels).toEqual(["Rename", "Mark as saved", "Delete"]);
  });
});

describe("ConversationListItem chat link", () => {
  afterEach(cleanup);

  it("points the row link at the conversation route", () => {
    renderItem();

    expect(chatUrl("c1")).toBe("/conversation/c1");
    expect(screen.getByRole("link")).toHaveAttribute("href", chatUrl("c1"));
  });

  it("labels date first then strategy step counts or No strategy", () => {
    renderItem({ item: { ...makeItem(), stepCount: 1 } });
    expect(screen.getByText(/· 1 strategy step$/)).toBeInTheDocument();

    cleanup();
    renderItem({ item: { ...makeItem(), stepCount: 4 } });
    expect(screen.getByText(/· 4 strategy steps$/)).toBeInTheDocument();

    cleanup();
    renderItem({ item: { ...makeItem(), stepCount: 0 } });
    expect(screen.getByText(/· No strategy$/)).toBeInTheDocument();
  });
});
