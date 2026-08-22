import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
from .config import load_settings
from .db import Database
from .llms import LLMHub

logging.basicConfig(level=logging.INFO)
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

async def start(update,context):
    if allowed(update):
        await update.message.reply_text("AI Board Free запущен. Выбери режим:",reply_markup=kb())

async def idcmd(update,context):
    await update.message.reply_text(f"Ваш Telegram user ID: {update.effective_user.id}")

async def modecmd(update,context):
    if allowed(update):
        m=await db.get_mode(update.effective_user.id)
        await update.message.reply_text(f"Текущий режим: {MODES.get(m,m)}",reply_markup=kb())

async def cb(update,context):
    q=update.callback_query; await q.answer()
    if not allowed(update): return
    m=q.data.split(":",1)[1]
    await db.set_mode(update.effective_user.id,m)
    await q.edit_message_text(f"Режим установлен: {MODES[m]}",reply_markup=kb())

async def run(mode,prompt,hist):
    if mode=="auto": mode=(await hub.auto_route(prompt)).lower()
    if mode=="groq": return await hub.ask_groq(prompt,hist),mode
    if mode=="openrouter": return await hub.ask_openrouter(prompt,hist),mode
    if mode=="dual": return await hub.dual(prompt,hist),mode
    if mode=="board": return await hub.board(prompt,hist),mode
    return await hub.ask_groq(prompt,hist),"groq"

async def sendlong(update,text):
    while text:
        part=text[:3900]; await update.message.reply_text(part); text=text[3900:]

async def answer(update,prompt,forced=None):
    if not allowed(update) or not prompt.strip(): return
    uid,chat=update.effective_user.id,update.effective_chat.id
    mode=forced or await db.get_mode(uid); hist=await db.history(chat,s.history_limit)
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        out,used=await run(mode,prompt,hist)
        await db.add_message(uid,chat,"user",prompt,used); await db.add_message(uid,chat,"assistant",out,used)
        await sendlong(update,f"{MODES.get(used,used)}\n\n{out}")
    except Exception as e:
        logging.exception("AI request failed")
        await update.message.reply_text(f"Ошибка AI: {type(e).__name__}. Открой Railway → Deployments → Logs.")

async def text(update,context): await answer(update,update.message.text)
async def dual(update,context): await answer(update," ".join(context.args),"dual")
async def board(update,context): await answer(update," ".join(context.args),"board")
async def new(update,context):
    await db.clear_history(update.effective_chat.id); await update.message.reply_text("История очищена.")

async def post_init(app): await db.connect()
async def post_shutdown(app): await db.close()

def main():
    app=ApplicationBuilder().token(s.telegram_token).post_init(post_init).post_shutdown(post_shutdown).build()
    app.add_handler(CommandHandler("start",start)); app.add_handler(CommandHandler("id",idcmd))
    app.add_handler(CommandHandler("mode",modecmd)); app.add_handler(CommandHandler("new",new))
    app.add_handler(CommandHandler("dual",dual)); app.add_handler(CommandHandler("board",board))
    app.add_handler(CallbackQueryHandler(cb,pattern=r"^mode:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text))
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__=="__main__": main()
