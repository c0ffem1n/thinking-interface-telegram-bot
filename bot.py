import asyncio
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

from google_api import GoogleTasksHandler
from database import DatabaseHandler

# Load environment variables
load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# FSM States
ACTION, CONTEXT, DURATION, TRIGGER, PRIORITY, FEEDBACK = range(6)

# Handlers
db = DatabaseHandler()
try:
    google_handler = GoogleTasksHandler()
except Exception as e:
    logger.error(f"Google API Initialization failed: {e}")
    google_handler = None

# In-memory task cache
tasks_db = {}
active_feedback_task = {}

_state_lock = asyncio.Lock()


class ActiveFeedbackFilter(filters.BaseFilter):
    """Only handle text when user is awaiting feedback; avoids racing ConversationHandler."""

    def check_update(self, update: Update):
        user = update.effective_user
        msg = update.effective_message
        if not user or not msg or not msg.text:
            return False
        return user.id in active_feedback_task


# --- Helpers ---

def validate_action(text):
    words = text.split()
    if len(words) < 2:
        return False
    verb_pattern = re.compile(r'.*(ть|ти|чь|л|ла|ло|ли|ю|ешь|ет|ем|ете|ут|ют|аю|яю|ишь|ит|им|ите|ят)$', re.IGNORECASE)
    has_verb = any(verb_pattern.match(word) for word in words)
    return has_verb

def _is_task_available(task):
    """Pending tasks hidden until postponed_until (if set) has passed."""
    postponed_until = task.get('postponed_until')
    if not postponed_until:
        return True
    now = datetime.now(timezone.utc)
    until = postponed_until
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until <= now


def get_active_task(user_id):
    user_tasks = tasks_db.get(user_id, [])
    # Plan says: 🔥 Сегодня обязательно, ⚠️ Можно перенести, 🧊 Фоновое
    active = [
        t
        for t in user_tasks
        if t['status'] == 'pending'
        and t['priority'] == '🔥 Сегодня обязательно'
        and _is_task_available(t)
    ]
    if active:
        return active[0]

    other = [t for t in user_tasks if t['status'] == 'pending' and _is_task_available(t)]
    if other:
        priority_map = {'🔥 Сегодня обязательно': 0, '⚠️ Можно перенести': 1, '🧊 Фоновое': 2}
        other.sort(key=lambda x: priority_map.get(x['priority'], 3))
        return other[0]
    return None

# --- Command Handlers ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🧠 Я твой Интерфейс Мышления.\n"
        "Я не храню списки задач — я помогаю тебе ДЕЙСТВОВАТЬ.\n\n"
        "Я заставлю тебя формулировать задачи максимально конкретно.\n\n"
        "Доступные команды:\n"
        "/add - Добавить микро-действие\n"
        "/now - Что мне делать ПРЯМО СЕЙЧАС?\n"
        "/cancel - Отменить текущий ввод"
    )

