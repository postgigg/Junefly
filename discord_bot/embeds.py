"""
Rich Discord embed builders for signal display.
"""

import discord

from config.contracts import CONTRACTS


def build_signal_embed(signal: dict) -> discord.Embed:
    """Build a Discord embed for a signal."""
    contract_def = CONTRACTS.get(signal["contract"], {})
    name = contract_def.get("name", signal["contract"])
    current = signal["current_price"]
    is_stale = signal.get("is_stale", False)

    color = 0xFF9800 if is_stale else 0x2962FF

    embed = discord.Embed(
        title=f"{name} Signals",
        color=color,
    )

    # Point forecasts
    point = signal.get("point_forecasts", {})
    confidence = signal.get("confidence", {})
    forecast_lines = []
    for h_str in sorted(point.keys(), key=int):
        h = int(h_str)
        label = contract_def.get("horizon_labels", {}).get(h, f"{h}d")
        pt = point[h_str]
        conf = confidence.get(h_str, "?")
        forecast_lines.append(f"`{label:<10}` `${pt:>8.2f}` [{conf}]")

    embed.add_field(
        name=f"Current: ${current:,.2f}",
        value="\n".join(forecast_lines) if forecast_lines else "No forecasts",
        inline=False,
    )

    # Probability table for first horizon
    probs = signal.get("probabilities", {})
    first_horizon = sorted(probs.keys(), key=int)[0] if probs else None
    if first_horizon:
        h_probs = probs[first_horizon]
        prob_lines = []
        for level_str in sorted(h_probs.keys(), key=float):
            level = float(level_str)
            prob = h_probs[level_str]
            bar_len = int(prob * 15)
            bar = "\u2588" * bar_len + "\u2591" * (15 - bar_len)
            marker = " \u25c0" if abs(level - current) < 0.5 else ""
            prob_lines.append(f"`>${level:>6.0f}` `{prob*100:5.1f}%` {bar}{marker}")

        # Truncate if too many lines (Discord embed limit)
        if len(prob_lines) > 15:
            prob_lines = prob_lines[:15]
            prob_lines.append("...")

        h_label = contract_def.get("horizon_labels", {}).get(int(first_horizon), first_horizon)
        embed.add_field(
            name=f"P(Above Level) — {h_label}",
            value="\n".join(prob_lines),
            inline=False,
        )

    # Covariates
    cov = signal.get("covariates_snapshot", {})
    if cov:
        cov_text = " | ".join([f"{k}: `{v}`" for k, v in cov.items()])
        if len(cov_text) > 1024:
            cov_text = cov_text[:1020] + "..."
        embed.add_field(name="Covariates", value=cov_text, inline=False)

    # Footer
    footer_parts = [f"Data as of {signal['data_as_of']}"]
    if is_stale:
        footer_parts.append("WARNING: STALE DATA")
    footer_parts.append("Not financial advice")
    embed.set_footer(text=" | ".join(footer_parts))

    return embed


def build_accuracy_embed(stats: dict) -> discord.Embed:
    """Build a Discord embed for accuracy stats."""
    embed = discord.Embed(
        title="SignalFM Accuracy Tracker",
        color=0x2962FF,
    )

    total = stats.get("total_predictions", 0)
    settled = stats.get("settled", 0)
    pending = stats.get("pending", 0)
    brier = stats.get("brier_score")

    overview = f"Total: `{total}` | Settled: `{settled}` | Pending: `{pending}`"
    if brier is not None:
        overview += f"\nBrier Score: `{brier:.4f}` (0=perfect, 0.25=random)"
    embed.add_field(name="Overview", value=overview, inline=False)

    # By contract
    by_contract = stats.get("by_contract", {})
    if by_contract:
        lines = [f"`{c}`: {d['count']} predictions, Brier `{d['brier_score']:.4f}`"
                 for c, d in by_contract.items()]
        embed.add_field(name="By Contract", value="\n".join(lines), inline=False)

    embed.set_footer(text="Full details: signalfm.com/accuracy")
    return embed
