"""
Discord slash commands: /signals, /wti, /accuracy, /subscribe, /help
"""

import logging

import discord
from discord import app_commands
from discord.ext import commands

from discord_bot.embeds import build_signal_embed, build_accuracy_embed
from discord_bot.permissions import check_tier

logger = logging.getLogger(__name__)


def setup_commands(bot: commands.Bot):
    """Register all slash commands."""

    @bot.tree.command(name="signals", description="Get today's prediction market signals")
    async def signals_cmd(interaction: discord.Interaction):
        await interaction.response.defer()

        from signals.signal_store import get_latest_signal_per_contract
        signals = get_latest_signal_per_contract()

        if not signals:
            await interaction.followup.send("No signals available. Check back after market close (5:30 PM ET).")
            return

        # Check user tier for signal limit
        tier = await check_tier(interaction.user.id)
        signal_list = list(signals.values())
        if tier == "free":
            signal_list = signal_list[:3]

        for signal in signal_list:
            embed = build_signal_embed(signal)
            await interaction.followup.send(embed=embed)

        if tier == "free" and len(signals) > 3:
            await interaction.followup.send(
                f"Showing 3 of {len(signals)} signals. Upgrade to Pro for all signals: <https://signalfm.com/pricing>"
            )

    @bot.tree.command(name="wti", description="Get WTI crude oil signals")
    async def wti_cmd(interaction: discord.Interaction):
        await interaction.response.defer()

        from signals.signal_store import get_latest_signals
        signals = get_latest_signals(contract="WTIOIL", limit=1)

        if not signals:
            await interaction.followup.send("No WTI signals available.")
            return

        embed = build_signal_embed(signals[0])
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="spx", description="Get S&P 500 signals")
    async def spx_cmd(interaction: discord.Interaction):
        await interaction.response.defer()

        from signals.signal_store import get_latest_signals
        signals = get_latest_signals(contract="SPX", limit=1)

        if not signals:
            await interaction.followup.send("No S&P 500 signals available.")
            return

        embed = build_signal_embed(signals[0])
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="accuracy", description="View prediction accuracy stats")
    async def accuracy_cmd(interaction: discord.Interaction):
        await interaction.response.defer()

        from signals.accuracy_tracker import get_accuracy_stats
        stats = get_accuracy_stats()
        embed = build_accuracy_embed(stats)
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="subscribe", description="Get subscription info")
    async def subscribe_cmd(interaction: discord.Interaction):
        embed = discord.Embed(
            title="SignalFM Subscriptions",
            description=(
                "**Free** — Top 3 signals daily\n"
                "**Pro ($29/mo)** — All signals, Discord alerts, all horizons\n"
                "**Premium ($79/mo)** — Everything + API + PDF reports\n\n"
                "Sign up at https://signalfm.com/pricing"
            ),
            color=0x2962FF,
        )
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(name="signalfm-help", description="How to use SignalFM signals")
    async def help_cmd(interaction: discord.Interaction):
        embed = discord.Embed(
            title="How to Read SignalFM Signals",
            description=(
                "Each signal shows **P(price > level)** at a given time horizon.\n\n"
                "**Example:** `Above $68: 72.3%` means 72.3% chance the price\n"
                "settles above $68 at that horizon.\n\n"
                "**Confidence:** HIGH = narrow band, LOW = wide uncertainty.\n\n"
                "**Brier Score:** Measures accuracy (0=perfect, 0.25=coin flip).\n\n"
                "Commands: `/signals` `/wti` `/spx` `/accuracy` `/subscribe`\n\n"
                "Full docs: https://signalfm.com/help"
            ),
            color=0x2962FF,
        )
        embed.set_footer(text="Not financial advice. See signalfm.com/help for details.")
        await interaction.response.send_message(embed=embed)
