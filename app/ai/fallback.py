import math
from datetime import datetime, timedelta
from typing import Any, Optional

FALLBACK_MODEL_VERSION = "fallback-basic-v1"

# Conservative baseline hourly sales (litres/hour) when a station has zero sales records yet
DEFAULT_HOURLY_DEMAND_BY_GRADE = {
    "octane": 25.0,
    "petrol": 22.0,
    "diesel": 30.0,
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometres between two coordinates."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def compute_recent_hourly_average(
    sales_history: list[dict[str, Any]],
    grade: str,
) -> float:
    """Calculate rule-based recent hourly average litres sold from sales history."""
    if not sales_history:
        return DEFAULT_HOURLY_DEMAND_BY_GRADE.get(grade, 20.0)

    total_litres = 0.0
    total_hours = 0.0
    for row in sales_history:
        litres = float(row.get("litres_sold", 0.0))
        start: datetime = row["period_start"]
        end: datetime = row["period_end"]
        duration_h = max(1.0, (end - start).total_seconds() / 3600.0)
        total_litres += litres
        total_hours += duration_h

    if total_hours <= 0.0 or total_litres <= 0.0:
        return DEFAULT_HOURLY_DEMAND_BY_GRADE.get(grade, 20.0)

    return round(total_litres / total_hours, 2)


def fallback_forecast(
    *,
    grade: str,
    sales_history: list[dict[str, Any]],
    start_time: datetime,
    hours: int = 24,
) -> list[dict[str, Any]]:
    """Rule-based hourly demand forecast labelled 'Basic estimate' (AIR7)."""
    avg_hourly = compute_recent_hourly_average(sales_history, grade)
    base_start = start_time.replace(minute=0, second=0, microsecond=0)
    results: list[dict[str, Any]] = []

    for h in range(hours):
        w_start = base_start + timedelta(hours=h)
        w_end = w_start + timedelta(hours=1)
        # Light daytime/nighttime heuristic weighting around the recent average
        hour_of_day = w_start.hour
        if 8 <= hour_of_day <= 20:
            factor = 1.15
        elif 6 <= hour_of_day < 8 or 20 < hour_of_day <= 22:
            factor = 0.95
        else:
            factor = 0.65

        pred = round(avg_hourly * factor, 2)
        lower = round(max(0.0, pred * 0.75), 2)
        upper = round(pred * 1.25, 2)
        results.append(
            {
                "window_start": w_start,
                "window_end": w_end,
                "predicted_litres": pred,
                "lower": lower,
                "upper": upper,
            }
        )
    return results


def _hours_until_exhausted(
    available_litres: float,
    hourly_values: list[float],
) -> Optional[float]:
    if available_litres <= 0.0:
        return 0.0

    positive_vals = [v for v in hourly_values if v > 0.0]
    if not positive_vals:
        return None

    remaining = available_litres
    elapsed_hours = 0.0
    for val in hourly_values:
        if val <= 0.0:
            elapsed_hours += 1.0
            continue
        if remaining <= val:
            elapsed_hours += remaining / val
            return round(elapsed_hours, 2)
        remaining -= val
        elapsed_hours += 1.0

    # Extrapolate beyond the 24h window using the mean hourly demand
    mean_hourly = sum(positive_vals) / len(positive_vals)
    extra_hours = remaining / mean_hourly
    return round(elapsed_hours + extra_hours, 2)


def fallback_stockout(
    *,
    available_litres: float,
    hourly_forecasts: list[dict[str, Any]],
    start_time: datetime,
) -> dict[str, Any]:
    """Rule-based time-to-stock-out estimate using cumulative forecast demand (AIR2, AIR7)."""
    preds = [float(f["predicted_litres"]) for f in hourly_forecasts]
    lowers = [float(f["lower"]) for f in hourly_forecasts]
    uppers = [float(f["upper"]) for f in hourly_forecasts]

    est_hours = _hours_until_exhausted(available_litres, preds)
    # Higher demand (upper) means shorter time to stock-out (lower_hours)
    lower_hours = _hours_until_exhausted(available_litres, uppers)
    upper_hours = _hours_until_exhausted(available_litres, lowers)

    est_at = (
        start_time + timedelta(hours=est_hours)
        if est_hours is not None
        else None
    )
    return {
        "estimated_hours_remaining": est_hours,
        "lower_hours": lower_hours,
        "upper_hours": upper_hours,
        "estimated_stockout_at": est_at,
    }


def fallback_recommend(
    *,
    customer_lat: float,
    customer_lng: float,
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rank verified stations using weighted score over distance, stock, busyness, rating (AIR3)."""
    scored: list[dict[str, Any]] = []
    for c in candidates:
        dist_km = haversine_km(
            customer_lat, customer_lng, c["latitude"], c["longitude"]
        )
        available = float(c.get("available_litres", 0.0))
        capacity = max(1.0, float(c.get("capacity_litres", 10000.0)))
        rating = float(c["average_rating"]) if c.get("average_rating") is not None else 3.5
        busyness = float(c.get("predicted_hourly_demand", 20.0))
        is_stale = bool(c.get("is_stale", True))

        # Normalized components [0..1]
        distance_score = max(0.0, 1.0 - (dist_km / 20.0))
        stock_ratio = min(1.0, available / capacity)
        stock_score = 0.0 if available <= 0.0 else (0.3 + 0.7 * stock_ratio)
        if is_stale:
            stock_score *= 0.4
        busyness_score = max(0.0, 1.0 - min(busyness, 100.0) / 100.0)
        rating_score = rating / 5.0

        total_score = round(
            100.0
            * (
                0.40 * distance_score
                + 0.30 * stock_score
                + 0.15 * rating_score
                + 0.15 * busyness_score
            ),
            2,
        )

        reasons = [f"{round(dist_km, 2)} km away"]
        if available > 0:
            reasons.append(f"{round(available, 1)} L available")
        else:
            reasons.append("Currently out of stock")
        if is_stale:
            reasons.append("Stock data is stale (>6h)")
        if c.get("average_rating") is not None:
            reasons.append(f"Rated {round(rating, 1)}/5")
        reasons.append(f"Est. demand ~{round(busyness, 1)} L/hr")

        scored.append(
            {
                **c,
                "distance_km": round(dist_km, 2),
                "score": total_score,
                "reasons": reasons,
            }
        )

    scored.sort(key=lambda item: (-item["score"], item["distance_km"]))
    return scored


def fallback_refuel(
    *,
    fillups: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    """Estimate next refueling time from customer's average gap between >=3 fill-ups (AIR4)."""
    ordered = sorted(fillups, key=lambda x: x["filled_at"])
    intervals_days: list[float] = []
    for idx in range(1, len(ordered)):
        delta_days = (ordered[idx]["filled_at"] - ordered[idx - 1]["filled_at"]).total_seconds() / 86400.0
        if delta_days > 0:
            intervals_days.append(delta_days)

    if not intervals_days:
        avg_interval = 7.0
    else:
        avg_interval = sum(intervals_days) / len(intervals_days)

    last_fillup: datetime = ordered[-1]["filled_at"]
    next_refuel_at = last_fillup + timedelta(days=avg_interval)
    days_remaining = round((next_refuel_at - now).total_seconds() / 86400.0, 2)

    return {
        "average_interval_days": round(avg_interval, 2),
        "estimated_days_remaining": max(0.0, days_remaining),
        "estimated_next_refuel_at": next_refuel_at,
    }
