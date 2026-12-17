import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / 'db.sqlite3'
BACKUP_DIR = BASE_DIR / 'backups'


def backup():
    BACKUP_DIR.mkdir(exist_ok=True)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    dst = BACKUP_DIR / f'db_{ts}.sqlite3'
    src = sqlite3.connect(DB)
    dst_conn = sqlite3.connect(dst)
    with dst_conn:
        src.backup(dst_conn)
    src.close()
    dst_conn.close()
    print(f'Бэкап создан: {dst}')
    return dst


if __name__ == '__main__':
    backup()