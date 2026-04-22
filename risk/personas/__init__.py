"""Multi-persona risk framework.

Three built-in personas span the risk spectrum:
  - Lewis   : risk-averse, tight sizing, wide stops
  - Damian  : balanced (the default)
  - Joe     : aggressive, larger size, tighter stops

All profiles are Pydantic models; Decimals are used throughout.
"""

from risk.personas.damian_balanced import DAMIAN, damian_profile
from risk.personas.joe_aggressive import JOE, joe_profile
from risk.personas.lewis_conservative import LEWIS, lewis_profile
from risk.personas.persona_selector import (
    PersonaProfile,
    PersonaSelector,
    list_personas,
    select_persona,
)

__all__ = [
    "DAMIAN",
    "JOE",
    "LEWIS",
    "PersonaProfile",
    "PersonaSelector",
    "damian_profile",
    "joe_profile",
    "lewis_profile",
    "list_personas",
    "select_persona",
]
