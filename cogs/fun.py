import discord
from discord.ext import commands, tasks
from discord import app_commands
import random
import aiosqlite
from database import DB_PATH

WOULD_YOU_RATHER = [
    "Would you rather fight 100 duck-sized horses or 1 horse-sized duck?",
    "Would you rather have the ability to fly but only at walking speed, or teleport but only to places you've already been?",
    "Would you rather always speak in rhymes or always sing instead of talking?",
    "Would you rather have no internet for a month or no phone for a month?",
    "Would you rather know how you die or when you die?",
    "Would you rather be invisible or be able to fly?",
    "Would you rather eat only pizza for a year or eat only ramen for a year?",
    "Would you rather lose your phone or lose your wallet?",
    "Would you rather be stuck in traffic for 3 hours or have a flight delay of 6 hours?",
    "Would you rather have a pause button or a rewind button for your life?",
]

DEBATE_TOPICS = [
    "Pineapple on pizza: culinary genius or war crime?",
    "Is a hot dog a sandwich? Debate.",
    "Tabs vs spaces — the eternal conflict",
    "Morning person or night owl: which is superior?",
    "Is Die Hard a Christmas movie? Defend your answer.",
    "Could you beat a gorilla in a fight if you trained for 10 years?",
    "PS5 vs Xbox vs PC — settle this once and for all",
    "Is cereal a soup? Prove your case.",
    "Cats vs dogs — which is objectively the better pet?",
    "GTA V or Red Dead Redemption 2 — which is the masterpiece?",
]

ACTIVITY_SUGGESTIONS = {
    "🎮 Games": [
        "Play Skribbl.io together",
        "Start a Minecraft world",
        "Jackbox Party Pack — get a host to share screen",
        "Cards Against Humanity online (cardcastgame.com)",
        "Among Us lobby time",
        "Start a ranked Valorant stack",
        "Chess.com blitz tournament",
    ],
    "🎬 Movies / TV": [
        "Watch a movie with Watch2Gether or Teleparty",
        "Start a new anime together",
        "Pick a series and binge an episode",
        "Watch a documentary — try a 3-episode rule",
    ],
    "🎵 Music": [
        "Start a collaborative Spotify playlist",
        "DJ battle — everyone shares one banger",
        "!play and take turns adding songs",
        "Find an album none of you have heard before",
    ],
    "🧠 Brain": [
        "Start a trivia night — use !poll for questions",
        "Play GeoGuessr and share your scores",
        "Try a puzzle on jigsaw.puzzle.org",
        "Debate a !daily topic to the death",
    ],
}


