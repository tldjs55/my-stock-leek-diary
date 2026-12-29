import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

import portfolio as pf
import storage


def stock(symbol='2330', **changes):
    trade = {'Date': '2024-01-04', 'Type': pf.BUY, 'Price': 10.5, 'Quantity': 1000, 'Plot': 0}
    return {'Symbol': symbol, 'Name': '台積電', 'Market': '台股', 'Transactions': [trade | changes]}


def test_new_database_is_empty_and_private(tmp_path):
    path = tmp_path / 'p.db'
    assert storage.load(path) == []
    assert path.stat().st_mode & 0o777 == 0o600


def test_save_then_load_keeps_everything(tmp_path):
    path = tmp_path / 'p.db'
    data = [stock('B', Note="'); DROP TABLE trades; -- <b>想法</b>", NoteDate='2024-02-01'),
            stock('A', Quantity=0.5, Plot=7)]
    storage.save(path, [], data)
    assert storage.load(path) == data
    storage.save(path, data, [])
    assert storage.load(path) == []


def test_stale_edit_is_rejected(tmp_path):
    path = tmp_path / 'p.db'
    storage.save(path, [], [stock()])
    with pytest.raises(storage.ConflictError):
        storage.save(path, [], [stock('A')])
    assert storage.load(path) == [stock()]


def test_only_one_of_many_simultaneous_saves_wins(tmp_path):
    path = tmp_path / 'p.db'
    storage.load(path)

    def attempt(number):
        try:
            storage.save(path, [], [stock(f'S{number}')])
            return 1
        except storage.ConflictError:
            return 0
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(8))) == 1
    assert len(storage.load(path)) == 1


def test_failed_save_keeps_original(tmp_path, monkeypatch):
    path = tmp_path / 'p.db'
    storage.save(path, [], [stock()])
    with pytest.raises(pf.PortfolioFileError):
        storage.save(path, [stock()], [stock(Price=float('nan'))])
    monkeypatch.setattr(pf, 'validate', lambda portfolio: None)  # 就算檢查漏掉，資料庫也會擋下並復原
    with pytest.raises(pf.PortfolioFileError):
        storage.save(path, [stock()], [stock('A'), stock('B', Price=-1)])
    assert storage.load(path) == [stock()]


def test_unusable_files_are_untouched(tmp_path):
    broken = tmp_path / 'broken.db'
    broken.write_text('{broken' * 200)
    with pytest.raises(pf.PortfolioFileError):
        storage.load(broken)
    assert broken.read_text() == '{broken' * 200
    newer = tmp_path / 'newer.db'
    with sqlite3.connect(newer) as db:
        db.execute('PRAGMA user_version = 99')
    with pytest.raises(pf.PortfolioFileError):
        storage.load(newer)


def test_old_database_is_upgraded_without_losing_anything(tmp_path):
    path = tmp_path / 'old.db'
    with sqlite3.connect(path) as db:
        for statement in storage.SCHEMA:
            db.execute(statement.replace(',\n        plot       INTEGER', ''))
        db.execute("INSERT INTO stocks VALUES ('A', '名稱', '台股', 0)")
        db.execute("INSERT INTO trades VALUES (5, 'A', '2024-01-04', '買入', 10.5, 1000, '想法', '2024-02-01')")
        db.execute('PRAGMA user_version = 2')
    data = storage.load(path)
    assert data[0]['Transactions'] == [{'Date': '2024-01-04', 'Type': pf.BUY, 'Price': 10.5, 'Quantity': 1000,
                                        'Note': '想法', 'NoteDate': '2024-02-01', 'Plot': 0}]
    assert storage.load(path) == data
    storage.save(path, data, data)
    assert storage.load(path) == data
