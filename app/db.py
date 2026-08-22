import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
 id BIGSERIAL PRIMARY KEY,
 telegram_user_id BIGINT NOT NULL,
 chat_id BIGINT NOT NULL,
 role TEXT NOT NULL,
 mode TEXT,
 content TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS user_settings (
 telegram_user_id BIGINT PRIMARY KEY,
 mode TEXT NOT NULL DEFAULT 'auto',
 updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

class Database:
    def __init__(self, url):
        self.url, self.pool = url, None
    async def connect(self):
        if self.url:
            self.pool = await asyncpg.create_pool(self.url, min_size=1, max_size=5)
            async with self.pool.acquire() as c:
                await c.execute(SCHEMA)
    async def close(self):
        if self.pool: await self.pool.close()
    async def add_message(self, uid, chat, role, content, mode=None):
        if self.pool:
            await self.pool.execute("INSERT INTO messages(telegram_user_id,chat_id,role,mode,content) VALUES($1,$2,$3,$4,$5)", uid, chat, role, mode, content)
    async def history(self, chat, limit=12):
        if not self.pool: return []
        rows = await self.pool.fetch("""SELECT role,content FROM
        (SELECT id,role,content FROM messages WHERE chat_id=$1 ORDER BY id DESC LIMIT $2)t
        ORDER BY id ASC""", chat, limit)
        return [{"role":r["role"],"content":r["content"]} for r in rows]
    async def clear_history(self, chat):
        if self.pool: await self.pool.execute("DELETE FROM messages WHERE chat_id=$1", chat)
    async def set_mode(self, uid, mode):
        if self.pool:
            await self.pool.execute("""INSERT INTO user_settings(telegram_user_id,mode) VALUES($1,$2)
            ON CONFLICT(telegram_user_id) DO UPDATE SET mode=EXCLUDED.mode,updated_at=NOW()""", uid, mode)
    async def get_mode(self, uid):
        if not self.pool: return "auto"
        r = await self.pool.fetchrow("SELECT mode FROM user_settings WHERE telegram_user_id=$1", uid)
        return r["mode"] if r else "auto"
