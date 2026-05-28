import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "bot_data.db")


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS quotes (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id   INTEGER NOT NULL,
                added_by   INTEGER NOT NULL,
                quoted_user_id INTEGER NOT NULL,
                quote_text TEXT    NOT NULL,
                timestamp  TEXT    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS custom_responses (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id       INTEGER NOT NULL,
                trigger_phrase TEXT    NOT NULL,
                response       TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS gaming_sessions (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id     INTEGER NOT NULL,
                host_id      INTEGER NOT NULL,
                game_name    TEXT    NOT NULL,
                start_time   TEXT    DEFAULT CURRENT_TIMESTAMP,
                end_time     TEXT,
                participants TEXT
            );

            CREATE TABLE IF NOT EXISTS win_loss (
                guild_id  INTEGER NOT NULL,
                user_id   INTEGER NOT NULL,
                game_name TEXT    NOT NULL,
                wins      INTEGER DEFAULT 0,
                losses    INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id, game_name)
            );

            CREATE TABLE IF NOT EXISTS streaks (
                guild_id        INTEGER NOT NULL,
                user_id         INTEGER NOT NULL,
                current_streak  INTEGER DEFAULT 1,
                longest_streak  INTEGER DEFAULT 1,
                last_seen       TEXT    DEFAULT CURRENT_DATE,
                PRIMARY KEY (guild_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS activity (
                guild_id       INTEGER NOT NULL,
                user_id        INTEGER NOT NULL,
                week_start     TEXT    NOT NULL,
                messages_count INTEGER DEFAULT 0,
                voice_minutes  INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id, week_start)
            );

            CREATE TABLE IF NOT EXISTS voice_tracking (
                guild_id  INTEGER NOT NULL,
                user_id   INTEGER NOT NULL,
                join_time TEXT    NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS study_sessions (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id         INTEGER NOT NULL,
                user_id          INTEGER NOT NULL,
                duration_minutes INTEGER NOT NULL,
                completed        INTEGER DEFAULT 0,
                start_time       TEXT    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS study_goals (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id   INTEGER NOT NULL,
                user_id    INTEGER NOT NULL,
                goal_text  TEXT    NOT NULL,
                date       TEXT    DEFAULT CURRENT_DATE,
                completed  INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS guild_config (
                guild_id               INTEGER PRIMARY KEY,
                daily_channel_id       INTEGER,
                announcement_channel_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS nicknames (
                guild_id       INTEGER NOT NULL,
                user_id        INTEGER NOT NULL,
                original_nick  TEXT,
                funny_nick     TEXT,
                assigned_week  TEXT,
                PRIMARY KEY (guild_id, user_id)
            );
            """
        )
        await db.commit()
    print("✅ Database initialized")


async def get_db() -> aiosqlite.Connection:
    return await aiosqlite.connect(DB_PATH)
