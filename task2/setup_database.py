import sqlite3
from contextlib import closing
from pathlib import Path

from shop.database import DATABASE


SCHEMA = Path(__file__).resolve().parent / 'DB' / 'db.sqlite3.sql'


def main():
    if DATABASE.exists():
        print(f'{DATABASE.name} уже существует.')
        return

    temporary_path = DATABASE.with_suffix('.sqlite3.tmp')
    try:
        with temporary_path.open('xb'):
            pass
    except FileExistsError:
        raise SystemExit(f'Файл {temporary_path.name} уже существует. Проверьте другой запуск.')

    try:
        if DATABASE.exists():
            return
        with closing(sqlite3.connect(temporary_path)) as connection:
            connection.executescript(SCHEMA.read_text(encoding='utf-8'))
            if connection.execute('PRAGMA foreign_key_check').fetchall():
                raise RuntimeError('В рабочей базе обнаружены нарушенные внешние ключи.')

        temporary_path.rename(DATABASE)
    finally:
        temporary_path.unlink(missing_ok=True)

    print(f'Рабочая база создана: {DATABASE.name}.')


if __name__ == '__main__':
    main()
