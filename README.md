# Telegram AI Board FREE

Нужны только:
- TELEGRAM_TOKEN
- GROQ_API_KEY
- OPENROUTER_API_KEY

Railway Variables:
TELEGRAM_TOKEN=...
GROQ_API_KEY=...
OPENROUTER_API_KEY=...
GROQ_MODEL=openai/gpt-oss-20b
OPENROUTER_MODEL=openrouter/free
HISTORY_LIMIT=12

После запуска:
1. /start
2. Проверить Groq.
3. Проверить OpenRouter.
4. /dual вопрос
5. /board вопрос
6. /id и затем добавить ALLOWED_USER_IDS=<ваш id>

PostgreSQL можно подключить позже через DATABASE_URL.
