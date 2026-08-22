import logging
from telegram import Update,InlineKeyboardButton,InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder,CommandHandler,CallbackQueryHandler,MessageHandler,ContextTypes,filters
from .config import load_settings
from .db import Database
from .llms import LLMHub
logging.basicConfig(level=logging.INFO)
s=load_settings(); db=Database(s.database_url); hub=LLMHub(s.groq_api_key,s.openrouter_api_key,s.groq_model,s.openrouter_model)
MODES={"auto":"🤖 Auto","groq":"⚡ Groq","openrouter":"🌐 OpenRouter","dual":"⚔️ Два ИИ","board":"🏛 Совет директоров"}
def allowed(u): return not s.allowed_user_ids or (u.effective_user and u.effective_user.id in s.allowed_user_ids)
def kb(): return InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Auto",callback_data="mode:auto"),InlineKeyboardButton("⚡ Groq",callback_data="mode:groq")],[InlineKeyboardButton("🌐 OpenRouter",callback_data="mode:openrouter"),InlineKeyboardButton("⚔️ Два ИИ",callback_data="mode:dual")],[InlineKeyboardButton("🏛 Совет директоров",callback_data="mode:board")]])
def pctx(p):
    if not p: return ""
    vals=[("ID",p.get("id")),("Название",p.get("name")),("Страна",p.get("country")),("Сектор",p.get("sector")),("Мощность, МВт",p.get("capacity_mw")),("CAPEX",p.get("capex")),("Валюта",p.get("currency")),("PPA",p.get("ppa_term")),("Статус",p.get("status")),("Заметки",p.get("notes"))]
    return "\n".join(f"{k}: {v}" for k,v in vals if v is not None and str(v).strip())
def pinfo(p): return "Активный проект не выбран." if not p else "📁 Активный проект\n\n"+pctx(p)
async def start(u,c):
    if not allowed(u): return
    p=await db.active_project(u.effective_user.id)
    await u.message.reply_text("AI Board V2 запущен.\n\n/projects — список\n/project_new <название>\n/project_open <название или ID>\n/project_info\n/project_update поле=значение\n/project_close\n\n/help — все команды"+("\n\n"+pinfo(p) if p else ""),reply_markup=kb())
async def helpcmd(u,c):
    if not allowed(u): return
    await u.message.reply_text("/projects\n/project_new Mongolia Solar 100 MW\n/project_open Mongolia Solar 100 MW\n/project_info\n/project_update country=Mongolia\n/project_update sector=Solar PV\n/project_update capacity_mw=100\n/project_update capex=65000000\n/project_update currency=USD\n/project_update ppa_term=15 years\n/project_update status=development\n/project_update notes=Grid study pending\n/project_close")
async def idcmd(u,c): await u.message.reply_text(f"Ваш Telegram user ID: {u.effective_user.id}")
async def modecmd(u,c):
    if allowed(u):
        m=await db.get_mode(u.effective_user.id); await u.message.reply_text(f"Текущий режим: {MODES.get(m,m)}",reply_markup=kb())
async def cb(u,c):
    q=u.callback_query; await q.answer()
    if not allowed(u): return
    m=q.data.split(":",1)[1]; await db.set_mode(u.effective_user.id,m); await q.edit_message_text(f"Режим установлен: {MODES[m]}",reply_markup=kb())
async def projects(u,c):
    if not allowed(u): return
    rows=await db.list_projects(u.effective_user.id); active=await db.active_project(u.effective_user.id)
    if not rows: return await u.message.reply_text("Проектов пока нет. Создай: /project_new Mongolia Solar 100 MW")
    lines=["📚 Проекты:"]+[f'{p["id"]}. {p["name"]}'+(" ✅" if active and p["id"]==active["id"] else "") for p in rows]
    await u.message.reply_text("\n".join(lines))
async def pnew(u,c):
    if not allowed(u): return
    name=" ".join(c.args).strip()
    if not name: return await u.message.reply_text("Использование: /project_new Mongolia Solar 100 MW")
    p=await db.create_project(u.effective_user.id,name); await u.message.reply_text("✅ Проект создан и открыт.\n\n"+pinfo(p))
