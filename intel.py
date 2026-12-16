import datetime as dt
import json
import logging
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from appscope.collectors.apple_rss import fetch_apple_chart
from appscope.collectors.play_charts import fetch_play_chart
from appscope.collectors.play import fetch_play_app

DATA = ROOT / 'data'
CFG = json.loads((ROOT / 'storage.json').read_text(encoding='utf8'))


def collect():
    today = dt.date.today().isoformat()
    month = today[:7]
    path = DATA / 'hot' / (month + '.db')
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.execute('ATTACH ? AS catalog', (str(DATA / 'catalog.db'),))
    db.executescript("""
    CREATE TABLE IF NOT EXISTS ranks(day TEXT,platform TEXT,country TEXT,app_id TEXT,
      position INTEGER,name TEXT,developer TEXT,PRIMARY KEY(day,platform,country,app_id));
    CREATE TABLE IF NOT EXISTS installs(day TEXT,app_id TEXT,total INTEGER,minimum INTEGER,
      ratings INTEGER,name TEXT,PRIMARY KEY(day,app_id));
    CREATE TABLE IF NOT EXISTS catalog.monthly(month TEXT,app_id TEXT,day TEXT,total INTEGER,
      ratings INTEGER,name TEXT,PRIMARY KEY(month,app_id));
    CREATE TABLE IF NOT EXISTS catalog.charts(month TEXT,platform TEXT,country TEXT,app_id TEXT,
      name TEXT,best INTEGER,mean REAL,samples INTEGER,PRIMARY KEY(month,platform,country,app_id));
    """)
    failures = []
    for country in CFG['countries']:
        for platform, fetch in [('ios', fetch_apple_chart), ('android', fetch_play_chart)]:
            if db.execute('SELECT 1 FROM ranks WHERE day=? AND platform=? AND country=?',
                          (today, platform, country)).fetchone():
                continue
            try:
                rows = fetch(country=country)
                if not rows:
                    raise ValueError('empty chart')
                with db:
                    db.executemany('INSERT OR IGNORE INTO ranks VALUES(?,?,?,?,?,?,?)',
                        [(today, platform, country, r['app_id'], r['rank'], r['name'],
                          r['developer']) for r in rows])
                logging.info('%s %s %d', platform, country, len(rows))
            except Exception:
                logging.exception('chart %s %s', platform, country)
                failures.append(platform + '-' + country)
    for app in CFG['watch']:
        if db.execute('SELECT 1 FROM installs WHERE day=? AND app_id=?',(today, app)).fetchone():
            continue
        time.sleep(1)
        try:
            r = fetch_play_app(app)
            if not r or not r.get('real_installs'):
                raise ValueError('missing realInstalls')
            with db:
                db.execute('INSERT OR IGNORE INTO installs VALUES(?,?,?,?,?,?)',
                    (today, app, r['real_installs'], r['min_installs'], r['rating_count'], r['name']))
            logging.info('%s %s', app, r['real_installs'])
        except Exception:
            logging.exception('install %s', app)
            failures.append(app)
    with db:
        db.execute("""INSERT OR REPLACE INTO catalog.monthly
          SELECT ?,app_id,day,total,ratings,name FROM installs WHERE day=?""", (month,today))
        db.execute("""INSERT OR REPLACE INTO catalog.charts
          SELECT ?,platform,country,app_id,max(name),min(position),avg(position),count(*)
          FROM ranks GROUP BY platform,country,app_id""", (month,))
    db.close()
    return failures


if __name__ == '__main__':
    DATA.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
        handlers=[logging.FileHandler(DATA/'daily.log',encoding='utf8'),logging.StreamHandler()])
    failed = collect()
    logging.info('failed=%s',failed)
    if CFG['archive']:
        from history import pending
        pending(DATA, Path(CFG['archive']), CFG['hot_days'])
    sys.exit(int(bool(failed)))
