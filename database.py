import sqlite3
import logging
from datetime import datetime, timedelta
from typing import List, Tuple, Optional, Dict, Any
import uuid

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = None
        self.create_tables()

    def connect(self):
        """Создание подключения к базе данных"""
        if not self.conn:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
        return self.conn

    def create_tables(self):
        """Создание всех необходимых таблиц"""
        with self.connect() as conn:
            cursor = conn.cursor()

            # Пользователи
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    balance REAL DEFAULT 0,
                    admin_bonus REAL DEFAULT 0,
                    ref_code TEXT UNIQUE,
                    invited_by INTEGER,
                    completed_tasks INTEGER DEFAULT 0,
                    total_earned REAL DEFAULT 0,
                    is_active BOOLEAN DEFAULT 1,
                    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_task_time TIMESTAMP,
                    FOREIGN KEY (invited_by) REFERENCES users(user_id)
                )
            ''')

            # Задания
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT,
                    link TEXT,
                    total_reviews INTEGER,
                    completed_reviews INTEGER DEFAULT 0,
                    price REAL,
                    is_hidden BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    created_by INTEGER
                )
            ''')

            # Взятые задания
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS user_tasks (
                    user_task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    task_id INTEGER,
                    status TEXT DEFAULT 'in_progress',
                    taken_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (task_id) REFERENCES tasks(task_id),
                    UNIQUE(user_id, task_id)
                )
            ''')

            # Отзывы
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS reviews (
                    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    task_id INTEGER,
                    user_task_id INTEGER,
                    screenshot_file_id TEXT,
                    status TEXT DEFAULT 'pending',
                    reviewed_by INTEGER,
                    reviewed_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (task_id) REFERENCES tasks(task_id),
                    FOREIGN KEY (user_task_id) REFERENCES user_tasks(user_task_id),
                    FOREIGN KEY (reviewed_by) REFERENCES users(user_id)
                )
            ''')

            # Вывод средств
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS withdrawals (
                    withdrawal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    amount REAL,
                    method TEXT,
                    details TEXT,
                    status TEXT DEFAULT 'pending',
                    processed_by INTEGER,
                    processed_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (processed_by) REFERENCES users(user_id)
                )
            ''')

            # Тексты для отзывов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS texts (
                    text_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT,
                    content TEXT
                )
            ''')

            # История операций с балансом
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS balance_history (
                    operation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    admin_id INTEGER,
                    amount REAL,
                    operation_type TEXT,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (admin_id) REFERENCES users(user_id)
                )
            ''')

            # Индексы для производительности
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_ref_code ON users(ref_code)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_tasks_user_id ON user_tasks(user_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_reviews_status ON reviews(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_reviews_created_at ON reviews(created_at)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)')

            conn.commit()

    # ========== Методы для пользователей ==========

    def add_user(self, user_id: int, username: str, invited_by: int = None) -> bool:
        """Добавление нового пользователя"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                ref_code = str(uuid.uuid4())[:8].upper()

                cursor.execute('''
                    INSERT OR IGNORE INTO users (user_id, username, ref_code, invited_by)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, username, ref_code, invited_by))

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при добавлении пользователя {user_id}: {e}")
            return False

    def get_user(self, user_id: int) -> Optional[sqlite3.Row]:
        """Получение информации о пользователе"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
                return cursor.fetchone()
        except Exception as e:
            logger.error(f"Ошибка при получении пользователя {user_id}: {e}")
            return None

    def get_user_by_username(self, username: str) -> Optional[sqlite3.Row]:
        """Поиск пользователя по username"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                # Убираем @ если есть
                if username.startswith('@'):
                    username = username[1:]
                cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
                return cursor.fetchone()
        except Exception as e:
            logger.error(f"Ошибка при поиске пользователя по username {username}: {e}")
            return None

    def update_balance(self, user_id: int, amount: float, operation_type: str = 'task', admin_id: int = None,
                       reason: str = None) -> bool:
        """Обновление баланса пользователя с записью в историю"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Обновляем баланс
                cursor.execute('''
                    UPDATE users 
                    SET balance = balance + ?,
                        total_earned = total_earned + ?
                    WHERE user_id = ? AND balance + ? >= 0
                ''', (amount, max(amount, 0), user_id, amount))

                if cursor.rowcount > 0 and (admin_id or operation_type != 'task'):
                    # Записываем в историю
                    cursor.execute('''
                        INSERT INTO balance_history (user_id, admin_id, amount, operation_type, reason)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (user_id, admin_id, amount, operation_type, reason))

                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Ошибка при обновлении баланса {user_id}: {e}")
            return False

    def deduct_balance(self, user_id: int, amount: float, admin_id: int,
                       reason: str = "Снятие администратором") -> bool:
        """Снятие баланса пользователя администратором"""
        try:
            # Проверяем, что сумма положительная
            if amount <= 0:
                return False

            # Проверяем, что у пользователя достаточно средств
            user = self.get_user(user_id)
            if not user or user['balance'] < amount:
                return False

            # Снимаем баланс (отрицательное значение)
            return self.update_balance(user_id, -amount, 'admin_deduct', admin_id, reason)
        except Exception as e:
            logger.error(f"Ошибка при снятии баланса {user_id}: {e}")
            return False

    def update_admin_bonus(self, user_id: int, amount: float) -> bool:
        """Обновление бонусного баланса администратора"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE users 
                    SET admin_bonus = admin_bonus + ?
                    WHERE user_id = ?
                ''', (amount, user_id))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Ошибка при обновлении админ-бонуса {user_id}: {e}")
            return False

    def get_referrals(self, user_id: int, level: int = 1) -> List[sqlite3.Row]:
        """Получение рефералов пользователя"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                if level == 1:
                    cursor.execute('SELECT * FROM users WHERE invited_by = ?', (user_id,))
                elif level == 2:
                    cursor.execute('''
                        SELECT u2.* FROM users u1
                        JOIN users u2 ON u1.user_id = u2.invited_by
                        WHERE u1.invited_by = ?
                    ''', (user_id,))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении рефералов {user_id}: {e}")
            return []

    def get_referral_stats(self, user_id: int) -> Dict[str, Any]:
        """Статистика по рефералам"""
        level1 = self.get_referrals(user_id, 1)
        level2 = self.get_referrals(user_id, 2)

        return {
            'level1_count': len(level1),
            'level2_count': len(level2),
            'total_count': len(level1) + len(level2)
        }

    # ========== Методы для заданий ==========

    def add_task(self, category: str, link: str, total_reviews: int, price: float, created_by: int) -> int:
        """Добавление нового задания"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO tasks (category, link, total_reviews, price, created_by)
                    VALUES (?, ?, ?, ?, ?)
                ''', (category, link, total_reviews, price, created_by))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.error(f"Ошибка при добавлении задания: {e}")
            return -1

    def get_task(self, task_id: int) -> Optional[sqlite3.Row]:
        """Получение информации о задании"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM tasks WHERE task_id = ?', (task_id,))
                return cursor.fetchone()
        except Exception as e:
            logger.error(f"Ошибка при получении задания {task_id}: {e}")
            return None

    def get_available_tasks(self, user_id: int) -> List[sqlite3.Row]:
        """Получение доступных заданий для пользователя"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT t.* FROM tasks t
                    WHERE t.is_hidden = 0 
                    AND t.completed_reviews < t.total_reviews
                    AND NOT EXISTS (
                        SELECT 1 FROM user_tasks ut 
                        WHERE ut.user_id = ? AND ut.task_id = t.task_id
                    )
                    ORDER BY t.task_id DESC
                ''', (user_id,))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении заданий: {e}")
            return []

    def take_task(self, user_id: int, task_id: int) -> bool:
        """Взятие задания пользователем"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Проверяем, не взято ли уже задание
                cursor.execute('''
                    SELECT 1 FROM user_tasks 
                    WHERE user_id = ? AND task_id = ?
                ''', (user_id, task_id))
                if cursor.fetchone():
                    return False

                # Проверяем, есть ли свободные места
                cursor.execute('''
                    SELECT total_reviews, completed_reviews 
                    FROM tasks WHERE task_id = ?
                ''', (task_id,))
                task = cursor.fetchone()
                if not task or task['completed_reviews'] >= task['total_reviews']:
                    return False

                # Берем задание
                cursor.execute('''
                    INSERT INTO user_tasks (user_id, task_id)
                    VALUES (?, ?)
                ''', (user_id, task_id))

                # Обновляем время последнего задания
                cursor.execute('''
                    UPDATE users SET last_task_time = CURRENT_TIMESTAMP 
                    WHERE user_id = ?
                ''', (user_id,))

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при взятии задания: {e}")
            return False

    def get_user_active_task(self, user_id: int) -> Optional[sqlite3.Row]:
        """Получение активного задания пользователя"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT ut.*, t.* FROM user_tasks ut
                    JOIN tasks t ON ut.task_id = t.task_id
                    WHERE ut.user_id = ? AND ut.status = 'in_progress'
                    LIMIT 1
                ''', (user_id,))
                return cursor.fetchone()
        except Exception as e:
            logger.error(f"Ошибка при получении активного задания: {e}")
            return None

    def can_take_task(self, user_id: int) -> Tuple[bool, Optional[str]]:
        """Проверка, может ли пользователь взять задание (кулдаун 48 часов)"""
        try:
            user = self.get_user(user_id)
            if not user or user['last_task_time'] is None:
                return True, None

            last_time = datetime.strptime(user['last_task_time'], '%Y-%m-%d %H:%M:%S')
            cooldown_end = last_time + timedelta(hours=48)

            if datetime.now() < cooldown_end:
                time_left = cooldown_end - datetime.now()
                hours = int(time_left.total_seconds() // 3600)
                minutes = int((time_left.total_seconds() % 3600) // 60)
                return False, f"{hours}ч {minutes}м"

            return True, None
        except Exception as e:
            logger.error(f"Ошибка при проверке кулдауна: {e}")
            return True, None

    # ========== Методы для отзывов ==========

    def add_review(self, user_id: int, task_id: int, user_task_id: int, screenshot_file_id: str) -> int:
        """Добавление отзыва со скриншотом"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO reviews (user_id, task_id, user_task_id, screenshot_file_id)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, task_id, user_task_id, screenshot_file_id))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.error(f"Ошибка при добавлении отзыва: {e}")
            return -1

    def get_pending_reviews(self, limit: int = 10, offset: int = 0) -> List[sqlite3.Row]:
        """Получение отзывов на проверку"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT r.*, u.username, t.link, t.category 
                    FROM reviews r
                    JOIN users u ON r.user_id = u.user_id
                    JOIN tasks t ON r.task_id = t.task_id
                    WHERE r.status = 'pending'
                    ORDER BY r.created_at DESC
                    LIMIT ? OFFSET ?
                ''', (limit, offset))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении отзывов: {e}")
            return []

    def get_review(self, review_id: int) -> Optional[sqlite3.Row]:
        """Получение информации об отзыве"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT r.*, u.username, t.link, t.category, t.price 
                    FROM reviews r
                    JOIN users u ON r.user_id = u.user_id
                    JOIN tasks t ON r.task_id = t.task_id
                    WHERE r.review_id = ?
                ''', (review_id,))
                return cursor.fetchone()
        except Exception as e:
            logger.error(f"Ошибка при получении отзыва {review_id}: {e}")
            return None

    def approve_review(self, review_id: int, admin_id: int) -> bool:
        """Одобрение отзыва и начисление средств"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Получаем информацию об отзыве
                review = self.get_review(review_id)
                if not review:
                    return False

                user_id = review['user_id']
                task_id = review['task_id']
                price = review['price']

                # Начинаем транзакцию
                cursor.execute('BEGIN TRANSACTION')

                # Одобряем отзыв
                cursor.execute('''
                    UPDATE reviews 
                    SET status = 'approved', 
                        reviewed_by = ?,
                        reviewed_at = CURRENT_TIMESTAMP
                    WHERE review_id = ?
                ''', (admin_id, review_id))

                # Помечаем задание пользователя как выполненное
                cursor.execute('''
                    UPDATE user_tasks 
                    SET status = 'completed',
                        completed_at = CURRENT_TIMESTAMP
                    WHERE user_task_id = ?
                ''', (review['user_task_id'],))

                # Увеличиваем счетчик выполненных отзывов в задании
                cursor.execute('''
                    UPDATE tasks 
                    SET completed_reviews = completed_reviews + 1
                    WHERE task_id = ?
                ''', (task_id,))

                # Начисляем деньги пользователю
                cursor.execute('''
                    UPDATE users 
                    SET balance = balance + ?,
                        completed_tasks = completed_tasks + 1,
                        total_earned = total_earned + ?
                    WHERE user_id = ?
                ''', (price, price, user_id))

                # Записываем в историю
                cursor.execute('''
                    INSERT INTO balance_history (user_id, admin_id, amount, operation_type, reason)
                    VALUES (?, ?, ?, ?, ?)
                ''', (user_id, admin_id, price, 'task_approval', f'Одобрение отзыва #{review_id}'))

                # Начисляем бонус администратору
                cursor.execute('''
                    UPDATE users 
                    SET admin_bonus = admin_bonus + ?
                    WHERE user_id = ?
                ''', (15, admin_id))

                # Начисляем реферальные бонусы
                user = self.get_user(user_id)
                if user and user['invited_by']:
                    # Первый уровень (10%)
                    ref1_id = user['invited_by']
                    ref1_bonus = price * 0.10
                    if ref1_bonus > 0:
                        cursor.execute('''
                            UPDATE users SET balance = balance + ? 
                            WHERE user_id = ?
                        ''', (ref1_bonus, ref1_id))

                        cursor.execute('''
                            INSERT INTO balance_history (user_id, admin_id, amount, operation_type, reason)
                            VALUES (?, ?, ?, ?, ?)
                        ''', (ref1_id, admin_id, ref1_bonus, 'referral',
                              f'Реферальный бонус 1 уровня от пользователя {user_id}'))

                    # Второй уровень (5%)
                    ref1 = self.get_user(ref1_id)
                    if ref1 and ref1['invited_by']:
                        ref2_id = ref1['invited_by']
                        ref2_bonus = price * 0.05
                        if ref2_bonus > 0:
                            cursor.execute('''
                                UPDATE users SET balance = balance + ? 
                                WHERE user_id = ?
                            ''', (ref2_bonus, ref2_id))

                            cursor.execute('''
                                INSERT INTO balance_history (user_id, admin_id, amount, operation_type, reason)
                                VALUES (?, ?, ?, ?, ?)
                            ''', (ref2_id, admin_id, ref2_bonus, 'referral',
                                  f'Реферальный бонус 2 уровня от пользователя {user_id}'))

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при одобрении отзыва: {e}")
            conn.rollback()
            return False

    def reject_review(self, review_id: int, admin_id: int) -> bool:
        """Отклонение отзыва"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE reviews 
                    SET status = 'rejected', 
                        reviewed_by = ?,
                        reviewed_at = CURRENT_TIMESTAMP
                    WHERE review_id = ?
                ''', (admin_id, review_id))

                # Разблокируем задание для пользователя
                review = self.get_review(review_id)
                if review:
                    cursor.execute('''
                        DELETE FROM user_tasks 
                        WHERE user_task_id = ?
                    ''', (review['user_task_id'],))

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при отклонении отзыва: {e}")
            return False

    # ========== Методы для выводов ==========

    def create_withdrawal(self, user_id: int, amount: float, method: str, details: str) -> int:
        """Создание заявки на вывод"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Проверяем баланс
                user = self.get_user(user_id)
                if not user or user['balance'] < amount:
                    return -1

                # Списываем сумму с баланса
                cursor.execute('''
                    UPDATE users 
                    SET balance = balance - ?
                    WHERE user_id = ?
                ''', (amount, user_id))

                # Записываем в историю
                cursor.execute('''
                    INSERT INTO balance_history (user_id, amount, operation_type, reason)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, -amount, 'withdrawal_request', f'Заявка на вывод {method}'))

                # Создаем заявку
                cursor.execute('''
                    INSERT INTO withdrawals (user_id, amount, method, details)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, amount, method, details))

                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.error(f"Ошибка при создании вывода: {e}")
            return -1

    def get_pending_withdrawals(self) -> List[sqlite3.Row]:
        """Получение заявок на вывод"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT w.*, u.username 
                    FROM withdrawals w
                    JOIN users u ON w.user_id = u.user_id
                    WHERE w.status = 'pending'
                    ORDER BY w.created_at DESC
                ''')
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении выводов: {e}")
            return []

    def process_withdrawal(self, withdrawal_id: int, admin_id: int, approve: bool) -> bool:
        """Обработка заявки на вывод"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                if approve:
                    # Одобряем вывод
                    cursor.execute('''
                        UPDATE withdrawals 
                        SET status = 'approved',
                            processed_by = ?,
                            processed_at = CURRENT_TIMESTAMP
                        WHERE withdrawal_id = ?
                    ''', (admin_id, withdrawal_id))
                else:
                    # Отклоняем вывод и возвращаем деньги
                    cursor.execute('''
                        SELECT user_id, amount FROM withdrawals 
                        WHERE withdrawal_id = ?
                    ''', (withdrawal_id,))
                    withdrawal = cursor.fetchone()

                    if withdrawal:
                        cursor.execute('''
                            UPDATE users 
                            SET balance = balance + ?
                            WHERE user_id = ?
                        ''', (withdrawal['amount'], withdrawal['user_id']))

                        # Записываем в историю возврат средств
                        cursor.execute('''
                            INSERT INTO balance_history (user_id, admin_id, amount, operation_type, reason)
                            VALUES (?, ?, ?, ?, ?)
                        ''', (withdrawal['user_id'], admin_id, withdrawal['amount'], 'withdrawal_reject',
                              f'Отмена вывода #{withdrawal_id}'))

                    cursor.execute('''
                        UPDATE withdrawals 
                        SET status = 'rejected',
                            processed_by = ?,
                            processed_at = CURRENT_TIMESTAMP
                        WHERE withdrawal_id = ?
                    ''', (admin_id, withdrawal_id))

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при обработке вывода: {e}")
            return False

    # ========== Методы для статистики ==========

    def get_statistics(self) -> Dict[str, Any]:
        """Получение общей статистики"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Статистика по отзывам
                cursor.execute('''
                    SELECT 
                        COUNT(*) as total,
                        SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) as approved,
                        SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) as rejected,
                        SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending
                    FROM reviews
                ''')
                reviews_stats = cursor.fetchone()

                # Статистика по выплатам
                cursor.execute('''
                    SELECT 
                        COUNT(*) as total,
                        SUM(CASE WHEN status = 'approved' THEN amount ELSE 0 END) as total_amount
                    FROM withdrawals
                    WHERE status = 'approved'
                ''')
                withdrawals_stats = cursor.fetchone()

                # Статистика по пользователям
                cursor.execute('SELECT COUNT(*) FROM users')
                total_users = cursor.fetchone()[0]

                # Общий баланс всех пользователей
                cursor.execute('SELECT SUM(balance) as total_balance FROM users')
                total_balance = cursor.fetchone()['total_balance'] or 0

                return {
                    'total_reviews': reviews_stats['total'] if reviews_stats else 0,
                    'approved_reviews': reviews_stats['approved'] if reviews_stats else 0,
                    'rejected_reviews': reviews_stats['rejected'] if reviews_stats else 0,
                    'pending_reviews': reviews_stats['pending'] if reviews_stats else 0,
                    'total_withdrawals': withdrawals_stats['total'] if withdrawals_stats else 0,
                    'total_withdrawn': withdrawals_stats['total_amount'] if withdrawals_stats else 0,
                    'total_users': total_users,
                    'total_balance': total_balance
                }
        except Exception as e:
            logger.error(f"Ошибка при получении статистики: {e}")
            return {}

    def get_top_users(self, days: int = 30, limit: int = 3) -> List[sqlite3.Row]:
        """Получение топа пользователей за период"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                date_threshold = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')

                cursor.execute('''
                    SELECT 
                        u.user_id,
                        u.username,
                        COUNT(r.review_id) as review_count,
                        SUM(t.price) as total_earned
                    FROM users u
                    JOIN reviews r ON u.user_id = r.user_id
                    JOIN tasks t ON r.task_id = t.task_id
                    WHERE r.status = 'approved' 
                    AND r.reviewed_at >= ?
                    GROUP BY u.user_id
                    ORDER BY review_count DESC
                    LIMIT ?
                ''', (date_threshold, limit))

                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении топа: {e}")
            return []

    # ========== Методы для администраторов ==========

    def get_all_tasks(self) -> List[sqlite3.Row]:
        """Получение всех заданий"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT t.*, 
                        (SELECT COUNT(*) FROM user_tasks ut WHERE ut.task_id = t.task_id) as taken_count
                    FROM tasks t
                    ORDER BY t.task_id DESC
                ''')
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении всех заданий: {e}")
            return []

    def update_task(self, task_id: int, **kwargs) -> bool:
        """Обновление задания"""
        try:
            if not kwargs:
                return False

            with self.connect() as conn:
                cursor = conn.cursor()

                # Формируем запрос на обновление
                set_clause = ', '.join([f"{k} = ?" for k in kwargs.keys()])
                values = list(kwargs.values())
                values.append(task_id)

                cursor.execute(f'''
                    UPDATE tasks 
                    SET {set_clause}
                    WHERE task_id = ?
                ''', values)

                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Ошибка при обновлении задания: {e}")
            return False

    def delete_task(self, task_id: int) -> bool:
        """Удаление задания (только если нет активных отзывов)"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()

                # Проверяем, есть ли активные отзывы
                cursor.execute('''
                    SELECT COUNT(*) as active_reviews 
                    FROM user_tasks ut
                    JOIN reviews r ON ut.user_task_id = r.user_task_id
                    WHERE ut.task_id = ? AND r.status = 'pending'
                ''', (task_id,))

                result = cursor.fetchone()
                if result and result['active_reviews'] > 0:
                    return False

                # Удаляем задание
                cursor.execute('DELETE FROM tasks WHERE task_id = ?', (task_id,))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Ошибка при удалении задания: {e}")
            return False

    # ========== Методы для текстов отзывов ==========

    def get_review_text(self, category: str) -> Optional[str]:
        """Получение текста для отзыва по категории"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT content FROM texts 
                    WHERE category = ? 
                    ORDER BY RANDOM() 
                    LIMIT 1
                ''', (category,))
                result = cursor.fetchone()
                return result['content'] if result else None
        except Exception as e:
            logger.error(f"Ошибка при получении текста: {e}")
            return None

    def add_review_text(self, category: str, content: str) -> bool:
        """Добавление текста для отзыва"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO texts (category, content)
                    VALUES (?, ?)
                ''', (category, content))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Ошибка при добавлении текста: {e}")
            return False

    def get_all_texts(self) -> List[sqlite3.Row]:
        """Получение всех текстов"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM texts ORDER BY category')
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"Ошибка при получении текстов: {e}")
            return []

    def delete_text(self, text_id: int) -> bool:
        """Удаление текста"""
        try:
            with self.connect() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM texts WHERE text_id = ?', (text_id,))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Ошибка при удалении текста: {e}")
            return False