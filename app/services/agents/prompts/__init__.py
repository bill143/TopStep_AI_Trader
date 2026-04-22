"""Production prompt specifications for every agent graph node.

Each spec module exports:

* ``SYSTEM_PROMPT`` — instruction set for the model
* ``build_user_prompt(context)`` — function that renders the per-run payload
* ``OUTPUT_SCHEMA`` — Pydantic model the response must validate against

The ``graph.py`` upgrade reads these three symbols from the module and
passes them to the LLM router.
"""

from app.services.agents.prompts.types import (
    AnalystNote,
    DecisionIntent,
    ResearchArgument,
    RiskVerdict,
)

__all__ = [
    "AnalystNote",
    "DecisionIntent",
    "ResearchArgument",
    "RiskVerdict",
]
