"""Модуль работы с базой данных."""
import aiosqlite
import json
from pathlib import Path
from config import DATABASE_PATH


async def init_db():
    """Инициализация базы данных."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                budget REAL DEFAULT 0,
                goal TEXT DEFAULT 'balanced',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS fridge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                quantity REAL DEFAULT 1,
                unit TEXT DEFAULT 'шт',
                price_per_unit REAL DEFAULT 0,
                photo_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS recipe_ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipe_name TEXT NOT NULL,
                product_name TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit TEXT DEFAULT 'шт',
                price_per_unit REAL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                portions INTEGER DEFAULT 1,
                instructions TEXT
            )
        """)
        await db.commit()


async def get_or_create_user(user_id: int) -> dict:
    """Получить или создать пользователя."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row:
            return dict(row)
        await db.execute(
            "INSERT INTO users (user_id) VALUES (?)", (user_id,)
        )
        await db.commit()
        return {"user_id": user_id, "budget": 0, "goal": "balanced"}


async def set_user_budget(user_id: int, budget: float):
    """Установить бюджет пользователя."""
    await get_or_create_user(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET budget = ? WHERE user_id = ?", (budget, user_id)
        )
        await db.commit()


async def set_user_goal(user_id: int, goal: str):
    """Установить цель пользователя (weight_loss, balanced, muscle)."""
    await get_or_create_user(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET goal = ? WHERE user_id = ?", (goal, user_id)
        )
        await db.commit()


async def add_to_fridge(
    user_id: int,
    product_name: str,
    quantity: float = 1,
    unit: str = "шт",
    price_per_unit: float = 0,
    photo_path: str = None,
) -> int:
    """Добавить продукт в холодильник."""
    await get_or_create_user(user_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """INSERT INTO fridge (user_id, product_name, quantity, unit, price_per_unit, photo_path)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, product_name.strip().lower(), quantity, unit, price_per_unit, photo_path),
        )
        await db.commit()
        return cursor.lastrowid


async def get_fridge(user_id: int) -> list[dict]:
    """Получить содержимое холодильника."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM fridge WHERE user_id = ? ORDER BY product_name",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def remove_from_fridge(user_id: int, fridge_id: int):
    """Удалить продукт из холодильника."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "DELETE FROM fridge WHERE id = ? AND user_id = ?", (fridge_id, user_id)
        )
        await db.commit()


async def update_fridge_item(
    user_id: int, fridge_id: int, quantity: float = None, price: float = None
):
    """Обновить количество или цену продукта."""
    if quantity is not None:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE fridge SET quantity = ? WHERE id = ? AND user_id = ?",
                (quantity, fridge_id, user_id),
            )
            await db.commit()
    if price is not None:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute(
                "UPDATE fridge SET price_per_unit = ? WHERE id = ? AND user_id = ?",
                (price, fridge_id, user_id),
            )
            await db.commit()


def _match_product(ing_name: str, prod_name: str) -> bool:
    """Проверить, подходит ли продукт под ингредиент (с учётом яйцо/яйца и т.п.)."""
    ing = ing_name.lower().strip()
    prod = prod_name.lower().strip()
    if ing in prod or prod in ing:
        return True
    if len(ing) >= 3 and len(prod) >= 3 and ing[:3] == prod[:3]:
        return True
    return False


def _init_recipes():
    """Базовые рецепты для демонстрации (в продакшене - из БД или API)."""
    return [
        {
            "name": "Омлет с овощами",
            "portions": 1,
            "ingredients": [
                ("яйцо", 2, "шт", 15),
                ("помидор", 1, "шт", 25),
                ("лук", 0.25, "шт", 10),
                ("масло растительное", 1, "ст.л", 20),
            ],
        },
        {
            "name": "Салат овощной",
            "portions": 1,
            "ingredients": [
                ("огурец", 1, "шт", 20),
                ("помидор", 1, "шт", 25),
                ("лук", 0.25, "шт", 10),
                ("масло растительное", 1, "ст.л", 20),
            ],
        },
        {
            "name": "Яичница",
            "portions": 1,
            "ingredients": [
                ("яйцо", 2, "шт", 15),
                ("масло растительное", 0.5, "ст.л", 10),
            ],
        },
        {
            "name": "Овощной суп",
            "portions": 2,
            "ingredients": [
                ("картофель", 2, "шт", 15),
                ("морковь", 1, "шт", 20),
                ("лук", 0.5, "шт", 10),
                ("капуста", 100, "г", 30),
            ],
        },
        {
            "name": "Паста с яйцом",
            "portions": 1,
            "ingredients": [
                ("макароны", 80, "г", 20),
                ("яйцо", 1, "шт", 15),
                ("лук", 0.25, "шт", 10),
            ],
        },
    ]


async def get_matching_recipes(fridge_products: dict, budget: float) -> list[dict]:
    """
    Подобрать рецепты из доступных продуктов.
    fridge_products: {product_name: {"quantity": float, "unit": str, "price_per_unit": float}}
    Возвращает рецепты с расчётом стоимости порции и докупки.
    """
    recipes = _init_recipes()
    result = []
    for recipe in recipes:
        need_to_buy = []
        total_buy_cost = 0
        total_have_cost = 0
        can_cook = True

        for ing_name, ing_qty, ing_unit, default_price in recipe["ingredients"]:
            ing_name_lower = ing_name.lower()
            have = 0
            have_price = default_price

            for prod_name, prod_data in fridge_products.items():
                if _match_product(ing_name, prod_name):
                    have = prod_data["quantity"]
                    have_price = prod_data.get("price_per_unit") or default_price
                    break

            need = max(0, ing_qty - have)
            if need > 0:
                buy_cost = need * have_price
                total_buy_cost += buy_cost
                need_to_buy.append(
                    {"name": ing_name, "quantity": need, "unit": ing_unit, "cost": buy_cost}
                )
                if total_buy_cost > budget:
                    can_cook = False  # Превысили бюджет на докупку
            else:
                used = min(have, ing_qty)
                total_have_cost += used * have_price

        cost_per_portion = (total_have_cost + total_buy_cost) / recipe["portions"]
        result.append(
            {
                "name": recipe["name"],
                "portions": recipe["portions"],
                "cost_per_portion": round(cost_per_portion, 2),
                "total_cost": round(total_have_cost + total_buy_cost, 2),
                "need_to_buy": need_to_buy,
                "total_buy_cost": round(total_buy_cost, 2),
                "within_budget": can_cook and total_buy_cost <= budget,
            }
        )

    return sorted(result, key=lambda x: (not x["within_budget"], x["cost_per_portion"]))