async def popen(u,c):
    if not allowed(u): return
    q=" ".join(c.args).strip()
    if not q: return await u.message.reply_text("Использование: /project_open <название или ID>")
    p=await db.find_project(u.effective_user.id,q)
    if not p: return await u.message.reply_text("Проект не найден.")
    await db.set_active_project(u.effective_user.id,p["id"]); await u.message.reply_text("✅ Проект открыт.\n\n"+pinfo(p))
async def pinfo_cmd(u,c):
    if allowed(u): await u.message.reply_text(pinfo(await db.active_project(u.effective_user.id)))
async def pupdate(u,c):
    if not allowed(u): return
    p=await db.active_project(u.effective_user.id)
    if not p: return await u.message.reply_text("Сначала открой проект: /project_open <название>")
    raw=" ".join(c.args).strip()
    if "=" not in raw: return await u.message.reply_text("Формат: /project_update country=Mongolia")
    field,value=[x.strip() for x in raw.split("=",1)]
    try:
        p=await db.update_project_field(u.effective_user.id,p["id"],field,value); await u.message.reply_text("✅ Обновлено.\n\n"+pinfo(p))
    except ValueError as e: await u.message.reply_text(f"Ошибка: {e}\nПоля: country, sector, capacity_mw, capex, currency, ppa_term, status, notes")
async def pclose(u,c):
    if allowed(u): await db.close_project(u.effective_user.id); await u.message.reply_text("Проект закрыт. Теперь сообщения идут в общий чат.")
async def run(mode,prompt,hist,pc):
    if mode=="auto": mode=(await hub.auto_route(prompt)).lower()
    if mode=="groq": return await hub.ask_groq(prompt,hist,project_context=pc),mode
    if mode=="openrouter": return await hub.ask_openrouter(prompt,hist,project_context=pc),mode
    if mode=="dual": return await hub.dual(prompt,hist,pc),mode
    if mode=="board": return await hub.board(prompt,hist,pc),mode
    return await hub.ask_groq(prompt,hist,project_context=pc),"groq"
async def sendlong(u,text):
    while text: await u.message.reply_text(text[:3900]); text=text[3900:]
async def answer(u,prompt,forced=None):
    if not allowed(u) or not prompt.strip(): return
    uid,chat=u.effective_user.id,u.effective_chat.id; p=await db.active_project(uid); pid=p["id"] if p else None; pc=pctx(p); mode=forced or await db.get_mode(uid); hist=await db.history(chat,s.history_limit,pid)
    await u.effective_chat.send_action(ChatAction.TYPING)
    try:
        out,used=await run(mode,prompt,hist,pc); await db.add_message(uid,chat,"user",prompt,used,pid); await db.add_message(uid,chat,"assistant",out,used,pid)
        prefix=MODES.get(used,used)+(f" | 📁 {p['name']}" if p else ""); await sendlong(u,f"{prefix}\n\n{out}")
    except Exception as e: logging.exception("AI request failed"); await u.message.reply_text(f"Ошибка AI: {type(e).__name__}. Проверь Railway Logs.")
async def text(u,c): await answer(u,u.message.text)
async def dual(u,c): await answer(u," ".join(c.args),"dual")
async def board(u,c): await answer(u," ".join(c.args),"board")
async def new(u,c):
    if not allowed(u): return
    p=await db.active_project(u.effective_user.id); pid=p["id"] if p else None; await db.clear_history(u.effective_chat.id,pid); await u.message.reply_text("История активного проекта очищена." if p else "История общего чата очищена.")
async def post_init(app): await db.connect(); logging.info("Database connected and schema ready")
async def post_shutdown(app): await db.close()
def main():
    app=ApplicationBuilder().token(s.telegram_token).post_init(post_init).post_shutdown(post_shutdown).build()
    for cmd,fn in [("start",start),("help",helpcmd),("id",idcmd),("mode",modecmd),("new",new),("dual",dual),("board",board),("projects",projects),("project_new",pnew),("project_open",popen),("project_info",pinfo_cmd),("project_update",pupdate),("project_close",pclose)]: app.add_handler(CommandHandler(cmd,fn))
    app.add_handler(CallbackQueryHandler(cb,pattern=r"^mode:")); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text)); app.run_polling(allowed_updates=Update.ALL_TYPES)
if __name__=="__main__": main()
