#!/usr/bin/env python3

import os
import time
from pathlib import Path
import curses

# TrashCleaner - TUI Версия (Без tkinter)
DAYS_LIMIT = 7

ALLOWED_DIRS = [
    "/tmp",
    "/var/tmp",
    "~/.cache/thumbnails",
    "~/.cache/mozilla/firefox",
    "~/.cache/google-chrome",
    "~/.cache/chromium",
]

# --- Логика работы с файлами ---

def get_allowed_dirs():
    result = []
    for folder in ALLOWED_DIRS:
        path = Path(folder).expanduser()
        if path.exists() and path.is_dir():
            try:
                result.append(path.resolve())
            except OSError:
                pass
    return result

def is_inside_allowed(path, allowed_dirs):
    try:
        real_path = path.resolve()
    except OSError:
        return False
    for allowed_dir in allowed_dirs:
        if real_path == allowed_dir or allowed_dir in real_path.parents:
            return True
    return False

def is_old_file(path):
    try:
        file_time = path.stat().st_mtime
    except OSError:
        return False
    now = time.time()
    age_days = (now - file_time) / 86400
    return age_days > DAYS_LIMIT

def scan_files(allowed_dirs):
    old_files = []
    total_size = 0
    for folder in allowed_dirs:
        for root, dirs, files in os.walk(folder, topdown=True, followlinks=False):
            root_path = Path(root)
            if not is_inside_allowed(root_path, allowed_dirs):
                dirs[:] = []
                continue
            safe_dirs = []
            for dirname in dirs:
                dir_path = root_path / dirname
                if not dir_path.is_symlink() and is_inside_allowed(dir_path, allowed_dirs):
                    safe_dirs.append(dirname)
            dirs[:] = safe_dirs

            for filename in files:
                file_path = root_path / filename
                if file_path.is_symlink() or not file_path.is_file():
                    continue
                if not is_inside_allowed(file_path, allowed_dirs):
                    continue
                if is_old_file(file_path):
                    try:
                        size = file_path.stat().st_size
                    except OSError:
                        size = 0
                    old_files.append(file_path)
                    total_size += size
    return old_files, total_size

def delete_files(files, allowed_dirs):
    deleted_count = 0
    deleted_size = 0
    for file_path in files:
        if not is_inside_allowed(file_path, allowed_dirs):
            continue
        if file_path.is_symlink() or not file_path.is_file():
            continue
        try:
            size = file_path.stat().st_size
            file_path.unlink()
            deleted_count += 1
            deleted_size += size
        except OSError:
            pass
    return deleted_count, deleted_size

def remove_empty_dirs(allowed_dirs):
    removed_count = 0
    for folder in allowed_dirs:
        for root, dirs, files in os.walk(folder, topdown=False, followlinks=False):
            root_path = Path(root)
            if root_path == folder or not is_inside_allowed(root_path, allowed_dirs):
                continue
            try:
                if not any(root_path.iterdir()):
                    root_path.rmdir()
                    removed_count += 1
            except OSError:
                pass
    return removed_count

def format_size(size):
    units = ["B", "KB", "MB", "GB"]
    value = float(size)
    for unit in units:
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"

# --- Интерфейс в терминале (TUI) ---

def draw_menu(stdscr):
    curses.curs_set(0)  # Скрыть мигающий курсор
    curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN) # Стиль для курсора
    curses.init_pair(2, curses.COLOR_GREEN, curses.COLOR_BLACK) # Стиль для успеха
    
    current_row = 0
    menu = ["1. Сканировать кэш", "2. Очистить файлы (требуется сканирование)", "3. Выйти"]
    
    allowed_dirs = get_allowed_dirs()
    found_files = []
    total_size = 0
    status_msg = "Статус: Ожидание сканирования"
    status_color = curses.COLOR_WHITE
    
    while True:
        stdscr.clear()
        height, width = stdscr.getmaxyx()
        
        # Шапка
        stdscr.attron(curses.A_BOLD)
        stdscr.addstr(1, 2, "=== TrashCleaner — Очиститель кэша ===")
        stdscr.attroff(curses.A_BOLD)
        stdscr.addstr(2, 2, f"Удаляются файлы старше {DAYS_LIMIT} дней.")
        
        # Вывод статуса
        stdscr.addstr(4, 2, status_msg)
        
        # Меню выбора
        stdscr.addstr(6, 2, "Управление: СТРЕЛКИ [↑/↓] и ENTER")
        for idx, row in enumerate(menu):
            x = 4
            y = 8 + idx
            if idx == current_row:
                stdscr.attron(curses.color_pair(1))
                stdscr.addstr(y, x, f" > {row} ")
                stdscr.attroff(curses.color_pair(1))
            else:
                stdscr.addstr(y, x, f"   {row}")
                
        # Логи в нижней части экрана
        stdscr.addstr(13, 2, "--- Лог путей из белого списка ---")
        for i, folder in enumerate(allowed_dirs[:4]):
            stdscr.addstr(14 + i, 4, f"- {folder}")
        if len(allowed_dirs) > 4:
            stdscr.addstr(18, 4, f"... и еще {len(allowed_dirs) - 4} папок")

        stdscr.refresh()
        
        # Обработка нажатий клавиш
        key = stdscr.getch()
        
        if key == curses.KEY_UP and current_row > 0:
            current_row -= 1
        elif key == curses.KEY_DOWN and current_row < len(menu) - 1:
            current_row += 1
        elif key in [curses.KEY_ENTER, 10, 13]: # Нажатие Enter
            if current_row == 0:  # Сканировать кэш
                status_msg = "Статус: Сканирование... Пожалуйста, подождите."
                stdscr.addstr(4, 2, status_msg)
                stdscr.refresh()
                
                found_files, total_size = scan_files(allowed_dirs)
                
                status_msg = f"Статус: Найдено {len(found_files)} файлов ({format_size(total_size)})"
                menu[1] = f"2. Очистить файлы ({format_size(total_size)})"
                
            elif current_row == 1:  # Очистить файлы
                if not found_files:
                    status_msg = "Статус: Ошибка! Сначала запустите сканирование."
                    continue
                    
                status_msg = "Статус: Удаление файлов..."
                stdscr.addstr(4, 2, status_msg)
                stdscr.refresh()
                
                del_count, del_size = delete_files(found_files, allowed_dirs)
                empty_dirs = remove_empty_dirs(allowed_dirs)
                
                status_msg = f"Успех: Удалено {del_count} файлов. Освобождено {format_size(del_size)}."
                menu[1] = "2. Очистить файлы (требуется сканирование)"
                found_files = [] # Сброс
                
            elif current_row == 2:  # Выйти
                break

def main():
    curses.wrapper(draw_menu)

if __name__ == "__main__":
    main()

