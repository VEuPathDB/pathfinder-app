Services
========

Core business logic for parameter optimization and export. Services are
stateless and orchestrated by the chat layer.

Overview
--------

- **Parameter optimization** — Optimize search parameters against positive/negative
  control lists using Bayesian optimization (TPE), grid, or random search.
- **Export** — Generate a downloadable file from strategy results and gene sets.
- **Seed catalog** - Curated strategies with their control sets, read by the
  mock model and the live tests.
- **Evidence facade** — The one door the agent and the jobs use to reach gene
  sets, control sets, variant comparisons and parameter sweeps.

The catalog, gene lookup, control tests and tool payloads are the
``veupathdb-mcp`` distribution, imported as ``veupathdb_mcp``; its
README is the reference for them.

Evidence Facade
---------------

**Purpose:** ``strategist.ai`` and ``strategist.jobs`` reach the evidence
producers only through this package. Every name here is a function with a body;
a result type is imported from the module that defines it. The import-linter
contract "The agent and the jobs reach the evidence producers only through its
facade" names the modules the facade owns.

.. automodule:: strategist.services.evidence.gene_sets
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.services.evidence.control_sets
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.services.evidence.comparisons
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.services.evidence.optimization
   :members:
   :undoc-members:
   :show-inheritance:

Parameter Optimization
----------------------

**Purpose:** Optimize search parameters against positive/negative control gene
lists using Bayesian optimization (TPE), grid search, or random search. Each
trial runs a temporary WDK strategy and scores the result.

**Key types:** ``ParameterSpec``, ``SweepPlan``, ``SweepResult``

.. automodule:: strategist.services.parameter_optimization
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.services.parameter_optimization.config
   :members:
   :undoc-members:
   :show-inheritance:

Export Service
--------------

**Purpose:** CSV/TSV/JSON generation for data exports. A step is exported
through the site's own tabular report as a temporary result the site serves; a
gene set's ids and other files are stored briefly in Postgres for client
retrieval.

.. automodule:: strategist.services.export.service
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: strategist.services.export.step_report
   :members:
   :undoc-members:
   :show-inheritance:

