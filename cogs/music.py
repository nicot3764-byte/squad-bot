import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import yt_dlp
import os
from collections import deque

# ─── yt-dlp config ────────────────────────────────────────────────────────────
YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "outtmpl": "%(extractor)s-%(id)s-%(title)s.%(ext)s",
    "restrictfilenames": True,
    "noplaylist": True,
    "nocheckcertificate": True,
    "ignoreerrors": False,
    "logtostderr": False,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
}

FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}

# ─── Mood playlists ─────────────────────────────────────────────────────────
VIBES = {
    "chill": [
        "lofi hip hop radio beats to relax",
        "chill vibes playlist 2024",
        "peaceful acoustic music",
    ],
    "hype": [
        "hype gaming music mix",
        "pump up workout music 2024",
        "high energy EDM mix",
    ],
    "focus": [
        "deep focus study music",
        "binaural beats focus concentration",
        "classical music for studying",
    ],
}

SILLY_NICKNAMES = [
    "Lord Snugglepaws", "Baron Von Derp", "Sir Yeets-a-Lot", "Princess Chaos",
    "Duke of Doomscrolling", "Captain Bedhead", "Countess Cringe", "The Eternal AFK",
    "Goblin Mode Activated", "Certified Gremlin", "Nap Champion", "Professional Lurker",
]


# ─── Audio Source ─────────────────────────────────────────────────────────────
class YTDLSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)
        self.data = data
        self.title = data.get("title", "Unknown")
        self.url = data.get("webpage_url", "")
        self.thumbnail = data.get("thumbnail", "")
        self.duration = data.get("duration", 0)
        self.uploader = data.get("uploader", "Unknown")

    @classmethod
    async def from_query(cls, query: str, *, loop=None, stream=True):
        loop = loop or asyncio.get_event_loop()
        ytdl = yt_dlp.YoutubeDL(YTDL_OPTIONS)
        data = await loop.run_in_executor(
            None, lambda: ytdl.extract_info(query, download=not stream)
        )
        if "entries" in data:
            data = data["entries"][0]
        filename = data["url"] if stream else ytdl.prepare_filename(data)
        return cls(discord.FFmpegPCMAudio(filename, **FFMPEG_OPTIONS), data=data)


# ─── Per-guild queue state ─────────────────────────────────────────────────────
class GuildMusicState:
    def __init__(self):
        self.queue: deque = deque()
        self.current: YTDLSource | None = None
        self.now_playing_msg: discord.Message | None = None
        self.votes_skip: set = set()
        self.votes_keep: set = set()
        self.loop = False
        self.volume = 0.5


