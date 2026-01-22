from database import Database
from config import CATEGORIES
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init_database():
    """Инициализация базы данных с тестовыми данными"""
    db = Database('bot.db')

    print("✅ База данных инициализирована")
    print("📊 Таблицы созданы")

    # Проверяем подключение
    with db.connect() as conn:
        cursor = conn.cursor()

        # Проверяем количество пользователей
        cursor.execute('SELECT COUNT(*) FROM users')
        user_count = cursor.fetchone()[0]
        print(f"👥 Пользователей в базе: {user_count}")

        # Проверяем количество заданий
        cursor.execute('SELECT COUNT(*) FROM tasks')
        task_count = cursor.fetchone()[0]
        print(f"📋 Заданий в базе: {task_count}")

        # Проверяем количество текстов
        cursor.execute('SELECT COUNT(*) FROM texts')
        text_count = cursor.fetchone()[0]
        print(f"📝 Текстов в базе: {text_count}")

    print("\n🎯 Добавление тестовых данных...")

    # Добавляем тестовые тексты для отзывов
    test_texts = [
        ('yandex', 'Отличное заведение! Вкусная еда, вежливый персонал, уютная атмосфера. Обязательно вернусь еще!'),
        ('yandex', 'Очень понравилось! Большие порции, демократичные цены. Рекомендую всем!'),
        ('2gis', 'Замечательное место для отдыха с семьей. Детям очень понравилось, есть игровая зона.'),
        ('2gis', 'Быстрое обслуживание, вкусная кухня. Приятный интерьер и удобное расположение.'),
        ('other', 'Отличный сервис, качественные услуги. Сотрудники профессиональные и внимательные.'),
    ]

    added_texts = 0
    for category, content in test_texts:
        if db.add_review_text(category, content):
            added_texts += 1

    print(f"✅ Добавлено тестовых текстов: {added_texts}")
    print("\n🎉 Инициализация завершена!")
    print("🚀 Теперь можно запускать бота: python main.py")


if __name__ == '__main__':
    init_database()