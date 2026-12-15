from __future__ import annotations

from typing import Final

CONSULT_DESCRIPTION: Final = """\
Ask the researcher 1-4 concise questions on a structured card when open biological \
or design choices would lead to materially different strategies, or when a genuine \
trade-off cannot be resolved without guessing their intent. Check the site catalog \
first when grounding options in specific searches or datasets, and mark a \
recommended default option on each choice question so the researcher can accept \
in one click. Do not use this when the request is already clear, for routine \
parameter tuning you can probe yourself, or to re-ask after an answer or skip. A \
question a tool recorded is asked exactly as recorded: its prompt and its option \
labels. This pauses the turn; the answers come back to you. reply streams above \
the card as the turn's reply."""

CLEAR_DESCRIPTION: Final = """\
Remove every step of the strategy so the researcher can start over. The researcher \
is asked first."""

CONTROL_TEST_DESCRIPTION: Final = """\
Test a built step of the strategy against a control set attached to this conversation, \
by its control_set_id. Read the step's WDK step id from \
get_strategy(summary_only=false). The test writes a copy of the step, a controls step and \
a temporary strategy into the researcher's VEuPathDB account and deletes them when it \
ends. It runs on the worker: the turn ends while it runs, and you are called again with \
its counts. A set this message already tested on the step is answered from that test."""