class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.daily_question_task.start()

    def cog_unload(self):
        self.daily_question_task.cancel()

    # ── Daily Question Task ────────────────────────────────────────────────────
    @tasks.loop(hours=24)
    async def daily_question_task(self):
        for guild in self.bot.guilds:
            async with aiosqlite.connect(DB_PATH) as db:
                row = await (
                    await db.execute(
                        "SELECT daily_channel_id FROM guild_config WHERE guild_id=?",
                        (guild.id,),
                    )
                ).fetchone()
            if not row or not row[0]:
                continue
            channel = guild.get_channel(row[0])
            if not channel:
                continue
            question = random.choice(WOULD_YOU_RATHER + DEBATE_TOPICS)
            embed = discord.Embed(
                title="☀️ Daily Question!",
                description=f"**{question}**",
                color=0xFF9F43,
            )
            embed.set_footer(text="Discuss! React 👍 for yes/option A • 👎 for no/option B")
            msg = await channel.send(embed=embed)
            await msg.add_reaction("👍")
            await msg.add_reaction("👎")
            await msg.add_reaction("🤷")

    @daily_question_task.before_loop
    async def before_daily(self):
        await self.bot.wait_until_ready()

    # ── Manual daily command ───────────────────────────────────────────────────
    @commands.command(name="daily")
    async def daily(self, ctx):
        """Post a random would-you-rather or debate prompt."""
        question = random.choice(WOULD_YOU_RATHER + DEBATE_TOPICS)
        embed = discord.Embed(
            title="🎲 Daily Question!",
            description=f"**{question}**",
            color=0xFF9F43,
        )
        embed.set_footer(text="React 👍 A • 👎 B • 🤷 Depends")
        msg = await ctx.send(embed=embed)
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")
        await msg.add_reaction("🤷")

    # ── Poll ───────────────────────────────────────────────────────────────────
    NUMBER_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

    @commands.command(name="poll")
    async def poll(self, ctx, *, args: str):
        """Create a poll. Usage: !poll Question | Option 1 | Option 2 | Option 3"""
        parts = [p.strip() for p in args.split("|")]
        if len(parts) < 2:
            return await ctx.send(
                "⚠️ Format: `!poll Question | Option A | Option B | ...`\n"
                "If you only put a question, I'll make a yes/no poll."
            )

        question = parts[0]
        options = parts[1:]

        if len(options) > 10:
            return await ctx.send("❌ Maximum 10 options!")

        if len(options) == 1:
            # Yes/No poll
            embed = discord.Embed(
                title="📊 Poll",
                description=f"**{question}**\n\n👍 Yes  ·  👎 No",
                color=0x3498DB,
            )
            embed.set_footer(text=f"Poll by {ctx.author.display_name}")
            msg = await ctx.send(embed=embed)
            await msg.add_reaction("👍")
            await msg.add_reaction("👎")
            return

        # Multi-option poll
        lines = "\n".join(
            f"{self.NUMBER_EMOJIS[i]} {opt}" for i, opt in enumerate(options)
        )
        embed = discord.Embed(
            title="📊 Poll",
            description=f"**{question}**\n\n{lines}",
            color=0x3498DB,
        )
        embed.set_footer(text=f"Poll by {ctx.author.display_name} • React to vote!")
        msg = await ctx.send(embed=embed)
        for i in range(len(options)):
            await msg.add_reaction(self.NUMBER_EMOJIS[i])

    # ── /bored Slash Command ───────────────────────────────────────────────────
    @app_commands.command(name="bored", description="Get a random activity suggestion for the group")
    async def bored(self, interaction: discord.Interaction):
        category = random.choice(list(ACTIVITY_SUGGESTIONS.keys()))
        suggestion = random.choice(ACTIVITY_SUGGESTIONS[category])

        embed = discord.Embed(
            title=f"{category} Suggestion",
            description=f"**{suggestion}**",
            color=0x9B59B6,
        )
        embed.set_footer(text="Not feeling it? Run /bored again! 🎲")
        await interaction.response.send_message(embed=embed)

    # ── Server setup ───────────────────────────────────────────────────────────
    @commands.command(name="setup")
    @commands.has_permissions(administrator=True)
    async def setup_cmd(self, ctx, channel: discord.TextChannel):
        """Set the daily question + announcement channel. Usage: !setup #channel"""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                INSERT INTO guild_config (guild_id, daily_channel_id, announcement_channel_id)
                VALUES (?, ?, ?)
                ON CONFLICT (guild_id)
                DO UPDATE SET daily_channel_id=?, announcement_channel_id=?
                """,
                (ctx.guild.id, channel.id, channel.id, channel.id, channel.id),
            )
            await db.commit()
        await ctx.send(
            f"✅ Daily questions and announcements will post in {channel.mention}!"
        )

    @commands.command(name="setannounce")
    @commands.has_permissions(administrator=True)
    async def set_announce(self, ctx, channel: discord.TextChannel):
        """Set a separate announcements channel."""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                INSERT INTO guild_config (guild_id, announcement_channel_id)
                VALUES (?, ?)
                ON CONFLICT (guild_id)
                DO UPDATE SET announcement_channel_id=?
                """,
                (ctx.guild.id, channel.id, channel.id),
            )
            await db.commit()
        await ctx.send(f"✅ Announcements channel set to {channel.mention}!")

    # ── Fun utility ────────────────────────────────────────────────────────────
    @commands.command(name="8ball", aliases=["ask"])
    async def eight_ball(self, ctx, *, question: str):
        """Ask the magic 8-ball. Usage: !8ball Will we win tonight?"""
        answers = [
            "🟢 It is certain.",
            "🟢 Without a doubt.",
            "🟢 You may rely on it.",
            "🟢 Yes, definitely.",
            "🟡 Ask again later.",
            "🟡 Cannot predict now.",
            "🟡 Concentrate and ask again.",
            "🔴 My reply is no.",
            "🔴 Outlook not so good.",
            "🔴 Very doubtful.",
            "🔴 Don't count on it.",
        ]
        embed = discord.Embed(title="🎱 Magic 8-Ball", color=0x2C3E50)
        embed.add_field(name="Question", value=question, inline=False)
        embed.add_field(name="Answer", value=random.choice(answers), inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="coinflip", aliases=["flip", "coin"])
    async def coinflip(self, ctx):
        """Flip a coin."""
        result = random.choice(["**Heads** 🪙", "**Tails** 🪙"])
        await ctx.send(f"🎲 {result}!")

    @commands.command(name="roll", aliases=["dice"])
    async def roll(self, ctx, dice: str = "1d6"):
        """Roll dice. Usage: !roll 2d20"""
        try:
            parts = dice.lower().split("d")
            num = int(parts[0]) if parts[0] else 1
            sides = int(parts[1])
            if num > 20 or sides > 1000:
                return await ctx.send("❌ Max 20 dice, max d1000.")
            rolls = [random.randint(1, sides) for _ in range(num)]
            total = sum(rolls)
            roll_str = ", ".join(str(r) for r in rolls)
            await ctx.send(f"🎲 Rolled {dice}: [{roll_str}] = **{total}**")
        except (IndexError, ValueError):
            await ctx.send("❌ Format: `!roll 2d20` (number of dice + d + sides)")

    @commands.command(name="choose")
    async def choose(self, ctx, *, options: str):
        """Let the bot decide. Usage: !choose pizza | burgers | tacos"""
        choices = [c.strip() for c in options.split("|") if c.strip()]
        if len(choices) < 2:
            return await ctx.send("⚠️ Give me at least 2 options, separated by `|`")
        winner = random.choice(choices)
        await ctx.send(f"🎯 I choose... **{winner}**!")


async def setup(bot):
    await bot.add_cog(Fun(bot))
