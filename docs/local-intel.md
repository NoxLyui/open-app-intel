# 本地 App 市场采集与历史归档

在仓库根目录运行以下 PowerShell 命令。使用 Python 3.10 或更高版本，无需编译。首次安装 SQLite 扩展需要网络。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-local.txt
.\.venv\Scripts\python -c "import duckdb; duckdb.sql('INSTALL sqlite')"
if (!(Test-Path storage.json)) { Copy-Item storage.example.json storage.json }
.\.venv\Scripts\python intel.py
.\.venv\Scripts\python -m pytest test_history.py -q
```

## 采集

storage.json 的 countries 选择 iOS 和 Android 免费榜市场，watch 指定 Android 包名。默认跟踪五款应用。每日首次成功后跳过同日重复采集。全球安装计数不能作为各国新增下载量。data/hot/YYYY-MM.db 保存明细，data/catalog.db 保存每月最新有效安装计数和榜单统计。采集日志位于 data/daily.log。新部署需自行设置每日任务，例如在 Windows 任务计划程序中每天 09:00 用虚拟环境的 python.exe 执行 intel.py，工作目录选仓库根目录。不会自动上传到 HF。

## Codex 只读 MCP

```powershell
codex mcp add app-intel -- "$PWD\.venv\Scripts\python.exe" -X utf8 "$PWD\app_intel_mcp.py"
codex mcp get app-intel --json | .\.venv\Scripts\python -X utf8 test_mcp_local.py
```

新会话可用 coverage、chart、search_apps、install_history。只读取在线明细和月汇总。冒烟测试需要先采集台湾 iOS 榜和 ChatGPT 数据。真实归档演练测试依赖原始环境，缺少样本时跳过。

## 外盘归档

提前建立独立目录并将 storage.json 中 archive 设为绝对路径，例如 "E:/AppIntel-Archive"。每日采集后导出整月均超过 hot_days 的明细，默认 90 天。外盘离线时延后，不自动删除原库。请独立备份 data/manifests、catalog.db、配置和未归档明细。对已结束的月份可运行以下命令。

```powershell
.\.venv\Scripts\python history.py export 2026-12 E:\AppIntel-Archive
.\.venv\Scripts\python history.py verify 2026-12 E:\AppIntel-Archive
.\.venv\Scripts\python history.py restore 2026-12 E:\AppIntel-Archive
```

ZSTD Parquet 文件按月分区，SHA-256 核验后恢复到 data/cache 独立目录。恢复不会覆盖在线数据库。当前月演练可在三个命令末尾加 --preview，演练索引独立，重复导出只验证既有副本。
