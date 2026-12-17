import type { UIMessage } from "ai";
import { beforeEach, describe, it, expect } from "vitest";

import { useConsultAnswersStore } from "@/state/useConsultAnswersStore";

import { buildChatRequestBody, clickedRowRequest } from "./buildRequestBody";
import { OPENAI_FLAGSHIP } from "@/lib/models/__fixtures__/models";

describe("buildChatRequestBody", () => {
  it("throws if siteId is empty", () => {
    expect(() =>
      buildChatRequestBody({
        conversationId: "c1",
        siteId: "",
        id: "x",
        trigger: "submit-message",
        messages: [],
        baseBody: undefined,
      }),
    ).toThrow(/siteId is required/);
  });

  it("throws if siteId is whitespace only", () => {
    expect(() =>
      buildChatRequestBody({
        conversationId: "c1",
        siteId: "   ",
        id: "x",
        trigger: "submit-message",
        messages: [],
        baseBody: undefined,
      }),
    ).toThrow();
  });

  it("includes siteId, conversationId, id, trigger, messages when siteId is set", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
    });
    expect(out).toMatchObject({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
    });
  });

  it("merges base body fields under our overrides", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: { extra: "passthrough", conversationId: "should-be-overridden" },
    });
    expect(out["extra"]).toBe("passthrough");
    expect(out.conversationId).toBe("c1");
  });

  it("includes phaseModels and phaseReasoning when non-empty", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      phaseModels: { explore: OPENAI_FLAGSHIP.id },
      phaseReasoning: { explore: "high" },
    });
    expect(out["phaseModels"]).toEqual({ explore: OPENAI_FLAGSHIP.id });
    expect(out["phaseReasoning"]).toEqual({ explore: "high" });
  });

  it("names the assistant when the caller gives one", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      assistantId: "helper",
    });
    expect(out["assistantId"]).toBe("helper");
  });

  it("omits the assistant when the caller names none", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
    });
    expect("assistantId" in out).toBe(false);
  });

  it("omits phaseModels and phaseReasoning when empty or missing", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      phaseModels: {},
      phaseReasoning: {},
    });
    expect("phaseModels" in out).toBe(false);
    expect("phaseReasoning" in out).toBe(false);
    expect("codeExecutionEnabled" in out).toBe(false);
    expect("planExecute" in out).toBe(false);
  });

  it("includes codeExecutionEnabled=false and planExecute options when set", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      codeExecutionEnabled: false,
      planExecute: true,
      planExecuteProvider: "anthropic",
    });
    expect(out["codeExecutionEnabled"]).toBe(false);
    expect(out["planExecute"]).toBe(true);
    expect(out["planExecuteProvider"]).toBe("anthropic");
  });
});

function answeredConsult(): UIMessage {
  return {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "tool-consult_user",
        toolCallId: "call-7",
        state: "approval-responded",
        approval: { id: "approval-7", approved: true },
        input: { questions: [] },
      },
    ] as UIMessage["parts"],
  };
}

const ANSWER = {
  questionId: "q1",
  prompt: "Fold-change threshold?",
  chosenLabels: ["2-fold"],
  note: "",
};

describe("the answers an approved consult carries", () => {
  beforeEach(() => {
    useConsultAnswersStore.setState({ byApprovalId: {} });
  });

  it("rides the message that answers the approval, keyed by its tool call", () => {
    useConsultAnswersStore.getState().recordAnswers("approval-7", [ANSWER]);
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [answeredConsult()],
      baseBody: undefined,
    });
    expect(out.messages[0]?.parts[1]).toEqual({
      type: "data-user-question-answers",
      data: { toolCallId: "call-7", answers: [ANSWER] },
    });
  });

  it("refuses a send whose answered consult it never recorded", () => {
    expect(() =>
      buildChatRequestBody({
        conversationId: "c1",
        siteId: "plasmodb",
        id: "x",
        trigger: "submit-message",
        messages: [answeredConsult()],
        baseBody: undefined,
      }),
    ).toThrow(/approval-7/);
  });

  it("leaves another tool's answered approval alone", () => {
    const message: UIMessage = {
      id: "m2",
      role: "assistant",
      parts: [
        {
          type: "tool-delete_step",
          toolCallId: "call-9",
          state: "approval-responded",
          approval: { id: "approval-9", approved: true },
          input: { stepId: 3 },
        },
      ] as UIMessage["parts"],
    };
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [message],
      baseBody: undefined,
    });
    expect(out.messages[0]?.parts).toHaveLength(1);
  });

  it("leaves a message that answers nothing alone", () => {
    const plain: UIMessage = {
      id: "m0",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
    };
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [plain],
      baseBody: undefined,
    });
    expect(out.messages).toEqual([plain]);
  });
});

describe("the row a click names", () => {
  it("rides the body of the message the click sends", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: clickedRowRequest("r7").body,
    });
    expect(out["rowId"]).toBe("r7");
  });

  it("is absent from a typed message", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
    });
    expect("rowId" in out).toBe(false);
  });
});

describe("the focused step a turn carries", () => {
  it("attaches focusStepId when set and omits it otherwise", () => {
    const withFocus = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      focusStepId: "step_3",
    });
    expect(withFocus["focusStepId"]).toBe("step_3");

    const withoutFocus = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
    });
    expect("focusStepId" in withoutFocus).toBe(false);
    expect("focusSteps" in withoutFocus).toBe(false);
  });

  it("attaches focusSteps when multiple steps are selected", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [],
      baseBody: undefined,
      focusStepId: "s1",
      focusSteps: [
        { stepId: "s1", label: "Search A", subtreeCount: 1 },
        { stepId: "c1", label: "Combined", subtreeCount: 3 },
      ],
    });
    expect(out["focusSteps"]).toEqual([
      { stepId: "s1", label: "Search A", subtreeCount: 1 },
      { stepId: "c1", label: "Combined", subtreeCount: 3 },
    ]);
  });
});

describe("the files a turn carries", () => {
  const png = {
    type: "file" as const,
    mediaType: "image/png",
    filename: "table.png",
    url: "data:image/png;base64,iVBORw0KGgo=",
  };

  it("keeps the files of the message being sent and drops those of earlier ones", () => {
    const out = buildChatRequestBody({
      conversationId: "c1",
      siteId: "plasmodb",
      id: "x",
      trigger: "submit-message",
      messages: [
        { id: "u1", role: "user", parts: [{ type: "text", text: "first" }, png] },
        { id: "a1", role: "assistant", parts: [{ type: "text", text: "seen" }] },
        { id: "u2", role: "user", parts: [{ type: "text", text: "second" }, png] },
      ],
      baseBody: undefined,
    });
    expect(out.messages.map((m) => m.parts.map((p) => p.type))).toEqual([
      ["text"],
      ["text"],
      ["text", "file"],
    ]);
  });
});
