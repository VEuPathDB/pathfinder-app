Domain Logic
============

Pure domain logic with no I/O or framework dependencies. The strategy authoring
model, the parameter model and the WDK value types ship in the
``veupathdb-py`` distribution; what remains here is Strategist's own reading of them.

Overview
--------

- **Strategy Validation** — Validate against WDK constraints; emit field paths.
- **Strategy Explanation** — Prose for a plan the researcher is about to run.

Strategy Validation
-------------------

**Purpose:** Validate plans against WDK constraints: required parameters, valid
search names, step structure. Emits ``ValidationError`` with field paths for
UI display.

**Key function:** :py:func:`validate_strategy`

.. automodule:: strategist.domain.strategy.validate
   :members:
   :undoc-members:
   :show-inheritance:

Evidence
--------

**Purpose:** The control sets a thread attaches and what a control test filed.

.. automodule:: strategist.domain.evidence
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.domain.control_enrichment
   :members:
   :undoc-members:
   :show-inheritance:
