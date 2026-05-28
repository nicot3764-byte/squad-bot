import discord
from discord.ext import commands
import os
import asyncio
from dotenv import load_dotenv
from database import init_db

load_dotenv()

intents = discord.Intents.all()

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

COGS = ["cogs.music", "cogs.stats", "cogs.jokes", "cogs.study", "cogs.fun"]


@bot.event
async def on_ready():
    await init_db()
    print(f"✅ {bot.user} is online and ready!")
    try:
        synced = await bot.tree.sync()
        print(f"🔄 Synced {len(synced)} slash command(s)")
    except Exception as e:
        print(f"⚠️  Slash command sync error: {e}")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️  Missing argument. Use `!help` for usage info.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send(f"⚠️  Bad argument. Use `!help` for usage info.")
    else:
        await ctx.send(f"❌ Error: {error}")


@bot.command(name="help")
async def help_cmd(ctx):
    embed = discord.Embed(
        title="📖 Bot Help",
        description="Here's everything I can do!",
        color=0x7289DA,
    )
    embed.add_field(
        name="🎵 Music",
        value=(
            "`!play <url/search>` — Play from YouTube or Spotify\n"
            "`!queue` — Show the queue\n"
            "`!skip` — Vote to skip current song\n"
            "`!pause` / `!resume` — Pause/resume\n"
            "`!stop` — Stop and clear queue\n"
            "`/vibes` — Auto-playlist by mood\n"
        ),
        inline=False,
    )
    embed.add_field(
        name="📊 Stats",
        value=(
            "`!startgame <game>` — Start a gaming session\n"
            "`!endgame` — End your gaming session\n"
            "`!win [game]` / `!loss [game]` — Log a win/loss\n"
            "`!leaderboard` — Activity leaderboard\n"
            "`!stats [@user]` — View someone's stats\n"
            "`!wl [@user]` — Win/loss record\n"
        ),
        inline=False,
    )
    embed.add_field(
        name="😂 Quotes & Fun",
        value=(
            "`!quote @user <text>` — Save a quote\n"
            "`!randomquote` — Pull a random quote\n"
            "`!whosaidit` — Guess who said it!\n"
            "`!addresponse <trigger> | <reply>` — Add custom reply\n"
            "`!roulette` — Spin the nickname roulette\n"
        ),
        inline=False,
    )
    embed.add_field(
        name="📚 Study",
        value=(
            "`!study <minutes>` — Start a study session\n"
            "`!pomodoro` — Start 25/5 Pomodoro cycles\n"
            "`!goal <text>` — Set a daily study goal\n"
            "`!studyleaderboard` — Top studiers\n"
        ),
        inline=False,
    )
    embed.add_field(
        name="🎮 Fun",
        value=(
            "`!poll <question> | <opt1> | <opt2> ...` — Create a poll\n"
            "`/bored` — Get an activity suggestion\n"
            "`!setup <#channel>` — Set daily question channel\n"
        ),
        inline=False,
    )
    await ctx.send(embed=embed)


async def main():
    async with bot:
        for cog in COGS:
            try:
                await bot.load_extension(cog)
                print(f"✅ Loaded {cog}")
            except Exception as e:
                print(f"❌ Failed to load {cog}: {e}")
        token = os.getenv("DISCORD_TOKEN")
        if not token:
            raise ValueError("DISCORD_TOKEN not set in .env file!")
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
