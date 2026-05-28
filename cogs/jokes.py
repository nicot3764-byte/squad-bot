import discord
from discord.ext import commands, tasks
import aiosqlite
import random
import asyncio
from database import DB_PATH
from datetime import date

SILLY_NICKNAMES = [
    "Lord Snugglepaws", "Baron Von Derp", "Sir Yeets-a-Lot", "Princess Chaos",
    "Duke of Doomscrolling", "Captain Bedhead", "Countess Cringe", "The Eternal AFK",
    "Goblin Mode Activated", "Certified Gremlin", "Nap Champion", "Professional Lurker",
    "Chief Brainrot Officer", "Head of Vibes", "Keeper of the Memes", "Local Cryptid",
    "Minister of Silly Walks", "Supreme Overlord of Nothing", "Agent of Chaos",
]


class Jokes(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._wsi_sessions: dict[int, dict] = {}  # guild_id → {quote, author_id, msg_id}
        self.nickname_roulette_task.start()

    def cog_unload(self):
        self.nickname_roulette_task.cancel()

    # ── Custom Response Trigger ────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        gid = message.guild.id
        content_lower = message.content.lower()

        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (
                await db.execute(
                    "SELECT trigger_phrase, response FROM custom_responses WHERE guild_id=?",
                    (gid,),
                )
            ).fetchall()

        for trigger, response in rows:
            if trigger.lower() in content_lower:
                await message.channel.send(response)
                break

        # "Who Said It" guess handler
        if gid in self._wsi_sessions:
            session = self._wsi_sessions[gid]
            if message.channel.id == session["channel_id"] and message.mentions:
                guessed = message.mentions[0]
                if guessed.id == session["author_id"]:
                    member = message.guild.get_member(session["author_id"])
                    name = member.display_name if member else "them"
                    await message.channel.send(
                        f"✅ **{message.author.display_name}** got it! It was **{name}**! 🎉"
                    )
                    del self._wsi_sessions[gid]
                else:
                    await message.channel.send(f"❌ Nope! Keep guessing...")

    # ── Quote Commands ─────────────────────────────────────────────────────────
    @commands.command(name="quote")
    async def save_quote(self, ctx, member: discord.Member, *, text: str):
        """Save a quote. Usage: !quote @friend "that thing they said" """
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO quotes (guild_id, added_by, quoted_user_id, quote_text) VALUES (?,?,?,?)",
                (ctx.guild.id, ctx.author.id, member.id, text),
            )
            await db.commit()

        embed = discord.Embed(
            description=f'📌 *"{text}"*\n— **{member.display_name}**',
            color=0xF39C12,
        )
        embed.set_footer(text=f"Saved by {ctx.author.display_name}")
        await ctx.send(embed=embed)

    @commands.command(name="randomquote", aliases=["rq"])
    async def random_quote(self, ctx, member: discord.Member = None):
        """Pull a random saved quote. Optionally filter by user."""
        async with aiosqlite.connect(DB_PATH) as db:
            if member:
                row = await (
                    await db.execute(
                        "SELECT quoted_user_id, quote_text, timestamp FROM quotes WHERE guild_id=? AND quoted_user_id=? ORDER BY RANDOM() LIMIT 1",
                        (ctx.guild.id, member.id),
                    )
                ).fetchone()
            else:
                row = await (
                    await db.execute(
                        "SELECT quoted_user_id, quote_text, timestamp FROM quotes WHERE guild_id=? ORDER BY RANDOM() LIMIT 1",
                        (ctx.guild.id,),
                    )
                ).fetchone()

        if not row:
            return await ctx.send("📭 No quotes saved yet! Use `!quote @user <text>`")

        uid, text, ts = row
        m = ctx.guild.get_member(uid)
        name = m.display_name if m else "Someone"
        embed = discord.Embed(
            description=f'💬 *"{text}"*\n— **{name}**',
            color=0x9B59B6,
        )
        embed.set_footer(text=f"Saved on {ts[:10]}")
        await ctx.send(embed=embed)

    @commands.command(name="quotes")
    async def list_quotes(self, ctx, member: discord.Member = None):
        """List quotes, optionally filtered by member."""
        async with aiosqlite.connect(DB_PATH) as db:
            if member:
                rows = await (
                    await db.execute(
                        "SELECT id, quote_text FROM quotes WHERE guild_id=? AND quoted_user_id=? ORDER BY id DESC LIMIT 10",
                        (ctx.guild.id, member.id),
                    )
                ).fetchall()
            else:
                rows = await (
                    await db.execute(
                        "SELECT id, quoted_user_id, quote_text FROM quotes WHERE guild_id=? ORDER BY id DESC LIMIT 10",
                        (ctx.guild.id,),
                    )
                ).fetchall()

        if not rows:
            return await ctx.send("No quotes found.")

        lines = []
        for row in rows:
            if member:
                qid, text = row
                lines.append(f"`#{qid}` {text[:60]}...")
            else:
                qid, uid, text = row
                m = ctx.guild.get_member(uid)
                name = m.display_name if m else f"User {uid}"
                lines.append(f"`#{qid}` **{name}**: {text[:50]}...")

        embed = discord.Embed(
            title=f"📚 Quotes{f' from {member.display_name}' if member else ''}",
            description="\n".join(lines),
            color=0x3498DB,
        )
        await ctx.send(embed=embed)

    @commands.command(name="deletequote", aliases=["dq"])
    async def delete_quote(self, ctx, quote_id: int):
        """Delete a quote by ID. Only mods or the person who added it can delete."""
        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT added_by FROM quotes WHERE id=? AND guild_id=?",
                    (quote_id, ctx.guild.id),
                )
            ).fetchone()
            if not row:
                return await ctx.send("❌ Quote not found.")
            if row[0] != ctx.author.id and not ctx.author.guild_permissions.manage_messages:
                return await ctx.send("❌ You can only delete your own quotes.")
            await db.execute("DELETE FROM quotes WHERE id=?", (quote_id,))
            await db.commit()
        await ctx.send(f"🗑️ Quote #{quote_id} deleted.")

    # ── Who Said It ────────────────────────────────────────────────────────────
    @commands.command(name="whosaidit", aliases=["wsi"])
    async def who_said_it(self, ctx):
        """Start a 'Who Said It?' guessing game."""
        if ctx.guild.id in self._wsi_sessions:
            return await ctx.send("⏳ A 'Who Said It?' game is already running!")

        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT quoted_user_id, quote_text FROM quotes WHERE guild_id=? ORDER BY RANDOM() LIMIT 1",
                    (ctx.guild.id,),
                )
            ).fetchone()

        if not row:
            return await ctx.send("📭 Not enough quotes saved! Add some with `!quote @user <text>`")

        uid, text = row
        self._wsi_sessions[ctx.guild.id] = {
            "author_id": uid,
            "channel_id": ctx.channel.id,
        }

        embed = discord.Embed(
            title="🤔 Who Said It?",
            description=f'*"{text}"*',
            color=0xE74C3C,
        )
        embed.set_footer(text="Tag the person you think said this! You have 60 seconds.")
        await ctx.send(embed=embed)

        await asyncio.sleep(60)
        if ctx.guild.id in self._wsi_sessions:
            member = ctx.guild.get_member(uid)
            name = member.display_name if member else "Someone"
            await ctx.send(f"⏰ Time's up! It was **{name}**!")
            del self._wsi_sessions[ctx.guild.id]

    # ── Custom Response Management ─────────────────────────────────────────────
    @commands.command(name="addresponse", aliases=["ar"])
    @commands.has_permissions(manage_messages=True)
    async def add_response(self, ctx, *, args: str):
        """Add a custom auto-response. Usage: !addresponse trigger phrase | bot reply"""
        if "|" not in args:
            return await ctx.send("⚠️ Format: `!addresponse trigger | response`")
        trigger, response = [p.strip() for p in args.split("|", 1)]
        if not trigger or not response:
            return await ctx.send("⚠️ Both trigger and response are required.")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO custom_responses (guild_id, trigger_phrase, response) VALUES (?,?,?)",
                (ctx.guild.id, trigger.lower(), response),
            )
            await db.commit()
        await ctx.send(f"✅ I'll now reply to `{trigger}` with: *{response}*")

    @commands.command(name="listresponses", aliases=["lr"])
    async def list_responses(self, ctx):
        """List all custom responses."""
        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (
                await db.execute(
                    "SELECT id, trigger_phrase, response FROM custom_responses WHERE guild_id=?",
                    (ctx.guild.id,),
                )
            ).fetchall()

        if not rows:
            return await ctx.send("No custom responses set up yet.")

        lines = [f"`#{rid}` **{t}** → {r[:40]}" for rid, t, r in rows]
        embed = discord.Embed(
            title="🤖 Custom Responses",
            description="\n".join(lines),
            color=0x2ECC71,
        )
        await ctx.send(embed=embed)

    @commands.command(name="removeresponse", aliases=["rr"])
    @commands.has_permissions(manage_messages=True)
    async def remove_response(self, ctx, response_id: int):
        """Remove a custom response by ID."""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "DELETE FROM custom_responses WHERE id=? AND guild_id=?",
                (response_id, ctx.guild.id),
            )
            await db.commit()
        await ctx.send(f"🗑️ Response #{response_id} removed.")

    # ── Nickname Roulette ──────────────────────────────────────────────────────
    @commands.command(name="roulette")
    async def nickname_roulette(self, ctx):
        """Spin the nickname roulette — someone gets a silly nickname for the week!"""
        members = [m for m in ctx.guild.members if not m.bot and m != ctx.me]
        if not members:
            return await ctx.send("❌ Not enough members!")

        victim = random.choice(members)
        nickname = random.choice(SILLY_NICKNAMES)
        current_nick = victim.display_name

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                INSERT INTO nicknames (guild_id, user_id, original_nick, funny_nick, assigned_week)
                VALUES (?,?,?,?,?)
                ON CONFLICT (guild_id, user_id)
                DO UPDATE SET original_nick=?, funny_nick=?, assigned_week=?
                """,
                (
                    ctx.guild.id, victim.id, current_nick, nickname, date.today().isoformat(),
                    current_nick, nickname, date.today().isoformat(),
                ),
            )
            await db.commit()

        try:
            await victim.edit(nick=nickname)
            embed = discord.Embed(
                title="🎰 NICKNAME ROULETTE",
                description=f"The wheel lands on... **{victim.mention}**!",
                color=0xFF6B6B,
            )
            embed.add_field(name="New Nickname", value=f"**{nickname}**")
            embed.add_field(name="Was", value=current_nick)
            embed.set_footer(text="This nickname lasts until next roulette spin 🎲")
            await ctx.send(embed=embed)
        except discord.Forbidden:
            await ctx.send(
                f"🎰 The wheel landed on **{victim.mention}** who shall henceforth be known as **{nickname}**! "
                f"(I don't have permission to change their nickname, but we all know who they are now 👀)"
            )

    @commands.command(name="resetnick")
    @commands.has_permissions(manage_nicknames=True)
    async def reset_nick(self, ctx, member: discord.Member):
        """Reset a member's nickname to their original."""
        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT original_nick FROM nicknames WHERE guild_id=? AND user_id=?",
                    (ctx.guild.id, member.id),
                )
            ).fetchone()

        original = row[0] if row else None
        try:
            await member.edit(nick=original)
            await ctx.send(f"✅ Reset **{member.display_name}**'s nickname.")
        except discord.Forbidden:
            await ctx.send("❌ I don't have permission to change that nickname.")

    # ── Weekly auto-roulette task ──────────────────────────────────────────────
    @tasks.loop(hours=168)  # Once a week
    async def nickname_roulette_task(self):
        """Auto-run nickname roulette weekly in all guilds."""
        for guild in self.bot.guilds:
            async with aiosqlite.connect(DB_PATH) as db:
                config = await (
                    await db.execute(
                        "SELECT announcement_channel_id FROM guild_config WHERE guild_id=?",
                        (guild.id,),
                    )
                ).fetchone()

            if not config or not config[0]:
                continue

            channel = guild.get_channel(config[0])
            if not channel:
                continue

            members = [m for m in guild.members if not m.bot]
            if not members:
                continue

            victim = random.choice(members)
            nickname = random.choice(SILLY_NICKNAMES)

            try:
                await victim.edit(nick=nickname)
            except discord.Forbidden:
                pass

            await channel.send(
                f"🎰 **Weekly Nickname Roulette!** This week's unlucky winner is {victim.mention}, "
                f"now known as **{nickname}**! 🎲"
            )

    @nickname_roulette_task.before_loop
    async def before_roulette(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Jokes(bot))
