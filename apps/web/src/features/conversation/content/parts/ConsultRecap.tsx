"use client";

import { useAuiState } from "@assistant-ui/react";
import { HelpCircle } from "lucide-react";

import type { ConsultQuestion } from "@strategist/shared/generated/types/ConsultQuestion";
import type { UserQuestionAnswer } from "@strategist/shared/generated/types/UserQuestionAnswer";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { answeredInALaterMessage, isOpenCard } from "./cardAnswers";
import {
  type ConsultRecap,
  findConsultRecap,
  findPendingConsult,
  findSkippedConsult,
  isConsultCall,
} from "./consultData";

export function ConsultRecord({ toolCallId }: { toolCallId: string }) {
  const currentId = useAuiState((s) => s.message.id);
  const chat = useChatHelpers();
  const message = chat.messages.find((m) => m.id === currentId);
  if (message?.role !== "assistant") return null;
  if (message.parts.find(isConsultCall)?.toolCallId !== toolCallId) return null;
  if (isOpenCard(chat.messages, toolCallId)) return null;
  const skipped = findSkippedConsult(message, chat.messages);
  if (skipped !== null) {
    return <ConsultSkippedView questions={skipped} />;
  }
  const setAside = findPendingConsult(message);
  if (
    setAside !== null &&
    setAside.questions.length > 0 &&
    answeredInALaterMessage(chat.messages, message.id)
  ) {
    return <ConsultSetAsideView questions={setAside.questions} />;
  }
  const recap = findConsultRecap(message);
  if (recap !== null && recap.questions.length > 0) {
    return <ConsultRecapView recap={recap} />;
  }
  return null;
}

function answerText(answer: UserQuestionAnswer | undefined): string {
  if (answer === undefined) return "-";
  const note = answer.note ?? "";
  const labels = answer.chosenLabels ?? [];
  if (labels.length === 0) return note === "" ? "-" : note;
  const chosen = labels.join(", ");
  return note === "" ? chosen : `${chosen} (${note})`;
}

export function ConsultRecapView({ recap }: { recap: ConsultRecap }) {
  const answerByQuestion = new Map(recap.answers.map((a) => [a.questionId, a]));
  return (
    <div
      data-testid="consult-recap"
      className="space-y-2.5 rounded-xl border border-border bg-card p-4"
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <HelpCircle className="size-4 text-muted-foreground" aria-hidden />
        Your answers
      </div>
      <ul data-testid="consult-recap-pairs" className="space-y-3 text-sm">
        {recap.questions.map((q) => (
          <li key={q.id} className="space-y-1 leading-snug">
            <p data-testid="consult-recap-question" className="text-foreground">
              <span className="font-medium text-foreground/65">Q:</span> {q.prompt}
            </p>
            <p data-testid="consult-recap-answer" className="text-foreground">
              <span className="font-medium text-foreground/65">A:</span>{" "}
              {answerText(answerByQuestion.get(q.id))}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ConsultQuestionNotice({
  testId,
  heading,
  questions,
}: {
  testId: string;
  heading: string;
  questions: ConsultQuestion[];
}) {
  return (
    <div
      data-testid={testId}
      className="space-y-2 rounded-xl border border-border bg-card p-4"
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <HelpCircle className="size-4 text-muted-foreground" aria-hidden />
        {heading}
      </div>
      <ul className="space-y-1.5 text-sm">
        {questions.map((q) => (
          <li key={q.id} className="leading-snug text-foreground/75">
            {q.prompt}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ConsultSetAsideView({ questions }: { questions: ConsultQuestion[] }) {
  return (
    <ConsultQuestionNotice
      testId="consult-set-aside"
      heading="You answered in your next message."
      questions={questions}
    />
  );
}

export function ConsultSkippedView({ questions }: { questions: ConsultQuestion[] }) {
  return (
    <ConsultQuestionNotice
      testId="consult-skipped"
      heading="Skipped questions (using defaults)"
      questions={questions}
    />
  );
}
