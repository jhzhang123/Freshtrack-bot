"""
🛒 FreshTrack — Telegram Grocery Bot
Tracks groceries, expiry dates, and supports Rachael's weight-loss diet.
"""

import sqlite3
import logging
import os
from datetime import datetime, timedelta, date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ─── Config ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
CHAT_ID   = os.environ.get("TELEGRAM_CHAT_ID", "")   # Your personal chat ID for scheduled alerts
DB_PATH   = "groceries.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ─── Conversation states ───────────────────────────────────────────────────────
NAME, QTY, EXPIRY, CATEGORY = range(4)

# ─── Nutrition wisdom ─────────────────────────────────────────────────────────
PROTEIN_FOODS = [
    "🥚 Eggs — cheap, complete protein (~6g per egg)",
    "🍗 Chicken breast — lean, ~31g protein per 100g",
    "🐟 Canned tuna — pantry-friendly, ~25g protein per 100g",
    "🫘 Edamame — plant-based, ~11g protein per 100g",
    "🧀 Greek yoghurt — ~10g protein per 100g, great for gut health",
    "🥩 Lean beef mince — ~26g protein per 100g",
    "🐠 Salmon — protein + omega-3 for metabolism support",
    "🫙 Cottage cheese — low-cal, high satiety",
    "🫛 Lentils — 18g protein per cup, high fibre",
    "🍤 Prawns — very low-calorie, ~24g protein per 100g",
]

DIET_TIPS = [
    "💡 Tip: Prioritise foods with >20g protein per 100g — they keep Rachael fuller longer.",
    "💡 Tip: Vegetables like broccoli, spinach & zucchini are near-zero calorie fillers.",
    "💡 Tip: Swap white rice for cauliflower rice to cut ~200 cal per serving.",
    "💡 Tip: Meal prepping lean proteins on Sunday saves weekday decision fatigue.",
    "💡 Tip: Greek yoghurt + berries = a high-protein dessert under 150 cal.",
    "💡 Tip: Drinking water before meals can reduce calorie intake by ~13%.",
    "💡 Tip: High-fibre foods (oats, lentils, chia) slow digestion and reduce cravings.",
]

CATEGORIES = ["🥩 Protein", "🥦 Vegetables", "🍎 Fruits", "🥛 Dairy", "🌾 Grains", "🧊 Frozen", "🥫 Pantry", "🧃 Drinks", "🍫 Snacks", "💊 Supplements"]

# ─── Database ──────────────────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS groceries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            quantity    TEXT,
            category    TEXT,
            expiry_date TEXT,
            added_on    TEXT,
            consumed    INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def db_add_item(name, quantity, category, expiry_date):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO groceries (name, quantity, category, expiry_date, added_on)
        VALUES (?, ?, ?, ?, ?)
    """, (name, quantity, category, expiry_date, date.today().isoformat()))
    conn.commit()
    conn.close()

def db_get_active():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM groceries WHERE consumed = 0 ORDER BY expiry_date ASC NULLS LAST")
    rows = c.fetchall()
    conn.close()
    return rows

def db_mark_consumed(item_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE groceries SET consumed = 1 WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()

def db_delete_item(item_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM groceries WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()

def db_get_expiring(days=3):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    threshold = (date.today() + timedelta(days=days)).isoformat()
    today = date.today().isoformat()
    c.execute("""
        SELECT * FROM groceries
        WHERE consumed = 0
          AND expiry_date IS NOT NULL
          AND expiry_date != ''
          AND expiry_date <= ?
          AND expiry_date >= ?
        ORDER BY expiry_date ASC
    """, (threshold, today))
    rows = c.fetchall()
    conn.close()
    return rows

def db_get_expired():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    today = date.today().isoformat()
    c.execute("""
        SELECT * FROM groceries
        WHERE consumed = 0
          AND expiry_date IS NOT NULL
          AND expiry_date != ''
          AND expiry_date < ?
        ORDER BY expiry_date ASC
    """, (today,))
    rows = c.fetchall()
    conn.close()
    return rows

def db_search(query):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM groceries WHERE consumed = 0 AND name LIKE ?", (f"%{query}%",))
    rows = c.fetchall()
    conn.close()
    return rows

# ─── Helpers ───────────────────────────────────────────────────────────────────
def parse_date(text):
    """Try multiple date formats."""
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None

def days_until(expiry_str):
    if not expiry_str:
        return None
    exp = date.fromisoformat(expiry_str)
    return (exp - date.today()).days

def expiry_emoji(days):
    if days is None:
        return "📦"
    if days < 0:
        return "❌"
    if days == 0:
        return "🔴"
    if days <= 2:
        return "🟠"
    if days <= 5:
        return "🟡"
    return "🟢"

def format_item(row):
    """Format a single grocery row nicely."""
    item_id, name, qty, cat, expiry, added_on, consumed = row
    d = days_until(expiry)
    emoji = expiry_emoji(d)

    expiry_text = ""
    if expiry:
        exp_date = date.fromisoformat(expiry).strftime("%d %b %Y")
        if d is None:
            expiry_text = ""
        elif d < 0:
            expiry_text = f"\n   ⚠️ *EXPIRED* {abs(d)}d ago ({exp_date})"
        elif d == 0:
            expiry_text = f"\n   🔴 Expires *TODAY* ({exp_date})"
        else:
            expiry_text = f"\n   {emoji} Expires in *{d}d* ({exp_date})"

    cat_text = f" · {cat}" if cat else ""
    qty_text = f" ({qty})" if qty else ""

    return f"{emoji} *{name}*{qty_text}{cat_text}{expiry_text}"

import random

def protein_nudge(category):
    """Return a nudge if the category isn't protein-focused."""
    low_protein = ["🍎 Fruits", "🌾 Grains", "🧃 Drinks", "🍫 Snacks"]
    if category in low_protein:
        tip = random.choice(DIET_TIPS)
        suggestion = random.choice(PROTEIN_FOODS)
        return f"\n\n💪 *Diet tip for Rachael:*\n{tip}\n\n*Protein idea to balance this:*\n{suggestion}"
    return ""

