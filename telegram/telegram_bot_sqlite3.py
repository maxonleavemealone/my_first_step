import telebot
import os
import sqlite3
from dotenv import load_dotenv

# Загружаем настройки бота и его сохраненные данные
load_dotenv(os.path.join(os.path.dirname(__file__), "token.env"))
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN в token.env")

con = sqlite3.connect("bot.db", check_same_thread=False)
cur = con.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS films (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS contacts (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)")
cur.execute(
    "CREATE TABLE IF NOT EXISTS numbers "
    "(id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "contact_id INTEGER NOT NULL, number TEXT NOT NULL, "
    "UNIQUE(contact_id, number), "
    "FOREIGN KEY(contact_id) REFERENCES contacts(id) ON DELETE CASCADE)"
)
con.commit()


# Создаем объект бота с токеном из переменной окружения
bot = telebot.TeleBot(TOKEN)

# Множество ID чатов, где бот временно остановлен.
# Оно хранится в памяти и очищается при перезапуске программы.
stopped_chats = set()


def is_paused_chat(message):
    # Проверяет, находится ли чат в списке остановленных чатов
    if message.chat.id not in stopped_chats:
        return False

    text = message.text or ""
    command = text.split(maxsplit=1)[0].split("@")[0].lower() if text else ""
    return command != "/start"


@bot.message_handler(func=is_paused_chat)
def ignore_paused_chat(message):
    # Игнорировать сообщения из остановленных чатов, кроме команды /start
    return

# Команда /del_phone имя удаляет контакт вместе со всеми его номерами
@bot.message_handler(commands =["del_phone"])
def del_phone(message):
    #Удалить контакт по точному имени
    parts = message.text.split(maxsplit = 1)
    if len(parts) != 2:
        bot.send_message(message.chat.id, "Напиши так: /del_phone имя_контакта")
        return

    name_to_delete = parts[1]
    row = cur.execute("SELECT id FROM contacts WHERE name = ?", (name_to_delete,)).fetchone()
    if row is None:
        bot.send_message(message.chat.id, f"Контакт с именем {name_to_delete} не найдено")
    else:
        contact_id = row[0]
        cur.execute("DELETE FROM contacts where id = ?", (contact_id,))
        con.commit()
        bot.send_message(message.chat.id, f"Контакт {name_to_delete} удален")

# Команда /find имя ищет контакты, в имени которых есть указанная часть
@bot.message_handler(commands = ["find"] )
def find_phone(message):
    #Найти контакты по части имени без учета регистра
    parts = message.text.split(maxsplit = 1)
    if len(parts) != 2:
        bot.send_message(message.chat.id, "Напиши так: /find имя_контакта")
        return

    name_to_find = parts[1]
    rows = cur.execute("SELECT id, name FROM contacts WHERE name LIKE ? COLLATE NOCASE ORDER BY name", (f"%{name_to_find}%",)).fetchall()
    if not rows:
        bot.send_message(message.chat.id, f"Контакт с именем, содержащим '{name_to_find}' не найден")
    else:
        lines = []
        for contact_id, name in rows:
            numbers = cur.execute("SELECT number FROM numbers WHERE contact_id = ?", (contact_id,)).fetchall()
            numbers_list = ", ".join(number[0] for number in numbers)
            lines.append(f"{name} - {numbers_list}")
        bot.send_message(message.chat.id, f"Найдены контакты:\n" + "\n".join(lines))
# Команда /phone показывает все сохраненные контакты и их номера.
@bot.message_handler(commands = ["phone"])
def show_phone(message):
    #Отправить пользователю список контактов.
    rows = cur.execute("SELECT id, name FROM contacts ORDER BY name").fetchall()
    if not rows:
        bot.send_message(message.chat.id, "Список контактов пуст. Добавьте контакт с помощью команды add_phone имя номер_телефона.")
    else:
        lines = []
        for contact_id, name in rows:
            numbers = cur.execute("SELECT number FROM numbers WHERE contact_id = ?", (contact_id,)).fetchall()
            numbers_list = ", ".join(number[0] for number in numbers)
            lines.append(f"{name} - {numbers_list}" if numbers_list else name)
        contacts_list = "\n".join(lines)
        bot.send_message(message.chat.id, f"Текущий список контактов:\n{contacts_list}")
# Последнее слово команды считается номером, остальные слова — именем.
@bot.message_handler(commands = ["add_phone"])
def set_phone(message):
    #Добавить номер к контакту, не заменяя другие номера с тем же именем.
    parts = message.text.split(maxsplit = 1)
    if len(parts) != 2:
        bot.send_message(message.chat.id, "Напиши так: /add_phone имя номер_телефона")
        return

    contact = parts[1].rsplit(maxsplit=1)
    if len(contact) != 2:
        bot.send_message(message.chat.id, "Напиши так: /add_phone имя номер_телефона")
        return

    name, phone_number = contact
    if not name.replace(" ", "").replace("-", "").isalpha():
        bot.send_message(message.chat.id, "Имя контакта должно содержать только буквы, пробелы и дефис.")
        return
    if not phone_number.replace("+", "").replace("-", "").isdigit():
        bot.send_message(message.chat.id, "Номер телефона должен содержать только цифры, плюс и дефис.")
        return
    row = cur.execute("SELECT id FROM contacts WHERE name = ?", (name,)).fetchone()
    if row is None:
        cur.execute("INSERT INTO contacts (name) VALUES (?)", (name,))
        contact_id = cur.lastrowid
    else:
        contact_id = row[0]
    dup = cur.execute("SELECT id FROM numbers WHERE contact_id = ? AND number = ?", (contact_id, phone_number)).fetchone()
    if dup is not None:
        bot.send_message(message.chat.id, f"Контакт {name} с номером {phone_number} уже существует.")
        return
    cur.execute("INSERT INTO numbers (contact_id, number) VALUES (?, ?)", (contact_id, phone_number))
    con.commit()
    bot.send_message(message.chat.id, f"Номер {phone_number} добавлен к контакту {name}.")
    
    

# Команда /del название удаляет фильм из списка
@bot.message_handler(commands = ["del_films"])
def delete_film(message):
    #Удалить фильм по точному названию
    parts = message.text.split(maxsplit = 1)
    if len(parts) == 2:
        cur.execute("DELETE FROM films WHERE name = ?", (parts[1],))
        con.commit()
        if cur.rowcount > 0:
            bot.send_message(message.chat.id, f"Фильм {parts[1]} удален из списка.")
        else:
            bot.send_message(message.chat.id, f"Фильм {parts[1]} не найден в списке")
    else:
        bot.send_message(message.chat.id, "Напиши так:/del_films название_фильма")
# Команда /films показывает все фильмы.
@bot.message_handler(commands=["films"])
def show_films(message):
    rows = cur.execute("SELECT name FROM films ORDER BY name").fetchall()
    if not rows:
        bot.send_message(message.chat.id, "Список фильмов пуст. Добавьте фильм с помощью команды /add_films название_фильма.")
    else:
        films_list = "\n".join(f"{index + 1}. {row[0]}" for index, row in enumerate(rows))
        bot.send_message(message.chat.id, f"Текущий список фильмов:\n{films_list}")


    
    
# Команда /add_films название добавляет фильм в список
@bot.message_handler(commands=["add_films"])
def add_film(message):
    #Добавить название фильма и сохранить обновленные данные
    parts = message.text.split(maxsplit=1)
    if len(parts) == 2:
        cur.execute("INSERT INTO films (name) VALUES (?)", (parts[1],))
        con.commit()
        bot.send_message(message.chat.id, f"Фильм {parts[1]} добавлен в список.")
    else:
        bot.send_message(message.chat.id, "Напиши так: /add_films название_фильма")

@bot.message_handler(commands=["help"])
def help_command(message):
    # Отправляет пользователю список доступных команд и их описание
    help_text = (
        "Доступные команды:\n"
        "/add_films название_фильма - Добавить фильм в список\n"
        "/del_films название_фильма - Удалить фильм из списка\n"
        "/films - Показать все фильмы\n"
        "/add_phone имя номер_телефона - Добавить контакт с номером\n"
        "/del_phone имя - Удалить контакт и все его номера\n"
        "/find имя - Найти контакты по части имени\n"
        "/phone - Показать все контакты и их номера\n"
        "/start - Включить бота в чате\n"
        "/stop - Приостановить ответы бота в чате\n"
    )
    bot.send_message(message.chat.id, help_text)
# Команда /start снова включает бота для текущего чата
@bot.message_handler(commands=["start"])
def start(message):
    # Убрать чат из списка остановленных и отправить приветствие
    stopped_chats.discard(message.chat.id)
    bot.send_message(
        message.chat.id, "Привет! Я твой помощник для управления списком фильмов и телефонными контактами. Чтобы узнать что я умею, напиши /help."
    )
# Команда /stop приостанавливает ответы бота в текущем чате
@bot.message_handler(commands = ["stop"])
def stop_bot(message):
    # Добавить чат в список остановленных
    stopped_chats.add(message.chat.id)
    bot.send_message(message.chat.id, "Бот приостановлен. Чтобы снова начать, отправьте команду /start.")

# Начать постоянно получать и обрабатывать новые сообщения Telegram
bot.infinity_polling()
