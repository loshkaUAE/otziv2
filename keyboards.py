from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from config import CATEGORIES


# ========== Главные меню ==========

def main_menu(is_admin: bool = False) -> InlineKeyboardMarkup:
    """Главное меню"""
    buttons = [
        [InlineKeyboardButton("📋 Задания", callback_data='tasks')],
        [InlineKeyboardButton("👤 Профиль", callback_data='profile')],
        [InlineKeyboardButton("💰 Вывод средств", callback_data='withdraw_menu')],
        [InlineKeyboardButton("💎 Крипто-вывод", callback_data='crypto_withdraw')],
        [InlineKeyboardButton("👥 Рефералы", callback_data='referrals')],
        [InlineKeyboardButton("📞 Поддержка", callback_data='support')],
        [InlineKeyboardButton("📰 Новости", callback_data='news')],
        [InlineKeyboardButton("🏆 Топ", callback_data='top')],
    ]

    if is_admin:
        buttons.append([InlineKeyboardButton("⚙️ Админ-панель", callback_data='admin')])

    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def admin_menu() -> InlineKeyboardMarkup:
    """Меню администратора"""
    buttons = [
        [InlineKeyboardButton("➕ Добавить задание", callback_data='admin_add_task')],
        [InlineKeyboardButton("✏️ Редактировать задания", callback_data='admin_edit_tasks')],
        [InlineKeyboardButton("✅ Проверить отзывы", callback_data='admin_check_reviews')],
        [InlineKeyboardButton("💰 Управление выплатами", callback_data='admin_withdrawals')],
        [InlineKeyboardButton("📝 Управление текстами", callback_data='admin_texts')],
        [InlineKeyboardButton("📊 Статистика", callback_data='admin_stats')],
        [InlineKeyboardButton("💸 Снять баланс", callback_data='admin_deduct_balance')],
        [InlineKeyboardButton("🔙 В главное меню", callback_data='back_to_main')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


# ========== Меню заданий ==========

def tasks_menu(tasks_exist: bool = True) -> InlineKeyboardMarkup:
    """Меню заданий"""
    buttons = []
    if tasks_exist:
        buttons.append([InlineKeyboardButton("📋 Список заданий", callback_data='tasks_list')])
    buttons.append([InlineKeyboardButton("🔄 Проверить активное задание", callback_data='check_active_task')])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])
    return InlineKeyboardMarkup(buttons)


