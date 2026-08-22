
import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id BIGSERIAL PRIMARY KEY,
    owner_user_id BIGINT NOT NULL,
    name TEXT NOT NULL,
    country TEXT,
    sector TEXT,
    capacity_mw NUMERIC,
    capex NUMERIC,
    currency TEXT,
    ppa_term TEXT,
    status TEXT DEFAULT 'active',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(owner_user_id, name)
);

CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    telegram_user_id BIGINT NOT NULL,
    chat_id BIGINT NOT NULL,
    role TEXT NOT NULL,
    mode TEXT,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE messages ADD COLUMN IF NOT EXISTS project_id BIGINT;

CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project_id, id DESC);

CREATE TABLE IF NOT EXISTS user_settings (
    telegram_user_id BIGINT PRIMARY KEY,
    mode TEXT NOT NULL DEFAULT 'auto',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE user_settings ADD COLUMN IF NOT EXISTS active_project_id BIGINT;

CREATE TABLE IF NOT EXISTS documents (
    id BIGSERIAL PRIMARY KEY,
    owner_user_id BIGINT NOT NULL,
    project_id BIGINT NOT NULL,
    telegram_file_id TEXT,
    filename TEXT NOT NULL,
    mime_type TEXT,
    size_bytes BIGINT,
    extracted_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_project ON documents(project_id, id DESC);
"""

PROJECT_FIELDS = {
    "country":"country","sector":"sector","capacity_mw":"capacity_mw","capex":"capex",
    "currency":"currency","ppa_term":"ppa_term","status":"status","notes":"notes"
}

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

    async def add_message(self, uid, chat, role, content, mode=None, project_id=None):
        if self.pool:
            await self.pool.execute(
                """INSERT INTO messages(telegram_user_id,chat_id,role,mode,content,project_id)
                   VALUES($1,$2,$3,$4,$5,$6)""",
                uid, chat, role, mode, content, project_id)

    async def history(self, chat, limit=16, project_id=None):
        if not self.pool: return []
        if project_id is None:
            rows = await self.pool.fetch(
                """SELECT role,content FROM (
                SELECT id,role,content FROM messages
                WHERE chat_id=$1 AND project_id IS NULL
                ORDER BY id DESC LIMIT $2)t ORDER BY id ASC""", chat, limit)
        else:
            rows = await self.pool.fetch(
                """SELECT role,content FROM (
                SELECT id,role,content FROM messages
                WHERE chat_id=$1 AND project_id=$2
                ORDER BY id DESC LIMIT $3)t ORDER BY id ASC""", chat, project_id, limit)
        return [{"role":r["role"],"content":r["content"]} for r in rows]

    async def clear_history(self, chat, project_id=None):
        if not self.pool: return
        if project_id is None:
            await self.pool.execute("DELETE FROM messages WHERE chat_id=$1 AND project_id IS NULL", chat)
        else:
            await self.pool.execute("DELETE FROM messages WHERE chat_id=$1 AND project_id=$2", chat, project_id)

    async def set_mode(self, uid, mode):
        if self.pool:
            await self.pool.execute(
                """INSERT INTO user_settings(telegram_user_id,mode) VALUES($1,$2)
                ON CONFLICT(telegram_user_id) DO UPDATE SET mode=EXCLUDED.mode,updated_at=NOW()""",
                uid, mode)

    async def get_mode(self, uid):
        if not self.pool: return "auto"
        r = await self.pool.fetchrow("SELECT mode FROM user_settings WHERE telegram_user_id=$1", uid)
        return r["mode"] if r else "auto"

    async def create_project(self, uid, name):
        row = await self.pool.fetchrow(
            """INSERT INTO projects(owner_user_id,name) VALUES($1,$2)
               ON CONFLICT(owner_user_id,name) DO UPDATE SET updated_at=NOW()
               RETURNING *""", uid, name)
        await self.set_active_project(uid, row["id"])
        return dict(row)

    async def list_projects(self, uid):
        rows = await self.pool.fetch(
            "SELECT * FROM projects WHERE owner_user_id=$1 ORDER BY updated_at DESC,id DESC", uid)
        return [dict(r) for r in rows]

    async def find_project(self, uid, query):
        query=query.strip()
        if query.isdigit():
            r=await self.pool.fetchrow("SELECT * FROM projects WHERE owner_user_id=$1 AND id=$2",uid,int(query))
            return dict(r) if r else None
        r=await self.pool.fetchrow(
            "SELECT * FROM projects WHERE owner_user_id=$1 AND lower(name)=lower($2) LIMIT 1",uid,query)
        if r: return dict(r)
        r=await self.pool.fetchrow(
            "SELECT * FROM projects WHERE owner_user_id=$1 AND name ILIKE $2 ORDER BY updated_at DESC LIMIT 1",
            uid,f"%{query}%")
        return dict(r) if r else None

    async def set_active_project(self, uid, pid):
        await self.pool.execute(
            """INSERT INTO user_settings(telegram_user_id,active_project_id) VALUES($1,$2)
            ON CONFLICT(telegram_user_id) DO UPDATE SET active_project_id=EXCLUDED.active_project_id,updated_at=NOW()""",
            uid,pid)

    async def close_project(self, uid):
        await self.pool.execute(
            """INSERT INTO user_settings(telegram_user_id,active_project_id) VALUES($1,NULL)
            ON CONFLICT(telegram_user_id) DO UPDATE SET active_project_id=NULL,updated_at=NOW()""", uid)

    async def active_project(self, uid):
        if not self.pool: return None
        r=await self.pool.fetchrow(
            """SELECT p.* FROM user_settings u JOIN projects p ON p.id=u.active_project_id
               WHERE u.telegram_user_id=$1 AND p.owner_user_id=$1""",uid)
        return dict(r) if r else None

    async def update_project_field(self, uid, pid, field, value):
        if field not in PROJECT_FIELDS:
            raise ValueError("Unsupported project field")
        col=PROJECT_FIELDS[field]
        if field in ("capacity_mw","capex"):
            value=float(value.replace(",","."))
        q=f"UPDATE projects SET {col}=$1,updated_at=NOW() WHERE id=$2 AND owner_user_id=$3 RETURNING *"
        r=await self.pool.fetchrow(q,value,pid,uid)
        return dict(r) if r else None

    async def add_document(self, uid, pid, file_id, filename, mime_type, size_bytes, text):
        r=await self.pool.fetchrow(
            """INSERT INTO documents(owner_user_id,project_id,telegram_file_id,filename,mime_type,size_bytes,extracted_text)
               VALUES($1,$2,$3,$4,$5,$6,$7) RETURNING *""",
            uid,pid,file_id,filename,mime_type,size_bytes,text)
        return dict(r)

    async def list_documents(self, uid, pid):
        rows=await self.pool.fetch(
            """SELECT id,filename,mime_type,size_bytes,created_at FROM documents
               WHERE owner_user_id=$1 AND project_id=$2 ORDER BY id DESC""",uid,pid)
        return [dict(r) for r in rows]

    async def delete_document(self, uid, pid, doc_id):
        r=await self.pool.fetchrow(
            """DELETE FROM documents WHERE owner_user_id=$1 AND project_id=$2 AND id=$3
               RETURNING id,filename""",uid,pid,doc_id)
        return dict(r) if r else None

    async def document_context(self, uid, pid, query, max_chars=12000):
        if not self.pool or not pid:
            return ""
        rows=await self.pool.fetch(
            """SELECT id,filename,extracted_text,
               ts_rank(to_tsvector('simple',coalesce(extracted_text,'')),
                       plainto_tsquery('simple',$3)) AS rank
               FROM documents
               WHERE owner_user_id=$1 AND project_id=$2
               ORDER BY rank DESC NULLS LAST,id DESC
               LIMIT 4""",uid,pid,query)
        chunks=[]
        used=0
        for r in rows:
            text=(r["extracted_text"] or "").strip()
            if not text: continue
            take=min(3500,max_chars-used)
            if take<=0: break
            chunks.append(f"[Документ #{r['id']}: {r['filename']}]\n{text[:take]}")
            used += take
        return "\n\n".join(chunks)
