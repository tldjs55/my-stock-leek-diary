"""把交易與日記存進本機的 SQLite 資料庫。"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import portfolio as pf

VERSION = 3
SCHEMA = (
    '''CREATE TABLE stocks (
        symbol   TEXT PRIMARY KEY,
        name     TEXT NOT NULL,
        market   TEXT NOT NULL CHECK (market IN ('台股', '美股')),
        position INTEGER NOT NULL
    )''',
    '''CREATE TABLE trades (
        id         INTEGER PRIMARY KEY,
        symbol     TEXT NOT NULL REFERENCES stocks (symbol) ON DELETE CASCADE,
        date       TEXT NOT NULL,
        type       TEXT NOT NULL CHECK (type IN ('買入', '賣出')),
        price      REAL NOT NULL CHECK (price > 0),
        quantity   NUMERIC NOT NULL CHECK (quantity > 0),
        note       TEXT,
        note_date  TEXT,
        plot       INTEGER
    )''',
    'CREATE INDEX trades_by_symbol ON trades (symbol)',
)
# 資料庫欄位 -> 程式裡的名稱
FIELDS = {'date': 'Date', 'type': 'Type', 'price': 'Price', 'quantity': 'Quantity',
          'note': 'Note', 'note_date': 'NoteDate', 'plot': 'Plot'}


class ConflictError(Exception):
    """開始編輯之後，資料已在別處變更。"""


@contextmanager
def _transaction(path):
    """在同一筆資料庫交易內執行：全部成功才寫入，出錯就完全復原。"""
    try:
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))  # 財務資料只讓目前的使用者讀寫
        db = sqlite3.connect(path, timeout=5, isolation_level=None)
    except (OSError, sqlite3.Error) as e:
        raise pf.PortfolioFileError(f'無法開啟資料庫：{e}') from e
    try:
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.execute('COMMIT')
    except sqlite3.Error as e:
        raise pf.PortfolioFileError(f'資料庫無法使用：{e}') from e
    finally:
        db.close()  # 還沒 COMMIT 的內容會自動復原


def _prepare(db):
    """第一次使用時建立資料表；舊版資料庫補上新欄位，原有內容不動。"""
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version == 0:
        for statement in SCHEMA:
            db.execute(statement)
        db.execute(f'PRAGMA user_version = {VERSION}')
    elif version == 2:
        db.execute('ALTER TABLE trades ADD COLUMN plot INTEGER')  # 種在哪一格田
        db.execute(f'PRAGMA user_version = {VERSION}')
    elif version != VERSION:
        raise pf.PortfolioFileError('資料庫是由其他版本的程式建立的')


def _read(db):
    stocks = {symbol: {'Symbol': symbol, 'Name': name, 'Market': market, 'Transactions': []}
              for symbol, name, market in db.execute('SELECT symbol, name, market FROM stocks ORDER BY position')}
    for symbol, *values in db.execute(f'SELECT symbol, {", ".join(FIELDS)} FROM trades ORDER BY id'):
        trade = {key: value for key, value in zip(FIELDS.values(), values) if value is not None}
        stocks[symbol]['Transactions'].append(trade)
    portfolio = list(stocks.values())
    pf.validate(portfolio)
    return pf.place(portfolio)


def _write(db, portfolio):
    db.execute('DELETE FROM trades')
    db.execute('DELETE FROM stocks')
    marks = ', '.join('?' * (len(FIELDS) + 1))
    for position, stock in enumerate(portfolio):
        db.execute('INSERT INTO stocks VALUES (?, ?, ?, ?)', (stock['Symbol'], stock['Name'], stock['Market'], position))
        db.executemany(f'INSERT INTO trades (symbol, {", ".join(FIELDS)}) VALUES ({marks})',
                       [(stock['Symbol'], *(t.get(key) for key in FIELDS.values())) for t in stock['Transactions']])


def load(path):
    with _transaction(Path(path)) as db:
        _prepare(db)
        return _read(db)


def save(path, original, portfolio):
    """original 是開始編輯時的內容；比對與寫入在同一筆交易內，不會蓋掉別處的修改。"""
    pf.validate(portfolio)
    with _transaction(Path(path)) as db:
        _prepare(db)
        if _read(db) != original:
            raise ConflictError
        _write(db, portfolio)
