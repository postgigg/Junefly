"""
SignalFM Discord bot setup and event handlers.
"""

import logging
import os
import sys

import discord
from discord.ext import commands, tasks

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config.settings import DISCORD_BOT_TOKEN, DISCORD_SIGNALS_CHANNEL_ID
from discord_bot.commands import setup_commands
from discord_bot.embeds import build_signal_embed

logger = logging.getLogger(__name__)

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    logger.info(f"Bot connected as {bot.user} (ID: {bot.user.id})")
    try:
        synced = await bot.tree.sync()
        logger.info(f"Synced {len(synced)} slash commands")
    except Exception as e:
        logger.error(f"Failed to sync commands: {e}")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    logger.error(f"Command error: {error}")


async def post_daily_signals():
    """Post daily signals to the signals channel. Called by external scheduler."""
    if not DISCORD_SIGNALS_CHANNEL_ID:
        return

    channel = bot.get_channel(int(DISCORD_SIGNALS_CHANNEL_ID))
    if not channel:
        logger.error(f"Signals channel {DISCORD_SIGNALS_CHANNEL_ID} not found")
        return

    try:
        from signals.signal_store import get_latest_signal_per_contract
        signals = get_latest_signal_per_contract()

        if not signals:
            await channel.send("No signals available today.")
            return

        for contract_id, signal in signals.items():
            embed = build_signal_embed(signal)
            try:
                await channel.send(embed=embed)
            except discord.Forbidden:
                logger.error(f"Missing permissions to post in {channel.name}")
                break
            except discord.HTTPException as e:
                if e.status == 400 and "embed" in str(e).lower():
                    # Embed too large, send truncated
                    logger.warning(f"Embed too large for {contract_id}, truncating")
                    embed.description = embed.description[:4000] if embed.description else ""
                    await channel.send(embed=embed)

        logger.info(f"Posted {len(signals)} signal embeds to Discord")
    except Exception as e:
        logger.exception(f"Failed to post daily signals: {e}")


def run_bot():
    """Start the bot. Blocks until disconnected."""
    if not DISCORD_BOT_TOKEN:
        logger.error("DISCORD_BOT_TOKEN not set, cannot start bot")
        return

    setup_commands(bot)
    bot.run(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_bot()
