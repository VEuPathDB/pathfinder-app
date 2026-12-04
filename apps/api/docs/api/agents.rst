Agents
======

Strategist runs two agents, both built with
`pydantic-ai <https://ai.pydantic.dev/>`_. A Build turn runs the single agent,
which builds and changes the strategy and ends on the follow-up rows. An
Explore turn runs the Explore agent, which reads and answers and writes no
strategy.

.. list-table:: Agent Comparison
   :widths: 20 30 25 25
   :header-rows: 1

   * - Agent
     - Purpose
     - Toolset
     - When Used
   * - **Single**
     - Build and change the strategy
     - Catalog reads, strategy writes, rows, checks
     - Every Build turn
   * - **Explore**
     - Read and answer; offer a reading to build
     - Catalog and record reads, readings, memory
     - Every Explore turn

Single Agent
------------

**Purpose:** Run one Build turn: read the catalog, write the strategy, check
it against what the researcher asked, and end on the rows.

.. automodule:: strategist.ai.single.agent
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.ai.single.tools
   :members:
   :undoc-members:
   :show-inheritance:

Explore Agent
-------------

**Purpose:** Run one Explore turn with tools that write no strategy.

.. automodule:: strategist.ai.explore.explore_agent
   :members:
   :undoc-members:
   :show-inheritance:

Investigation Ledger
--------------------

**Purpose:** The typed record of what the thread has established.

.. automodule:: strategist.ai.lead.ledger
   :members:
   :undoc-members:
   :show-inheritance:

Shared Agent State
------------------

**Purpose:** The state a sub-agent carries across its own tool calls, and the
history processor that keeps a long phase inside its context budget.

.. automodule:: strategist.ai.agents.state
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.ai.agents.compactor
   :members:
   :undoc-members:
   :show-inheritance:
