"""Telegram-бот поверх RagBot.

    python -m app.telegram_bot

Нужны TELEGRAM_BOT_TOKEN и OPENAI_API_KEY в окружении (.env).
ALLOWED_USER_IDS ограничивает круг пользователей: бот внутренний,
а найти бота в Telegram по имени может кто угодно.
"""
import asyncio
import html
import logging

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from . import config
from .rag import RagBot

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("rag-bot")

TELEGRAM_LIMIT = 4096
HELP = (
    "Я отвечаю на вопросы по базе знаний и ссылаюсь на документы.\n"
    "Если ответа в базе нет, честно скажу «Я не знаю».\n\n"
    "Просто напишите вопрос, например:\n"
    "• Кто обучал Aldric of Hollin?\n"
    "• Как работает vardan talisman?\n"
    "• Кто командует Grey Cavalcade?\n\n"
    "/help — эта подсказка"
)

def allowed(update: Update) -> bool:
    return not config.ALLOWED_USER_IDS or update.effective_user.id in config.ALLOWED_USER_IDS


def _fit(raw: str, budget: int) -> str:
    """Экранирует текст и обрезает так, чтобы HTML уложился в budget символов."""
    k = len(raw)
    while k > 0 and len(html.escape(raw[:k])) + 1 > budget:
        k -= 50
    return html.escape(raw[: max(k, 0)]) + ("…" if k < len(raw) else "")


def render(result) -> str:
    """HTML для Telegram: ответ, свёрнутый ход рассуждения, источники."""
    answer = html.escape(result.answer)
    sources = ""
    if result.sources:
        sources = "<b>Источники</b>\n" + "\n".join(
            f"[{s['n']}] {html.escape(s['title'])} — {html.escape(s['section'])}"
            # <code>: иначе Telegram делает из «orvald.md» ссылку на домен .md
            f" <code>{html.escape(s['source'])}</code>"
            for s in result.sources
        )
    parts = [answer]
    if result.reasoning:
        head, tail = "<blockquote expandable><b>Ход рассуждения</b>\n", "</blockquote>"
        budget = TELEGRAM_LIMIT - len(answer) - len(sources) - len(head) - len(tail) - 8
        if budget > 100:
            parts.append(head + _fit(result.reasoning, budget) + tail)
    if sources:
        parts.append(sources)
    return "\n\n".join(parts)[:TELEGRAM_LIMIT]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await update.message.reply_text("Бот доступен только сотрудникам.")
        return
    await update.message.reply_text("Привет! " + HELP)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP)


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        log.warning("Отказ: пользователь не в ALLOWED_USER_IDS")
        await update.message.reply_text("Бот доступен только сотрудникам.")
        return
    await update.message.chat.send_action(ChatAction.TYPING)
    # Пайплайн синхронный: уводим его в поток, чтобы бот принимал другие сообщения
    bot: RagBot = context.application.bot_data["rag"]
    result = await asyncio.to_thread(
        bot.ask, update.message.text, update.effective_user.id, True, "telegram"
    )
    log.info("status=%s latency=%sms sources=%s", result.status, result.latency_ms,
             [s["source"] for s in result.sources])
    await update.message.reply_text(
        render(result), parse_mode=ParseMode.HTML, disable_web_page_preview=True
    )


def main() -> None:
    if not config.TELEGRAM_BOT_TOKEN:
        raise SystemExit("Не задан TELEGRAM_BOT_TOKEN (см. .env.example)")
    if not config.ALLOWED_USER_IDS:
        log.warning("ALLOWED_USER_IDS пуст: бот отвечает любому пользователю Telegram")
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.bot_data["rag"] = RagBot()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    log.info("Бот запущен: модель %s, защита %s", config.LLM_MODEL, config.GUARDS)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
