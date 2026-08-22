
import logging, tempfile, os
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
from .config import load_settings
from .db import Database
from .llms import LLMHub
from .parsers import parse_file, SUPPORTED

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s",level=logging.INFO)
s=load_settings()
db=Database(s.database_url)
hub=LLMHub(s.groq_api_key,s.openrouter_api_key,s.groq_model,s.openrouter_model)

MODES={"auto":"🤖 Auto","groq":"⚡ Groq","openrouter":"🌐 OpenRouter","dual":"⚔️ Два ИИ","board":"🏛 Совет директоров"}

def allowed(update):
    return not s.allowed_user_ids or (update.effective_user and update.effective_user.id in s.allowed_user_ids)

def kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🤖 Auto",callback_data="mode:auto"),InlineKeyboardButton("⚡ Groq",callback_data="mode:groq")],
        [InlineKeyboardButton("🌐 OpenRouter",callback_data="mode:openrouter"),InlineKeyboardButton("⚔️ Два ИИ",callback_data="mode:dual")],
        [InlineKeyboardButton("🏛 Совет директоров",callback_data="mode:board")]])

def project_context(p):
    if not p: return ""
    fields=[("ID",p.get("id")),("Название",p.get("name")),("Страна",p.get("country")),("Сектор",p.get("sector")),
            ("Мощность, МВт",p.get("capacity_mw")),("CAPEX",p.get("capex")),("Валюта",p.get("currency")),
            ("PPA",p.get("ppa_term")),("Статус",p.get("status")),("Заметки",p.get("notes"))]
    return "\n".join(f"{k}: {v}" for k,v in fields if v is not None and str(v).strip())

def project_info_text(p):
    return "Активный проект не выбран." if not p else "📁 Активный проект\n\n"+project_context(p)

async def start(update,context):
    if not allowed(update): return
    await update.message.reply_text(
        "AI Board V3 запущен.\n\nПроекты: /projects /project_new /project_open /project_info /project_update /project_close\n"
        "Документы: просто отправь PDF/DOCX/XLSX/TXT/CSV в активный проект.\n"
        "/documents — список документов\n/document_delete <ID> — удалить документ\n\n/help — помощь",
        reply_markup=kb())

async def help_cmd(update,context):
    if not allowed(update): return
    await update.message.reply_text(
        "/mode — AI режим\n/new — очистить историю текущего проекта\n/id — Telegram ID\n"
        "/dual <вопрос>\n/board <вопрос>\n\n"
        "/projects\n/project_new <название>\n/project_open <название или ID>\n/project_info\n"
        "/project_update field=value\n/project_close\n\n"
        "Поддерживаемые файлы: PDF, DOCX, XLSX, TXT, CSV.\n"
        "Файл сохраняется в активный проект и участвует в последующих ответах.\n"
        "/documents\n/document_delete <ID>")

async def idcmd(update,context):
    await update.message.reply_text(f"Ваш Telegram user ID: {update.effective_user.id}")

async def modecmd(update,context):
    if not allowed(update): return
    m=await db.get_mode(update.effective_user.id)
    await update.message.reply_text(f"Текущий режим: {MODES.get(m,m)}",reply_markup=kb())

async def cb(update,context):
    q=update.callback_query; await q.answer()
    if not allowed(update): return
    m=q.data.split(":",1)[1]; await db.set_mode(update.effective_user.id,m)
    await q.edit_message_text(f"Режим установлен: {MODES[m]}",reply_markup=kb())

async def projects_cmd(update,context):
    rows=await db.list_projects(update.effective_user.id); active=await db.active_project(update.effective_user.id)
    if not rows:
        await update.message.reply_text("Проектов нет.\n/project_new Mongolia Solar 100 MW"); return
    lines=["📚 Проекты:"]
    for p in rows: lines.append(f'{p["id"]}. {p["name"]}'+(" ✅" if active and p["id"]==active["id"] else ""))
    await update.message.reply_text("\n".join(lines))

