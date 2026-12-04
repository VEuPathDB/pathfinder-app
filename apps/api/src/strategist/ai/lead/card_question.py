"""A question a consult card asks."""

from __future__ import annotations

from assistant_core.graph.turn_state import ConsultQuestion
from pydantic import model_validator

from strategist.domain.reply_note import A_RECORD


class CardQuestion(ConsultQuestion):
    """A question card, written for the researcher."""

    @model_validator(mode="after")
    def _is_written_for_the_researcher(self) -> CardQuestion:
        """A card arrives before the facts that link a record, so a question
        names a record in words."""
        texts = [self.prompt, self.context, *(o.label for o in self.options)]
        found = [
            m.group().strip() for text in texts for m in A_RECORD.finditer(text or "")
        ]
        if found:
            msg = (
                f"the question {self.prompt!r} carries the reference(s) {found}; a "
                "card is read before the facts that link it exist, so name the "
                "record in words"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _offers_a_choice(self) -> CardQuestion:
        """A question that offers options offers two at least, each its own label.

        One with none is answered in the researcher's words.
        """
        labels = [option.label for option in self.options]
        if len(set(labels)) < len(labels):
            msg = f"the question {self.prompt!r} offers the labels {labels} more than once"
            raise ValueError(msg)
        if len(labels) == 1:
            msg = (
                f"the question {self.prompt!r} offers 1 option {labels}, which is no "
                f"choice: offer two options at least that each change something, or "
                f"none for an answer in the researcher's words"
            )
            raise ValueError(msg)
        return self