async def show_now(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    async with _state_lock:
        task = get_active_task(user_id)
        task_snapshot = (
            {k: task[k] for k in ('id', 'action', 'context', 'duration', 'trigger')}
            if task
            else None
        )

    if not task_snapshot:
        await update.message.reply_text("На данный момент задач нет. Используй /add, чтобы сфокусироваться.")
        return

    text = (
        f"🎯 СЕЙЧАС ТЫ ДЕЛАЕШЬ ТОЛЬКО ЭТО:\n\n"
        f"👉 {task_snapshot['action'].upper()}\n\n"
        f"📍 Контекст: {task_snapshot['context']}\n"
        f"⏳ Время: {task_snapshot['duration']} мин\n"
        f"⚡ Триггер: {task_snapshot['trigger']}\n\n"
        f"Готов начать?"
    )

    tid = task_snapshot['id']
    keyboard = [
        [InlineKeyboardButton("▶️ Начать", callback_data=f"start_{tid}")],
        [InlineKeyboardButton("⏸️ Отложить на 15 мин", callback_data=f"postpone_{tid}")],
        [InlineKeyboardButton("❌ Удалить/В мусор", callback_data=f"delete_{tid}")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, reply_markup=reply_markup)

# --- FSM Flow (Smart Input) ---

async def add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Что именно ты собираешься сделать? (ДЕЙСТВИЕ: Глагол + Объект)\n"
        "Пример: 'Прочитать 1 страницу текста B1'"
    )
    return ACTION

async def add_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if not validate_action(text):
        await update.message.reply_text(
            "Слишком размыто. Какое именно физическое действие? Используй формат: Глагол + Объект.\n"
            "Например: 'Вымыть посуду', а не просто 'Посуда'."
        )
        return ACTION
    
    context.user_data['action'] = text
    await update.message.reply_text("Где или с помощью чего ты это сделаешь? (КОНТЕКСТ)\nПример: 'за столом', 'в телефоне'")
    return CONTEXT

async def add_context(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['context'] = update.message.text
    await update.message.reply_text("Сколько минут это займет? (ДЛИТЕЛЬНОСТЬ)\nВведи число минут.")
    return DURATION

async def add_duration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if not text.isdigit():
        await update.message.reply_text("Пожалуйста, введи число (количество минут).")
        return DURATION
    
    context.user_data['duration'] = int(text)
    await update.message.reply_text("Что станет сигналом к началу? (ТРИГГЕР)\nПример: 'сразу после кофе', 'когда приду домой'")
    return TRIGGER

async def add_trigger(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['trigger'] = update.message.text
    
    reply_keyboard = [['🔥 Сегодня обязательно', '⚠️ Можно перенести', '🧊 Фоновое']]
    await update.message.reply_text(
        "Приоритет этой задачи?",
        reply_markup=ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return PRIORITY

async def add_priority(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    priority = update.message.text

    if priority not in ['🔥 Сегодня обязательно', '⚠️ Можно перенести', '🧊 Фоновое']:
        priority = '⚠️ Можно перенести'

    downgraded_fire = False
    async with _state_lock:
        # Enforce limit of 3 Fire tasks (count + append are atomic)
        if priority == '🔥 Сегодня обязательно':
            current_tasks = tasks_db.get(user_id, [])
            fire_tasks_count = sum(
                1
                for t in current_tasks
                if t['priority'] == '🔥 Сегодня обязательно' and t['status'] == 'pending'
            )
            if fire_tasks_count >= 3:
                priority = '⚠️ Можно перенести'
                downgraded_fire = True

        task_id = str(uuid.uuid4())
        task_data = {
            'id': task_id,
            'action': context.user_data['action'],
            'context': context.user_data['context'],
            'duration': context.user_data['duration'],
            'trigger': context.user_data['trigger'],
            'priority': priority,
            'status': 'pending',
        }

        if user_id not in tasks_db:
            tasks_db[user_id] = []
        tasks_db[user_id].append(task_data)

    if downgraded_fire:
        await update.message.reply_text(
            "⚠️ У тебя уже есть 3 активные задачи (🔥). Эта задача сохранена как 'Можно перенести'."
        )

    # Sync to Google Tasks
    if google_handler:
        title = f"{priority} {task_data['action']}"
        notes = (
            f"Контекст: {task_data['context']}\n"
            f"Длительность: {task_data['duration']} мин\n"
            f"Триггер: {task_data['trigger']}"
        )
        try:
            gtask = google_handler.create_task(title, notes=notes)
            if gtask and isinstance(gtask, dict) and gtask.get('id'):
                async with _state_lock:
                    for t in tasks_db.get(user_id, []):
                        if t['id'] == task_data['id']:
                            t['google_id'] = gtask['id']
                            break
            else:
                logger.error(
                    "Google Tasks create_task returned no task id; check tasklist_id and API."
                )
        except Exception as e:
            logger.error(f"Failed to sync with Google Tasks: {e}")

    await update.message.reply_text(
        f"✅ Задача добавлена!\n\n{priority} {task_data['action']}\n\nИспользуй /now, чтобы сфокусироваться на текущей задаче.",
        reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Ввод отменен.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END

# --- Callback & Feedback Logic ---

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    data = query.data
    
    action_type, task_id = data.split('_', 1)
    
    if action_type == 'start':
        await query.edit_message_text("Вперед! Я спрошу тебя о результате через заданное время.")
        async with _state_lock:
            task = next((t for t in tasks_db.get(user_id, []) if t['id'] == task_id), None)
            delay = task['duration'] if task else 5
        context.job_queue.run_once(
            send_reminder,
            delay * 60,
            data={'chat_id': query.message.chat_id, 'user_id': user_id, 'task_id': task_id},
        )

    elif action_type == 'postpone':
        await query.edit_message_text("Отложено на 15 минут. Почему ты не можешь сделать это сейчас?")
        async with _state_lock:
            active_feedback_task[user_id] = {'task_id': task_id, 'type': 'postpone'}
        
        reply_keyboard = [['Устал', 'Отвлекся'], ['Слишком сложно', 'Нет смысла']]
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text="Выбери причину:",
            reply_markup=ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True, resize_keyboard=True)
        )
        
    elif action_type == 'delete':
        async with _state_lock:
            tasks_db[user_id] = [t for t in tasks_db.get(user_id, []) if t['id'] != task_id]
        await query.edit_message_text("Задача удалена.")

async def send_reminder(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    chat_id = job.data['chat_id']
    task_id = job.data['task_id']
    
    keyboard = [
        [InlineKeyboardButton("✅ Сделано", callback_data=f"done_{task_id}")],
        [InlineKeyboardButton("❌ Не сделал", callback_data=f"failed_{task_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(chat_id=chat_id, text="Ну как? Ты закончил задачу?", reply_markup=reply_markup)

async def feedback_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    data = query.data
    action_type, task_id = data.split('_', 1)
    
    if action_type == 'done':
        google_id_to_complete = None
        async with _state_lock:
            user_tasks = tasks_db.get(user_id, [])
            for t in user_tasks:
                if t['id'] == task_id:
                    t['status'] = 'completed'
                    google_id_to_complete = t.get('google_id')
                    break
        if google_handler and google_id_to_complete:
            google_handler.update_task_status(google_id_to_complete)
        await query.edit_message_text("Отлично! Ты стал на шаг ближе к цели. /now")

    elif action_type == 'failed':
        await query.edit_message_text("Что помешало завершить?")
        async with _state_lock:
            active_feedback_task[user_id] = {'task_id': task_id, 'type': 'fail'}
        reply_keyboard = [['Устал', 'Отвлекся'], ['Слишком сложно', 'Нет смысла']]
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text="Выбери причину:",
            reply_markup=ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True, resize_keyboard=True)
        )

async def handle_feedback_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    reason = update.message.text
    async with _state_lock:
        if user_id not in active_feedback_task:
            return
        task_info = active_feedback_task.pop(user_id)

    db.save_feedback(user_id, task_info['task_id'], reason)

    if task_info.get('type') == 'postpone':
        until = datetime.now(timezone.utc) + timedelta(minutes=15)
        google_id = None
        async with _state_lock:
            for t in tasks_db.get(user_id, []):
                if t['id'] == task_info['task_id']:
                    t['postponed_until'] = until
                    google_id = t.get('google_id')
                    break
        if google_handler and google_id:
            try:
                google_handler.update_task_due(google_id, until)
            except Exception as e:
                logger.error(f"Failed to update Google Task due after postpone: {e}")

    thank = (
        "\u0421\u043f\u0430\u0441\u0438\u0431\u043e \u0437\u0430 \u0447\u0435\u0441\u0442\u043d\u043e\u0441\u0442\u044c. \u0422\u0432\u043e\u044f \u043f\u0440\u0438\u0447\u0438\u043d\u0430 '"
        + reason
        + "' \u0441\u043e\u0445\u0440\u0430\u043d\u0435\u043d\u0430 \u0434\u043b\u044f \u0430\u043d\u0430\u043b\u0438\u0437\u0430 \u043c\u044b\u0448\u043b\u0435\u043d\u0438\u044f.\n"
    )
    tail = (
        "\u0417\u0430\u0434\u0430\u0447\u0430 \u043e\u0442\u043b\u043e\u0436\u0435\u043d\u0430 \u043d\u0430 15 \u043c\u0438\u043d\u0443\u0442 \u2014 \u043e\u043d\u0430 \u0441\u043d\u043e\u0432\u0430 \u043f\u043e\u044f\u0432\u0438\u0442\u0441\u044f \u0432 /now \u043f\u043e\u0441\u043b\u0435 \u044d\u0442\u043e\u0433\u043e."
        if task_info.get('type') == 'postpone'
        else "\u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439 \u0441\u043c\u0435\u043d\u0438\u0442\u044c \u043a\u043e\u043d\u0442\u0435\u043a\u0441\u0442 \u0438\u043b\u0438 \u0432\u0437\u044f\u0442\u044c \u0437\u0430\u0434\u0430\u0447\u0443 \u043f\u043e\u043f\u0440\u043e\u0449\u0435. /now"
    )
    await update.message.reply_text(thank + tail, reply_markup=ReplyKeyboardRemove())

# --- Main ---

def main():
    if not TOKEN:
        print("Error: TELEGRAM_BOT_TOKEN not found.")
        return

    application = ApplicationBuilder().token(TOKEN).build()

    # Add Task Conversation
    add_conv = ConversationHandler(
        entry_points=[CommandHandler('add', add_start)],
        states={
            ACTION: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_action)],
            CONTEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_context)],
            DURATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_duration)],
            TRIGGER: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_trigger)],
            PRIORITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_priority)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("now", show_now))
    application.add_handler(add_conv)
    
    # Callback Handlers
    application.add_handler(CallbackQueryHandler(button_callback, pattern="^(start|postpone|delete)_"))
    application.add_handler(CallbackQueryHandler(feedback_callback, pattern="^(done|failed)_"))
    
    # Text feedback (only when awaiting a reason; avoids overlapping /add conversation)
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND & ActiveFeedbackFilter(), handle_feedback_text)
    )

    print("Thinking Interface Bot started...")
    application.run_polling()

if __name__ == '__main__':
    main()