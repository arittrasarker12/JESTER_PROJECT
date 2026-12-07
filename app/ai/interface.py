import importlib
from datetime import datetime
from typing import Any, Optional, Protocol, runtime_checkable

from app.core.config import get_settings


class ModelUnavailableError(RuntimeError):
    """Raised when the external trained AI model is not installed or ready."""


@runtime_checkable
class AIModelProvider(Protocol):
    """Documented interface that the AI team member's module implements (SRS 2.2, 2.3, NFR-M1).

    Any external module (default ``smartfuel_ai``, configurable via ``SMARTFUEL_AI_MODULE``)
    or registered provider implementing these four functions integrates directly with
    SmartFuel without modifying backend business logic.
    """

    model_version: str

    def is_model_ready(self) -> bool:
        """Return True if trained model artifacts are loaded and ready."""
        ...

    def forecast(
        self,
        *,
        station_id: int,
        grade: str,
        sales_history: list[dict[str, Any]],
        start_time: datetime,
        hours: int = 24,
    ) -> list[dict[str, Any]]:
        """Return hourly demand forecasts: [{window_start, window_end, predicted_litres, lower, upper}]."""
        ...

    def stockout(
        self,
        *,
        station_id: int,
        grade: str,
        available_litres: float,
        hourly_forecasts: list[dict[str, Any]],
        start_time: datetime,
    ) -> dict[str, Any]:
        """Return {estimated_hours_remaining, lower_hours, upper_hours, estimated_stockout_at}."""
        ...

    def recommend(
        self,
        *,
        customer_lat: float,
        customer_lng: float,
        grade: str,
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Return ranked station dicts with {station_id, score, reasons, predicted_hourly_demand}."""
        ...

    def refuel(
        self,
        *,
        vehicle_id: int,
        tank_capacity_l: float,
        fillups: list[dict[str, Any]],
        now: datetime,
    ) -> dict[str, Any]:
        """Return {average_interval_days, estimated_days_remaining, estimated_next_refuel_at}."""
        ...


_registered_provider: Optional[AIModelProvider] = None


def register_ai_provider(provider: Optional[AIModelProvider]) -> None:
    """Register or clear an in-process AI provider (used for wiring or testing)."""
    global _registered_provider
    _registered_provider = provider


def get_ai_provider() -> Optional[AIModelProvider]:
    """Return the active external AI provider if available and ready, else None."""
    if _registered_provider is not None:
        try:
            if hasattr(_registered_provider, "is_model_ready") and not _registered_provider.is_model_ready():
                return None
            return _registered_provider
        except Exception:
            return None

    module_path = get_settings().AI_MODULE_PATH
    if not module_path:
        return None
    try:
        mod = importlib.import_module(module_path)
    except ImportError:
        return None

    try:
        if hasattr(mod, "is_model_ready") and not mod.is_model_ready():
            return None
    except Exception:
        return None

    required = ("forecast", "stockout", "recommend", "refuel")
    if all(callable(getattr(mod, fn, None)) for fn in required):
        return mod  # type: ignore[return-value]
    return None
