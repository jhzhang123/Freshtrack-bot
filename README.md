# 🛒 FreshTrack — Telegram Grocery Bot

A personal Telegram bot that tracks your grocery purchases, watches expiry dates,
and keeps Rachael's weight-loss diet on track with protein-first nudges.

---

## ✨ Features

| Feature | Description |
|---|---|
| ➕ **Add items** | Name, quantity, category (tap to choose), expiry date |
| 📋 **List groceries** | All active items grouped by category with expiry colour-coding |
| ⏰ **Expiry alerts** | Manual check + automatic daily 8am message |
| ✅ **Mark consumed** | Tap to mark items as used |
| 🗑 **Delete items** | Remove items from tracking |
| 🔍 **Search** | Find items by name |
| 💪 **Protein ideas** | Random high-protein food suggestions for weight loss |
| 📊 **Summary** | Diet health score + category breakdown |

---

## ⚡ Quick Setup (5 mins)

### Step 1 — Create your Telegram bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Follow prompts (name it e.g. `FreshTrack`, username e.g. `freshtrack_jh_bot`)
4. Copy the **bot token** it gives you

### Step 2 — Get your Chat ID

1. Start a chat with your new bot (tap Start)
2. Send it any message (e.g. `hello`)
3. Open this URL in your browser (replace `YOUR_TOKEN`):
   ```
   https://api.telegram.org/botYOUR_TOKEN/getUpdates
   ```
4. Look for `"id"` inside `"chat"` — that's your Chat ID

### Step 3 — Install and run

```bash
# Clone / copy these files into a folder
cd grocery_bot

# Install dependencies
pip install -r requirements.txt

# Set your credentials as environment variables
export TELEGRAM_BOT_TOKEN="your_bot_token_here"
export TELEGRAM_CHAT_ID="your_chat_id_here"   # for daily 8am alerts

# Run the bot
python grocery_bot.py
```

That's it! Open Telegram, find your bot, and send `/start`.

---

## 🤖 Bot Commands

```
/start      — Welcome message & command list
/add        — Add a new grocery item (guided flow)
/list       — View all current groceries
/expiring   — Items expiring within 3 days
/done       — Mark an item as consumed
/delete     — Remove an item
/search     — Search for an item by name
/protein    — Get high-protein food ideas for Rachael
/summary    — Diet health score & category stats
/help       — Show command list
```

---

## 🟢 Expiry Colour Coding

| Colour | Meaning |
|---|---|
| 🟢 Green | Expires in 6+ days — all good |
| 🟡 Yellow | Expires in 3–5 days — keep an eye |
| 🟠 Orange | Expires in 1–2 days — use soon! |
| 🔴 Red | Expires TODAY |
| ❌ Black | Already expired — discard |

---

## 💪 Diet Support for Rachael

The bot encourages protein-dense, weight-loss-friendly shopping:
- When you add snacks, grains, or fruit, it shows a **protein tip + suggestion**
- `/protein` gives 5 random high-protein food picks with macro info
- `/summary` shows your **Diet Health Score** based on current stock ratio

**Protein-rich categories it tracks:** Chicken, Eggs, Tuna, Salmon, Greek Yoghurt, Lentils, Prawns, Cottage Cheese, Edamame, Lean Beef

---

## ☁️ Running 24/7 (Optional)

To keep the bot running permanently so daily alerts work:

**Option A — Free cloud (Railway.app)**
1. Push files to a GitHub repo
2. Connect to Railway → New Project → Deploy from GitHub
3. Set env vars `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in Settings

**Option B — Home server / Raspberry Pi**
```bash
# Run in background using screen
screen -S grocery_bot
python grocery_bot.py
# Ctrl+A then D to detach
```

**Option C — Systemd service (Linux)**
```ini
# /etc/systemd/system/grocery_bot.service
[Unit]
Description=FreshTrack Grocery Bot

[Service]
ExecStart=/usr/bin/python3 /path/to/grocery_bot.py
Environment="TELEGRAM_BOT_TOKEN=xxx"
Environment="TELEGRAM_CHAT_ID=yyy"
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable --now grocery_bot
```

---

## 📁 File Structure

```
grocery_bot/
├── grocery_bot.py      # Main bot script
├── requirements.txt    # Python dependencies
├── README.md           # This file
└── groceries.db        # SQLite database (auto-created on first run)
```

---

*Built with ❤️ for Jiehuang & Rachael*
