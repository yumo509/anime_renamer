# anime_renamer v3.13.2
# 动漫批量重命名工具

> 适配飞牛NAS / Plex / Emby / Jellyfin 刮削标准

智能动漫资源批量重命名工具：TMDB / Bangumi 双源查询中文显示名，按媒体服务器刮削标准整理目录与文件，支持外挂字幕同步、片源质量比对升级（`upgrade`）、操作日志回滚、可选 qBittorrent 未下载完检查，并可打包为 Windows 单文件 EXE。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)

> **当前版本：v3.13.2（Windows + Linux）**。本维护版为 `upgrade` 增加续作/季号身份误判防护：来源或目标系列目录名含续作/季号标记却被当作独立系列映射到默认第 1 季（`Season 01`/`S01`）、基础标题遇到目标库续作目录、计划新系列遇到同名/基础标题续作目录时，相关自动条目转为待确认，不自动合并、改写目标或重定向；新增专用原因码 `sequel_mark_guard` 与 10 项合成回归测试，全量测试 708 项通过。不查询 TMDB、不做内容鉴定，显式匹配季号与普通系列行为不变；详见 [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md)「v3.13.2 续作/季号身份护栏与本地验证记录（2026-12-19）」与 [CHANGELOG.md](CHANGELOG.md)。Windows 文件安全沿用 2026-12-17 发布验收的句柄绑定实现与验收记录（见 [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md)「Windows 发布验收记录（2026-12-17）」）；**Linux F4 适配**已在 Ubuntu 24.04.1 LTS 的本地 xfs/tmpfs 与 SMB/CIFS 合成目录通过测试，NFS 挂载仅支持预览、执行/改名按失败关闭拒绝，详见 [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md)「Linux F4 适配与验证记录（2026-12-17）」；Linux 方案不能阻止同父目录源 basename 最终瞬间替换/原地改写，只能改名后读回检测并停止人工审核，不等同于 Windows 本地句柄绑定保证。
>
> **发布方式**：GitHub 仓库发布源码、测试与配置（四个 `.py`、文档、`requirements.txt`、`constraints.txt`、`tests/`、`testdata/` 与 `.github/workflows/`），不提交预编译 EXE；`tests/`、`testdata/` 仅用于 CI 回归测试，不会进入 EXE 或 Release ZIP。推送 `v*` 标签或手动触发打包工作流时，使用 Python 3.13.12 与锁定依赖自动构建 Windows 单文件 EXE，并在打包后执行 EXE 冒烟检查，生成 ZIP 上传 Release / Actions Artifact；push 到 `main`、Pull Request 或手动触发测试工作流时，在 Windows 与 Ubuntu 上运行源码回归测试。

## 📦 快速开始

**源码运行**需要 Python 3.8+ 与 `requests>=2.31.0`，四个 `.py` 放在同一目录：

```powershell
pip install "requests>=2.31.0"

# 预览（默认不改文件）
python anime_renamer.py --path "D:\Anime\Downloads"

# 交互菜单（传统重命名 / 片源质量比对升级 / 取消）
python anime_renamer.py

# 确认预览无误后执行（会再确认一次；自动化可加 --yes）
python anime_renamer.py --path "D:\Anime\Downloads" --execute

# 回滚预览 / 执行回滚
python anime_renamer.py --rollback "D:\Anime\Downloads\rename_ops_20261217_120000_xxxxxxxx.jsonl"
python anime_renamer.py --rollback "D:\Anime\Downloads\rename_ops_20261217_120000_xxxxxxxx.jsonl" --execute
```

