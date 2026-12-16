import sqlite3
from pathlib import Path
import duckdb
import pytest
from history import check, export, pending, TABLES


def test_offline_and_restore(tmp_path):
    drive = tmp_path/'disk'
    (tmp_path/'hot').mkdir()
    path = tmp_path/'hot'/'2020-01.db'
    with sqlite3.connect(path) as db:
        for table in TABLES:
            db.execute(f'CREATE TABLE {table}(day TEXT,total INTEGER)')
            db.execute(f"INSERT INTO {table} VALUES ('2020-01-01',24171435234)")
    pending(tmp_path,drive,90)
    assert path.exists() and not drive.exists()
    drive.mkdir()
    pending(tmp_path,drive,90)
    folder = check(tmp_path,drive,'2020-01')
    assert export(tmp_path,drive,'2020-01') == folder
    restored = check(tmp_path,drive,'2020-01',restore=True)
    assert restored != folder
    assert duckdb.read_parquet(str(restored/'installs.parquet')).fetchone()[1] == 24171435234
    with (folder/'ranks.parquet').open('ab') as f:
        f.write(b'corruption')
    with pytest.raises(ValueError):
        check(tmp_path,drive,'2020-01',restore=True)
    assert path.exists()


def test_live_roundtrip():
    root = Path(__file__).parent/'data'
    if not (root/'hot'/'2026-12.db').exists() or not (root/'manifests'/'preview'/'2026-12.json').exists():
        pytest.skip('Optional local capture and archive required')
    folder = check(root,root/'drill','2026-12',True)
    cache = next((root/'cache'/'preview'/'2026-12').iterdir())
    with sqlite3.connect(root/'hot'/'2026-12.db') as db:
        for table in TABLES:
            rows = sorted(db.execute(f"SELECT * FROM {table} WHERE day='2026-12-16'"))
            for directory in (folder,cache):
                assert rows == sorted(duckdb.read_parquet(str(directory/(table+'.parquet')),hive_partitioning=False).fetchall())
