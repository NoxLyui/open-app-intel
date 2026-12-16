import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

DATA = Path(__file__).resolve().parent / "data"
mcp = FastMCP("app-intel")
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)


def query(path, sql, args=()):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        return [dict(row) for row in db.execute(sql, args)]


def snapshots():
    return sorted((DATA / "hot").glob("????-??.db"), reverse=True)


@mcp.tool(annotations=READ)
def coverage() -> dict:
    """查看本地可用月份、最新月各市场免费榜和全球安装计数的日期与记录数。"""
    files = snapshots()
    result = {"months": [p.stem for p in files]}
    if files:
        result["charts"] = query(files[0], """SELECT country,platform,max(day) latest,
            count(*) records FROM ranks GROUP BY country,platform""")
        result["installs"] = query(files[0], """SELECT max(day) latest,count(distinct app_id) apps
            FROM installs""")
    return result


@mcp.tool(annotations=READ)
def chart(country: str, platform: Literal["ios","android"], day: str = "", limit: int = 10) -> list[dict]:
    """查询国家免费榜。国家用 tw/us/jp，日期 YYYY-MM-DD，默认最近可用日。"""
    files = snapshots() if not day else [DATA/"hot"/(date.fromisoformat(day).isoformat()[:7]+".db")]
    for path in files:
        if not path.exists():
            return []
        rows = query(path, """SELECT day,position,name,app_id,developer FROM ranks
            WHERE country=? AND platform=? AND day=coalesce(nullif(?,''),(
            SELECT max(day) FROM ranks WHERE country=? AND platform=?))
            ORDER BY position LIMIT ?""",
            (country.lower(),platform,day,country.lower(),platform,max(1,min(limit,100))))
        if rows:
            return rows
    return []


@mcp.tool(annotations=READ)
def install_history(app_id: str, limit: int = 30, monthly: bool = False) -> list[dict]:
    """Android 包名的全球累计安装计数和评分人数，倒序。monthly 为每月最后观测，非地区下载量。"""
    limit = max(1,min(365,limit))
    if monthly:
        return query(DATA/"catalog.db", """SELECT month,day,name,total,ratings FROM monthly
            WHERE app_id=? ORDER BY month DESC LIMIT ?""",(app_id,limit))
    rows = []
    for path in snapshots():
        rows.extend(query(path, """SELECT day,name,total,ratings FROM installs WHERE app_id=?
            ORDER BY day DESC LIMIT ?""",(app_id,limit-len(rows))))
        if len(rows)==limit:
            break
    return rows


@mcp.tool(annotations=READ)
def search_apps(keyword: str, country: str = "", limit: int = 30) -> list[dict]:
    """按名称或应用 ID 搜索本地免费榜月度汇总，返回最佳排名、平均排名及样本数。"""
    return query(DATA/"catalog.db", """SELECT * FROM charts WHERE
        (instr(lower(name),lower(?)) OR instr(lower(app_id),lower(?)))
        AND (?='' OR country=?) ORDER BY month DESC,best LIMIT ?""",
        (keyword,keyword,country,country.lower(),max(1,min(limit,100))))


if __name__ == "__main__":
    mcp.run(transport="stdio")
