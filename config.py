import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv('BOT_TOKEN')
ADMIN_IDS = list(map(int, os.getenv('ADMIN_IDS', '').split(','))) if os.getenv('ADMIN_IDS') else []
DB_PATH = os.getenv('DB_PATH', 'bot.db')
MIN_WITHDRAWAL = int(os.getenv('MIN_WITHDRAWAL', 100))
ADMIN_BONUS_PER_REVIEW = float(os.getenv('ADMIN_BONUS_PER_REVIEW', 15))
REFERRAL_PERCENTS = [10, 5]  # Первый и второй уровень

# Категории заданий и цены
CATEGORIES = {
    'yandex': {'name': 'Яндекс Карты', 'price': 50},
    '2gis': {'name': '2ГИС', 'price': 40},
    'other': {'name': 'Другое', 'price': 30}
}

# Проверка обязательных переменных
if not TOKEN:
    raise ValueError("BOT_TOKEN не установлен в .env файле")
if not ADMIN_IDS:
    print("⚠️ ADMIN_IDS не установлены, бот запустится без администраторов")