def tasks_list_keyboard(tasks, page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список заданий с пагинацией"""
    buttons = []

    start_idx = page * per_page
    end_idx = start_idx + per_page

    for task in tasks[start_idx:end_idx]:
        task_id = task['task_id']
        category_name = CATEGORIES.get(task['category'], {}).get('name', task['category'])
        button_text = f"{category_name} - {task['price']}₽ ({task['completed_reviews']}/{task['total_reviews']})"
        buttons.append([InlineKeyboardButton(button_text, callback_data=f'task_{task_id}')])

    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f'tasks_page_{page - 1}'))

    if end_idx < len(tasks):
        nav_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=f'tasks_page_{page + 1}'))

    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='tasks')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def task_detail_keyboard(task_id: int, can_take: bool = True) -> InlineKeyboardMarkup:
    """Детали задания"""
    buttons = []

    if can_take:
        buttons.append([InlineKeyboardButton("✅ Взять задание", callback_data=f'take_task_{task_id}')])

    buttons.append([InlineKeyboardButton("📋 К списку заданий", callback_data='tasks_list')])
    buttons.append([InlineKeyboardButton("🔙 В главное меню", callback_data='back_to_main')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


# ========== Меню вывода ==========

def withdraw_menu() -> InlineKeyboardMarkup:
    """Меню вывода средств"""
    buttons = [
        [InlineKeyboardButton("💳 На карту", callback_data='withdraw_card')],
        [InlineKeyboardButton("💎 В криптовалюте (TON)", callback_data='withdraw_crypto')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def withdraw_confirm_keyboard(method: str) -> InlineKeyboardMarkup:
    """Подтверждение вывода"""
    buttons = [
        [InlineKeyboardButton("✅ Подтвердить", callback_data=f'confirm_withdraw_{method}')],
        [InlineKeyboardButton("❌ Отменить", callback_data='withdraw_menu')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


# ========== Меню рефералов ==========

def referrals_menu(ref_code: str) -> InlineKeyboardMarkup:
    """Меню рефералов"""
    buttons = [
        [InlineKeyboardButton("📋 Мои рефералы", callback_data='my_referrals')],
        [InlineKeyboardButton("🔗 Скопировать ссылку", callback_data=f'copy_ref_{ref_code}')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


# ========== Меню топа ==========

def top_menu() -> InlineKeyboardMarkup:
    """Меню топа"""
    buttons = [
        [InlineKeyboardButton("📅 Топ недели", callback_data='top_week')],
        [InlineKeyboardButton("📊 Топ месяца", callback_data='top_month')],
        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_main')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


# ========== Админские клавиатуры ==========

def admin_reviews_keyboard(reviews, page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список отзывов для проверки"""
    buttons = []

    start_idx = page * per_page
    end_idx = start_idx + per_page

    for review in reviews[start_idx:end_idx]:
        review_id = review['review_id']
        username = review['username'] or f"ID: {review['user_id']}"
        button_text = f"#{review_id} - {username}"
        buttons.append([InlineKeyboardButton(button_text, callback_data=f'review_{review_id}')])

    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f'reviews_page_{page - 1}'))

    if end_idx < len(reviews):
        nav_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=f'reviews_page_{page + 1}'))

    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def admin_review_detail_keyboard(review_id: int) -> InlineKeyboardMarkup:
    """Детали отзыва для админа"""
    buttons = [
        [InlineKeyboardButton("✅ Одобрить", callback_data=f'approve_review_{review_id}')],
        [InlineKeyboardButton("❌ Отклонить", callback_data=f'reject_review_{review_id}')],
        [InlineKeyboardButton("📋 К списку отзывов", callback_data='admin_check_reviews')],
        [InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def admin_withdrawals_keyboard(withdrawals) -> InlineKeyboardMarkup:
    """Список заявок на вывод"""
    buttons = []

    for withdrawal in withdrawals:
        withdrawal_id = withdrawal['withdrawal_id']
        username = withdrawal['username'] or f"ID: {withdrawal['user_id']}"
        button_text = f"#{withdrawal_id} - {username} - {withdrawal['amount']}₽"
        buttons.append([InlineKeyboardButton(button_text, callback_data=f'withdrawal_{withdrawal_id}')])

    buttons.append([InlineKeyboardButton("🔄 Обновить", callback_data='admin_withdrawals')])
    buttons.append([InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def admin_withdrawal_detail_keyboard(withdrawal_id: int) -> InlineKeyboardMarkup:
    """Детали заявки на вывод"""
    buttons = [
        [InlineKeyboardButton("✅ Одобрить", callback_data=f'approve_withdrawal_{withdrawal_id}')],
        [InlineKeyboardButton("❌ Отклонить", callback_data=f'reject_withdrawal_{withdrawal_id}')],
        [InlineKeyboardButton("📋 К списку выплат", callback_data='admin_withdrawals')],
        [InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def admin_tasks_keyboard(tasks, page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список заданий для редактирования"""
    buttons = []

    start_idx = page * per_page
    end_idx = start_idx + per_page

    for task in tasks[start_idx:end_idx]:
        task_id = task['task_id']
        category_name = CATEGORIES.get(task['category'], {}).get('name', task['category'])
        hidden = "🚫 " if task['is_hidden'] else ""
        button_text = f"{hidden}#{task_id} - {category_name} ({task['completed_reviews']}/{task['total_reviews']})"
        buttons.append([InlineKeyboardButton(button_text, callback_data=f'edit_task_{task_id}')])

    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f'edit_tasks_page_{page - 1}'))

    if end_idx < len(tasks):
        nav_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=f'edit_tasks_page_{page + 1}'))

    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton("➕ Добавить задание", callback_data='admin_add_task')])
    buttons.append([InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)
def admin_task_edit_keyboard(task_id: int) -> InlineKeyboardMarkup:
    """Меню редактирования задания"""
    buttons = [
        [InlineKeyboardButton("📁 Изменить категорию", callback_data=f'edit_task_category_{task_id}')],
        [InlineKeyboardButton("🔗 Изменить ссылку", callback_data=f'edit_task_link_{task_id}')],
        [InlineKeyboardButton("🔢 Изменить количество", callback_data=f'edit_task_reviews_{task_id}')],
        [InlineKeyboardButton("💰 Изменить цену", callback_data=f'edit_task_price_{task_id}')],
        [InlineKeyboardButton("👁️ Скрыть/Показать", callback_data=f'toggle_task_hide_{task_id}')],
        [InlineKeyboardButton("🗑️ Удалить задание", callback_data=f'delete_task_{task_id}')],
        [InlineKeyboardButton("📋 К списку заданий", callback_data='admin_edit_tasks')],
        [InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def admin_texts_keyboard(texts, page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список текстов"""
    buttons = []

    start_idx = page * per_page
    end_idx = start_idx + per_page

    for text in texts[start_idx:end_idx]:
        text_id = text['text_id']
        category = CATEGORIES.get(text['category'], {}).get('name', text['category'])
        content_preview = text['content'][:30] + "..." if len(text['content']) > 30 else text['content']
        button_text = f"{category}: {content_preview}"
        buttons.append([InlineKeyboardButton(button_text, callback_data=f'view_text_{text_id}')])

    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f'texts_page_{page - 1}'))

    if end_idx < len(texts):
        nav_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=f'texts_page_{page + 1}'))

    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton("➕ Добавить текст", callback_data='admin_add_text')])
    buttons.append([InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def admin_text_detail_keyboard(text_id: int) -> InlineKeyboardMarkup:
    """Детали текста"""
    buttons = [
        [InlineKeyboardButton("🗑️ Удалить текст", callback_data=f'delete_text_{text_id}')],
        [InlineKeyboardButton("📋 К списку текстов", callback_data='admin_texts')],
        [InlineKeyboardButton("🔙 В админ-панель", callback_data='admin')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


# ========== Клавиатуры выбора ==========

def categories_keyboard() -> InlineKeyboardMarkup:
    """Выбор категории"""
    buttons = []
    for cat_id, cat_info in CATEGORIES.items():
        buttons.append([InlineKeyboardButton(cat_info['name'], callback_data=f'category_{cat_id}')])

    buttons.append([InlineKeyboardButton("❌ Отмена", callback_data='cancel')])
    buttons.append([InlineKeyboardButton("🚪 Выход", callback_data='exit')])

    return InlineKeyboardMarkup(buttons)


def cancel_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура отмены"""
    buttons = [
        [InlineKeyboardButton("❌ Отмена", callback_data='cancel')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def back_to_main_keyboard() -> InlineKeyboardMarkup:
    """Кнопка назад в главное меню"""
    buttons = [
        [InlineKeyboardButton("🔙 В главное меню", callback_data='back_to_main')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)


def confirm_deduct_keyboard() -> InlineKeyboardMarkup:
    """Подтверждение снятия баланса"""
    buttons = [
        [InlineKeyboardButton("✅ Подтвердить снятие", callback_data='confirm_deduct')],
        [InlineKeyboardButton("❌ Отменить", callback_data='cancel_deduct')],
        [InlineKeyboardButton("🚪 Выход", callback_data='exit')]
    ]
    return InlineKeyboardMarkup(buttons)