"""
Telegram-бот: Система рекомендаций по питанию на основе бюджета и целей.
Фича "Холодильник онлайн" - меню из того, что есть, с учётом бюджета на докупку.
"""
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

from config import BOT_TOKEN
from database import (
    init_db,
    get_or_create_user,
    set_user_budget,
    set_user_goal,
    add_to_fridge,
    get_fridge,
    remove_from_fridge,
    get_matching_recipes,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Состояния для ConversationHandler
ADD_PRODUCT_QTY, ADD_PRODUCT_PRICE, ADD_PRODUCT_UNIT, ADD_PRODUCT_CONFIRM = range(4)
SET_BUDGET = 1
PHOTO_ADD_PRODUCT = 2


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start."""
    user = update.effective_user
    await get_or_create_user(user.id)
    text = f"""👋 Привет, {user.first_name}!

🍽 **Система рекомендаций по питанию**
Я помогу составить меню на основе того, что есть у тебя дома, с учётом бюджета на докупку.

📦 **Холодильник онлайн** — добавляй продукты (фото или вручную), и я подберу рецепты только из того, что есть. Буду считать стоимость одной порции в реальном времени.

**Команды:**
/fridge — содержимое холодильника
/add — добавить продукт вручную
/remove id — удалить продукт
/menu — подобрать меню из холодильника
/budget — установить бюджет на докупку
/goal — цель (похудение / сбалансированность / набор массы)

Отправь 📷 фото продуктов — Ollama распознает их (локально, бесплатно)."""
    await update.message.reply_text(text)


async def cmd_fridge(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать содержимое холодильника."""
    user_id = update.effective_user.id
    items = await get_fridge(user_id)
    if not items:
        await update.message.reply_text(
            "🔄 Холодильник пуст. Добавь продукты: /add или отправь фото."
        )
        return

    lines = ["📦 **Твой холодильник:**\n"]
    total = 0
    for i, it in enumerate(items, 1):
        cost = it["quantity"] * (it["price_per_unit"] or 0)
        total += cost
        price_str = f" ({it['price_per_unit']}₽/{it['unit']})" if it["price_per_unit"] else ""
        lines.append(
            f"{i}. {it['product_name']} — {it['quantity']} {it['unit']}{price_str} [id:{it['id']}]"
        )
    lines.append(f"\n💰 Оценка содержимого: ~{total:.0f}₽")
    lines.append("\nНажми на номер в меню, чтобы удалить, или /menu — подобрать рецепты.")
    await update.message.reply_text("\n".join(lines))


async def add_product_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начать добавление продукта вручную."""
    await update.message.reply_text(
        "📝 Введи название продукта (например: яйца, молоко, помидоры):"
    )
    return ADD_PRODUCT_QTY


async def add_product_qty(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Принять количество."""
    context.user_data["add_product_name"] = update.message.text.strip()
    await update.message.reply_text(
        "📏 Введи количество (число, например: 2 или 0.5):"
    )
    return ADD_PRODUCT_PRICE


async def add_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Принять цену."""
    try:
        qty = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Введи число. Например: 2")
        return ADD_PRODUCT_PRICE
    context.user_data["add_product_qty"] = qty
    await update.message.reply_text(
        "💰 Введи цену за единицу в рублях (0 если не знаешь):"
    )
    return ADD_PRODUCT_UNIT


async def add_product_unit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Принять цену и спросить единицу."""
    try:
        price = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Введи число. Например: 50")
        return ADD_PRODUCT_UNIT
    context.user_data["add_product_price"] = price

    keyboard = [
        [InlineKeyboardButton("шт", callback_data="unit_шт")],
        [InlineKeyboardButton("г", callback_data="unit_г")],
        [InlineKeyboardButton("мл", callback_data="unit_мл")],
        [InlineKeyboardButton("ст.л", callback_data="unit_ст.л")],
    ]
    await update.message.reply_text(
        "Выбери единицу измерения:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return ADD_PRODUCT_CONFIRM


async def add_product_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранить продукт в холодильник."""
    query = update.callback_query
    await query.answer()
    unit = query.data.replace("unit_", "")
    name = context.user_data.get("add_product_name", "продукт")
    qty = context.user_data.get("add_product_qty", 1)
    price = context.user_data.get("add_product_price", 0)

    await add_to_fridge(
        update.effective_user.id, name, qty, unit, price
    )
    context.user_data.clear()
    await query.edit_message_text(
        f"✅ Добавлено: {name} — {qty} {unit} (цена: {price}₽)"
    )
    return ConversationHandler.END


async def add_product_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена добавления."""
    context.user_data.clear()
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


async def photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Обработка фото. YOLO распознаёт продукты.
    """
    import os
    import logging
    logger = logging.getLogger(__name__)
    
    # Получаем фото
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    
    # Сохраняем
    os.makedirs("photos", exist_ok=True)
    path = f"photos/{update.effective_user.id}_{photo.file_unique_id}.jpg"
    await file.download_to_drive(path)
    logger.info(f"📸 Фото сохранено: {path}")

    await update.message.reply_text("🔍 Анализирую фото с помощью YOLO...")
    
    try:
        # Импортируем YOLO
        logger.info("🔄 Импортируем analyze_food_photo из vision_yolo")
        from vision_yolo import analyze_food_photo
        
        # Анализируем
        logger.info("🤖 Запускаем analyze_food_photo")
        products = await analyze_food_photo(path)
        logger.info(f"📦 Результат analyze_food_photo: {products}")
        
        if products and len(products) > 0:
            user_id = update.effective_user.id
            added = []
            
            for p in products:
                logger.info(f"➕ Добавляем в БД: {p}")
                await add_to_fridge(
                    user_id,
                    p["name"],
                    p["quantity"],
                    p.get("unit", "шт"),
                    0,
                )
                added.append(f"• {p['name']} — {p['quantity']} {p.get('unit', 'шт')}")
            
            # Отправляем ответ
            await update.message.reply_text(
                "✅ **Распознано и добавлено:**\n" + "\n".join(added)
                + "\n\n📝 Используй /fridge чтобы скорректировать количество или указать цену.",
                parse_mode="Markdown",
            )
            
            # Удаляем фото
            if os.path.exists(path):
                os.remove(path)
                logger.info(f"🗑️ Фото удалено: {path}")
            
            return ConversationHandler.END
        else:
            logger.warning("⚠️ products пустой или None")
            await update.message.reply_text(
                "🤔 Не удалось распознать продукты на фото. Попробуй сфотографировать при лучшем освещении."
            )
            
    except Exception as e:
        logger.error(f"❌ Ошибка в photo_received: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Ошибка при анализе фото. Добавь продукты вручную через /add"
        )
    
    # Fallback на ручной ввод
    await update.message.reply_text(
        "📷 Введи продукты вручную через запятую (например: яйца, молоко, помидоры):"
    )
    context.user_data["photo_path"] = path
    return PHOTO_ADD_PRODUCT

    # Fallback: ручной ввод
    await update.message.reply_text(
        "📷 Фото получено! (введи продукты вручную)\n\n"
        "Введи названия через запятую (например: яйца, молоко, помидоры). "
        "Цену можно указать потом в /fridge."
    )
    context.user_data["photo_path"] = path
    return PHOTO_ADD_PRODUCT


async def photo_products_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить продукты из списка после фото."""
    text = update.message.text.strip()
    user_id = update.effective_user.id
    parts = [p.strip() for p in text.split(",") if p.strip()]

    added = []
    for p in parts:
        await add_to_fridge(user_id, p, 1, "шт", 0)
        added.append(p)

    context.user_data.pop("photo_path", None)
    await update.message.reply_text(
        f"✅ Добавлено {len(added)} продуктов: {', '.join(added)}\n\n"
        "Используй /fridge чтобы указать количество и цену."
    )
    return ConversationHandler.END


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подобрать меню из холодильника."""
    user_id = update.effective_user.id
    user = await get_or_create_user(user_id)
    items = await get_fridge(user_id)
    budget = user.get("budget") or 0

    if not items:
        await update.message.reply_text(
            "Холодильник пуст. Добавь продукты: /add или отправь фото."
        )
        return

    fridge = {}
    for it in items:
        name = it["product_name"]
        fridge[name] = {
            "quantity": it["quantity"],
            "unit": it["unit"],
            "price_per_unit": it["price_per_unit"] or 0,
        }

    recipes = await get_matching_recipes(fridge, budget)

    if not recipes:
        await update.message.reply_text("Пока нет подходящих рецептов.")
        return

    lines = [
        f"🍽 **Меню из твоего холодильника** (бюджет на докупку: {budget}₽)\n"
    ]
    for r in recipes:
        status = "✅" if r["within_budget"] else "⚠️"
        lines.append(
            f"{status} **{r['name']}** — {r['cost_per_portion']}₽/порция "
            f"(всего {r['total_cost']}₽, {r['portions']} порц.)"
        )
        if r["need_to_buy"]:
            buy_str = ", ".join(
                f"{x['name']} {x['quantity']}{x['unit']}" for x in r["need_to_buy"]
            )
            lines.append(f"   📌 Докупить: {buy_str} (+{r['total_buy_cost']}₽)")
        lines.append("")

    await update.message.reply_text("\n".join(lines))


async def cmd_budget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Установить бюджет на докупку."""
    await update.message.reply_text("💰 Введи бюджет на докупку в рублях:")
    return SET_BUDGET


async def set_budget_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Принять бюджет."""
    try:
        budget = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Введи число. Например: 500")
        return SET_BUDGET
    await set_user_budget(update.effective_user.id, budget)
    await update.message.reply_text(f"✅ Бюджет на докупку: {budget}₽")
    return ConversationHandler.END


async def cmd_goal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбор цели питания."""
    keyboard = [
        [InlineKeyboardButton("Похудение", callback_data="goal_weight_loss")],
        [InlineKeyboardButton("Сбалансированность", callback_data="goal_balanced")],
        [InlineKeyboardButton("Набор массы", callback_data="goal_muscle")],
    ]
    await update.message.reply_text(
        "Выбери цель:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def goal_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора цели."""
    query = update.callback_query
    await query.answer()
    goal = query.data.replace("goal_", "")
    labels = {"weight_loss": "Похудение", "balanced": "Сбалансированность", "muscle": "Набор массы"}
    await set_user_goal(update.effective_user.id, goal)
    await query.edit_message_text(f"✅ Цель: {labels.get(goal, goal)}")


async def cmd_remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удалить продукт по id. Использование: /remove 5"""
    user_id = update.effective_user.id
    if not context.args:
        await update.message.reply_text("Использование: /remove <id>\nНапример: /remove 5\n(id смотри в /fridge)")
        return
    try:
        fridge_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Введи номер id числом.")
        return
    await remove_from_fridge(user_id, fridge_id)
    await update.message.reply_text("✅ Продукт удалён из холодильника.")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена любого диалога."""
    context.user_data.clear()
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


def main():
    async def on_init(_):
        await init_db()

    app = Application.builder().token(BOT_TOKEN).post_init(on_init).build()

    # Conversation: добавление продукта
    add_conv = ConversationHandler(
        entry_points=[CommandHandler("add", add_product_start)],
        states={
            ADD_PRODUCT_QTY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_qty)],
            ADD_PRODUCT_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_price)],
            ADD_PRODUCT_UNIT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_unit)],
            ADD_PRODUCT_CONFIRM: [CallbackQueryHandler(add_product_confirm, pattern="^unit_")],
        },
        fallbacks=[CommandHandler("cancel", add_product_cancel)],
    )

    # Conversation: бюджет
    budget_conv = ConversationHandler(
        entry_points=[CommandHandler("budget", cmd_budget)],
        states={
            SET_BUDGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, set_budget_done)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Conversation: фото -> список продуктов
    photo_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.PHOTO, photo_received)],
        states={
            PHOTO_ADD_PRODUCT: [MessageHandler(filters.TEXT & ~filters.COMMAND, photo_products_text)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("fridge", cmd_fridge))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("goal", cmd_goal))
    app.add_handler(CommandHandler("remove", cmd_remove))
    app.add_handler(CallbackQueryHandler(goal_callback, pattern="^goal_"))
    app.add_handler(add_conv)
    app.add_handler(budget_conv)
    app.add_handler(photo_conv)

    print("Бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
