import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)
from config import TOKEN, ADMIN_IDS, MIN_WITHDRAWAL, CATEGORIES, ADMIN_BONUS_PER_REVIEW
from database import Database
import keyboards as kb

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Инициализация базы данных
db = Database('bot.db')

# Состояния для ConversationHandler
(
    WITHDRAW_AMOUNT, WITHDRAW_DETAILS,
    ADD_TASK_CATEGORY, ADD_TASK_LINK, ADD_TASK_REVIEWS, ADD_TASK_PRICE,
    ADD_TEXT_CATEGORY, ADD_TEXT_CONTENT,
    EDIT_TASK_CATEGORY, EDIT_TASK_LINK, EDIT_TASK_REVIEWS, EDIT_TASK_PRICE,
    DEDUCT_BALANCE_USER, DEDUCT_BALANCE_AMOUNT, DEDUCT_BALANCE_CONFIRM
) = range(15)


# ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==========

async def ensure_user_exists(update: Update, context: ContextTypes.DEFAULT_TYPE) -> Optional[Dict]:
    """Проверка и создание пользователя при необходимости"""
    try:
        user_id = update.effective_user.id
        user = db.get_user(user_id)

        if not user:
            # Регистрируем нового пользователя
            username = update.effective_user.username
            invited_by = None

            # Проверяем реферальную ссылку
            if update.message and context.args and len(context.args) > 0:
                ref_code = context.args[0]
                # Находим пользователя с таким реферальным кодом
                with db.connect() as conn:
                    cursor = conn.cursor()
                    cursor.execute('SELECT user_id FROM users WHERE ref_code = ?', (ref_code,))
                    result = cursor.fetchone()
                    if result:
                        invited_by = result['user_id']

            db.add_user(user_id, username, invited_by)
            user = db.get_user(user_id)
            logger.info(f"Зарегистрирован новый пользователь: {user_id}")

        return user
    except Exception as e:
        logger.error(f"Ошибка в ensure_user_exists: {e}")
        return None


def is_admin(user_id: int) -> bool:
    """Проверка, является ли пользователь администратором"""
    return user_id in ADMIN_IDS


async def send_admin_notification(context: ContextTypes.DEFAULT_TYPE, message: str):
    """Отправка уведомления всем администраторам"""
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=f"🔔 {message}")
        except Exception as e:
            logger.error(f"Не удалось отправить уведомление админу {admin_id}: {e}")