# ─── Handlers ─────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (
        "🛒 *Welcome to FreshTrack!*\n\n"
        "I help you track groceries, watch expiry dates, and keep Rachael's weight-loss diet on point. 💪\n\n"
        "*Commands:*\n"
        "➕ /add — Add a grocery item\n"
        "📋 /list — View all groceries\n"
        "⏰ /expiring — Items expiring in 3 days\n"
        "🔍 /search `<name>` — Find an item\n"
        "✅ /done — Mark item as consumed\n"
        "🗑 /delete — Remove an item\n"
        "💪 /protein — High-protein food ideas\n"
        "📊 /summary — Fridge summary & stats\n"
        "❓ /help — Show this message"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


# ── /add conversation ──────────────────────────────────────────────────────────

async def add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "➕ *Adding a new item.*\n\nWhat's the name of the grocery?",
        parse_mode="Markdown"
    )
    return NAME

async def add_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text.strip().title()
    await update.message.reply_text(
        f"Got it: *{context.user_data['name']}*\n\nHow much / how many? (e.g. `2 packs`, `500g`) — or type *skip*",
        parse_mode="Markdown"
    )
    return QTY

async def add_qty(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    context.user_data["qty"] = "" if txt.lower() == "skip" else txt

    keyboard = [[InlineKeyboardButton(cat, callback_data=f"cat_{cat}")] for cat in CATEGORIES]
    await update.message.reply_text(
        "Which category?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CATEGORY

async def add_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cat = query.data.replace("cat_", "")
    context.user_data["category"] = cat
    await query.edit_message_text(
        f"Category: *{cat}*\n\nExpiry date? (e.g. `25/12/2025`, `25-12-2025`) — or type *none*",
        parse_mode="Markdown"
    )
    return EXPIRY

async def add_expiry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    expiry_str = ""

    if txt.lower() not in ("none", "skip", "-"):
        parsed = parse_date(txt)
        if not parsed:
            await update.message.reply_text(
                "❌ Couldn't read that date. Try `DD/MM/YYYY` or `DD-MM-YYYY`, or type *none*.",
                parse_mode="Markdown"
            )
            return EXPIRY
        expiry_str = parsed.isoformat()

    name     = context.user_data["name"]
    qty      = context.user_data.get("qty", "")
    category = context.user_data.get("category", "")

    db_add_item(name, qty, category, expiry_str)

    d = days_until(expiry_str) if expiry_str else None
    expiry_display = ""
    if expiry_str:
        exp_date = date.fromisoformat(expiry_str).strftime("%d %b %Y")
        if d is not None and d < 0:
            expiry_display = f"\n📅 Expiry: {exp_date} ⚠️ _already expired!_"
        elif d == 0:
            expiry_display = f"\n📅 Expiry: {exp_date} 🔴 _expires today!_"
        else:
            expiry_display = f"\n📅 Expiry: {exp_date} ({d}d away)"
    else:
        expiry_display = "\n📅 Expiry: not set"

    nudge = protein_nudge(category)

    await update.message.reply_text(
        f"✅ *{name}* added!\n"
        f"📦 Qty: {qty or '—'}\n"
        f"🏷 Category: {category}{expiry_display}"
        f"{nudge}",
        parse_mode="Markdown"
    )
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Cancelled.")
    context.user_data.clear()
    return ConversationHandler.END


# ── /list ──────────────────────────────────────────────────────────────────────

async def list_groceries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_active()
    if not rows:
        await update.message.reply_text(
            "🛒 Your grocery list is empty!\n\nUse /add to start tracking items.",
            parse_mode="Markdown"
        )
        return

    # Group by category
    grouped = {}
    for row in rows:
        cat = row[3] or "📦 Other"
        grouped.setdefault(cat, []).append(row)

    msg = f"🛒 *Groceries ({len(rows)} items)*\n\n"
    for cat, items in grouped.items():
        msg += f"*{cat}*\n"
        for item in items:
            msg += f"  {format_item(item)}\n"
        msg += "\n"

    msg += "_Use /expiring to see urgent items, /done to mark consumed_"
    await update.message.reply_text(msg, parse_mode="Markdown")


# ── /expiring ──────────────────────────────────────────────────────────────────

async def expiring_soon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    expired = db_get_expired()
    expiring = db_get_expiring(days=3)

    if not expired and not expiring:
        await update.message.reply_text(
            "✅ All clear! No items expiring in the next 3 days.",
            parse_mode="Markdown"
        )
        return

    msg = "⏰ *Expiry Alert*\n\n"

    if expired:
        msg += "❌ *Expired (please discard):*\n"
        for row in expired:
            msg += f"  {format_item(row)}\n"
        msg += "\n"

    if expiring:
        msg += "⚠️ *Expiring soon (within 3 days):*\n"
        for row in expiring:
            msg += f"  {format_item(row)}\n"
        msg += "\n"

    msg += "💡 _Use these up first! Mark consumed with /done_"
    await update.message.reply_text(msg, parse_mode="Markdown")


# ── /done ──────────────────────────────────────────────────────────────────────

async def mark_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_active()
    if not rows:
        await update.message.reply_text("Nothing to mark — list is empty!")
        return

    keyboard = []
    for row in rows:
        item_id, name, qty, cat, expiry, added_on, _ = row
        d = days_until(expiry)
        emoji = expiry_emoji(d)
        label = f"{emoji} {name}" + (f" ({qty})" if qty else "")
        keyboard.append([InlineKeyboardButton(label, callback_data=f"done_{item_id}")])

    keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="done_cancel")])
    await update.message.reply_text(
        "✅ Which item did you use/consume?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def done_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "done_cancel":
        await query.edit_message_text("❌ Cancelled.")
        return

    item_id = int(data.replace("done_", ""))
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name FROM groceries WHERE id = ?", (item_id,))
    row = c.fetchone()
    conn.close()

    if row:
        db_mark_consumed(item_id)
        await query.edit_message_text(f"✅ *{row[0]}* marked as consumed. Great job!", parse_mode="Markdown")
    else:
        await query.edit_message_text("❌ Item not found.")


# ── /delete ─────────────────────────────────────────────────────────────────────

async def delete_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_active()
    if not rows:
        await update.message.reply_text("Nothing to delete — list is empty!")
        return

    keyboard = []
    for row in rows:
        item_id, name, qty, cat, expiry, added_on, _ = row
        label = f"🗑 {name}" + (f" ({qty})" if qty else "")
        keyboard.append([InlineKeyboardButton(label, callback_data=f"del_{item_id}")])

    keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="del_cancel")])
    await update.message.reply_text(
        "🗑 Which item do you want to remove?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def delete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "del_cancel":
        await query.edit_message_text("❌ Cancelled.")
        return

    item_id = int(data.replace("del_", ""))
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name FROM groceries WHERE id = ?", (item_id,))
    row = c.fetchone()
    conn.close()

    if row:
        db_delete_item(item_id)
        await query.edit_message_text(f"🗑 *{row[0]}* removed from your list.", parse_mode="Markdown")
    else:
        await query.edit_message_text("❌ Item not found.")


# ── /search ─────────────────────────────────────────────────────────────────────

async def search_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /search `<name>`\nExample: `/search milk`", parse_mode="Markdown")
        return

    query = " ".join(context.args)
    rows = db_search(query)

    if not rows:
        await update.message.reply_text(f"🔍 No items found matching *{query}*.", parse_mode="Markdown")
        return

    msg = f"🔍 *Results for '{query}':*\n\n"
    for row in rows:
        msg += f"  {format_item(row)}\n\n"

    await update.message.reply_text(msg, parse_mode="Markdown")


# ── /protein ─────────────────────────────────────────────────────────────────────

async def protein_ideas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import random
    picks = random.sample(PROTEIN_FOODS, min(5, len(PROTEIN_FOODS)))
    tip   = random.choice(DIET_TIPS)

    msg = (
        "💪 *High-Protein Picks for Rachael's Diet*\n\n"
        + "\n".join(picks)
        + f"\n\n{tip}\n\n"
        "_Aim for 1.2–1.6g protein per kg of bodyweight on a weight-loss plan. "
        "Protein preserves muscle while in a calorie deficit!_"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


# ── /summary ─────────────────────────────────────────────────────────────────────

async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_active()
    expired = db_get_expired()
    expiring = db_get_expiring(3)

    total = len(rows)
    cats = {}
    for row in rows:
        cat = row[3] or "Other"
        cats[cat] = cats.get(cat, 0) + 1

    protein_count = cats.get("🥩 Protein", 0) + cats.get("🥛 Dairy", 0)
    veggie_count  = cats.get("🥦 Vegetables", 0) + cats.get("🍎 Fruits", 0)
    junk_count    = cats.get("🍫 Snacks", 0)

    health_score = "😐 Moderate"
    if total > 0:
        ratio = (protein_count + veggie_count) / total
        if ratio >= 0.6:
            health_score = "🌟 Excellent"
        elif ratio >= 0.4:
            health_score = "✅ Good"
        elif junk_count / total > 0.3:
            health_score = "⚠️ Needs work"

    cat_breakdown = "\n".join([f"   {cat}: {n}" for cat, n in sorted(cats.items(), key=lambda x: -x[1])])

    msg = (
        f"📊 *Fridge & Pantry Summary*\n\n"
        f"📦 Total items tracked: *{total}*\n"
        f"❌ Expired: *{len(expired)}*\n"
        f"⏰ Expiring in 3 days: *{len(expiring)}*\n\n"
        f"*Diet health score:* {health_score}\n"
        f"  🥩+🥛 Proteins & Dairy: {protein_count}\n"
        f"  🥦+🍎 Veg & Fruits: {veggie_count}\n"
        f"  🍫 Snacks: {junk_count}\n\n"
        f"*Category breakdown:*\n{cat_breakdown or '   —'}\n\n"
    )

    if junk_count > protein_count:
        msg += "💡 _Tip: You have more snacks than proteins. Consider swapping one snack category for a lean protein this shop!_"
    elif protein_count >= 3:
        msg += "💪 _Great job stocking proteins — Rachael's diet will thank you!_"
    else:
        msg += "💡 _Consider picking up more lean proteins next shop to support Rachael's weight-loss goals._"

    await update.message.reply_text(msg, parse_mode="Markdown")


# ── Scheduled daily alert ─────────────────────────────────────────────────────

async def daily_expiry_check(app):
    if not CHAT_ID:
        return

    expired  = db_get_expired()
    expiring = db_get_expiring(3)

    if not expired and not expiring:
        return

    msg = "🌅 *Good morning! Daily Grocery Check*\n\n"

    if expired:
        msg += "❌ *Expired items — please discard:*\n"
        for row in expired:
            msg += f"  • {row[1]}\n"
        msg += "\n"

    if expiring:
        msg += "⏰ *Expiring in the next 3 days:*\n"
        for row in expiring:
            d = days_until(row[4])
            label = "today" if d == 0 else f"in {d}d"
            msg += f"  • {row[1]} — expires {label}\n"
        msg += "\n"

    msg += "Use /expiring for full details. Have a great day! 😊"

    await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="Markdown")


# ── /help ─────────────────────────────────────────────────────────────────────

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


# ─── Main ──────────────────────────────────────────────────────────────────────

def main():
    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    # Conversation: /add
    add_conv = ConversationHandler(
        entry_points=[CommandHandler("add", add_start)],
        states={
            NAME:     [MessageHandler(filters.TEXT & ~filters.COMMAND, add_name)],
            QTY:      [MessageHandler(filters.TEXT & ~filters.COMMAND, add_qty)],
            CATEGORY: [CallbackQueryHandler(add_category, pattern=r"^cat_")],
            EXPIRY:   [MessageHandler(filters.TEXT & ~filters.COMMAND, add_expiry)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(add_conv)
    app.add_handler(CommandHandler("start",    start))
    app.add_handler(CommandHandler("help",     help_cmd))
    app.add_handler(CommandHandler("list",     list_groceries))
    app.add_handler(CommandHandler("expiring", expiring_soon))
    app.add_handler(CommandHandler("done",     mark_done))
    app.add_handler(CommandHandler("delete",   delete_item))
    app.add_handler(CommandHandler("search",   search_item))
    app.add_handler(CommandHandler("protein",  protein_ideas))
    app.add_handler(CommandHandler("summary",  summary))
    app.add_handler(CallbackQueryHandler(done_callback,   pattern=r"^done_"))
    app.add_handler(CallbackQueryHandler(delete_callback, pattern=r"^del_"))

    # Scheduled 8am daily alert
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        daily_expiry_check,
        "cron",
        hour=8,
        minute=0,
        args=[app],
        id="daily_check"
    )
    scheduler.start()

    logger.info("🛒 FreshTrack bot is running!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
