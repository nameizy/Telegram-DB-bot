import aiosqlite
from datetime import datetime

DB_PATH = "bookings.db"


async def init_db():
    """Создаёт таблицу bookings если её ещё нет."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                service_id TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        await db.commit()


async def add_booking(
    user_id: int,
    username: str | None,
    name: str,
    phone: str,
    service_id: str,
    date: str,
    time: str,
) -> int:
    """Добавляет новую заявку, возвращает id вставленной записи."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO bookings (user_id, username, name, phone, service_id, date, time, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, username, name, phone, service_id, date, time, datetime.now().isoformat()),
        )
        await db.commit()
        return cursor.lastrowid


async def get_user_bookings(user_id: int) -> list[dict]:
    """Возвращает все заявки конкретного юзера, отсортированные по дате."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM bookings WHERE user_id = ? ORDER BY date, time",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_all_bookings() -> list[dict]:
    """Возвращает все заявки (для админа), сортировка от свежих к старым."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM bookings ORDER BY created_at DESC") as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_booked_times(date: str) -> list[str]:
    """Возвращает список занятых слотов времени на указанную дату."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT time FROM bookings WHERE date = ?",
            (date,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]