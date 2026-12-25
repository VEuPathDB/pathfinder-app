AI & Models
===========

Per-provider settings, pricing, and model resolution. This is
what decides which LLM each role runs on and what a run costs; the model
catalog and the tier presets that back it are in :doc:`platform`.

Overview
--------

- **Model Resolution** — Pick the catalog entry a run uses from the request
  override, the persisted conversation state, or the role default.
- **Model Settings** — Per-provider ``ModelSettings`` for pydantic-ai.
- **Pricing** — Cost per run from token usage.

.. note::

   Each role carries its own default model
   (:py:func:`strategist.assistants.registry.installed_phase_defaults`). A
   request may override the model per role.

Model Resolution
----------------

**Purpose:** Resolve the catalog entry a run uses from the per-request
override, the persisted conversation state, or the role default.

.. automodule:: strategist.ai.agents._model_resolution
   :members:
   :undoc-members:
   :show-inheritance:
