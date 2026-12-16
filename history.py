import argparse
import datetime as dt
import hashlib
import json
import logging
import shutil
import sqlite3
import uuid
from pathlib import Path

import duckdb

DATA = Path(__file__).resolve().parent / 'data'
TABLES = ('ranks', 'installs')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def inspect_file(db, path):
    return list(db.execute('SELECT count(*),min(day),max(day) FROM read_parquet(?)',
                           [str(path)]).fetchone())


def verify(folder, checksum):
    manifest = folder / 'manifest.json'
    if digest(manifest) != checksum:
        raise ValueError('manifest checksum mismatch')
    info = json.loads(manifest.read_text())
    with duckdb.connect() as db:
        for table in TABLES:
            path = folder / (table + '.parquet')
            item = info[table]
            if digest(path) != item['sha256'] or inspect_file(db,path) != item['stats']:
                raise ValueError('invalid archive: ' + table)
    return info


def export(data, drive, month, preview=False):
    start = dt.date.fromisoformat(month + '-01')
    if not preview and start >= dt.date.today().replace(day=1):
        raise ValueError('month still open')
    source = data / 'hot' / (month + '.db')
    if not drive.is_dir() or not source.is_file():
        raise FileNotFoundError('missing drive or source')
    kind = 'preview' if preview else 'archive'
    index = data / 'manifests' / kind / (month + '.json')
    if index.exists():
        return check(data,drive,month,preview)
    rel = Path(kind, 'year=' + month[:4], 'month=' + month[5:], uuid.uuid4().hex)
    folder = drive / rel
    folder.mkdir(parents=True)
    info = {'month':month, 'kind':kind}
    with duckdb.connect() as db:
        db.execute('LOAD sqlite')
        for table in TABLES:
            rows = db.sql(f'SELECT * FROM sqlite_scan(?, ?)',params=[str(source),table])
            path = folder / (table + '.parquet')
            rows.write_parquet(str(path),compression='zstd')
            stats = inspect_file(db,path)
            with sqlite3.connect(source) as src:
                expected = list(src.execute(f'SELECT count(*),min(day),max(day) FROM {table}').fetchone())
            if stats != expected or any(d and d[:7]!=month for d in stats[1:]):
                raise ValueError('invalid month or row count')
            info[table] = {'stats':stats,'sha256':digest(path),'bytes':path.stat().st_size}
    manifest = folder / 'manifest.json'
    manifest.write_text(json.dumps(info,indent=2))
    checksum = digest(manifest)
    verify(folder, checksum)
    index.parent.mkdir(parents=True, exist_ok=True)
    with index.open('x') as out:
        json.dump({'path':rel.as_posix(),'sha256':checksum},out)
    return folder


def check(data,drive,month,preview=False,restore=False):
    dt.date.fromisoformat(month + '-01')
    kind = 'preview' if preview else 'archive'
    ref = json.loads((data/'manifests'/kind/(month+'.json')).read_text())
    folder = drive / ref['path']
    verify(folder,ref['sha256'])
    if restore:
        dest = data/'cache'/kind/month/uuid.uuid4().hex
        dest.mkdir(parents=True)
        for name in ('manifest.json','ranks.parquet','installs.parquet'):
            shutil.copyfile(folder/name,dest/name)
        verify(dest,ref['sha256'])
        folder = dest
    return folder


def pending(data,drive,days):
    cutoff = dt.date.today() - dt.timedelta(days=days)
    for path in sorted((data/'hot').glob('????-??.db')):
        if path.stem < cutoff.strftime('%Y-%m') and not (data/'manifests'/'archive'/(path.stem+'.json')).exists():
            if not drive.is_dir():
                logging.warning('archive pending: %s',path.stem)
                continue
            logging.info('archived %s',export(data,drive,path.stem))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['export','verify','restore'])
    parser.add_argument('month')
    parser.add_argument('drive',type=Path)
    parser.add_argument('--preview',action='store_true')
    args = parser.parse_args()
    if args.action == 'export':
        print(export(DATA,args.drive,args.month,args.preview))
    else:
        print(check(DATA,args.drive,args.month,args.preview,args.action=='restore'))
