"""
Format signals for display on web, Discord, and API.
"""

from config.contracts import CONTRACTS
from config.constants import TIERS


def format_signal_for_web(signal: dict) -> dict:
    """Format a signal dict for web template rendering."""
    contract_def = CONTRACTS.get(signal["contract"], {})

    probs = signal.get("probabilities", {})
    point = signal.get("point_forecasts", {})
    confidence = signal.get("confidence", {})

    # Build horizon tabs
    horizons = []
    for h_str, h_probs in sorted(probs.items(), key=lambda x: int(x[0])):
        h = int(h_str)
        label = contract_def.get("horizon_labels", {}).get(h, f"{h}d")
        pt = point.get(h_str)

        # Build probability bars
        bars = []
        for level_str, prob in sorted(h_probs.items(), key=lambda x: float(x[0])):
            level = float(level_str)
            bars.append({
                "level": level,
                "prob": prob,
                "prob_pct": f"{prob * 100:.1f}",
                "bar_width": prob * 100,
                "is_current": abs(level - signal["current_price"]) < 0.5,
            })

        horizons.append({
            "days": h,
            "label": label,
            "point_forecast": pt,
            "confidence": confidence.get(h_str, "MEDIUM"),
            "bars": bars,
        })

    return {
        **signal,
        "contract_name": contract_def.get("name", signal["contract"]),
        "contract_description": contract_def.get("description", ""),
        "platform": contract_def.get("platform", ""),
        "horizons_formatted": horizons,
        "covariates_list": [
            {"name": k, "value": v}
            for k, v in signal.get("covariates_snapshot", {}).items()
        ],
    }


def format_signal_for_api(signal: dict, tier: str = "free") -> dict:
    """Format signal for API response, respecting tier limits."""
    tier_config = TIERS.get(tier, TIERS["free"])
    result = {
        "contract": signal["contract"],
        "generated_at": signal["generated_at"],
        "data_as_of": signal["data_as_of"],
        "is_stale": signal["is_stale"],
        "current_price": signal["current_price"],
        "point_forecasts": signal["point_forecasts"],
        "confidence": signal["confidence"],
        "probabilities": signal["probabilities"],
    }

    if tier in ("pro", "premium"):
        result["quantile_forecasts"] = signal["quantile_forecasts"]
        result["covariates_snapshot"] = signal["covariates_snapshot"]

    return result


def format_signal_for_discord(signal: dict) -> dict:
    """Format signal for Discord embed. Returns embed-ready dict."""
    contract_def = CONTRACTS.get(signal["contract"], {})
    name = contract_def.get("name", signal["contract"])
    current = signal["current_price"]

    # Build probability lines for default horizon (1 day)
    probs = signal.get("probabilities", {}).get("1", {})
    lines = []
    for level_str, prob in sorted(probs.items(), key=lambda x: float(x[0])):
        level = float(level_str)
        bar = "\u2588" * int(prob * 20)
        marker = " \u25c0" if abs(level - current) < 0.5 else ""
        lines.append(f">${level:,.0f}: {prob * 100:5.1f}% {bar}{marker}")

    point = signal.get("point_forecasts", {}).get("1")
    conf = signal.get("confidence", {}).get("1", "?")

    return {
        "title": f"{name} Signals",
        "description": f"Current: ${current:,.2f} | Forecast: ${point:,.2f} | Confidence: {conf}",
        "probability_lines": "\n".join(lines),
        "data_as_of": signal["data_as_of"],
        "is_stale": signal["is_stale"],
    }