# ========== ОБРАБОТЧИКИ КОМАНД ==========

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    try:
        user = await ensure_user_exists(update, context)
        if not user:
            await update.message.reply_text("Произошла ошибка при регистрации. Попробуйте еще раз.")
            return

        welcome_text = (
            "👋 Добро пожаловать в бот для заработка на отзывах!\n\n"
            "💵 Зарабатывайте деньги, оставляя отзывы на различных платформах.\n"
            "📋 Выполняйте задания → отправляйте скриншоты → получайте оплату!\n\n"
            "👇 Выберите действие в меню ниже:"
        )

        await update.message.reply_text(
            welcome_text,
            reply_markup=kb.main_menu(is_admin(update.effective_user.id))
        )
    except Exception as e:
        logger.error(f"Ошибка в start_command: {e}")
        await update.message.reply_text("Произошла ошибка. Попробуйте еще раз.")


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /admin"""
    try:
        user_id = update.effective_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа к этой команде.")
            return

        await update.message.reply_text(
            "⚙️ Панель администратора",
            reply_markup=kb.admin_menu()
        )
    except Exception as e:
        logger.error(f"Ошибка в admin_command: {e}")


# ========== ОБРАБОТЧИКИ CALLBACK-ЗАПРОСОВ ==========

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Основной обработчик callback-запросов"""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    try:
        # Проверяем пользователя
        user = await ensure_user_exists(update, context)
        if not user:
            await query.edit_message_text("Произошла ошибка. Попробуйте еще раз.")
            return

        # Обработка выхода
        if data == 'exit':
            await query.edit_message_text(
                "До свидания! Используйте /start для возврата.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🚪 Выйти", callback_data='exit'),
                    InlineKeyboardButton("🔄 Перезапустить", callback_data='back_to_main')
                ]])
            )
            context.user_data.clear()
            return

        # Обработка возврата в главное меню
        if data == 'back_to_main':
            await query.edit_message_text(
                "Главное меню",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            return

        # Главное меню
        if data == 'tasks':
            tasks = db.get_available_tasks(user_id)
            await query.edit_message_text(
                "📋 Задания",
                reply_markup=kb.tasks_menu(len(tasks) > 0)
            )
            return

        if data == 'profile':
            # Получаем статистику рефералов
            ref_stats = db.get_referral_stats(user_id)
            ref_code = user['ref_code']

            username_display = user['username'] if user['username'] else "не указан"

            profile_text = (
                f"👤 Ваш профиль\n\n"
                f"👤 Username: @{username_display}\n"
                f"🆔 ID: {user['user_id']}\n"
                f"💰 Баланс: {user['balance']:.2f}₽\n"
                f"💵 Всего заработано: {user['total_earned']:.2f}₽\n"
                f"✅ Выполнено заданий: {user['completed_tasks']}\n"
                f"👥 Рефералов: {ref_stats['total_count']} (1ур: {ref_stats['level1_count']}, 2ур: {ref_stats['level2_count']})\n"
                f"🔗 Ваш реферальный код: {ref_code}\n"
            )

            # Для администраторов показываем два баланса
            if is_admin(user_id):
                profile_text += f"\n⚙️ Админ-бонусы: {user['admin_bonus']:.2f}₽"

            await query.edit_message_text(
                profile_text,
                reply_markup=kb.back_to_main_keyboard()
            )
            return

        if data == 'withdraw_menu':
            await query.edit_message_text(
                "💰 Вывод средств\n\n"
                f"Минимальная сумма вывода: {MIN_WITHDRAWAL}₽\n"
                "Выберите способ вывода:",
                reply_markup=kb.withdraw_menu()
            )
            return

        if data == 'crypto_withdraw':
            context.user_data['withdraw_method'] = 'crypto'
            await query.edit_message_text(
                "💎 Вывод в криптовалюте (TON)\n\n"
                f"Введите сумму для вывода (минимум {MIN_WITHDRAWAL}₽):",
                reply_markup=kb.cancel_keyboard()
            )
            return WITHDRAW_AMOUNT

        if data == 'referrals':
            ref_code = user['ref_code']
            ref_stats = db.get_referral_stats(user_id)
            ref_link = f"https://t.me/{(await context.bot.get_me()).username}?start={ref_code}"

            referrals_text = (
                f"👥 Реферальная система\n\n"
                f"🔗 Ваша ссылка: {ref_link}\n"
                f"📋 Код: {ref_code}\n\n"
                f"📊 Статистика:\n"
                f"• Рефералов 1 уровня: {ref_stats['level1_count']}\n"
                f"• Рефералов 2 уровня: {ref_stats['level2_count']}\n"
                f"• Всего: {ref_stats['total_count']}\n\n"
                f"💰 Вы получаете:\n"
                f"• 10% с заработка реферала 1 уровня\n"
                f"• 5% с заработка реферала 2 уровня"
            )

            await query.edit_message_text(
                referrals_text,
                reply_markup=kb.referrals_menu(ref_code)
            )
            return

        if data == 'top':
            await query.edit_message_text(
                "🏆 Топ пользователей\n\n"
                "Выберите период:",
                reply_markup=kb.top_menu()
            )
            return

        if data == 'top_week':
            top_users = db.get_top_users(days=7, limit=3)
            await show_top(query, top_users, "недели")
            return

        if data == 'top_month':
            top_users = db.get_top_users(days=30, limit=3)
            await show_top(query, top_users, "месяца")
            return

        if data == 'support':
            support_text = (
                "📞 Поддержка\n\n"
                "По всем вопросам обращайтесь к администраторам:\n"
                f"👑 Админы: {', '.join([str(admin_id) for admin_id in ADMIN_IDS])}\n\n"
                "⏰ Время работы: 10:00-20:00 (МСК)\n\n"
                "Мы поможем решить любые проблемы!"
            )
            await query.edit_message_text(
                support_text,
                reply_markup=kb.back_to_main_keyboard()
            )
            return

        if data == 'news':
            news_text = (
                "📰 Новости проекта\n\n"
                "🎉 Новый функционал:\n"
                "• Добавлен вывод в криптовалюте (TON)\n"
                "• Реализована система рейтинга\n"
                "• Улучшена админ-панель\n\n"
                "📊 Статистика:\n"
                "• Более 1000 выполненных заданий\n"
                "• 500+ активных пользователей\n"
                "• Выплачено более 50,000₽\n\n"
                "Следите за обновлениями!"
            )
            await query.edit_message_text(
                news_text,
                reply_markup=kb.back_to_main_keyboard()
            )
            return

        if data.startswith('copy_ref_'):
            ref_code = data.split('_')[2]
            await query.answer(f"Реферальный код скопирован: {ref_code}", show_alert=True)
            return

        # Задания
        if data == 'tasks_list':
            await show_tasks_list(query, context, user_id)
            return

        if data.startswith('tasks_page_'):
            page = int(data.split('_')[2])
            await show_tasks_list(query, context, user_id, page)
            return

        if data.startswith('task_'):
            task_id = int(data.split('_')[1])
            await show_task_detail(query, task_id, user_id)
            return

        if data.startswith('take_task_'):
            task_id = int(data.split('_')[2])
            await take_task(query, task_id, user_id, context)
            return

        if data == 'check_active_task':
            await check_active_task(query, user_id, context)
            return

        # Вывод средств
        if data == 'withdraw_card':
            context.user_data['withdraw_method'] = 'card'
            await query.edit_message_text(
                "💳 Вывод на банковскую карту\n\n"
                f"Введите сумму для вывода (минимум {MIN_WITHDRAWAL}₽):",
                reply_markup=kb.cancel_keyboard()
            )
            return WITHDRAW_AMOUNT

        # Админ-панель
        if data == 'admin':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            await query.edit_message_text(
                "⚙️ Панель администратора",
                reply_markup=kb.admin_menu()
            )
            return

        if data == 'admin_add_task':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            await query.edit_message_text(
                "➕ Добавление нового задания\n\n"
                "Выберите категорию задания:",
                reply_markup=kb.categories_keyboard()
            )
            return ADD_TASK_CATEGORY

        if data == 'admin_edit_tasks':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            tasks = db.get_all_tasks()
            if not tasks:
                await query.edit_message_text(
                    "📝 Нет заданий для редактирования",
                    reply_markup=kb.admin_menu()
                )
                return

            await query.edit_message_text(
                "✏️ Редактирование заданий\n\n"
                "Выберите задание для редактирования:",
                reply_markup=kb.admin_tasks_keyboard(tasks)
            )
            return

        if data.startswith('edit_tasks_page_'):
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            page = int(data.split('_')[3])
            tasks = db.get_all_tasks()
            await query.edit_message_text(
                "✏️ Редактирование заданий\n\n"
                "Выберите задание для редактирования:",
                reply_markup=kb.admin_tasks_keyboard(tasks, page)
            )
            return

        if data.startswith('edit_task_'):
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            task_id = int(data.split('_')[2])
            task = db.get_task(task_id)
            if not task:
                await query.edit_message_text("Задание не найдено")
                return

            category_name = CATEGORIES.get(task['category'], {}).get('name', task['category'])
            hidden = " (скрыто)" if task['is_hidden'] else ""

            task_info = (
                f"✏️ Редактирование задания #{task_id}\n\n"
                f"📁 Категория: {category_name}\n"
                f"🔗 Ссылка: {task['link']}\n"
                f"🔢 Отзывов: {task['completed_reviews']}/{task['total_reviews']}\n"
                f"💰 Цена: {task['price']}₽{hidden}"
            )

            await query.edit_message_text(
                task_info,
                reply_markup=kb.admin_task_edit_keyboard(task_id)
            )
            return

        if data.startswith('edit_task_category_'):
            task_id = int(data.split('_')[3])
            context.user_data['edit_task_id'] = task_id
            context.user_data['edit_field'] = 'category'

            await query.edit_message_text(
                "📁 Изменение категории\n\n"
                "Выберите новую категорию:",
                reply_markup=kb.categories_keyboard()
            )
            return EDIT_TASK_CATEGORY

        if data.startswith('edit_task_link_'):
            task_id = int(data.split('_')[3])
            context.user_data['edit_task_id'] = task_id
            context.user_data['edit_field'] = 'link'

            await query.edit_message_text(
                "🔗 Изменение ссылки\n\n"
                "Отправьте новую ссылку на задание:",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_LINK

        if data.startswith('edit_task_reviews_'):
            task_id = int(data.split('_')[3])
            context.user_data['edit_task_id'] = task_id
            context.user_data['edit_field'] = 'total_reviews'

            task = db.get_task(task_id)
            await query.edit_message_text(
                f"🔢 Изменение количества отзывов\n\n"
                f"Текущее количество: {task['total_reviews']}\n"
                f"Уже выполнено: {task['completed_reviews']}\n\n"
                f"Введите новое общее количество отзывов (не меньше {task['completed_reviews']}):",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_REVIEWS

        if data.startswith('edit_task_price_'):
            task_id = int(data.split('_')[3])
            context.user_data['edit_task_id'] = task_id
            context.user_data['edit_field'] = 'price'

            task = db.get_task(task_id)
            await query.edit_message_text(
                f"💰 Изменение цены\n\n"
                f"Текущая цена: {task['price']}₽\n\n"
                f"Введите новую цену задания:",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_PRICE

        if data.startswith('toggle_task_hide_'):
            task_id = int(data.split('_')[4])
            task = db.get_task(task_id)
            if not task:
                await query.edit_message_text("Задание не найдено")
                return

            new_hidden = not task['is_hidden']
            db.update_task(task_id, is_hidden=int(new_hidden))

            status = "скрыто" if new_hidden else "отображено"
            await query.edit_message_text(
                f"✅ Задание #{task_id} {status}",
                reply_markup=kb.admin_task_edit_keyboard(task_id)
            )
            return

        if data.startswith('delete_task_'):
            task_id = int(data.split('_')[2])
            success = db.delete_task(task_id)

            if success:
                await query.edit_message_text(
                    f"✅ Задание #{task_id} удалено",
                    reply_markup=kb.admin_menu()
                )
            else:
                await query.edit_message_text(
                    "❌ Не удалось удалить задание. Возможно, есть активные отзывы.",
                    reply_markup=kb.admin_task_edit_keyboard(task_id)
                )
            return

        if data == 'admin_check_reviews':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            reviews = db.get_pending_reviews()
            if not reviews:
                await query.edit_message_text(
                    "✅ Нет отзывов на проверку",
                    reply_markup=kb.admin_menu()
                )
                return

            await query.edit_message_text(
                "✅ Проверка отзывов\n\n"
                f"Найдено отзывов: {len(reviews)}\n"
                "Выберите отзыв для проверки:",
                reply_markup=kb.admin_reviews_keyboard(reviews)
            )
            return

        if data.startswith('reviews_page_'):
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            page = int(data.split('_')[2])
            reviews = db.get_pending_reviews()
            await query.edit_message_text(
                "✅ Проверка отзывов\n\n"
                f"Найдено отзывов: {len(reviews)}\n"
                "Выберите отзыв для проверки:",
                reply_markup=kb.admin_reviews_keyboard(reviews, page)
            )
            return

        if data.startswith('review_'):
            review_id = int(data.split('_')[1])
            await show_review_detail(query, review_id, context)
            return

        if data.startswith('approve_review_'):
            review_id = int(data.split('_')[2])
            success = db.approve_review(review_id, user_id)

            if success:
                review = db.get_review(review_id)
                await query.edit_message_text(
                    f"✅ Отзыв #{review_id} одобрен\n"
                    f"Пользователю начислено: {review['price']}₽\n"
                    f"Вам начислено: 15₽ бонус",
                    reply_markup=kb.admin_menu()
                )

                # Уведомляем пользователя
                try:
                    await context.bot.send_message(
                        chat_id=review['user_id'],
                        text=f"✅ Ваш отзыв одобрен! На ваш баланс начислено {review['price']}₽"
                    )
                except Exception as e:
                    logger.error(f"Не удалось уведомить пользователя: {e}")
            else:
                await query.edit_message_text(
                    "❌ Ошибка при одобрении отзыва",
                    reply_markup=kb.admin_review_detail_keyboard(review_id)
                )
            return

        if data.startswith('reject_review_'):
            review_id = int(data.split('_')[2])
            success = db.reject_review(review_id, user_id)

            if success:
                await query.edit_message_text(
                    f"❌ Отзыв #{review_id} отклонен",
                    reply_markup=kb.admin_menu()
                )

                # Уведомляем пользователя
                review = db.get_review(review_id)
                try:
                    await context.bot.send_message(
                        chat_id=review['user_id'],
                        text=f"❌ Ваш отзыв отклонен. Задание снова доступно для выполнения."
                    )
                except Exception as e:
                    logger.error(f"Не удалось уведомить пользователя: {e}")
            else:
                await query.edit_message_text(
                    "❌ Ошибка при отклонении отзыва",
                    reply_markup=kb.admin_review_detail_keyboard(review_id)
                )
            return

        if data == 'admin_withdrawals':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            withdrawals = db.get_pending_withdrawals()
            if not withdrawals:
                await query.edit_message_text(
                    "✅ Нет заявок на вывод",
                    reply_markup=kb.admin_menu()
                )
                return

            await query.edit_message_text(
                "💰 Управление выплатами\n\n"
                f"Найдено заявок: {len(withdrawals)}\n"
                "Выберите заявку для обработки:",
                reply_markup=kb.admin_withdrawals_keyboard(withdrawals)
            )
            return

        if data.startswith('withdrawal_'):
            withdrawal_id = int(data.split('_')[1])
            await show_withdrawal_detail(query, withdrawal_id, context)
            return

        if data.startswith('approve_withdrawal_'):
            withdrawal_id = int(data.split('_')[2])
            success = db.process_withdrawal(withdrawal_id, user_id, True)

            if success:
                await query.edit_message_text(
                    f"✅ Выплата #{withdrawal_id} одобрена",
                    reply_markup=kb.admin_menu()
                )

                # Уведомляем пользователя
                with db.connect() as conn:
                    cursor = conn.cursor()
                    cursor.execute('''
                        SELECT user_id, amount FROM withdrawals 
                        WHERE withdrawal_id = ?
                    ''', (withdrawal_id,))
                    withdrawal = cursor.fetchone()

                    if withdrawal:
                        try:
                            await context.bot.send_message(
                                chat_id=withdrawal['user_id'],
                                text=f"✅ Ваша заявка на вывод {withdrawal['amount']}₽ одобрена!"
                            )
                        except Exception as e:
                            logger.error(f"Не удалось уведомить пользователя: {e}")
            else:
                await query.edit_message_text(
                    "❌ Ошибка при одобрении выплаты",
                    reply_markup=kb.admin_withdrawal_detail_keyboard(withdrawal_id)
                )
            return

        if data.startswith('reject_withdrawal_'):
            withdrawal_id = int(data.split('_')[2])
            success = db.process_withdrawal(withdrawal_id, user_id, False)

            if success:
                await query.edit_message_text(
                    f"❌ Выплата #{withdrawal_id} отклонена\n"
                    f"Деньги возвращены на баланс пользователя",
                    reply_markup=kb.admin_menu()
                )

                # Уведомляем пользователя
                with db.connect() as conn:
                    cursor = conn.cursor()
                    cursor.execute('''
                        SELECT user_id, amount FROM withdrawals 
                        WHERE withdrawal_id = ?
                    ''', (withdrawal_id,))
                    withdrawal = cursor.fetchone()

                    if withdrawal:
                        try:
                            await context.bot.send_message(
                                chat_id=withdrawal['user_id'],
                                text=f"❌ Ваша заявка на вывод {withdrawal['amount']}₽ отклонена. Деньги возвращены на баланс."
                            )
                        except Exception as e:
                            logger.error(f"Не удалось уведомить пользователя: {e}")
            else:
                await query.edit_message_text(
                    "❌ Ошибка при отклонении выплаты",
                    reply_markup=kb.admin_withdrawal_detail_keyboard(withdrawal_id)
                )
            return

        if data == 'admin_texts':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            texts = db.get_all_texts()
            if not texts:
                await query.edit_message_text(
                    "📝 Нет сохраненных текстов",
                    reply_markup=kb.admin_menu()
                )
                return

            await query.edit_message_text(
                "📝 Управление текстами для отзывов\n\n"
                "Выберите текст для просмотра:",
                reply_markup=kb.admin_texts_keyboard(texts)
            )
            return

        if data.startswith('texts_page_'):
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            page = int(data.split('_')[2])
            texts = db.get_all_texts()
            await query.edit_message_text(
                "📝 Управление текстами для отзывов\n\n"
                "Выберите текст для просмотра:",
                reply_markup=kb.admin_texts_keyboard(texts, page)
            )
            return

        if data == 'admin_add_text':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            await query.edit_message_text(
                "➕ Добавление нового текста\n\n"
                "Выберите категорию для текста:",
                reply_markup=kb.categories_keyboard()
            )
            return ADD_TEXT_CATEGORY

        if data.startswith('view_text_'):
            text_id = int(data.split('_')[2])
            with db.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM texts WHERE text_id = ?', (text_id,))
                text = cursor.fetchone()

                if text:
                    category_name = CATEGORIES.get(text['category'], {}).get('name', text['category'])
                    await query.edit_message_text(
                        f"📝 Текст #{text_id}\n\n"
                        f"📁 Категория: {category_name}\n\n"
                        f"{text['content']}",
                        reply_markup=kb.admin_text_detail_keyboard(text_id)
                    )
            return

        if data.startswith('delete_text_'):
            text_id = int(data.split('_')[2])
            success = db.delete_text(text_id)

            if success:
                await query.edit_message_text(
                    f"✅ Текст #{text_id} удален",
                    reply_markup=kb.admin_menu()
                )
            else:
                await query.edit_message_text(
                    "❌ Ошибка при удалении текста",
                    reply_markup=kb.admin_menu()
                )
            return

        if data == 'admin_stats':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            stats = db.get_statistics()
            stats_text = (
                "📊 Статистика бота\n\n"
                f"👥 Всего пользователей: {stats['total_users']}\n"
                f"💰 Общий баланс всех пользователей: {stats['total_balance']:.2f}₽\n\n"
                f"📝 Отзывы:\n"
                f"• Всего отзывов: {stats['total_reviews']}\n"
                f"• ✓ Одобрено: {stats['approved_reviews']}\n"
                f"• ✗ Отклонено: {stats['rejected_reviews']}\n"
                f"• ⏳ Ожидает: {stats['pending_reviews']}\n\n"
                f"💰 Выплаты:\n"
                f"• Всего выплат: {stats['total_withdrawals']}\n"
                f"• Выплачено: {stats['total_withdrawn']:.2f}₽"
            )

            await query.edit_message_text(
                stats_text,
                reply_markup=kb.admin_menu()
            )
            return

        # Снятие баланса администратором
        if data == 'admin_deduct_balance':
            if not is_admin(user_id):
                await query.edit_message_text("⛔ У вас нет доступа")
                return

            await query.edit_message_text(
                "💸 Снятие баланса\n\n"
                "Введите username пользователя или его ID:",
                reply_markup=kb.cancel_keyboard()
            )
            return DEDUCT_BALANCE_USER

        # Подтверждение снятия баланса
        if data == 'confirm_deduct':
            await handle_deduct_balance_confirm(update, context)
            return

        if data == 'cancel_deduct':
            await query.edit_message_text(
                "❌ Снятие баланса отменено",
                reply_markup=kb.admin_menu()
            )
            context.user_data.clear()
            return

        # Если callback не обработан
        await query.edit_message_text(
            "Команда не распознана",
            reply_markup=kb.main_menu(is_admin(user_id))
        )

    except Exception as e:
        logger.error(f"Ошибка в handle_callback: {e}")
        await query.edit_message_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.main_menu(is_admin(user_id))
        )


# ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ CALLBACK ==========

async def show_tasks_list(query, context, user_id: int, page: int = 0):
    """Показать список заданий"""
    tasks = db.get_available_tasks(user_id)

    if not tasks:
        await query.edit_message_text(
            "📭 На данный момент нет доступных заданий.\n\n"
            "Проверьте позже или выполните активное задание.",
            reply_markup=kb.tasks_menu(False)
        )
        return

    await query.edit_message_text(
        f"📋 Доступные задания ({len(tasks)})\n\n"
        "Выберите задание:",
        reply_markup=kb.tasks_list_keyboard(tasks, page)
    )


async def show_task_detail(query, task_id: int, user_id: int):
    """Показать детали задания"""
    task = db.get_task(task_id)
    if not task:
        await query.edit_message_text("Задание не найдено")
        return

    category_name = CATEGORIES.get(task['category'], {}).get('name', task['category'])
    can_take, reason = db.can_take_task(user_id)

    task_text = (
        f"📋 Задание #{task_id}\n\n"
        f"📁 Категория: {category_name}\n"
        f"🔗 Ссылка: {task['link']}\n"
        f"🔢 Необходимо отзывов: {task['total_reviews']}\n"
        f"✅ Уже выполнено: {task['completed_reviews']}\n"
        f"💰 Цена за отзыв: {task['price']}₽\n\n"
    )

    if not can_take and reason:
        task_text += f"⏳ Вы сможете взять новое задание через: {reason}\n\n"

    await query.edit_message_text(
        task_text,
        reply_markup=kb.task_detail_keyboard(task_id, can_take)
    )


async def take_task(query, task_id: int, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Взять задание"""
    can_take, reason = db.can_take_task(user_id)

    if not can_take:
        await query.edit_message_text(
            f"⏳ Вы не можете взять задание сейчас.\n"
            f"Доступно через: {reason}",
            reply_markup=kb.back_to_main_keyboard()
        )
        return

    success = db.take_task(user_id, task_id)

    if success:
        task = db.get_task(task_id)
        category = task['category']

        # Получаем текст для отзыва
        review_text = db.get_review_text(category)
        if not review_text:
            review_text = "Текст для отзыва не найден. Обратитесь к администратору."

        await query.edit_message_text(
            f"✅ Задание взято!\n\n"
            f"📋 Категория: {CATEGORIES.get(category, {}).get('name', category)}\n"
            f"🔗 Ссылка: {task['link']}\n\n"
            f"✏️ Текст для отзыва:\n\n"
            f"{review_text}\n\n"
            f"📸 После публикации отзыва отправьте скриншот в этот чат.",
            reply_markup=kb.back_to_main_keyboard()
        )

        # Сохраняем task_id в user_data
        context.user_data['active_task_id'] = task_id
    else:
        await query.edit_message_text(
            "❌ Не удалось взять задание.\n"
            "Возможно, вы уже взяли это задание или места закончились.",
            reply_markup=kb.back_to_main_keyboard()
        )


async def check_active_task(query, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Проверить активное задание"""
    user_task = db.get_user_active_task(user_id)

    if not user_task:
        await query.edit_message_text(
            "📭 У вас нет активных заданий.\n"
            "Вы можете взять задание из списка.",
            reply_markup=kb.tasks_menu(True)
        )
        return

    category_name = CATEGORIES.get(user_task['category'], {}).get('name', user_task['category'])

    task_text = (
        f"📋 Активное задание\n\n"
        f"📁 Категория: {category_name}\n"
        f"🔗 Ссылка: {user_task['link']}\n"
        f"💰 Цена: {user_task['price']}₽\n\n"
        f"📸 Отправьте скриншот опубликованного отзыва в этот чат."
    )

    # Сохраняем task_id в user_data
    context.user_data['active_task_id'] = user_task['task_id']

    await query.edit_message_text(
        task_text,
        reply_markup=kb.back_to_main_keyboard()
    )


async def show_top(query, top_users, period: str):
    """Показать топ пользователей"""
    if not top_users:
        await query.edit_message_text(
            f"🏆 Топ за {period} пуст.\n\n"
            f"Будьте первым! Выполняйте задания и попадите в топ.",
            reply_markup=kb.top_menu()
        )
        return

    top_text = f"🏆 Топ за {period}\n\n"

    for i, user in enumerate(top_users, 1):
        username = user['username'] or f"ID: {user['user_id']}"
        top_text += f"{i}. {username} - {user['review_count']} отзывов ({user['total_earned']:.2f}₽)\n"

    await query.edit_message_text(
        top_text,
        reply_markup=kb.top_menu()
    )


async def show_review_detail(query, review_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Показать детали отзыва для админа"""
    review = db.get_review(review_id)
    if not review:
        await query.edit_message_text("Отзыв не найдено")
        return

    category_name = CATEGORIES.get(review['category'], {}).get('name', review['category'])
    username = review['username'] or f"ID: {review['user_id']}"

    review_text = (
        f"✅ Отзыв #{review_id}\n\n"
        f"👤 Пользователь: {username}\n"
        f"📁 Категория: {category_name}\n"
        f"🔗 Ссылка: {review['link']}\n"
        f"💰 Цена: {review['price']}₽\n"
        f"📅 Дата: {review['created_at']}\n\n"
        f"📸 Скриншот:"
    )

    await query.edit_message_text(review_text)

    # Отправляем фото
    try:
        await context.bot.send_photo(
            chat_id=query.message.chat_id,
            photo=review['screenshot_file_id'],
            reply_markup=kb.admin_review_detail_keyboard(review_id)
        )
    except Exception as e:
        logger.error(f"Не удалось отправить фото: {e}")
        await query.edit_message_text(
            f"{review_text}\n\n"
            f"❌ Не удалось загрузить скриншот (файл удален)",
            reply_markup=kb.admin_review_detail_keyboard(review_id)
        )


async def show_withdrawal_detail(query, withdrawal_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Показать детали заявки на вывод"""
    with db.connect() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT w.*, u.username 
            FROM withdrawals w
            JOIN users u ON w.user_id = u.user_id
            WHERE w.withdrawal_id = ?
        ''', (withdrawal_id,))
        withdrawal = cursor.fetchone()

        if not withdrawal:
            await query.edit_message_text("Заявка не найдена")
            return

        method_text = "💳 На карту" if withdrawal['method'] == 'card' else "💎 В криптовалюте"
        username = withdrawal['username'] or f"ID: {withdrawal['user_id']}"

        withdrawal_text = (
            f"💰 Заявка на вывод #{withdrawal_id}\n\n"
            f"👤 Пользователь: {username}\n"
            f"📋 Способ: {method_text}\n"
            f"💰 Сумма: {withdrawal['amount']}₽\n"
            f"📅 Дата: {withdrawal['created_at']}\n"
            f"🔍 Реквизиты: {withdrawal['details']}"
        )

        await query.edit_message_text(
            withdrawal_text,
            reply_markup=kb.admin_withdrawal_detail_keyboard(withdrawal_id)
        )


async def handle_deduct_balance_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение снятия баланса"""
    query = update.callback_query
    await query.answer()

    user = context.user_data.get('deduct_user')
    amount = context.user_data.get('deduct_amount')
    admin_id = query.from_user.id

    if not user or not amount:
        await query.edit_message_text("❌ Ошибка: данные не найдены")
        return ConversationHandler.END

    success = db.deduct_balance(user['user_id'], amount, admin_id, "Снятие администратором")

    if success:
        username_display = user['username'] if user['username'] else f"ID: {user['user_id']}"
        await query.edit_message_text(
            f"✅ Баланс пользователя успешно снят!\n\n"
            f"👤 Пользователь: {username_display}\n"
            f"💰 Снято: {amount}₽\n"
            f"📊 Новый баланс пользователя: {user['balance'] - amount}₽"
        )
    else:
        await query.edit_message_text(
            f"❌ Не удалось снять баланс.\n"
            f"Возможно, у пользователя недостаточно средств или произошла ошибка."
        )

    context.user_data.clear()
    return ConversationHandler.END
# ========== ОБРАБОТЧИКИ СООБЩЕНИЙ ==========

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка фото (скриншотов отзывов)"""
    try:
        user_id = update.message.from_user.id

        # Проверяем пользователя
        user = await ensure_user_exists(update, context)
        if not user:
            await update.message.reply_text("Произошла ошибка. Попробуйте еще раз.")
            return

        # Проверяем, есть ли активное задание
        task_id = context.user_data.get('active_task_id')
        if not task_id:
            await update.message.reply_text(
                "У вас нет активных заданий. Сначала возьмите задание.",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            return

        # Проверяем, действительно ли есть активное задание
        user_task = db.get_user_active_task(user_id)
        if not user_task or user_task['task_id'] != task_id:
            await update.message.reply_text(
                "У вас нет активных заданий или задание не совпадает.",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            return

        # Получаем file_id самого большого фото
        photo = update.message.photo[-1]
        file_id = photo.file_id

        # Сохраняем отзыв в базу
        review_id = db.add_review(
            user_id=user_id,
            task_id=task_id,
            user_task_id=user_task['user_task_id'],
            screenshot_file_id=file_id
        )

        if review_id == -1:
            await update.message.reply_text(
                "❌ Ошибка при сохранении отзыва. Попробуйте еще раз.",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            return

        # Уведомляем администраторов
        await send_admin_notification(
            context,
            f"Новый отзыв #{review_id} от пользователя @{update.effective_user.username or user_id}\n"
            f"Задание: {user_task['link']}"
        )

        # Очищаем активное задание
        context.user_data.pop('active_task_id', None)

        await update.message.reply_text(
            "✅ Скриншот отправлен на проверку!\n\n"
            "Администратор проверит ваш отзыв в течение 24 часов.\n"
            "После одобрения деньги будут начислены на ваш баланс.",
            reply_markup=kb.main_menu(is_admin(user_id))
        )

    except Exception as e:
        logger.error(f"Ошибка в handle_photo: {e}")
        await update.message.reply_text(
            "Произошла ошибка при обработке скриншота. Попробуйте еще раз.",
            reply_markup=kb.main_menu(is_admin(update.effective_user.id))
        )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений"""
    try:
        user_id = update.message.from_user.id
        text = update.message.text

        # Проверяем пользователя
        user = await ensure_user_exists(update, context)
        if not user:
            await update.message.reply_text("Произошла ошибка. Попробуйте еще раз.")
            return

        # Проверяем, находится ли пользователь в состоянии диалога
        if 'state' not in context.user_data:
            # Если не в состоянии диалога, показываем главное меню
            await update.message.reply_text(
                "Выберите действие в меню:",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            return

        current_state = context.user_data.get('state')

        if current_state == WITHDRAW_AMOUNT:
            return await handle_withdraw_amount(update, context, text)

        elif current_state == WITHDRAW_DETAILS:
            return await handle_withdraw_details(update, context, text)

        elif current_state == ADD_TASK_CATEGORY:
            return await handle_add_task_category(update, context, text)

        elif current_state == ADD_TASK_LINK:
            return await handle_add_task_link(update, context, text)

        elif current_state == ADD_TASK_REVIEWS:
            return await handle_add_task_reviews(update, context, text)

        elif current_state == ADD_TASK_PRICE:
            return await handle_add_task_price(update, context, text)

        elif current_state == ADD_TEXT_CATEGORY:
            return await handle_add_text_category(update, context, text)

        elif current_state == ADD_TEXT_CONTENT:
            return await handle_add_text_content(update, context, text)

        elif current_state == EDIT_TASK_CATEGORY:
            return await handle_edit_task_category(update, context, text)

        elif current_state == EDIT_TASK_LINK:
            return await handle_edit_task_link(update, context, text)

        elif current_state == EDIT_TASK_REVIEWS:
            return await handle_edit_task_reviews(update, context, text)

        elif current_state == EDIT_TASK_PRICE:
            return await handle_edit_task_price(update, context, text)

        elif current_state == DEDUCT_BALANCE_USER:
            return await handle_deduct_balance_user(update, context, text)

        elif current_state == DEDUCT_BALANCE_AMOUNT:
            return await handle_deduct_balance_amount(update, context, text)

        # Если состояние не распознано
        else:
            await update.message.reply_text(
                "Выберите действие в меню:",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            context.user_data.clear()

    except Exception as e:
        logger.error(f"Ошибка в handle_text: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.main_menu(is_admin(update.effective_user.id))
        )


# ========== ОБРАБОТЧИКИ ДЛЯ ВЫВОДА СРЕДСТВ ==========

async def handle_withdraw_amount(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка суммы вывода"""
    try:
        # Проверяем, что введено число
        try:
            amount = float(text.replace(',', '.'))
        except ValueError:
            await update.message.reply_text(
                "❌ Пожалуйста, введите корректную сумму (только числа).\n"
                f"Минимальная сумма: {MIN_WITHDRAWAL}₽",
                reply_markup=kb.cancel_keyboard()
            )
            return WITHDRAW_AMOUNT

        # Проверяем минимальную сумму
        if amount < MIN_WITHDRAWAL:
            await update.message.reply_text(
                f"❌ Минимальная сумма вывода: {MIN_WITHDRAWAL}₽\n"
                "Введите сумму заново:",
                reply_markup=kb.cancel_keyboard()
            )
            return WITHDRAW_AMOUNT

        # Проверяем баланс
        user_id = update.message.from_user.id
        user = db.get_user(user_id)

        if user['balance'] < amount:
            await update.message.reply_text(
                f"❌ Недостаточно средств на балансе.\n"
                f"Ваш баланс: {user['balance']:.2f}₽\n"
                "Введите меньшую сумму:",
                reply_markup=kb.cancel_keyboard()
            )
            return WITHDRAW_AMOUNT

        # Сохраняем сумму
        context.user_data['withdraw_amount'] = amount

        # Запрашиваем реквизиты
        method = context.user_data.get('withdraw_method', 'card')

        if method == 'card':
            await update.message.reply_text(
                f"💰 Сумма: {amount}₽\n"
                "💳 Введите номер банковской карты (16-19 цифр):",
                reply_markup=kb.cancel_keyboard()
            )
        else:  # crypto
            await update.message.reply_text(
                f"💰 Сумма: {amount}₽\n"
                "💎 Введите адрес TON кошелька:",
                reply_markup=kb.cancel_keyboard()
            )

        context.user_data['state'] = WITHDRAW_DETAILS
        return WITHDRAW_DETAILS

    except Exception as e:
        logger.error(f"Ошибка в handle_withdraw_amount: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.main_menu(is_admin(update.effective_user.id))
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_withdraw_details(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка реквизитов вывода"""
    try:
        details = text.strip()
        method = context.user_data.get('withdraw_method', 'card')
        amount = context.user_data.get('withdraw_amount', 0)

        # Валидация реквизитов
        if method == 'card':
            # Убираем все нецифровые символы
            card_number = ''.join(filter(str.isdigit, details))
            if len(card_number) < 16 or len(card_number) > 19:
                await update.message.reply_text(
                    "❌ Некорректный номер карты. Должно быть 16-19 цифр.\n"
                    "Введите номер карты заново:",
                    reply_markup=kb.cancel_keyboard()
                )
                return WITHDRAW_DETAILS
            details = card_number

        elif method == 'crypto':
            if len(details) < 10:  # Минимальная длина TON адреса
                await update.message.reply_text(
                    "❌ Некорректный адрес TON кошелька.\n"
                    "Введите адрес заново:",
                    reply_markup=kb.cancel_keyboard()
                )
                return WITHDRAW_DETAILS

        # Создаем заявку на вывод
        user_id = update.message.from_user.id
        withdrawal_id = db.create_withdrawal(user_id, amount, method, details)

        if withdrawal_id == -1:
            await update.message.reply_text(
                "❌ Ошибка при создании заявки. Попробуйте еще раз.",
                reply_markup=kb.main_menu(is_admin(user_id))
            )
            # Очищаем данные
            context.user_data.clear()
            return ConversationHandler.END

        # Уведомляем администраторов
        method_text = "карту" if method == 'card' else "криптовалюту"
        await send_admin_notification(
            context,
            f"Новая заявка на вывод #{withdrawal_id}\n"
            f"Пользователь: @{update.effective_user.username or user_id}\n"
            f"Сумма: {amount}₽ на {method_text}"
        )

        await update.message.reply_text(
            f"✅ Заявка на вывод #{withdrawal_id} создана!\n\n"
            f"💰 Сумма: {amount}₽\n"
            f"📋 Способ: {'💳 На карту' if method == 'card' else '💎 В криптовалюте'}\n"
            f"⏳ Статус: на проверке\n\n"
            "Администратор обработает вашу заявку в течение 24 часов.",
            reply_markup=kb.main_menu(is_admin(user_id))
        )

        # Очищаем данные
        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_withdraw_details: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.main_menu(is_admin(update.effective_user.id))
        )
        context.user_data.clear()
        return ConversationHandler.END


# ========== ОБРАБОТЧИКИ ДЛЯ ДОБАВЛЕНИЯ ЗАДАНИЙ ==========

async def handle_add_task_category(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка категории при добавлении задания"""
    try:
        # Проверяем, что это админ
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем, что категория валидная
        if text in CATEGORIES or text.startswith('category_'):
            category = text if text in CATEGORIES else text.split('_')[1]

            if category not in CATEGORIES:
                await update.message.reply_text(
                    "❌ Некорректная категория. Выберите из списка:",
                    reply_markup=kb.categories_keyboard()
                )
                return ADD_TASK_CATEGORY

            context.user_data['task_category'] = category
            context.user_data['state'] = ADD_TASK_LINK

            await update.message.reply_text(
                f"📁 Категория: {CATEGORIES[category]['name']}\n\n"
                "🔗 Введите ссылку на задание (начинается с http:// или https://):",
                reply_markup=kb.cancel_keyboard()
            )
            return ADD_TASK_LINK

        else:
            await update.message.reply_text(
                "❌ Некорректная категория. Выберите из списка:",
                reply_markup=kb.categories_keyboard()
            )
            return ADD_TASK_CATEGORY

    except Exception as e:
        logger.error(f"Ошибка в handle_add_task_category: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_add_task_link(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка ссылки при добавлении задания"""
    try:
        # Проверяем формат ссылки
        if not (text.startswith('http://') or text.startswith('https://')):
            await update.message.reply_text(
                "❌ Ссылка должна начинаться с http:// или https://\n"
                "Введите ссылку заново:",
                reply_markup=kb.cancel_keyboard()
            )
            return ADD_TASK_LINK

        context.user_data['task_link'] = text
        context.user_data['state'] = ADD_TASK_REVIEWS

        await update.message.reply_text(
            f"🔗 Ссылка: {text}\n\n"
            "🔢 Введите количество отзывов для этого задания (число):",
            reply_markup=kb.cancel_keyboard()
        )
        return ADD_TASK_REVIEWS

    except Exception as e:
        logger.error(f"Ошибка в handle_add_task_link: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_add_task_reviews(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка количества отзывов при добавлении задания"""
    try:
        # Проверяем, что введено число
        try:
            reviews = int(text)
            if reviews <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите положительное целое число (например, 10):",
                reply_markup=kb.cancel_keyboard()
            )
            return ADD_TASK_REVIEWS

        context.user_data['task_reviews'] = reviews
        context.user_data['state'] = ADD_TASK_PRICE

        category = context.user_data.get('task_category', 'other')
        default_price = CATEGORIES.get(category, {}).get('price', 30)

        await update.message.reply_text(
            f"🔢 Количество отзывов: {reviews}\n\n"
            f"💰 Рекомендованная цена для категории: {default_price}₽\n"
            "Введите цену за один отзыв (в рублях):",
            reply_markup=kb.cancel_keyboard()
        )
        return ADD_TASK_PRICE

    except Exception as e:
        logger.error(f"Ошибка в handle_add_task_reviews: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_add_task_price(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка цены при добавлении задания"""
    try:
        # Проверяем, что введено число
        try:
            price = float(text.replace(',', '.'))
            if price <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите положительное число (например, 50):",
                reply_markup=kb.cancel_keyboard()
            )
            return ADD_TASK_PRICE

        # Получаем все данные
        category = context.user_data.get('task_category', 'other')
        link = context.user_data.get('task_link', '')
        reviews = context.user_data.get('task_reviews', 1)

        # Создаем задание в базе
        user_id = update.message.from_user.id
        task_id = db.add_task(category, link, reviews, price, user_id)

        if task_id == -1:
            await update.message.reply_text(
                "❌ Ошибка при создании задания",
                reply_markup=kb.admin_menu()
            )
        else:
            category_name = CATEGORIES.get(category, {}).get('name', category)

            await update.message.reply_text(
                f"✅ Задание #{task_id} создано!\n\n"
                f"📁 Категория: {category_name}\n"
                f"🔗 Ссылка: {link}\n"
                f"🔢 Количество отзывов: {reviews}\n"
                f"💰 Цена за отзыв: {price}₽\n"
                f"💵 Общий бюджет: {price * reviews}₽",
                reply_markup=kb.admin_menu()
            )

        # Очищаем данные
        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_add_task_price: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


# ========== ОБРАБОТЧИКИ ДЛЯ РЕДАКТИРОВАНИЯ ЗАДАНИЙ ==========

async def handle_edit_task_category(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка изменения категории задания"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        task_id = context.user_data.get('edit_task_id')
        if not task_id:
            await update.message.reply_text("Ошибка: не найден ID задания")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем категорию
        if text in CATEGORIES or text.startswith('category_'):
            category = text if text in CATEGORIES else text.split('_')[1]

            if category not in CATEGORIES:
                await update.message.reply_text(
                    "❌ Некорректная категория. Выберите из списка:",
                    reply_markup=kb.categories_keyboard()
                )
                return EDIT_TASK_CATEGORY

            # Обновляем задание
            success = db.update_task(task_id, category=category)

            if success:
                category_name = CATEGORIES[category]['name']
                await update.message.reply_text(
                    f"✅ Категория задания #{task_id} изменена на: {category_name}",
                    reply_markup=kb.admin_menu()
                )
            else:
                await update.message.reply_text(
                    "❌ Ошибка при обновлении категории",
                    reply_markup=kb.admin_menu()
                )

            context.user_data.clear()
            return ConversationHandler.END

        else:
            await update.message.reply_text(
                "❌ Некорректная категория. Выберите из списка:",
                reply_markup=kb.categories_keyboard()
            )
            return EDIT_TASK_CATEGORY

    except Exception as e:
        logger.error(f"Ошибка в handle_edit_task_category: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_edit_task_link(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка изменения ссылки задания"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        task_id = context.user_data.get('edit_task_id')
        if not task_id:
            await update.message.reply_text("Ошибка: не найден ID задания")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем формат ссылки
        if not (text.startswith('http://') or text.startswith('https://')):
            await update.message.reply_text(
                "❌ Ссылка должна начинаться с http:// или https://\n"
                "Введите ссылку заново:",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_LINK

        # Обновляем задание
        success = db.update_task(task_id, link=text)

        if success:
            await update.message.reply_text(
                f"✅ Ссылка задания #{task_id} обновлена",
                reply_markup=kb.admin_menu()
            )
        else:
            await update.message.reply_text(
                "❌ Ошибка при обновлении ссылки",
                reply_markup=kb.admin_menu()
            )

        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_edit_task_link: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_edit_task_reviews(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка изменения количества отзывов"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        task_id = context.user_data.get('edit_task_id')
        if not task_id:
            await update.message.reply_text("Ошибка: не найден ID задания")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем, что введено число
        try:
            reviews = int(text)
            if reviews <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите положительное целое число:",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_REVIEWS

        # Проверяем, что новое количество не меньше уже выполненных
        task = db.get_task(task_id)
        if reviews < task['completed_reviews']:
            await update.message.reply_text(
                f"❌ Новое количество ({reviews}) не может быть меньше уже выполненных ({task['completed_reviews']})\n"
                "Введите число заново:",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_REVIEWS

        # Обновляем задание
        success = db.update_task(task_id, total_reviews=reviews)

        if success:
            await update.message.reply_text(
                f"✅ Количество отзывов задания #{task_id} изменено на: {reviews}",
                reply_markup=kb.admin_menu()
            )
        else:
            await update.message.reply_text(
                "❌ Ошибка при обновлении количества отзывов",
                reply_markup=kb.admin_menu()
            )

        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_edit_task_reviews: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_edit_task_price(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка изменения цены задания"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        task_id = context.user_data.get('edit_task_id')
        if not task_id:
            await update.message.reply_text("Ошибка: не найден ID задания")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем, что введено число
        try:
            price = float(text.replace(',', '.'))
            if price <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите положительное число (например, 50):",
                reply_markup=kb.cancel_keyboard()
            )
            return EDIT_TASK_PRICE

        # Обновляем задание
        success = db.update_task(task_id, price=price)

        if success:
            await update.message.reply_text(
                f"✅ Цена задания #{task_id} изменена на: {price}₽",
                reply_markup=kb.admin_menu()
            )
        else:
            await update.message.reply_text(
                "❌ Ошибка при обновлении цены",
                reply_markup=kb.admin_menu()
            )

        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_edit_task_price: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


# ========== ОБРАБОТЧИКИ ДЛЯ ТЕКСТОВ ОТЗЫВОВ ==========

async def handle_add_text_category(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка категории при добавлении текста"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем категорию
        if text in CATEGORIES or text.startswith('category_'):
            category = text if text in CATEGORIES else text.split('_')[1]

            if category not in CATEGORIES:
                await update.message.reply_text(
                    "❌ Некорректная категория. Выберите из списка:",
                    reply_markup=kb.categories_keyboard()
                )
                return ADD_TEXT_CATEGORY

            context.user_data['text_category'] = category
            context.user_data['state'] = ADD_TEXT_CONTENT

            await update.message.reply_text(
                f"📁 Категория: {CATEGORIES[category]['name']}\n\n"
                "📝 Введите текст для отзыва (можно несколько вариантов через пустую строку):",
                reply_markup=kb.cancel_keyboard()
            )
            return ADD_TEXT_CONTENT

        else:
            await update.message.reply_text(
                "❌ Некорректная категория. Выберите из списка:",
                reply_markup=kb.categories_keyboard()
            )
            return ADD_TEXT_CATEGORY

    except Exception as e:
        logger.error(f"Ошибка в handle_add_text_category: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_add_text_content(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка текста при добавлении"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        category = context.user_data.get('text_category', 'other')

        # Разделяем текст на отдельные отзывы (по пустым строкам)
        reviews = [r.strip() for r in text.split('\n\n') if r.strip()]

        added_count = 0
        for review in reviews:
            if db.add_review_text(category, review):
                added_count += 1

        category_name = CATEGORIES.get(category, {}).get('name', category)

        await update.message.reply_text(
            f"✅ Добавлено {added_count} текстов для категории '{category_name}'",
            reply_markup=kb.admin_menu()
        )

        context.user_data.clear()
        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Ошибка в handle_add_text_content: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


# ========== ОБРАБОТЧИКИ ДЛЯ СНЯТИЯ БАЛАНСА ==========

async def handle_deduct_balance_user(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка username пользователя для снятия баланса"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        user_input = text.strip()

        # Ищем пользователя
        target_user = None
        if user_input.isdigit():
            # Поиск по ID
            target_user = db.get_user(int(user_input))
        else:
            # Поиск по username
            target_user = db.get_user_by_username(user_input)

        if not target_user:
            await update.message.reply_text(
                "❌ Пользователь не найден.\n"
                "Введите username или ID пользователя заново:",
                reply_markup=kb.cancel_keyboard()
            )
            return DEDUCT_BALANCE_USER

        # Сохраняем пользователя
        context.user_data['deduct_user'] = target_user
        context.user_data['state'] = DEDUCT_BALANCE_AMOUNT

        username_display = target_user['username'] if target_user['username'] else "нет"
        await update.message.reply_text(
            f"👤 Пользователь найден:\n"
            f"Username: @{username_display}\n"
            f"ID: {target_user['user_id']}\n"
            f"Баланс: {target_user['balance']}₽\n\n"
            "Введите сумму для снятия (в рублях):",
            reply_markup=kb.cancel_keyboard()
        )
        return DEDUCT_BALANCE_AMOUNT

    except Exception as e:
        logger.error(f"Ошибка в handle_deduct_balance_user: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END


async def handle_deduct_balance_amount(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    """Обработка суммы для снятия баланса"""
    try:
        user_id = update.message.from_user.id
        if not is_admin(user_id):
            await update.message.reply_text("⛔ У вас нет доступа")
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем, что введено число
        try:
            amount = float(text.replace(',', '.'))
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "❌ Введите положительное число (например, 100):",
                reply_markup=kb.cancel_keyboard()
            )
            return DEDUCT_BALANCE_AMOUNT

        # Получаем пользователя
        target_user = context.user_data.get('deduct_user')
        if not target_user:
            await update.message.reply_text(
                "❌ Ошибка: пользователь не найден. Начните заново.",
                reply_markup=kb.admin_menu()
            )
            context.user_data.clear()
            return ConversationHandler.END

        # Проверяем, что сумма не превышает баланс
        if amount > target_user['balance']:
            await update.message.reply_text(
                f"❌ Сумма превышает баланс пользователя ({target_user['balance']}₽).\n"
                "Введите меньшую сумму:",
                reply_markup=kb.cancel_keyboard()
            )
            return DEDUCT_BALANCE_AMOUNT

        # Сохраняем сумму
        context.user_data['deduct_amount'] = amount

        # Показываем подтверждение
        username_display = target_user['username'] if target_user['username'] else str(target_user['user_id'])
        await update.message.reply_text(
            f"⚠️ Подтвердите снятие баланса:\n\n"
            f"👤 Пользователь: @{username_display}\n"
            f"💰 Текущий баланс: {target_user['balance']}₽\n"
            f"💸 Сумма для снятия: {amount}₽\n"
            f"📊 Баланс после снятия: {target_user['balance'] - amount}₽\n\n"
            f"Вы уверены?",
            reply_markup=kb.confirm_deduct_keyboard()
        )

        context.user_data['state'] = DEDUCT_BALANCE_CONFIRM
        return DEDUCT_BALANCE_CONFIRM

    except Exception as e:
        logger.error(f"Ошибка в handle_deduct_balance_amount: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте еще раз.",
            reply_markup=kb.admin_menu()
        )
        context.user_data.clear()
        return ConversationHandler.END
# ========== ОБРАБОТЧИКИ ОТМЕНЫ ==========

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик отмены"""
    user_id = update.effective_user.id

    # Очищаем данные
    context.user_data.clear()

    await update.message.reply_text(
        "❌ Операция отменена.",
        reply_markup=kb.main_menu(is_admin(user_id))
    )

    return ConversationHandler.END


# ========== СОЗДАНИЕ HANDLERS ==========

def create_conversation_handlers():
    """Создание всех ConversationHandler"""

    # Handler для вывода средств
    withdraw_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^(withdraw_card|withdraw_crypto)$')
        ],
        states={
            WITHDRAW_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ],
            WITHDRAW_DETAILS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для добавления задания
    add_task_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^admin_add_task$')
        ],
        states={
            ADD_TASK_CATEGORY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(category_|cancel|exit)')
            ],
            ADD_TASK_LINK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ],
            ADD_TASK_REVIEWS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ],
            ADD_TASK_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для добавления текста
    add_text_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^admin_add_text$')
        ],
        states={
            ADD_TEXT_CATEGORY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(category_|cancel|exit)')
            ],
            ADD_TEXT_CONTENT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для редактирования категории
    edit_task_category_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^edit_task_category_')
        ],
        states={
            EDIT_TASK_CATEGORY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(category_|cancel|exit)')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для редактирования ссылки
    edit_task_link_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^edit_task_link_')
        ],
        states={
            EDIT_TASK_LINK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для редактирования количества отзывов
    edit_task_reviews_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^edit_task_reviews_')
        ],
        states={
            EDIT_TASK_REVIEWS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для редактирования цены
    edit_task_price_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^edit_task_price_')
        ],
        states={
            EDIT_TASK_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    # Handler для снятия баланса администратором
    deduct_balance_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(handle_callback, pattern='^admin_deduct_balance$')
        ],
        states={
            DEDUCT_BALANCE_USER: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ],
            DEDUCT_BALANCE_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text),
                CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
            ],
            DEDUCT_BALANCE_CONFIRM: [
                CallbackQueryHandler(handle_callback, pattern='^(confirm_deduct|cancel_deduct|exit)$')
            ]
        },
        fallbacks=[
            CommandHandler('start', start_command),
            CommandHandler('cancel', cancel),
            CallbackQueryHandler(handle_callback, pattern='^(cancel|exit)$')
        ],
        map_to_parent={
            ConversationHandler.END: ConversationHandler.END
        }
    )

    return [
        withdraw_handler,
        add_task_handler,
        add_text_handler,
        edit_task_category_handler,
        edit_task_link_handler,
        edit_task_reviews_handler,
        edit_task_price_handler,
        deduct_balance_handler
    ]