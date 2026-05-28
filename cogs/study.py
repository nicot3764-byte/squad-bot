import discord
from discord.ext import commands
import aiosqlite
import asyncio
from database import DB_PATH
from datetime import date, timedelta


class ActiveSession:
    def __init__(self, guild_id, user_id, channel, duration):
        self.guild_id = guild_id
        self.user_id = user_id
        self.channel = channel
        self.duration = duration
        self.task = None


class Study(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # key: (guild_id, user_id) → ActiveSession
        self._sessions: dict[tuple, ActiveSession] = {}
        # key: (guild_id, user_id) → pomodoro task
        self._pomodoros: dict[tuple, asyncio.Task] = {}

    # ── Study Timer ────────────────────────────────────────────────────────────
    @commands.command(name="study")
    async def study(self, ctx, minutes: int):
        """Start a study session with a timer. Usage: !study 60"""
        key = (ctx.guild.id, ctx.author.id)
        if key in self._sessions:
            return await ctx.send("⏳ You already have an active study session! Use `!endstudy` to stop it.")
        if minutes < 1 or minutes > 480:
            return await ctx.send("❌ Please set a time between 1 and 480 minutes.")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO study_sessions (guild_id, user_id, duration_minutes) VALUES (?,?,?)",
                (ctx.guild.id, ctx.author.id, minutes),
            )
            await db.commit()

        session = ActiveSession(ctx.guild.id, ctx.author.id, ctx.channel, minutes)
        self._sessions[key] = session

        embed = discord.Embed(
            title="📚 Study Session Started!",
            description=f"**{ctx.author.display_name}** is studying for **{minutes} minutes**",
            color=0x3498DB,
        )
        embed.set_footer(text="Put your phone down and get to work! 💪")
        await ctx.send(embed=embed)

        session.task = asyncio.create_task(self._run_study_timer(ctx, session, minutes))

    async def _run_study_timer(self, ctx, session, minutes):
        key = (session.guild_id, session.user_id)
        try:
            # 5-minute break warning at halfway (if session > 20 mins)
            if minutes >= 20:
                halfway = minutes // 2
                await asyncio.sleep(halfway * 60)
                await session.channel.send(
                    f"⏰ **Halfway check-in!** {ctx.author.mention} — {halfway} minutes down, {minutes - halfway} to go! 💪"
                )
                await asyncio.sleep((minutes - halfway) * 60)
            else:
                await asyncio.sleep(minutes * 60)

            # Session complete
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """
                    UPDATE study_sessions SET completed=1
                    WHERE guild_id=? AND user_id=? AND completed=0
                    ORDER BY id DESC LIMIT 1
                    """,
                    (session.guild_id, session.user_id),
                )
                await db.commit()

            embed = discord.Embed(
                title="✅ Study Session Complete!",
                description=f"Great work, {ctx.author.mention}! You studied for **{minutes} minutes**. 🎉",
                color=0x2ECC71,
            )
            embed.set_footer(text="Take a 5-min break — you earned it!")
            await session.channel.send(embed=embed)

        except asyncio.CancelledError:
            pass
        finally:
            self._sessions.pop(key, None)

    @commands.command(name="endstudy")
    async def end_study(self, ctx):
        """End your study session early."""
        key = (ctx.guild.id, ctx.author.id)
        if key not in self._sessions:
            return await ctx.send("❌ No active study session found.")
        session = self._sessions[key]
        if session.task:
            session.task.cancel()
        self._sessions.pop(key, None)
        await ctx.send(f"📚 Study session ended early for **{ctx.author.display_name}**. Good effort!")

    # ── Pomodoro Mode ──────────────────────────────────────────────────────────
    @commands.command(name="pomodoro", aliases=["pomo"])
    async def pomodoro(self, ctx, work_min: int = 25, break_min: int = 5):
        """Start Pomodoro cycles. Usage: !pomodoro [work_mins] [break_mins]"""
        key = (ctx.guild.id, ctx.author.id)
        if key in self._pomodoros:
            return await ctx.send("🍅 You already have a Pomodoro running! Use `!stoppomodoro` to cancel.")

        embed = discord.Embed(
            title="🍅 Pomodoro Started!",
            description=(
                f"{ctx.author.mention} is doing **{work_min}min work / {break_min}min break** cycles.\n"
                f"Use `!stoppomodoro` to stop at any time."
            ),
            color=0xE74C3C,
        )
        await ctx.send(embed=embed)
        task = asyncio.create_task(
            self._run_pomodoro(ctx, key, work_min, break_min)
        )
        self._pomodoros[key] = task

    async def _run_pomodoro(self, ctx, key, work_min, break_min):
        cycle = 1
        total_work = 0
        try:
            while True:
                # Work phase
                await ctx.send(
                    f"🍅 **Pomodoro #{cycle}** — Work time! {ctx.author.mention} has **{work_min} minutes**. Focus up! 🎯"
                )
                await asyncio.sleep(work_min * 60)
                total_work += work_min

                # Log study time every cycle
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "INSERT INTO study_sessions (guild_id, user_id, duration_minutes, completed) VALUES (?,?,?,1)",
                        (ctx.guild.id, ctx.author.id, work_min),
                    )
                    await db.commit()

                # Long break every 4 cycles
                if cycle % 4 == 0:
                    long_break = break_min * 3
                    await ctx.send(
                        f"☕ **Long Break!** {ctx.author.mention} — You've done 4 cycles ({total_work} mins)! "
                        f"Take **{long_break} minutes**. You've earned it! 🏆"
                    )
                    await asyncio.sleep(long_break * 60)
                else:
                    await ctx.send(
                        f"⏸️ **Short Break!** {ctx.author.mention} — Take **{break_min} minutes**. Stretch, breathe, hydrate! 💧"
                    )
                    await asyncio.sleep(break_min * 60)

                cycle += 1

        except asyncio.CancelledError:
            await ctx.send(
                f"🛑 Pomodoro stopped for {ctx.author.mention}. Total focus time: **{total_work} minutes** across {cycle-1} cycle(s)! 🎉"
            )
        finally:
            self._pomodoros.pop(key, None)

    @commands.command(name="stoppomodoro", aliases=["stoppomo"])
    async def stop_pomodoro(self, ctx):
        """Stop your Pomodoro session."""
        key = (ctx.guild.id, ctx.author.id)
        if key not in self._pomodoros:
            return await ctx.send("❌ No active Pomodoro session found.")
        self._pomodoros[key].cancel()

    # ── Goal Setting ───────────────────────────────────────────────────────────
    @commands.command(name="goal")
    async def set_goal(self, ctx, *, text: str):
        """Set a study goal for today. Usage: !goal Finish chapter 5 of chemistry"""
        async with aiosqlite.connect(DB_PATH) as db:
            # Check if they already have a goal today
            existing = await (
                await db.execute(
                    "SELECT id FROM study_goals WHERE guild_id=? AND user_id=? AND date=CURRENT_DATE",
                    (ctx.guild.id, ctx.author.id),
                )
            ).fetchone()
            if existing:
                await db.execute(
                    "UPDATE study_goals SET goal_text=?, completed=0 WHERE id=?",
                    (text, existing[0]),
                )
            else:
                await db.execute(
                    "INSERT INTO study_goals (guild_id, user_id, goal_text) VALUES (?,?,?)",
                    (ctx.guild.id, ctx.author.id, text),
                )
            await db.commit()

        embed = discord.Embed(
            title="🎯 Goal Set!",
            description=f"**{ctx.author.display_name}** wants to: *{text}*",
            color=0xF39C12,
        )
        embed.set_footer(text="I'll check in with you later! Use !goalcheck to mark it done.")
        await ctx.send(embed=embed)

        # Schedule check-in after 4 hours
        self.bot.loop.create_task(self._goal_checkin(ctx, text))

    async def _goal_checkin(self, ctx, goal_text):
        await asyncio.sleep(4 * 3600)
        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT completed FROM study_goals WHERE guild_id=? AND user_id=? AND goal_text=? AND date=CURRENT_DATE",
                    (ctx.guild.id, ctx.author.id, goal_text),
                )
            ).fetchone()
        if row and not row[0]:
            await ctx.send(
                f"📋 Hey {ctx.author.mention}! Just checking in — did you manage to **{goal_text}**? "
                f"Use `!goalcheck` to mark it done! ✅"
            )

    @commands.command(name="goalcheck", aliases=["gc"])
    async def goal_check(self, ctx):
        """Mark today's goal as completed."""
        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT id, goal_text FROM study_goals WHERE guild_id=? AND user_id=? AND date=CURRENT_DATE",
                    (ctx.guild.id, ctx.author.id),
                )
            ).fetchone()
            if not row:
                return await ctx.send("❌ No goal set for today! Use `!goal <text>` to set one.")
            await db.execute(
                "UPDATE study_goals SET completed=1 WHERE id=?", (row[0],)
            )
            await db.commit()

        await ctx.send(
            f"✅ **Goal completed!** {ctx.author.mention} finished: *{row[1]}* 🎉 Proud of you!"
        )

    @commands.command(name="mygoal")
    async def my_goal(self, ctx):
        """Check today's goal status."""
        async with aiosqlite.connect(DB_PATH) as db:
            row = await (
                await db.execute(
                    "SELECT goal_text, completed FROM study_goals WHERE guild_id=? AND user_id=? AND date=CURRENT_DATE",
                    (ctx.guild.id, ctx.author.id),
                )
            ).fetchone()

        if not row:
            return await ctx.send("No goal set for today. Use `!goal <text>` to set one!")

        text, done = row
        status = "✅ Completed!" if done else "⏳ In progress..."
        embed = discord.Embed(title=f"🎯 Today's Goal — {status}", description=text, color=0x27AE60 if done else 0xF39C12)
        await ctx.send(embed=embed)

    @commands.command(name="goals")
    async def goals_summary(self, ctx):
        """View today's goals for the whole server."""
        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (
                await db.execute(
                    "SELECT user_id, goal_text, completed FROM study_goals WHERE guild_id=? AND date=CURRENT_DATE",
                    (ctx.guild.id,),
                )
            ).fetchall()

        if not rows:
            return await ctx.send("No goals set today!")

        lines = []
        for uid, text, done in rows:
            m = ctx.guild.get_member(uid)
            name = m.display_name if m else f"User {uid}"
            icon = "✅" if done else "⏳"
            lines.append(f"{icon} **{name}**: {text[:60]}")

        embed = discord.Embed(
            title=f"🎯 Today's Goals — {date.today().isoformat()}",
            description="\n".join(lines),
            color=0x3498DB,
        )
        await ctx.send(embed=embed)

    # ── Study Leaderboard ──────────────────────────────────────────────────────
    @commands.command(name="studyleaderboard", aliases=["studylb", "slb"])
    async def study_leaderboard(self, ctx, period: str = "week"):
        """Show study time leaderboard. Usage: !studylb [week|month|all]"""
        gid = ctx.guild.id

        async with aiosqlite.connect(DB_PATH) as db:
            if period == "week":
                cutoff = (date.today() - timedelta(days=7)).isoformat()
                where = f"AND start_time >= '{cutoff}'"
                title = "📚 Study Leaderboard — This Week"
            elif period == "month":
                cutoff = (date.today() - timedelta(days=30)).isoformat()
                where = f"AND start_time >= '{cutoff}'"
                title = "📚 Study Leaderboard — This Month"
            else:
                where = ""
                title = "📚 Study Leaderboard — All Time"

            rows = await (
                await db.execute(
                    f"""
                    SELECT user_id, SUM(duration_minutes) as total
                    FROM study_sessions
                    WHERE guild_id=? AND completed=1 {where}
                    GROUP BY user_id
                    ORDER BY total DESC
                    LIMIT 10
                    """,
                    (gid,),
                )
            ).fetchall()

        if not rows:
            return await ctx.send("📭 No study sessions logged yet!")

        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = []
        for i, (uid, total) in enumerate(rows):
            m = ctx.guild.get_member(uid)
            name = m.display_name if m else f"User {uid}"
            h, mins = divmod(total, 60)
            time_str = f"{h}h {mins}m" if h else f"{mins}m"
            lines.append(f"{medals[i]} **{name}** — {time_str}")

        embed = discord.Embed(title=title, description="\n".join(lines), color=0x9B59B6)
        embed.set_footer(text="Use !study <minutes> to log sessions • !pomodoro for focus cycles")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Study(bot))
