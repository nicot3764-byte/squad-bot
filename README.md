# 🤖 Squad Bot

A full-featured Discord bot for your friend group — music, stats, inside jokes, study tools, and more.

---

## ✨ Features

### 🎵 Music
| Command | What it does |
|---|---|
| `!play <url or search>` | Play from YouTube search or URL, or paste a Spotify track link |
| `!queue` / `!q` | View the current queue |
| `!skip` | Vote to skip (majority of voice channel wins) |
| `!pause` / `!resume` | Pause or resume playback |
| `!stop` | Stop music and disconnect |
| `!volume <0-100>` | Set the volume |
| `!nowplaying` | Show what's currently playing |
| `/vibes chill\|hype\|focus` | Auto-loads a mood-based playlist |

> React 👍/👎 on the "Now Playing" message to vote. Majority of voice channel members decides.

---

### 📊 Stats & Tracking
| Command | What it does |
|---|---|
| `!startgame <game>` | Start a session — auto-detects who's in VC with you |
| `!endgame` | End your session and log the time |
| `!win [game]` | Log a win (uses active game if no name given) |
| `!loss [game]` | Log a loss |
| `!wl [@user] [game]` | View win/loss records |
| `!leaderboard` | Weekly activity leaderboard (messages + voice time) |
| `!stats [@user]` | Full stats for a member |
| `!streaks` | Daily message streak leaderboard |

---

### 😂 Inside Jokes & Custom Commands
| Command | What it does |
|---|---|
| `!quote @user <text>` | Save a quote |
| `!randomquote` | Pull a random saved quote |
| `!quotes [@user]` | List recent quotes |
| `!deletequote <id>` | Delete a quote |
| `!whosaidit` | Mini-game: guess who said the mystery quote (60s timer) |
| `!addresponse trigger \| reply` | Bot auto-replies when someone says the trigger *(mod only)* |
| `!listresponses` | See all custom auto-responses |
| `!removeresponse <id>` | Delete a custom response *(mod only)* |
| `!roulette` | Randomly picks someone and gives them a silly nickname |
| `!resetnick @user` | Restore a member's original nickname *(mod only)* |

---

### 📚 Study Tools
| Command | What it does |
|---|---|
| `!study <minutes>` | Start a timed study session with halfway check-in |
| `!endstudy` | End your session early |
| `!pomodoro [work] [break]` | Start 25/5 Pomodoro cycles (customizable) |
| `!stoppomodoro` | Stop your Pomodoro |
| `!goal <text>` | Set a daily study goal (bot checks in 4 hours later) |
| `!goalcheck` | Mark today's goal as done |
| `!mygoal` | See your current goal status |
| `!goals` | See everyone's goals for today |
| `!studyleaderboard [week\|month\|all]` | Top studiers by logged time |

---

### 🎮 Bonus Fun
| Command | What it does |
|---|---|
| `!daily` | Post a random "Would You Rather" or debate prompt |
| `!poll Question \| A \| B \| C` | Create a reaction poll (up to 10 options) |
| `/bored` | Get a random activity suggestion (games, movies, music, etc.) |
| `!8ball <question>` | Ask the magic 8-ball |
| `!coinflip` | Flip a coin |
| `!roll 2d20` | Roll dice |
| `!choose A \| B \| C` | Let the bot pick for you |

---

## 🚀 Setup

### 1. Prerequisites
- Python 3.10+
- [FFmpeg](https://ffmpeg.org/download.html) installed and on your PATH

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Create your bot
1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. New Application → Bot → copy the token
3. Under **Bot**, enable: `Presence Intent`, `Server Members Intent`, `Message Content Intent`
4. Under **OAuth2 → URL Generator**: scopes = `bot` + `applications.commands`, permissions:
   - Send Messages, Read Message History, Add Reactions
   - Connect, Speak (for music)
   - Manage Nicknames (for roulette)
   - Embed Links, Attach Files

### 4. Configure environment
```bash
cp .env.example .env
# Edit .env and paste your DISCORD_TOKEN
```

### 5. (Optional) Spotify support
Get a Spotify Client ID and Secret from [developer.spotify.com](https://developer.spotify.com/dashboard) and add them to `.env`. Without this, Spotify links still work via YouTube search fallback.

### 6. Run the bot
```bash
python bot.py
```

### 7. First-time server setup
```
!setup #general       → Sets the daily questions + announcement channel
```

---

## 📁 File Structure
```
discord-bot/
├── bot.py              # Entry point
├── database.py         # SQLite DB init & helpers
├── requirements.txt
├── .env                # Your secrets (never commit this!)
├── .env.example        # Template
└── cogs/
    ├── music.py        # 🎵 Music features
    ├── stats.py        # 📊 Stats & gaming tracking
    ├── jokes.py        # 😂 Quotes, custom responses, roulette
    ├── study.py        # 📚 Study timers & goals
    └── fun.py          # 🎮 Daily questions, polls, /bored
```

---

## 🛠️ Tips
- **Slash commands** (`/vibes`, `/bored`) appear after running the bot once (may take up to an hour to sync globally, or use `guild_id` for instant sync in one server)
- **Music** requires FFmpeg on your PATH and the bot in a voice channel
- All data is stored in `bot_data.db` (SQLite) — back this up if you care about your quotes and stats!
- The weekly roulette and daily questions run automatically — no intervention needed

---

*Built with [discord.py 2.x](https://discordpy.readthedocs.io/) · Powered by yt-dlp · Data in SQLite*
