import time
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / 'db.sqlite3'


def measure_select(n=1000):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    t0 = time.perf_counter()
    cur.execute('SELECT * FROM enrollments LIMIT ?', (n,))
    rows = cur.fetchall()
    dt = time.perf_counter() - t0
    conn.close()
    print(f'SELECT {len(rows)} записей: {dt*1000:.2f} мс')
    return dt


def measure_insert(n=1500):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS _measure_tmp (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            val TEXT
        )
    """)
    t0 = time.perf_counter()
    cur.executemany('INSERT INTO _measure_tmp (val) VALUES (?)',
                    [(f'row-{i}',) for i in range(n)])
    conn.commit()
    dt = time.perf_counter() - t0
    cur.execute('DROP TABLE _measure_tmp')
    conn.commit()
    conn.close()
    print(f'INSERT {n} записей: {dt*1000:.2f} мс')
    return dt


if __name__ == '__main__':
    measure_select(1000)
    measure_insert(1500)