Agents
======

Strategist runs the single agent, built with
`pydantic-ai <https://ai.pydantic.dev/>`_. Every turn runs the single agent,
which reads the catalog, explores data, builds and edits the strategy, and ends
on follow-up rows.

.. list-table:: Agent Overview
   :widths: 20 45 35
   :header-rows: 1

   * - Agent
     - Purpose
     - Toolset
   * - **Single**
     - Answer questions, read the catalog, and build or edit the strategy
     - Catalog and record reads, strategy writes, EDA, checks, memory

Single Agent
------------

**Purpose:** Run one turn: read the catalog, explore or write the strategy,
check it against what the researcher asked, and end on the rows.

.. automodule:: strategist.ai.single.agent
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.ai.single.tools
   :members:
   :undoc-members:
   :show-inheritance:

Shared Agent State
------------------

**Purpose:** The state an agent carries across its own tool calls, and the
history processor that keeps a long turn inside its context budget.

.. automodule:: strategist.ai.agents.state
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.ai.agents.compactor
   :members:
   :undoc-members:
   :show-inheritance:
