/**
 * @vitest-environment jsdom
 */
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import type * as AssistantUi from "@assistant-ui/react";

vi.mock("@assistant-ui/react", async (importOriginal) => {
  const actual = await importOriginal<typeof AssistantUi>();
  return {
    ...actual,
    ActionBarPrimitive: {
      ...actual.ActionBarPrimitive,
      Reload: ({ children }: { children: ReactNode }) => children,
    },
  };
});

import { FailureNotice } from "./FailureNotice";

const DETAIL = "The worker running this turn stopped before it finished.";

describe("FailureNotice", () => {
  it("names the failure and repeats what the backend said", () => {
    render(<FailureNotice detail={DETAIL} />);
    const notice = screen.getByTestId("failure-notice");
    expect(notice).toHaveTextContent("Response failed");
    expect(notice).toHaveTextContent(DETAIL);
  });

  it("offers a retry", () => {
    render(<FailureNotice detail={DETAIL} />);
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("is text alone, never a card, and sets no outer margin", () => {
    render(<FailureNotice detail={DETAIL} />);
    const tokens = screen.getByTestId("failure-notice").className.split(/\s+/);
    expect(
      tokens.filter((t) => /^(border|rounded-lg|rounded-md|bg-destructive)/.test(t)),
    ).toEqual([]);
    expect(tokens.filter((t) => /^m[ytb]-/.test(t))).toEqual([]);
    expect(tokens).toContain("text-destructive");
  });

  it("draws no border on the retry button either", () => {
    render(<FailureNotice detail={DETAIL} />);
    const tokens = screen
      .getByRole("button", { name: "Try again" })
      .className.split(/\s+/);
    expect(tokens.filter((t) => t === "border" || t.startsWith("border-"))).toEqual([]);
  });

  it("offers an edit of the message, and no retry, when it is given one", () => {
    const edit = vi.fn();
    render(<FailureNotice detail={DETAIL} retry={false} onEdit={edit} />);

    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Edit message" }));
    expect(edit).toHaveBeenCalledTimes(1);
  });
});
