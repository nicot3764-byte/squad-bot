import discord
from discord.ext import commands
import aiosqlite
from database import DB_PATH
from datetime import date, datetime, timedelta


def get_week_start() -> str:
    today = date.today()
    return (today - timedelta(days=today.weekday())).isoformat()


class Stats(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # guild_id → {user_id: datetime}
        self._voice_joins: dict[int, dict[int, datetime]] = {}
        # guild_id → {user_id: (game, start, participants)}
        self._active_games: dict[int, dict[int, dict]] = {}

    # ── Streak & Activity Tracking ─────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        gid = message.guild.id
        uid = message.author.id
        week = get_week_start()

        async with aiosqlite.connect(DB_PATH) as db:
            # Activity counter
            await db.execute(
                """
                INSERT INTO activity (guild_id, user_id, week_start, messages_count)
                VALUES (?, ?, ?, 1)
                ON CONFLICT (guild_id, user_id, week_start)
                DO UPDATE SET messages_count = messages_count + 1
                """,
                (gid, uid, week),
            )
            # Streak update
            row = await (
                await db.execute(
                    "SELECT current_streak, longest_streak, last_seen FROM streaks WHERE guild_id=? AND user_id=?",
                    (gid, uid),
                )
            ).fetchone()
            today = date.today().isoformat()
            if row is None:
                await db.execute(
                    "INSERT INTO streaks (guild_id, user_id, current_streak, longest_streak, last_seen) VALUES (?,?,1,1,?)",
                    (gid, uid, today),
                )
            else:
                cur, longest, last = row
                last_date = date.fromisoformat(last)
                delta = (date.today() - last_date).days
                if delta == 0:
                    pass  # Same day, no update
                elif delta == 1:
                    new_streak = cur + 1
                    new_longest = max(longest, new_streak)
                    await db.execute(
                        "UPDATE streaks SET current_streak=?, longest_streak=?, last_seen=? WHERE guild_id=? AND user_id=?",
                        (new_streak, new_longest, today, gid, uid),
                    )
                else:
                    await db.execute(
                        "UPDATE streaks SET current_streak=1, last_seen=? WHERE guild_id=? AND user_id=?",
                        (today, gid, uid),
                    )
            await db.commit()

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.bot:
            return
        gid = member.guild.id
        uid = member.id

        if not before.channel and after.channel:
            # Joined voice
            self._voice_joins.setdefault(gid, {})[uid] = datetime.utcnow()

        elif before.channel and not after.channel:
            # Left voice
            joins = self._voice_joins.get(gid, {})
            if uid in joins:
                duration = (datetime.utcnow() - joins.pop(uid)).seconds // 60
                week = get_week_start()
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        """
                        INSERT INTO activity (guild_id, user_id, week_start, voice_minutes)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT (guild_id, user_id, week_start)
                        DO UPDATE SET voice_minutes = voice_minutes + ?
                        """,
                        (gid, uid, week, duration, duration),
                    )
                    await db.commit()

    # ── Gaming Session Commands ────────────────────────────────────────────────
    @commands.command(name="startgame")
    async def startgame(self, ctx, *, game: str):
        """Start a gaming session. Usage: !startgame Valorant"""
        gid = ctx.guild.id
        uid = ctx.author.id

        # Auto-detect voice channel members as participants
        participants = []
        if ctx.author.voice:
            participants = [
                m.id for m in ctx.author.voice.channel.members if not m.bot
            ]

        self._active_games.setdefault(gid, {})[uid] = {
            "game": game,
            "start": datetime.utcnow(),
            "participants": participants,
        }

        names = ""
        if len(participants) > 1:
            mentions = [ctx.guild.get_member(i).display_name for i in participants if ctx.guild.get_member(i)]
            names = f" with {', '.join(mentions)}"

        embed = discord.Embed(
            title="🎮 Gaming Session Started",
            description=f"**{game}**{names}",
            color=0x57F287,
        )
        embed.set_footer(text="Use !endgame when you're done • !win or !loss to log results")
        await ctx.send(embed=embed)

    @commands.command(name="endgame")
    async def endgame(self, ctx):
        """End your active gaming session."""
        gid = ctx.guild.id
        uid = ctx.author.id

        if gid not in self._active_games or uid not in self._active_games[gid]:
            return await ctx.send("❌ No active session found. Use `!startgame <game>` first.")

        session = self._active_games[gid].pop(uid)
        duration = datetime.utcnow() - session["start"]
        minutes = int(duration.total_seconds() // 60)
        hours, mins = divmod(minutes, 60)
        time_str = f"{hours}h {mins}m" if hours else f"{mins}m"

        participants_str = ",".join(str(i) for i in session["participants"])

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO gaming_sessions (guild_id, host_id, game_name, end_time, participants) VALUES (?,?,?,CURRENT_TIMESTAMP,?)",
                (gid, uid, session["game"], participants_str),
            )
            await db.commit()

        embed = discord.Embed(
            title="🏁 Gaming Session Ended",
            description=f"**{session['game']}** — {time_str}",
            color=0xFEE75C,
        )
        if len(session["participants"]) > 1:
            names = [
                ctx.guild.get_member(i).display_name
                for i in session["participants"]
                if ctx.guild.get_member(i)
            ]
            embed.add_field(name="Players", value=", ".join(names))
        await ctx.send(embed=embed)

    # ── Win / Loss ─────────────────────────────────────────────────────────────
    async def _log_wl(self, ctx, result: str, game: str = None):
        gid = ctx.guild.id
        uid = ctx.author.id

        # Use active game if no game specified
        if not game:
            session = self._active_games.get(gid, {}).get(uid)
            game = session["game"] if session else "General"

        col = "wins" if result == "win" else "losses"
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                f"""
                INSERT INTO win_loss (guild_id, user_id, game_name, {col})
                VALUES (?, ?, ?, 1)
                ON CONFLICT (guild_id, user_id, game_name)
                DO UPDATE SET {col} = {col} + 1
                """,
                (gid, uid, game),
            )
            row = await (
                await db.execute(
                    "SELECT wins, losses FROM win_loss WHERE guild_id=? AND user_id=? AND game_name=?",
                    (gid, uid, game),
                )
            ).fetchone()
            await db.commit()

        wins, losses = row or (0, 0)
        emoji = "🏆" if result == "win" else "💀"
        total = wins + losses
        wr = f"{wins/total*100:.0f}%" if total else "N/A"
        await ctx.send(
            f"{emoji} Logged **{result.upper()}** for {game}! "
            f"Record: {wins}W/{losses}L ({wr} WR)"
        )

    @commands.command(name="win")
    async def win(self, ctx, *, game: str = None):
        """Log a win. Usage: !win [game name]"""
        await self._log_wl(ctx, "win", game)

    @commands.command(name="loss")
    async def loss(self, ctx, *, game: str = None):
        """Log a loss. Usage: !loss [game name]"""
        await self._log_wl(ctx, "loss", game)

    # ── Leaderboards ───────────────────────────────────────────────────────────
    @commands.command(name="leaderboard", aliases=["lb"])
    async def leaderboard(self, ctx):
        """Show the weekly activity leaderboard."""
        week = get_week_start()
        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (
                await db.execute(
                    """
                    SELECT user_id, messages_count, voice_minutes
                    FROM activity
                    WHERE guild_id=? AND week_start=?
                    ORDER BY (messages_count + voice_minutes) DESC
                    LIMIT 10
                    """,
                    (ctx.guild.id, week),
                )
            ).fetchall()

        if not rows:
            return await ctx.send("📊 No activity data yet this week!")

        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = []
        for i, (uid, msgs, voice) in enumerate(rows):
            member = ctx.guild.get_member(uid)
            name = member.display_name if member else f"User {uid}"
            lines.append(
                f"{medals[i]} **{name}** — {msgs} msgs · {voice} voice mins"
            )

        embed = discord.Embed(
            title=f"📊 Weekly Activity Leaderboard",
            description="\n".join(lines),
            color=0xF1C40F,
        )
        embed.set_footer(text=f"Week of {week}")
        await ctx.send(embed=embed)

    @commands.command(name="wl")
    async def wl(self, ctx, member: discord.Member = None, *, game: str = None):
        """Show win/loss stats. Usage: !wl [@user] [game]"""
        target = member or ctx.author
        gid = ctx.guild.id

        async with aiosqlite.connect(DB_PATH) as db:
            if game:
                rows = await (
                    await db.execute(
                        "SELECT game_name, wins, losses FROM win_loss WHERE guild_id=? AND user_id=? AND game_name LIKE ?",
                        (gid, target.id, f"%{game}%"),
                    )
                ).fetchall()
            else:
                rows = await (
                    await db.execute(
                        "SELECT game_name, wins, losses FROM win_loss WHERE guild_id=? AND user_id=? ORDER BY (wins+losses) DESC",
                        (gid, target.id),
                    )
                ).fetchall()

        if not rows:
            return await ctx.send(f"No records found for **{target.display_name}**.")

        embed = discord.Embed(
            title=f"🎮 {target.display_name}'s Win/Loss Record",
            color=0xE74C3C,
        )
        for game_name, wins, losses in rows:
            total = wins + losses
            wr = f"{wins/total*100:.0f}%" if total else "N/A"
            embed.add_field(
                name=game_name,
                value=f"🏆 {wins}W / 💀 {losses}L — {wr} WR",
                inline=True,
            )
        await ctx.send(embed=embed)

    @commands.command(name="stats")
    async def stats(self, ctx, member: discord.Member = None):
        """View a member's full stats."""
        target = member or ctx.author
        gid = ctx.guild.id
        week = get_week_start()

        async with aiosqlite.connect(DB_PATH) as db:
            act = await (
                await db.execute(
                    "SELECT messages_count, voice_minutes FROM activity WHERE guild_id=? AND user_id=? AND week_start=?",
                    (gid, target.id, week),
                )
            ).fetchone()
            streak = await (
                await db.execute(
                    "SELECT current_streak, longest_streak FROM streaks WHERE guild_id=? AND user_id=?",
                    (gid, target.id),
                )
            ).fetchone()
            total_study = await (
                await db.execute(
                    "SELECT SUM(duration_minutes) FROM study_sessions WHERE guild_id=? AND user_id=? AND completed=1",
                    (gid, target.id),
                )
            ).fetchone()

        msgs, voice = act or (0, 0)
        cur_streak, long_streak = streak or (0, 0)
        study_mins = total_study[0] or 0
        study_h = study_mins // 60

        embed = discord.Embed(
            title=f"📊 {target.display_name}'s Stats",
            color=target.color,
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="💬 Messages (this week)", value=str(msgs))
        embed.add_field(name="🎙️ Voice Time (this week)", value=f"{voice} min")
        embed.add_field(name="🔥 Current Streak", value=f"{cur_streak} days")
        embed.add_field(name="⚡ Longest Streak", value=f"{long_streak} days")
        embed.add_field(name="📚 Total Study Time", value=f"{study_h}h {study_mins % 60}m")
        await ctx.send(embed=embed)

    @commands.command(name="streaks")
    async def streaks_lb(self, ctx):
        """Show the server streak leaderboard."""
        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (
                await db.execute(
                    "SELECT user_id, current_streak, longest_streak FROM streaks WHERE guild_id=? ORDER BY current_streak DESC LIMIT 10",
                    (ctx.guild.id,),
                )
            ).fetchall()
        if not rows:
            return await ctx.send("No streak data yet!")
        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = []
        for i, (uid, cur, lng) in enumerate(rows):
            m = ctx.guild.get_member(uid)
            name = m.display_name if m else f"User {uid}"
            lines.append(f"{medals[i]} **{name}** — 🔥 {cur} days (best: {lng})")
        embed = discord.Embed(title="🔥 Daily Streak Leaderboard", description="\n".join(lines), color=0xFF6B35)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Stats(bot))