**Windows EXE**：从 [GitHub Release](https://github.com/yumo509/anime_renamer/releases) 下载由 Actions 自动构建的 `动漫批量重命名工具_Windows_x64.zip`，解压后运行 `动漫批量重命名工具.exe`（无需安装 Python / requests / 四个 `.py`；`upgrade` 画质比较仍需自备外部 `ffprobe`）。仓库源码不包含预编译 EXE。

```powershell
# 预览（默认不改文件）
.\动漫批量重命名工具.exe --path "D:\Anime\Downloads"

# 片源比对升级预览
.\动漫批量重命名工具.exe upgrade --from "D:\Anime\Downloads" --to "E:\Anime\Library"
```

- 示例路径仅作写法示范，请换成自己的目录；所有命令默认只预览，真正修改必须加 `--execute`。
- `--key` / 环境变量 `TMDB_API_KEY` 可选；不填时 `auto` 模式自动使用 Bangumi（无需 Key）。Key 不会被打印或写入日志。
- 画质比较需要外部 `ffprobe`（`--ffprobe` 或 PATH）；找不到时不会自动替换已有集，但仍可规划缺集。
- 更多参数、示例与行为见 [CLI_USAGE.md](CLI_USAGE.md)。

## 🧰 使用者需要自备什么

| 项目 | 是否必需 | 说明 |
|---|---|---|
| Python 3.8+ | 源码运行必需 | 本机验证环境见 [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md)，不代表更低版本已逐一验证 |
| requests（≥2.31.0） | 源码运行必需 | `requirements.txt` 另含 PyInstaller 构建依赖，普通源码运行只需安装 `requests` |
| 四个 `.py` 同目录 | 源码运行必需 | 只调用 `anime_renamer.py`，其余三个为内部模块，不要单独当入口 |
| TMDB API Key | 可选 | 不填时 `auto` / `bangumi` 使用 Bangumi（无需 Key）；仅 `--source tmdb` 需要 `--key` 或环境变量 `TMDB_API_KEY` |
| ffprobe | 仅 `upgrade` 画质比较需要 | 传统重命名不依赖；可用 `--ffprobe` 或 PATH；找不到时不自动替换已有集，仍可能规划缺集 |
| qBittorrent Web UI | 可选 | 提供 `--qb-url`（或环境变量 `QB_URL`）时才做未下载完检查，传统重命名与 `upgrade` 均支持 |
| 代理（可选） | 可选 | HTTP/HTTPS 代理无需额外依赖；`socks5://` 需另装 PySocks，详见 [CLI_USAGE.md](CLI_USAGE.md) |
| Windows EXE 用户 | — | 从 Release 下载 Actions 自动构建的 EXE 即可，不必自备 Python / requests / 四个 `.py`；`upgrade` 画质比较仍需外部 ffprobe |

## ✨ 功能特点

- 🌐 **双源搜索**：TMDB（默认优先）+ Bangumi 中文名查询，支持 `auto` / `tmdb` / `bangumi` 与 `--proxy`。
- 📁 **标准刮削格式**：`动漫名 (年份)/Season N/动漫名 SxxExx.ext`；保留已有系列的 Season 写法或扁平结构。
- 🎬 **季数与特别篇**：中文/罗马/阿拉伯数字/序数季号识别，`Specials` / `Season 00` / `S00E01` 归集。
- 🔍 **智能匹配**：Romaji、别名与多语言匹配；跨语言过滤降低英文词误配到无关中文结果。
- 📝 **外挂字幕同步**：支持常见字幕格式与 `.chs` / `.cht` / `.zh-Hans` 等语言标记，保留原后缀写法。
- 📦 **附件跟随**：同词干（或同词干加标签）的 zip / rar / 7z 随视频复制、归档与回滚；压缩包不作为「有字幕」证据。
- 🎞️ **片源质量比对升级**：`upgrade` 按集比较来源与目标库画质，仅明显更好时替换/补缺，旧片源归档到目标库外，可回滚。
- 📥 **qBittorrent 未下载完检查（可选）**：提供 `--qb-url`（或环境变量 `QB_URL`）时，排除未下载完的视频及同集字幕/附件；传统重命名与 `upgrade` 均支持。
- 🧠 **元数据缓存**：TMDB / Bangumi 成功响应默认缓存 7 天，重复预览更快；`ANIME_RENAMER_CACHE_TTL=0` 可关闭，`ANIME_RENAMER_CACHE_DIR` 可改目录。
- 🔒 **安全预览**：默认只预览；支持 `--execute` 确认门禁与 `--rollback` 回滚。
- 🛡️ **冲突与保守留审**：V2/样片等冲突不覆盖；身份、季数、多集、篇章、字幕归属、目标名异常等不确定情况标待确认，不自动执行；`upgrade` 另对含续作/季号标记却被当作独立 S01、基础标题遇目标库续作目录、新系列遇同名/基础标题续作目录的自动动作转待确认（`sequel_mark_guard`），不自动合并/重定向。
- ⚡ **依赖简单**：源码仅需 `requests`；Windows 用户可直接使用 Release 中的单文件 EXE。

完整参数、说明与边界见下方 [📚 文档导航](#-文档导航)。

## 🖥️ 交互界面

无参数且输入、输出均为终端时进入菜单：

```text
动漫批量重命名工具 v3.13.2
1. 传统重命名  2. 片源质量比对升级  0. 取消（默认）
请选择（默认0）:
```

- **1 传统重命名**：按提示填写媒体目录、数据源、代理、预览/执行、简单数字季数、单集合并、年份、特别篇格式与确认信息；媒体目录必填，无隐含真实盘符。
- **2 片源升级**：填写来源与目标库；默认沿用 CLI 默认值（归档自动选取、ffprobe 自动查找、`follow` 布局），默认预览；执行仍需共享门禁确认，不自动附加 `--yes`。
- 输入/输出被重定向时无参数入口直接安全退出 0（不消费管道输入）；自动化请使用显式 CLI。
- 菜单默认取消/默认预览；`Ctrl+C` 退出码 130；不自动恢复未完成操作，请保留原日志。

## 🎞️ 片源质量比对升级

把新下载或待整理的来源，与目标库按集比较；只有新片明显更好时才复制进库，旧片源移到库外归档，可用同一套 `--rollback` 撤回。

```powershell
# 预览（默认不改文件）
python anime_renamer.py upgrade --from "D:\Anime\Downloads" --to "E:\Anime\Library"

# 指定归档目录与 ffprobe 后实际执行（会再确认一次）
python anime_renamer.py upgrade --from "D:\Anime\Downloads" --to "E:\Anime\Library" --archive "E:\Anime\Replaced\manual" --ffprobe "D:\Tools\ffprobe.exe" --execute

# 回滚预览 / 执行回滚
python anime_renamer.py --rollback "E:\Anime\Replaced\20261217_120000\upgrade_ops_20261217_120000.jsonl"
python anime_renamer.py --rollback "E:\Anime\Replaced\20261217_120000\upgrade_ops_20261217_120000.jsonl" --execute
```

**评分原则（保守）**：

- 分辨率优先（2160 > 1440 > 1080 > 720 > 480）；720p HEVC 默认不覆盖已有 1080p AVC。
- 同分辨率再比较片源提示、编码（AV1/HEVC 优于 AVC）、10bit、字幕（外挂或内嵌中文软字幕加分；硬字幕较弱）、音轨。
- 必须有明显分差才替换；探测失败、集数不确定、体积异常偏小或分差接近时保留目标原片。
- 目标已有系列跟随其现有布局（Season NN 或扁平）；目标不存在的新系列默认标准 Season NN（可用 `--dest-layout flat` 改扁平）。
- **续作/季号身份护栏**：来源或目标系列目录名含续作季号标记（`Ⅱ`/`II`/`贰`/`第N季`/`S2` 等）却被当作独立系列映射到默认第 1 季（`S01`/`Season 01`），或来源基础标题遇到目标库续作目录（即使同时存在基础目录）、计划新系列遇到同名/基础标题续作目录时，相关自动动作转待确认（`needs_review`，`reason_code=sequel_mark_guard`），不自动合并、改写目标或重定向；既有待确认原因不覆盖，不查询 TMDB。
- 替换已有集保留目标库现有文件名；来源字幕映射到目标视频词干并保留 `.chs.ass` 等后缀；同名 zip/rar/7z 附件随视频复制/归档/回滚。
- 默认归档根在目标库同级 `<库名>_replaced/<时间戳>/`；跨卷执行先复制并校验 SHA-256，不直接 rename，不删除视频。
- qBittorrent 未下载完排除与完整评分/审核规则见 [CLI_USAGE.md](CLI_USAGE.md)。

## 📂 输出结构

```text
D:\Anime\Downloads\
├── 作品A (2024)\
│   ├── Season 01\
│   │   ├── 作品A S01E01.mkv
│   │   ├── 作品A S01E01.chs.ass
│   │   └── 作品A S01E02.mkv
│   ├── Season 02\
│   │   └── 作品A S02E01.mkv
│   └── Season 00\              ← 特别篇 / 剧场版
│       └── 作品A S00E01.mkv
├── 未匹配作品 S04\             ← API 搜不到时按现名归集（保留内部原文件名）
└── rename_log.txt / rename_plan_*.json / rename_ops_*.jsonl / tree_log.txt / difficult_review_*.txt
```

## 📚 文档导航

| 文档 | 内容 |
|---|---|
| [CLI_USAGE.md](CLI_USAGE.md) | 完整命令行参数、`upgrade`/qB/缓存说明、交互模式、退出码、审核输出、字幕/季数/多集/篇章等规则与安全边界 |
| [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md) | 源码与 Windows EXE 构建/分发、外部 ffprobe、GitHub Actions 测试与打包、文件安全模块、Windows 发布验收记录与已知边界 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更、性能/修复/功能记录与当前发布收口说明 |
| [CHANGELOG_ARCHIVE.md](CHANGELOG_ARCHIVE.md) | 早期版本与迁移的历史更新记录 |
| [LICENSE](LICENSE) | MIT 开源协议 |

## 🗂️ 仓库内容

| 文件/目录 | 说明 |
|---|---|
| `anime_renamer.py` | 唯一推荐入口：传统重命名、`upgrade` 子命令、回滚与无参数交互菜单 |
| `quality_upgrade.py` | `upgrade` 片源质量比对、规划与执行模块（由主入口调用，不单独运行） |
| `file_safety.py` | 传统改名与 `upgrade` 共用的文件安全后端：不覆盖提交、WAL 与保守回滚（仅标准库） |
| `upgrade_review.py` | `upgrade` 审核字段与 CSV/Markdown 审核导出（由 `quality_upgrade.py` 调用） |
| `requirements.txt` | 运行依赖 `requests` 与构建依赖 `pyinstaller`；普通源码运行只需安装 `requests` |
| `constraints.txt` | 完整传递依赖版本锁定；构建或测试可执行 `python -m pip install -r requirements.txt -c constraints.txt` |
| `tests/`、`testdata/` | 源码合成回归测试与所需的历史繁简映射对照文件；只使用临时目录与合成夹具，不访问真实媒体、真实凭据或内网环境，不进入 EXE 或 Release ZIP |
| `.github/workflows/build-exe.yml` | GitHub Actions 自动打包工作流：`v*` 标签或手动触发时使用 Python 3.13.12 与锁定依赖构建 EXE，执行构建后冒烟检查，生成 ZIP 上传 Artifact/Release |
| `.github/workflows/test.yml` | GitHub Actions 回归测试工作流：`push` 到 `main`、Pull Request 或手动触发时在 Windows / Ubuntu 上以 Python 3.13.12 运行 `tests/` 单元测试，权限只读，不构建或发布 EXE |
| 其他文档/配置 | `README.md`、`CLI_USAGE.md`、`PACKAGING_GUIDE.md`、`CHANGELOG.md`、`CHANGELOG_ARCHIVE.md`、`LICENSE`、`.gitignore`、`.gitattributes`（`* -text`，跨平台保持原始换行/字节） |

> Release ZIP 只包含单个 Windows EXE；`tests/`、`testdata/`、`constraints.txt` 与测试/打包工作流配置只存在于仓库，不会被 PyInstaller 打入 EXE，也不随 Release ZIP 分发。缺少 `quality_upgrade.py` 会导致 `upgrade` 不可用；缺少 `file_safety.py` 主入口启动即失败；`upgrade_review.py` 缺失可能在清单/导出阶段报错。

## 🛡️ 安全说明与当前边界

- **默认安全**：所有命令默认只预览；确认预览无误后再加 `--execute`（执行前会再次确认，自动化才使用 `--yes`）。真实媒体操作前请先预览、审核清单并做好备份。
- **持久日志与回滚**：执行先写 JSONL 操作日志（意图/阶段/结果逐次落盘）；支持 `--rollback` 预览后再执行回滚。中断不自动恢复，请保留原日志/归档/临时副本供人工审核；不要手工删锁、改日志或盲目重跑。
- **Windows 文件安全**：Windows 执行/回滚使用句柄绑定不覆盖改名原语（优先 128 位文件 ID，明确不支持时回退 64 位卷序列号+文件索引并记录后端），已在本地 NTFS、NFS、SMB 挂载合成目录及 Windows 发布验收中验证；Linux 使用 fd 绑定目录链与源 fd 核对，见下一条；跨主机/非协作远程写者不在保证内。
- **Linux 文件安全**：Linux 执行/回滚使用父目录 fd 链绑定与源/临时文件 fd 身份/哈希核对，经绑定父目录 fd 调用 `renameat2(RENAME_NOREPLACE)` 并在改名后读回目标身份；不支持 `RENAME_NOREPLACE` 的文件系统/内核（如 NFS 返回 `EINVAL`）明确拒绝、不回退普通 rename。已验证本地 xfs/tmpfs 与 SMB/CIFS（SMB 3.0）；NFS 挂载仅支持预览、执行/改名拒绝；同父目录源 basename 最终瞬间替换/原地改写只能提交后检测停审，跨主机/非协作远程写者不在保证内。
- **保守留审**：身份/季数/双源季集冲突、多集文件、具名篇章/续作、字幕归属不明、不安全目标名、qB 未下完、探测失败等不会自动修改，会标待确认并写入审核输出。正确季数/名称不证明下载完成、内容身份或画质胜出。
- **局部字形兼容**：内置有限逐字繁简兼容表，不是完整繁简转换；`乾/著/覆` 等语境仍有已知误转，详见 [CLI_USAGE.md](CLI_USAGE.md)。
- **验证边界**：仓库 `tests/` 为本地/CI 合成回归测试（仅临时目录与合成夹具，无真实媒体、真实凭据或内网依赖）；当前 Windows 发布验收以一次性合成夹具和只读真实小批预览为主；Linux F4 使用真实 Linux 合成测试（本地 xfs/tmpfs 与 SMB/CIFS 挂载；NFS 验证失败关闭拒绝），未执行真实媒体写入或全库预览，未构建/发布 Linux 冻结二进制；TTY 验收由 Windows ConPTY 伪控制台脚本驱动而非人工物理窗口；更详细的范围与限制见 [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md) 与 [CHANGELOG.md](CHANGELOG.md)。

## 📄 开源协议

本项目使用 **MIT License**。详见 [LICENSE](LICENSE) 文件。

- ✅ 允许自由使用、修改、分发
- ✅ 与脚本免责声明兼容
- ✅ 不限制商用（如封装到 NAS 工具套件中）

## 👤 作者

- **yumo509** <yumo509@foxmail.com>
- 本脚本由 AI 辅助生成，经人工反复调试和验证

## ⚠️ 免责声明

本脚本仅供个人学习、研究和合法使用。使用者应遵守当地法律法规，仅对合法获取的视频资源进行整理。作者不对因使用本脚本而产生的任何直接或间接损失承担责任，包括但不限于文件丢失、数据损坏、误重命名等。使用本脚本即表示您已阅读并同意以上条款。

## 🔗 相关链接

- [TMDB API](https://www.themoviedb.org/settings/api) — 申请 API Key（可选，无 Key 自动用 Bangumi）
- [Bangumi](https://bgm.tv/) — 国内动漫数据库，无需 API Key
- [Plex 命名规范](https://support.plex.tv/articles/naming-and-organizing-your-tv-show-files/)
- [Emby 命名规范](https://emby.media/support/articles/TV-Naming.html)
- [Jellyfin 命名规范](https://jellyfin.org/docs/general/server/media/shows/)
- [GitHub Actions 构建记录](https://github.com/yumo509/anime_renamer/actions)
- [GitHub Releases](https://github.com/yumo509/anime_renamer/releases)
