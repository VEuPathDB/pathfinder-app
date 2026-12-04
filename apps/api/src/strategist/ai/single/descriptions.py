from __future__ import annotations

from typing import Final

CONSULT_DESCRIPTION: Final = """\
Ask the researcher a question the turn cannot go on without: a value with no \
sensible default. A question a tool recorded, such as ask_eda_cut's, is asked \
exactly as recorded: its prompt and its option labels. Otherwise choose a sensible \
default, build, and say what you chose. This pauses the turn; the answers come back \
to you. reply streams above the card as the turn's reply."""

CLEAR_DESCRIPTION: Final = """\
Remove every step of the strategy so the researcher can start over. The researcher \
is asked first."""

CONTROL_TEST_DESCRIPTION: Final = """\
Test a built step of the strategy against a control set attached to this conversation, \
by the id list_control_sets gives it. Read the step's WDK step id from \
get_strategy(summary_only=false). The test writes a copy of the step, a controls step and \
a temporary strategy into the researcher's VEuPathDB account and deletes them when it \
ends. It runs on the worker: the turn ends while it runs, and you are called again with \
its counts. A set this message already tested on the step is answered from that test."""