# ─── Cog ──────────────────────────────────────────────────────────────────────
class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.states: dict[int, GuildMusicState] = {}

    def get_state(self, guild_id: int) -> GuildMusicState:
        if guild_id not in self.states:
            self.states[guild_id] = GuildMusicState()
        return self.states[guild_id]

    # ── Helpers ────────────────────────────────────────────────────────────────
    def format_duration(self, seconds: int) -> str:
        if not seconds:
            return "?:??"
        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"

    async def ensure_voice(self, ctx) -> bool:
        if not ctx.author.voice:
            await ctx.send("❌ You need to be in a voice channel!")
            return False
        if not ctx.voice_client:
            await ctx.author.voice.channel.connect()
        return True

    async def play_next(self, ctx):
        state = self.get_state(ctx.guild.id)
        if not state.queue:
            await ctx.send("✅ Queue finished! Use `!play` to add more songs.")
            state.current = None
            return

        source = state.queue.popleft()
        state.current = source
        state.votes_skip.clear()
        state.votes_keep.clear()

        ctx.voice_client.play(
            source,
            after=lambda e: asyncio.run_coroutine_threadsafe(
                self.play_next(ctx), self.bot.loop
            ),
        )
        source.volume = state.volume

        embed = self._now_playing_embed(source, len(state.queue))
        msg = await ctx.send(embed=embed)
        state.now_playing_msg = msg
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")

    def _now_playing_embed(self, source: YTDLSource, queue_len: int) -> discord.Embed:
        embed = discord.Embed(
            title="🎵 Now Playing",
            description=f"**[{source.title}]({source.url})**",
            color=0x1DB954,
        )
        embed.add_field(name="Duration", value=self.format_duration(source.duration))
        embed.add_field(name="Uploader", value=source.uploader)
        embed.add_field(name="Up Next", value=f"{queue_len} song(s) in queue")
        if source.thumbnail:
            embed.set_thumbnail(url=source.thumbnail)
        embed.set_footer(text="React 👍 to keep • 👎 to skip (majority rules)")
        return embed

    # ── Vote handling ──────────────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_reaction_add(self, reaction, user):
        if user.bot:
            return
        guild = reaction.message.guild
        if not guild:
            return
        state = self.get_state(guild.id)
        if (
            state.now_playing_msg
            and reaction.message.id == state.now_playing_msg.id
        ):
            vc = guild.voice_client
            if not vc or not vc.is_playing():
                return
            listeners = [m for m in vc.channel.members if not m.bot]
            needed = max(1, len(listeners) // 2)

            if str(reaction.emoji) == "👎":
                state.votes_skip.add(user.id)
            elif str(reaction.emoji) == "👍":
                state.votes_keep.add(user.id)

            if len(state.votes_skip) >= needed:
                await reaction.message.channel.send(
                    f"⏭️ Vote passed ({len(state.votes_skip)}/{needed}) — skipping!"
                )
                vc.stop()

    # ── Commands ───────────────────────────────────────────────────────────────
    @commands.command(name="play", aliases=["p"])
    async def play(self, ctx, *, query: str):
        """Play a song from YouTube or Spotify URL."""
        if not await self.ensure_voice(ctx):
            return

        # Spotify link → extract track name and search YouTube
        if "open.spotify.com/track" in query:
            try:
                import spotipy
                from spotipy.oauth2 import SpotifyClientCredentials

                sp = spotipy.Spotify(
                    auth_manager=SpotifyClientCredentials(
                        client_id=os.getenv("SPOTIFY_CLIENT_ID"),
                        client_secret=os.getenv("SPOTIFY_CLIENT_SECRET"),
                    )
                )
                track_id = query.split("/track/")[1].split("?")[0]
                track = sp.track(track_id)
                artists = ", ".join(a["name"] for a in track["artists"])
                query = f"{track['name']} {artists} official audio"
                await ctx.send(f"🎧 Spotify → searching YouTube for **{query}**")
            except Exception as e:
                await ctx.send(f"⚠️ Spotify lookup failed, searching directly: {e}")

        async with ctx.typing():
            try:
                source = await YTDLSource.from_query(query, loop=self.bot.loop)
            except Exception as e:
                return await ctx.send(f"❌ Could not fetch audio: {e}")

        state = self.get_state(ctx.guild.id)
        vc = ctx.voice_client

        if vc.is_playing() or vc.is_paused():
            state.queue.append(source)
            embed = discord.Embed(
                title="➕ Added to Queue",
                description=f"**{source.title}**",
                color=0x7289DA,
            )
            embed.add_field(name="Position", value=f"#{len(state.queue)}")
            embed.add_field(name="Duration", value=self.format_duration(source.duration))
            await ctx.send(embed=embed)
        else:
            state.queue.appendleft(source)
            await self.play_next(ctx)

    @commands.command(name="queue", aliases=["q"])
    async def queue_cmd(self, ctx):
        """Show the current queue."""
        state = self.get_state(ctx.guild.id)
        if not state.current and not state.queue:
            return await ctx.send("📭 Queue is empty. Use `!play` to add songs!")

        embed = discord.Embed(title="🎵 Music Queue", color=0x7289DA)
        if state.current:
            embed.add_field(
                name="▶️ Now Playing",
                value=f"**{state.current.title}** ({self.format_duration(state.current.duration)})",
                inline=False,
            )
        if state.queue:
            lines = [
                f"`{i+1}.` {s.title} ({self.format_duration(s.duration)})"
                for i, s in enumerate(list(state.queue)[:10])
            ]
            embed.add_field(name="📋 Up Next", value="\n".join(lines), inline=False)
            if len(state.queue) > 10:
                embed.set_footer(text=f"...and {len(state.queue)-10} more")
        await ctx.send(embed=embed)

    @commands.command(name="skip", aliases=["s"])
    async def skip(self, ctx):
        """Vote to skip the current song."""
        vc = ctx.voice_client
        if not vc or not vc.is_playing():
            return await ctx.send("❌ Nothing is playing!")
        state = self.get_state(ctx.guild.id)
        listeners = [m for m in vc.channel.members if not m.bot]
        needed = max(1, len(listeners) // 2)
        state.votes_skip.add(ctx.author.id)
        if len(state.votes_skip) >= needed:
            await ctx.send(f"⏭️ Skipping! ({len(state.votes_skip)}/{needed} votes)")
            vc.stop()
        else:
            await ctx.send(
                f"🗳️ Skip vote: {len(state.votes_skip)}/{needed} needed. React 👎 on the now-playing message!"
            )

    @commands.command(name="pause")
    async def pause(self, ctx):
        """Pause playback."""
        if ctx.voice_client and ctx.voice_client.is_playing():
            ctx.voice_client.pause()
            await ctx.send("⏸️ Paused.")
        else:
            await ctx.send("❌ Nothing to pause.")

    @commands.command(name="resume")
    async def resume(self, ctx):
        """Resume playback."""
        if ctx.voice_client and ctx.voice_client.is_paused():
            ctx.voice_client.resume()
            await ctx.send("▶️ Resumed.")
        else:
            await ctx.send("❌ Nothing to resume.")

    @commands.command(name="stop")
    async def stop(self, ctx):
        """Stop music and clear queue."""
        state = self.get_state(ctx.guild.id)
        state.queue.clear()
        state.current = None
        if ctx.voice_client:
            await ctx.voice_client.disconnect()
        await ctx.send("⏹️ Stopped and cleared the queue. Bye! 👋")

    @commands.command(name="volume", aliases=["vol"])
    async def volume(self, ctx, vol: int):
        """Set volume (0–100)."""
        if not 0 <= vol <= 100:
            return await ctx.send("❌ Volume must be 0–100.")
        state = self.get_state(ctx.guild.id)
        state.volume = vol / 100
        if ctx.voice_client and ctx.voice_client.source:
            ctx.voice_client.source.volume = state.volume
        await ctx.send(f"🔊 Volume set to **{vol}%**")

    @commands.command(name="nowplaying", aliases=["np"])
    async def nowplaying(self, ctx):
        """Show what's currently playing."""
        state = self.get_state(ctx.guild.id)
        if not state.current:
            return await ctx.send("❌ Nothing is playing right now.")
        await ctx.send(embed=self._now_playing_embed(state.current, len(state.queue)))

    # ── /vibes slash command ───────────────────────────────────────────────────
    @app_commands.command(name="vibes", description="Auto-play a playlist based on mood")
    @app_commands.describe(mood="Pick the vibe: chill, hype, or focus")
    @app_commands.choices(
        mood=[
            app_commands.Choice(name="🌙 Chill", value="chill"),
            app_commands.Choice(name="🔥 Hype", value="hype"),
            app_commands.Choice(name="📖 Focus", value="focus"),
        ]
    )
    async def vibes(self, interaction: discord.Interaction, mood: str):
        if not interaction.user.voice:
            return await interaction.response.send_message(
                "❌ You need to be in a voice channel!", ephemeral=True
            )
        await interaction.response.defer()
        vc = interaction.guild.voice_client
        if not vc:
            vc = await interaction.user.voice.channel.connect()

        state = self.get_state(interaction.guild.id)
        state.queue.clear()
        if vc.is_playing():
            vc.stop()

        searches = VIBES[mood]
        emoji = {"chill": "🌙", "hype": "🔥", "focus": "📖"}[mood]
        await interaction.followup.send(
            f"{emoji} Loading **{mood.upper()}** vibes... hang tight! 🎵"
        )

        ctx_channel = interaction.channel

        # Create a fake ctx-like object for play_next
        class FakeCtx:
            guild = interaction.guild
            voice_client = vc
            channel = ctx_channel

            async def send(self, *args, **kwargs):
                return await ctx_channel.send(*args, **kwargs)

            async def typing(self):
                class CM:
                    async def __aenter__(self_):
                        pass
                    async def __aexit__(self_, *a):
                        pass
                return CM()

        fake_ctx = FakeCtx()

        for query in searches:
            try:
                source = await YTDLSource.from_query(query, loop=self.bot.loop)
                state.queue.append(source)
            except Exception:
                pass

        if state.queue:
            await self.play_next(fake_ctx)
        else:
            await interaction.followup.send("❌ Couldn't load any tracks. Try again!")


async def setup(bot):
    await bot.add_cog(Music(bot))
