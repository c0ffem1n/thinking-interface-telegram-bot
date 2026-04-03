<div align="center">

# Thinking Interface — Telegram bot
### Guided micro-actions · Google Tasks · Habit analytics

**Languages / Языки:** [**English**](#english) · [**Русский**](#русский--russian)


</div>

---

<a id="english"></a>
## English

### Project folder

The codebase is easier to recognize in a folder named **`thinking-interface-telegram-bot`** (instead of a generic `tg_taskbot`). Rename the directory when nothing is locking it (close the IDE window opened on this project, then rename in File Explorer or run `Rename-Item` in PowerShell from the parent `Documents` folder).

### What this project is

**Thinking Interface** (in the bot: *«Интерфейс Мышления»*) is a Telegram bot that does **not** behave like a classic todo list. It pushes you to phrase tasks as **small, physical actions** (verb + object), with **context**, **duration**, **trigger**, and **priority**. The goal is to reduce procrastination and vagueness by making “what to do *right now*” obvious.

Optional **Google Tasks** sync creates a list named **Mind Interface** and mirrors new tasks there. A small **SQLite** database stores reasons when you postpone or fail—useful for reflecting on patterns.

---

### Features

| Area | Description |
|------|-------------|
| **Guided /add flow** | Step-by-step: action → context → duration (minutes) → trigger → priority. |
| **Action validation** | Hints when the action is too vague; tuned for **Russian** verb endings. |
| **Priorities** | 🔥 Must today · ⚠️ Can reschedule · 🧊 Background. **Max 3** pending 🔥 tasks per user (extra ones downgrade). |
| **/now** | Shows the single “focus” task: prioritises 🔥 pending, otherwise lowest priority among pending. |
| **Inline actions** | Start (schedules reminder), postpone (asks reason), delete, done / not done. |
| **Feedback** | Postpone/failure reasons are saved to `analytics.db` for later analysis. |
| **Google Tasks** | New tasks sync to list “Mind Interface”; completing in the bot can mark them completed in Google. |

---

### Architecture (high level)

```
User (Telegram) → bot.py (handlers, FSM, in-memory tasks per user)
                       ├── database.py → SQLite (feedback / reasons)
                       └── google_api.py → Google Tasks API (optional)
```

- **Runtime task list** is in memory (`tasks_db`); restarting the bot clears it unless you extend persistence.
- **Secrets** live only in `.env` and `credentials.json` (never commit them—see `.gitignore`).

---

### Requirements

- **Python** 3.10+ recommended  
- **Telegram Bot Token** from [@BotFather](https://t.me/BotFather)  
- (Optional) **Google Cloud** OAuth **Desktop** client JSON for Google Tasks API  

---

### Setup

1. **Clone or copy** the project (folder name may be `thinking-interface-telegram-bot`).

2. **Create a virtual environment** (recommended):
   ```bash
   python -m venv .venv
   .venv\Scripts\activate    # Windows
   # source .venv/bin/activate   # Linux / macOS
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment**
   - Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN=...`
   - For Google: copy `credentials.example.json` to `credentials.json` and fill with your OAuth client (Desktop app). First run may open a browser for consent; `token.json` will be created.

5. **Run**
   ```bash
   python bot.py
   ```

---

### Commands (in-bot)

| Command | Description |
|---------|-------------|
| `/start` | Introduction and command list (Russian UI). |
| `/add` | Start the guided micro-task wizard. |
| `/now` | Show the current focus task and buttons. |
| `/cancel` | Cancel the active `/add` conversation. |

---

### Security notes

- Never commit `.env`, `credentials.json`, or `token.json`.
- If tokens ever leaked, **revoke and reissue** them (BotFather + Google Cloud Console).

---


---

<div align="center"><strong>↓ Русская версия ниже · Russian version below ↓</strong></div>

---

<a id="русский--russian"></a>
## Русский

### О чём проект

**Интерфейс Мышления** — это Telegram-бот, который **не** заменяет бесконечный список дел. Он заставляет формулировать задачи как **микро-действия** (глагол + объект), с **контекстом**, **длительностью**, **триггером** и **приоритетом**. Идея — убрать размытость и дать ясный ответ на вопрос: **что делать прямо сейчас**.

По желанию включается синхронизация с **Google Tasks**: создаётся список **Mind Interface**, куда попадают новые задачи. В SQLite (`analytics.db`) сохраняются **причины** откладывания и срыва — чтобы потом посмотреть на свои паттерны.

---

### Возможности

| Область | Описание |
|---------|----------|
| **Пошаговый /add** | Действие → контекст → время (минуты) → триггер → приоритет. |
| **Проверка действия** | Подсказки, если формулировка слишком абстрактная; ориентация на **русские** окончания глаголов. |
| **Приоритеты** | 🔥 Сегодня обязательно · ⚠️ Можно перенести · 🧊 Фоновое. Не больше **три** активных 🔥; лишние понижаются до ⚠️. |
| **/now** | Одна «фокусная» задача: сначала 🔥 в ожидании, иначе по шкале приоритетов среди pending. |
| **Кнопки** | Старт (напоминание по времени), отложить (с причиной), удалить, сделано / не сделано. |
| **Обратная связь** | Причины пишутся в `analytics.db`. |
| **Google Tasks** | Новые задачи уходят в список Mind Interface; при «сделано» в боте можно обновить статус в Google. |

---

### Архитектура (кратко)

```
Пользователь (Telegram) → bot.py (обработчики, FSM, задачи в памяти по user_id)
                              ├── database.py → SQLite (причины / аналитика)
                              └── google_api.py → Google Tasks API (опционально)
```

- **Список задач в рантайме** хранится в памяти; после перезапуска бота он **обнуляется** (если не добавить своё хранилище).
- **Секреты** только в `.env` и `credentials.json` (в git не кладём — см. `.gitignore`).

---

### Требования

- **Python** от 3.10 (желательно)  
- **Токен бота** у [@BotFather](https://t.me/BotFather)  
- (Опционально) **OAuth-клиент** типа «Desktop» в Google Cloud и файл `credentials.json`  

---

### Установка

1. **Скопируйте или клонируйте** проект (папка может называться `thinking-interface-telegram-bot`).

2. **Виртуальное окружение**:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate    # Windows
   # source .venv/bin/activate   # Linux / macOS
   ```

3. **Зависимости**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Настройка**
   - Скопируйте `.env.example` → `.env`, укажите `TELEGRAM_BOT_TOKEN=...`
   - Для Google: `credentials.example.json` → `credentials.json` с данными OAuth. При первом запуске может открыться браузер; появится `token.json`.

5. **Запуск**:
   ```bash
   python bot.py
   ```

---

### Команды

| Команда | Назначение |
|---------|------------|
| `/start` | Описание бота и список команд. |
| `/add` | Мастер добавления микро-задачи. |
| `/now` | Текущая фокус-задача и кнопки. |
| `/cancel` | Прервать ввод в `/add`. |

---

### Безопасность

- Не коммитьте `.env`, `credentials.json`, `token.json`.
- При утечке токенов — **отзовите и выпустите новые** (BotFather и консоль Google Cloud).

---


---

<div align="center">

**Languages / Языки:** [**English**](#english) · [**Русский**](#русский--russian)

</div>
