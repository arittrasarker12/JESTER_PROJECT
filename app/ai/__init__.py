"""AI Integration package (NFR-M1).

Exposes the contract for the separately developed AI module and the rule-based
fallback logic (AIR7) without duplicating the core ML training/model code.
"""

from app.ai.interface import (
    AIModelProvider,
    ModelUnavailableError,
    get_ai_provider,
    register_ai_provider,
)

__all__ = [
    "AIModelProvider",
    "ModelUnavailableError",
    "get_ai_provider",
    "register_ai_provider",
]
