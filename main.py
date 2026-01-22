import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from config import TOKEN, ADMIN_IDS
import handlers
from handlers import (
    start_command, admin_command, handle_callback,
    handle_photo, handle_text, cancel, create_conversation_handlers
)

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


def main():
    """Основная функция запуска бота"""
    try:
        # Создаем приложение
        application = Application.builder().token(TOKEN).build()

        # Регистрируем обработчики команд
        application.add_handler(CommandHandler("start", start_command))
        application.add_handler(CommandHandler("admin", admin_command))
        application.add_handler(CommandHandler("cancel", cancel))

        # Регистрируем обработчики callback-запросов
        application.add_handler(CallbackQueryHandler(handle_callback))

        # Регистрируем обработчики сообщений
        application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

        # Регистрируем Conversation handlers
        conversation_handlers = create_conversation_handlers()
        for handler in conversation_handlers:
            application.add_handler(handler)

        # Запускаем бота
        logger.info("Бот запущен...")
        print(f"✅ Бот запущен!")
        print(f"👑 Администраторы: {ADMIN_IDS}")
        print(f"💾 База данных: bot.db")

        application.run_polling(allowed_updates=Update.ALL_TYPES)

    except Exception as e:
        logger.error(f"Ошибка при запуске бота: {e}")
        print(f"❌ Ошибка при запуске бота: {e}")


if __name__ == '__main__':
    main()