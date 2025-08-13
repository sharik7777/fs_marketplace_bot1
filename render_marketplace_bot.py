"""
Render-ready Telegram Marketplace Bot (Polling) with Full Dashboard, Buy/Sell, Priority & Referral Points
"""

import os
import logging
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters, ConversationHandler

# Added HTTP server for Render 24/7 keep-alive
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type','text/html')
        self.end_headers()
        self.wfile.write(b'Bot is running')

def run_server():
    server_address = ('', int(os.environ.get('PORT', 8000)))
    httpd = HTTPServer(server_address, SimpleHandler)
    httpd.serve_forever()

# Start HTTP server in separate thread
Thread(target=run_server, daemon=True).start()

# ---------- Logging ----------
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- Config ----------
BOT_TOKEN = os.environ.get('BOT_TOKEN')
ADMIN_ID = int(os.environ.get('ADMIN_ID', '0'))
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin_username')
DATA_DIR = 'data'
DB_PATH = os.path.join(DATA_DIR, 'marketplace.db')
IMAGES_DIR = os.path.join(DATA_DIR, 'images')
os.makedirs(IMAGES_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

# ---------- DB Init ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # Listings table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER,
            seller_username TEXT,
            title TEXT,
            description TEXT,
            link TEXT,
            price REAL,
            category TEXT,
            image TEXT,
            status TEXT DEFAULT 'approved',
            priority INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # Users points table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users_points (
            user_id INTEGER PRIMARY KEY,
            referral_points INTEGER DEFAULT 0,
            priority_points INTEGER DEFAULT 0,
            last_referral_update TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# ---------- Keyboards ----------
def main_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add('Buy 🛒', 'Sell 📤')
    kb.add('Buy Points 💎', 'Dashboard 📊')
    kb.add('Gaming 🎮')
    return kb

def points_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    kb.add('Buy Referral Points', 'Buy Priority Points')
    kb.add('Back 🔙')
    return kb

def categories_keyboard(one_time=True):
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=one_time)
    kb.add('YouTube', 'Telegram')
    kb.add('Instagram', 'Other')
    kb.add('Back 🔙')
    return kb

def listing_inline_kb(listing_id: int, seller_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton('Contact Seller 📩', url=f'tg://user?id={seller_id}'))
    kb.add(InlineKeyboardButton('Buy Priority 🚀', url=f'https://t.me/{ADMIN_USERNAME}'))
    return kb

# ---------- Admin Decorator ----------
def admin_only(func):
    @wraps(func)
    async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        user = update.effective_user
        if not user or user.id != ADMIN_ID:
            if update.callback_query:
                await update.callback_query.answer('Only admin can perform this.', show_alert=True)
            else:
                await update.effective_message.reply_text('Only admin can perform this command.')
            return
        return await func(update, context, *args, **kwargs)
    return wrapped

# ---------- Bot Handlers ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Welcome to Marketplace Bot! Choose an option:', reply_markup=main_keyboard())

# ----- Buy Points Flow -----
async def buy_points_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Choose point type to buy:', reply_markup=points_keyboard())

async def buy_points_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f'To buy Referral Points (1000 pts = 4 Rs, 1 referral = 200 pts), contact admin: https://t.me/{ADMIN_USERNAME}')

async def buy_points_priority(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f'To buy Priority Points (1000 pts = 10 Rs, Master: 3000 pts = 30 Rs), contact admin: https://t.me/{ADMIN_USERNAME}')

# ----- Admin Commands -----
@admin_only
async def cmd_sendpromotion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Send promotion link and location for listings.')

@admin_only
async def cmd_removepromotion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Remove promotion from listings.')

# ----- Dashboard Example -----
async def dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('SELECT referral_points, priority_points FROM users_points WHERE user_id=?', (user.id,))
    row = cur.fetchone()
    conn.close()
    referral = row[0] if row else 0
    priority = row[1] if row else 0
    text = f'📊 Dashboard:\nReferral Points: {referral}\nPriority Points: {priority}'
    kb = points_keyboard()
    await update.message.reply_text(text, reply_markup=kb)

# ---------- Main ----------
def main():
    application = Application.builder().token(BOT_TOKEN).build()

    # Basic commands
    application.add_handler(CommandHandler('start', start))
    application.add_handler(MessageHandler(filters.Regex('^Buy Points 💎$'), buy_points_start))
    application.add_handler(MessageHandler(filters.Regex('^Buy Referral Points$'), buy_points_referral))
    application.add_handler(MessageHandler(filters.Regex('^Buy Priority Points$'), buy_points_priority))
    application.add_handler(MessageHandler(filters.Regex('^Dashboard 📊$'), dashboard))
    application.add_handler(MessageHandler(filters.Regex('^Gaming 🎮$'), lambda u, c: u.message.reply_text('Gaming section coming soon!')))

    # Admin commands
    application.add_handler(CommandHandler('promotion', cmd_sendpromotion))
    application.add_handler(CommandHandler('removepromotion', cmd_removepromotion))

    logger.info('Starting bot...')
    application.run_polling(allowed_updates=None)

if __name__ == '__main__':
    main()