async def project_new_cmd(update,context):
    name=" ".join(context.args).strip()
    if not name: await update.message.reply_text("/project_new Mongolia Solar 100 MW"); return
    p=await db.create_project(update.effective_user.id,name)
    await update.message.reply_text("✅ Проект создан и открыт:\n\n"+project_info_text(p))

async def project_open_cmd(update,context):
    q=" ".join(context.args).strip()
    if not q: await update.message.reply_text("/project_open <название или ID>"); return
    p=await db.find_project(update.effective_user.id,q)
    if not p: await update.message.reply_text("Проект не найден."); return
    await db.set_active_project(update.effective_user.id,p["id"])
    await update.message.reply_text("✅ Проект открыт:\n\n"+project_info_text(p))

async def project_info_cmd(update,context):
    await update.message.reply_text(project_info_text(await db.active_project(update.effective_user.id)))

async def project_update_cmd(update,context):
    p=await db.active_project(update.effective_user.id)
    if not p: await update.message.reply_text("Сначала /project_open <название>"); return
    raw=" ".join(context.args).strip()
    if "=" not in raw: await update.message.reply_text("/project_update country=Mongolia"); return
    field,value=[x.strip() for x in raw.split("=",1)]
    try:
        p=await db.update_project_field(update.effective_user.id,p["id"],field,value)
        await update.message.reply_text("✅ Обновлено.\n\n"+project_info_text(p))
    except Exception as e:
        await update.message.reply_text(f"Ошибка: {e}")

async def project_close_cmd(update,context):
    await db.close_project(update.effective_user.id); await update.message.reply_text("Проект закрыт.")

async def documents_cmd(update,context):
    p=await db.active_project(update.effective_user.id)
    if not p: await update.message.reply_text("Сначала открой проект."); return
    rows=await db.list_documents(update.effective_user.id,p["id"])
    if not rows: await update.message.reply_text("В проекте пока нет документов."); return
    lines=[f"📄 Документы проекта «{p['name']}»:"]
    for d in rows:
        size=(d["size_bytes"] or 0)/1024
        lines.append(f'{d["id"]}. {d["filename"]} ({size:.0f} KB)')
    await update.message.reply_text("\n".join(lines))

async def document_delete_cmd(update,context):
    p=await db.active_project(update.effective_user.id)
    if not p: await update.message.reply_text("Сначала открой проект."); return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("/document_delete <ID>"); return
    d=await db.delete_document(update.effective_user.id,p["id"],int(context.args[0]))
    await update.message.reply_text("Удалено: "+d["filename"] if d else "Документ не найден.")

async def document_handler(update,context):
    if not allowed(update): return
    p=await db.active_project(update.effective_user.id)
    if not p:
        await update.message.reply_text("Сначала открой или создай проект. Файл не сохранён.")
        return
    doc=update.message.document
    ext=Path(doc.file_name or "").suffix.lower()
    if ext not in SUPPORTED:
        await update.message.reply_text("Формат не поддерживается. Нужен PDF, DOCX, XLSX, TXT или CSV.")
        return
    max_bytes=s.max_file_mb*1024*1024
    if doc.file_size and doc.file_size>max_bytes:
        await update.message.reply_text(f"Файл слишком большой. Лимит этого бота: {s.max_file_mb} MB.")
        return

    await update.effective_chat.send_action(ChatAction.TYPING)
    tgfile=await context.bot.get_file(doc.file_id)
    suffix=ext or ".bin"
    temp_path=None
    try:
        with tempfile.NamedTemporaryFile(delete=False,suffix=suffix) as tmp:
            temp_path=tmp.name
        await tgfile.download_to_drive(custom_path=temp_path)
        text=parse_file(temp_path)
        if not text.strip():
            await update.message.reply_text("Файл получен, но текст извлечь не удалось.")
            return
        saved=await db.add_document(
            update.effective_user.id,p["id"],doc.file_id,doc.file_name or f"document{suffix}",
            doc.mime_type,doc.file_size or 0,text)
        preview=text[:700].replace("\n"," ")
        await update.message.reply_text(
            f"✅ Документ сохранён в проект «{p['name']}».\n"
            f"ID: {saved['id']}\nФайл: {saved['filename']}\n"
            f"Извлечено символов: {len(text)}\n\n"
            f"Теперь можно спросить, например:\n"
            f"«Какие ключевые условия и риски есть в загруженном документе?»")
    except Exception as e:
        logging.exception("document parse failed")
        await update.message.reply_text(f"Не удалось обработать файл: {type(e).__name__}")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

async def run(mode,prompt,hist,pctx,dctx):
    if mode=="auto": mode=(await hub.auto_route(prompt)).lower()
    if mode=="groq": return await hub.ask_groq(prompt,hist,project_context=pctx,doc_context=dctx),mode
    if mode=="openrouter": return await hub.ask_openrouter(prompt,hist,project_context=pctx,doc_context=dctx),mode
    if mode=="dual": return await hub.dual(prompt,hist,pctx,dctx),mode
    if mode=="board": return await hub.board(prompt,hist,pctx,dctx),mode
    return await hub.ask_groq(prompt,hist,project_context=pctx,doc_context=dctx),"groq"

async def sendlong(update,text):
    while text:
        await update.message.reply_text(text[:3900]); text=text[3900:]

async def answer(update,prompt,forced=None):
    if not allowed(update) or not prompt.strip(): return
    uid,chat=update.effective_user.id,update.effective_chat.id
    p=await db.active_project(uid); pid=p["id"] if p else None
    mode=forced or await db.get_mode(uid)
    hist=await db.history(chat,s.history_limit,pid)
    pctx=project_context(p)
    dctx=await db.document_context(uid,pid,prompt,s.doc_context_chars) if pid else ""
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        out,used=await run(mode,prompt,hist,pctx,dctx)
        await db.add_message(uid,chat,"user",prompt,used,pid)
        await db.add_message(uid,chat,"assistant",out,used,pid)
        prefix=MODES.get(used,used)+(f" | 📁 {p['name']}" if p else "")
        await sendlong(update,f"{prefix}\n\n{out}")
    except Exception as e:
        logging.exception("AI request failed")
        await update.message.reply_text(f"Ошибка AI: {type(e).__name__}. Проверь Railway Logs.")

async def text_handler(update,context): await answer(update,update.message.text)
async def dual_cmd(update,context): await answer(update," ".join(context.args),"dual")
async def board_cmd(update,context): await answer(update," ".join(context.args),"board")

async def new_cmd(update,context):
    p=await db.active_project(update.effective_user.id); pid=p["id"] if p else None
    await db.clear_history(update.effective_chat.id,pid)
    await update.message.reply_text("История активного проекта очищена." if p else "История общего чата очищена.")

async def post_init(app):
    await db.connect()
    logging.info("Database connected and schema ready")

async def post_shutdown(app): await db.close()

def main():
    app=ApplicationBuilder().token(s.telegram_token).post_init(post_init).post_shutdown(post_shutdown).build()
    for name,fn in [
        ("start",start),("help",help_cmd),("id",idcmd),("mode",modecmd),("new",new_cmd),
        ("dual",dual_cmd),("board",board_cmd),("projects",projects_cmd),("project_new",project_new_cmd),
        ("project_open",project_open_cmd),("project_info",project_info_cmd),("project_update",project_update_cmd),
        ("project_close",project_close_cmd),("documents",documents_cmd),("document_delete",document_delete_cmd)]:
        app.add_handler(CommandHandler(name,fn))
    app.add_handler(CallbackQueryHandler(cb,pattern=r"^mode:"))
    app.add_handler(MessageHandler(filters.Document.ALL,document_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text_handler))
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__=="__main__":
    main()
