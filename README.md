# anime_renamer v3.12.11（Windows 发布版）
# 动漫批量重命名工具

> 适配飞牛NAS / Plex / Emby / Jellyfin 刮削标准
>
> 当前为 **Windows 发布版**：已通过 2026-12-17 Windows 发布验收（一次性合成夹具为主，含 TTY 菜单、CMD/PowerShell 宿主、本地 NTFS 与 NFS/SMB 挂载合成目录执行/回滚验证，详见 PACKAGING_GUIDE.md「Windows 发布验收记录」）。Linux 源码模式仍使用路径式 `renameat2`，**Linux F4 句柄/竞态适配尚未完成**，不把 Windows 验收等同于 Linux 同等安全保证。
>
> **发布方式**：GitHub 仓库发布的是**源码**（四个 `.py`、文档/配置和 `.github/workflows/build-exe.yml`），不提交预编译 EXE；推送 `v*` 标签或手动触发 Actions 时，工作流使用 Python 3.13 打包 Windows 单文件 EXE 并生成 ZIP 上传 Release/Artifact（详见 PACKAGING_GUIDE.md）。

智能动漫资源批量重命名工具，支持 TMDB/Bangumi 双源、外挂字幕同步、命令行参数、打包为单文件 EXE。

一个智能的动漫资源批量重命名工具，从 TMDB / Bangumi 查询中文显示名，按媒体服务器刮削标准整理文件；不保证每个显示名都是完整官方简体。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)

## 文件角色：普通使用者从哪里开始

| 文件/目录 | 作用 | 普通用户是否单独运行/携带 |
|---|---|---|
| `anime_renamer.py` | 唯一推荐用户入口：无参数选择传统重命名/upgrade、重命名CLI、`upgrade`CLI、回滚 | 源码运行必须；平时只调用它 |
| `quality_upgrade.py` | 内部片源比较、规划与执行模块；复用主脚本的识别/文件安全能力 | 源码发布必须与主入口放同一目录；不需要另开或单独运行 |
| `file_safety.py` | 内部共享文件安全后端：不覆盖提交、写前日志及保守回滚 | 源码运行必须同目录；主入口启动即导入，不是独立入口 |
| `upgrade_review.py` | 内部JSON描述字段及CSV/Markdown审核导出 | 源码发布必须同目录；不是另一个操作入口 |
| `requirements.txt` | 当前列出`requests>=2.31.0`运行依赖及`pyinstaller>=6.0.0`构建工具 | 安装参考；仅源码运行不要求装PyInstaller |
| `tests/` | 开发回归；不是媒体处理入口 | 开发测试及其测试中间文件**不随本源码包提供**，也不纳入仓库。普通运行不需要；不能把沙盒测试当真实下载完成证明 |
| `testdata/` | 开发夹具与构造沙盒 | **不随本源码包提供**；普通运行不需要 |
| `.github/workflows/` | 仓库CI/打包配置，含自动打包 EXE 的 `build-exe.yml` | 随本源码包提供（`.github/workflows/build-exe.yml`）；普通运行不需要 |
| `validation/` | 此前 v3 研究阶段的开发验证材料 | **不随本源码包提供**；不是运行依赖 |
| `local_backups/`、`build/`、`dist/` | 本地备份/审核、构建中间物及输出 | 不把测试/构建目录当运行依赖；已有备份/日志须妥善保留，不要随意删 |

**最小源码运行包**：以上四个`.py`同目录，兼容Python及`requests`。只装运行依赖可用 `python -m pip install "requests>=2.31.0"`；`pip install -r requirements.txt`还会安装打包工具，普通用户不必为运行额外打包。建议随源码附上LICENSE及操作文档；它们不是Python导入模块。

主入口导入`requests`与`file_safety.py`，缺任何一个都会启动失败；后者仅用Python标准库，不新增pip依赖。缺`quality_upgrade.py`会导致upgrade入口导入失败；缺`upgrade_review.py`可能直到升级清单/导出阶段才报错，**主帮助能打开不等于四文件齐全**。不要拿缺模块的目录做实际执行。

`ffprobe`是单独外部工具：传统命名不依赖它；upgrade画质比较需要它。未找到时不会自动替换已有集，但仍可规划缺集，不代表新增内容已经探测或完整。用已有`--ffprobe`指定路径。无参数终端菜单可选upgrade；与`upgrade`子命令使用同一参数解析、规划、执行确认和WAL/回滚后端，不另开Python进程。

**单文件WindowsEXE**已捆绑Python、requests及上述内部模块，用户不必再携带四个`.py`、安装Python或PyInstaller。画质比较仍需可访问的外部ffprobe；EXE打包/分发和源码文件的区别见PACKAGING_GUIDE.md。GitHub 仓库/源码包不包含预编译 EXE，Release 或 Actions Artifact 中的 EXE 由 `.github/workflows/build-exe.yml` 自动构建。Linux使用源码说明，不把WindowsEXE当Linux程序。


## 使用者需要自备什么

下列以当前源码与文档为准；不要把示例盘符当成你机器上的必填路径。

| 项目 | 是否必需 | 说明 |
|---|---|---|
| Python 3.8+ | 源码运行必需 | README / PACKAGING_GUIDE 标明 3.8+；本机验证过的环境见打包指南，不代表更低版本已验 |
| requests（≥2.31.0） | 源码运行必需 | 可用 python -m pip install "requests>=2.31.0"；requirements.txt 另含 PyInstaller，普通运行不必装 |
| PySocks | 仅使用 `socks5://` 代理时需要 | 可选，不是默认必装依赖。使用 `socks5://` 代理需要额外安装 PySocks，可用 `python -m pip install "requests[socks]"` 或 `python -m pip install PySocks`；HTTP/HTTPS 代理不需要这项。未安装 PySocks 时，`socks5://` 请求会失败，并提示缺少 SOCKS 支持的依赖（Missing dependencies for SOCKS support）；搜索时会显示「TMDB 搜索出错」或「Bangumi 搜索出错」并按未搜到处理，看起来像搜索出错。不在 `requirements.txt` 中，`pip install -r requirements.txt` 不会安装它。单文件 Windows EXE 使用打包时带入的依赖，不能靠事后对 Python 执行 pip 安装来补上 PySocks；当前 `requirements.txt` 和 GitHub 打包工作流都不安装 PySocks。 |
| 四个 .py 同目录 | 源码运行必需 | 只调用 anime_renamer.py；另三个是内部模块，不要单独当入口 |
| 网络访问 | 查库时需要 | 访问 TMDB / Bangumi；直连失败可用可选 --proxy |
| TMDB API Key | 可选 | 不填时 auto/bangumi 用 Bangumi（无需 Key）。仅 --source tmdb 时才需要 Key（--key 或环境变量 TMDB_API_KEY） |
| ffprobe | 仅 upgrade / 部分画质探测需要 | 传统重命名不依赖。upgrade 找不到时不自动替换已有集，仍可能规划缺集；可用 --ffprobe 指定，或放在 PATH |
| ffmpeg | 非必需 | 代码查找的是 ffprobe；不必为运行本工具单独准备 ffmpeg |
| qBittorrent Web UI | 可选 | 仅当提供 --qb-url（或环境变量 QB_URL）时才做「未下载完」检查（传统重命名与 upgrade 均支持）；不提供则完全跳过 |
| Windows EXE 用户 | — | 不必自备 Python / requests / 四个 .py；仍需自备外部 ffprobe（若要用 upgrade 画质比较） |

安装与调用细节见 CLI_USAGE.md；打包与分发见 PACKAGING_GUIDE.md。

## 三个内部模块说明

当前源码由主入口 `anime_renamer.py` 加三个内部模块组成。GitHub 上此前公开的版本只有 `anime_renamer.py` 一个脚本；从那个单文件版本升级时，要一起带上 `anime_renamer.py`、`quality_upgrade.py`、`upgrade_review.py`、`file_safety.py` 四个 `.py`，只替换 `anime_renamer.py` 无法运行。

| 模块 | 用途 | 由谁调用 | 使用者是否单独运行 | 缺失时的表现 | 相关输出 |
|---|---|---|---|---|---|
| `quality_upgrade.py` | 片源质量比对、升级规划与执行 | 主入口的 `upgrade` 子命令，以及无参数菜单中的 upgrade | 不用单独运行。它可以直接显示 upgrade 帮助（`python quality_upgrade.py --help`），但这不是受支持的入口 | 主帮助仍可显示；`upgrade` 子命令和菜单中的 upgrade 导入失败 | 与 upgrade 相同：预览/执行结果；写入日志目录的 `upgrade_ops_<时间戳>.jsonl`、`upgrade_manifest_<时间戳>.json` 及下述审核文件 |
| `upgrade_review.py` | 只读的审核导出：整理审核字段并写出 CSV、Markdown 审核文件，不决定或执行媒体操作 | 由 `quality_upgrade.py` 在写出清单时调用 | 不用单独运行；没有命令行入口 | 可能到 upgrade 写出清单或审核导出阶段才报错 | 显式 `--archive` 时在归档目录写出 `upgrade_plan_<时间戳>.csv`、`upgrade_reviews_<时间戳>.csv`、`upgrade_replacements_<时间戳>.csv`、`upgrade_add_groups_<时间戳>.csv`、`upgrade_review_<时间戳>.md` |
| `file_safety.py` | 传统改名与 upgrade 共用的文件安全后端：不覆盖改名、写前日志（WAL）及保守回滚；仅用标准库 | 主入口启动时即导入，upgrade 也经此使用 | 不用单独运行；没有命令行入口 | 主入口启动即失败，报 `No module named 'file_safety'`，主帮助也无法显示 | 传统改名的 `rename_ops_*.jsonl`、upgrade 的 `upgrade_ops_*.jsonl` 等操作日志，以及回滚/恢复相关日志 |

- 三个内部模块必须与 `anime_renamer.py` 放在同一目录。主帮助能打开不等于四个文件齐全。
- 单文件 Windows EXE 已把三个内部模块打包进去，EXE 用户不必携带这四个 `.py`。
- GitHub 自动打包 EXE 的工作流只在推送 `v` 开头的标签，或在 Actions 页面手动触发时运行；普通推送不会触发。当前工作流使用 Python 3.13，并在 PyInstaller 命令中显式写出三个内部模块的 `--hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety`。它只打包该提交里已有的文件，因此发布提交必须包含四个 `.py`；仓库里缺少对应的 `.py` 时打出的 EXE 才会缺模块，`file_safety.py` 缺失时 EXE 启动即失败。GitHub 仓库不提交预编译 EXE，工作流生成的 ZIP 上传 Release/Artifact。
- 本源码包包含 `.github/workflows/build-exe.yml`，普通运行不需要它。

## 文件安全与中断后处理

文件/字幕提交与回滚共用内部安全后端；普通运行仍只调用主入口，CLI选项不变。Windows 上的改名/发布/回滚改用句柄绑定不覆盖原语：打开并锁住源对象与从盘符根到目标的各级祖先目录句柄，核对身份与内容哈希后由内核不覆盖改名，并在改名后按句柄与目标路径读回身份；优先使用 128 位文件 ID，文件系统明确不支持时显式回退到 64 位卷序列号+文件索引身份并记录所用后端，两者都不可用或句柄绑定不符时直接拒绝，不退回路径式改名。Linux 仍使用现有 renameat2 不覆盖路径原语（Linux 句柄绑定适配尚未完成）。目标抢先出现则失败；副本先写目标旁独占的`.anime_renamer_partial_*`，校验后发布。失败的私有临时文件/staging保留供核对，**不要把它们当成成功入库或自动清理的许可**。

执行时先建立持久JSONL写前日志，意图/阶段/结果逐次flush+fsync；原名日志优先放处理根目录，upgrade优先放归档。不可用时回退Windows `%LOCALAPPDATA%\anime_renamer\journals` 或Linux `$XDG_STATE_HOME/anime_renamer/journals`（未设置用`~/.local/state`）；以实际打印路径为准，不能写入冻结解包目录。已有同名日志不覆盖；无法安全建日志就不执行。

中断不自动恢复。保留所有日志、归档、临时副本，先审核意图和结果；未完成/损坏日志与未知提交状态禁止自动回滚。完整新日志也须核对当前文件所有权及哈希，已变化则不搬动；新日志另外记录源/目标原生身份（卷号、文件 ID、身份后端）供回滚核对，旧copy/rename记录缺所有权字段则可读但需人工审核；缺失空目录的rmdir旧记录仍可安全重建，但也须有有效原始日志上下文。细节见CLI_USAGE。Windows 句柄绑定只覆盖本机同一 Windows 重定向器可见的共享模式互斥；NFS/SMB 由其他主机或 NAS 本机进程直接写入时不受本工具控制。此设计不是多文件ACID事务，不保证跨主机/非协作写者、断电或存储控制器故障下万无一失；目录元数据刷盘仅尽力而为，目录指纹检查会增加执行I/O。跨卷改名拒绝，不能把跨卷回滚当已验证。

Windows 句柄绑定改名/回滚已在源码单测（含 64 位身份回退模拟）及本地 NTFS、NFS、SMB 挂载合成目录中验证；当前 Windows 发布版 EXE 已按含该实现的脚本重新构建并通过 2026-12-17 Windows 发布验收：主/upgrade 帮助、无参数非 TTY、真实 CMD/Windows PowerShell 宿主帮助与非 TTY、Windows ConPTY 伪控制台（isatty=True，脚本驱动）TTY 菜单与预览取消、本地 NTFS 与 NFS/SMB 挂载一次性合成目录的传统执行/回滚与重复回滚预览，并完成真实双源小批只读预览与合成 qB 排除检查（详见 PACKAGING_GUIDE.md）。真实媒体库执行/回滚、长路径、冻结日志回退、并发目标拒绝及跨主机非协作写者等边界仍按本文与 PACKAGING_GUIDE 的说明处理；Linux 源码模式仍使用路径式 `renameat2`，Linux F4 适配尚未完成。

### 恢复日志必须整组保留
回滚/补偿会向**原始父JSONL追加**恢复意图与完成记录（不截断旧记录），并产生独立子日志与临时`<父日志>.recovery.lock`门禁。原始父日志及其目录必须可写；不能只拿一个只读副本当独立恢复入口。正常完成才移除本次自建门禁；中断、子日志未知/损坏/缺失或修订未完成时保留门禁并拒绝继续。不要依据PID或文件时间自动删锁、手补完成字段或删子日志。

`save_jsonl`审核副本仍可使用，但只在其操作证据与可访问的原始WAL一致、原始会话可验证时关联回原始日志；复制文件不能绕过原始日志的未完成恢复。父记录修订与子日志封存必须全部持久化才算恢复完成。门禁只协调使用同一父日志的本程序恢复调用，不是整个媒体库的写者锁，更不证明下载完成。

## 特别篇、字幕与合法目标名

- 传统执行会实际重命名已有 `Specials` / `Season 00` 中的特别篇及其字幕，而不只是显示箭头。季度整理仍可先将特别篇目录规范到 `Season 00`；仅预览不会改媒体。
- 传统重命名续作窄规则：处理根下带续作标记、原计划进入 Season 01 的零散文件，按原文件名归档到「原名主干」文件夹（同名字幕与 zip/rar/7z 跟随）；已在系列目录内的同类情况标待确认、不改路径；同目录同名字幕与 zip/rar/7z（含字体包）若为独立动作，一并标待确认，避免视频留审而跟随文件被单独搬走；若系列目录改名（如补年份）会改变这些原地待确认文件的完整路径，该目录改名也标待确认；预览中依赖该留审改名的动作（含间接依赖）标为 not_attempted_dependency，与执行时因依赖未成功而不尝试一致，不再显示为 planned；不改这些动作的目标路径。该状态改写也不改变实体的最终路径（final）：这些动作在重建逻辑视图时仍按改写前纳入，实体 final 与改写前预览一致。成功改到原名文件夹后，不再仅因曾计划进的旧目标系列在 finish 时被标 blocked_review；源文件本就在留审目录内、或新目标仍在留审范围时仍拦截。
- 同级目录合并前会比较双方续作标记（Ⅱ/II/贰/第N季/S2 等）：标记不一致时不自动合并、不改用对方标题，源系列目录原地待确认；两边都无标记或标记相同则保持原同作品合并。目录名 _2/_3 冲突后缀不是续作标记。
- 少量疑难待确认清单：传统重命名每次收尾都会在**处理根目录内**写出 difficult_review_<时间戳>.txt（与 rename_log.txt 同级，不是处理根的上一级），并把全文摘录进 rename_log.txt。没有符合口径的项时，文件内容为「（本轮没有符合口径的少量疑难项）」。主要收录判断不确定的身份/合并类留审（续作标记不一致、篇章身份、作品匹配、作品容器、季数证据冲突、季数重划分等）；此外，日志原因括号内的未知原因码若含 identity / mismatch / container，且未被排除列表挡住，也会收录（例如字形转换后名称碰撞 conversion_identity_collision）。明确较差版本、qB 未下完、系列目录续作规则留审、目录范围与单集身份待确认（整季打包类）、多集标记与 legacy_dependency_review 不列入。整夹待确认会列出夹内视频及同名字幕与同名 zip/rar/7z（含字体包）；字体包只作跟随记录，不作为「有字幕」证据。日志仅有文件名时：处理根下唯一同名才补全路径；找不到或多个同名则写明无法定位，不编造路径。按原因分组计数；单类视频数 ≤ 40 视为少量并写「为什么不处理 / 判断 / 建议」；超过标「反复出现」仍列出。无交互询问，不阻塞运行。
- 末尾冲突后缀清理只遍历 `Season *` 目录内的规范视频名（如 `作品 S01E01_2.mkv`，计数2–99），以视频带同属字幕一起规划。不会清理 `notes_2.txt`、`Area_51.mkv` 或任意文档/标题的数字。不是任意数字文件的改名功能。
- 传统与upgrade共享字幕归属预检：同视频词干，或其后的受支持语言/标记，例如 `.chs.ass`、`.chs&jpn.ass`、`.zh-Hans.srt`、`.en.forced.srt`。语言码采用保守常见集合，不声称覆盖全部语言。`.v2.ass`、`.BD.ass` 等不明版本/来源后缀，以及同时可能属于另一视频的字幕，要求人工审核；不会把版本号猜成语言，也不会只搬视频而静默孤立这些字幕。upgrade仅将受影响系列留审，不借此放开作品匹配。
- 附件跟随：传统重命名（视频字幕组合、单集预合并、季度合并）和 upgrade（复制、归档旧片、回滚）都会带上同词干（或同词干加标签）的 zip/rar/7z 附件；附件归属有歧义时留审。压缩包（含字体包）只作附件跟随，**不作为有字幕证据**。
- 同集多版本优选补充：同编码且双方码率已知、达到 2× 档差时先按码率决定；码率同档时字幕档优先于编码小差距；字幕档未知不阻止码率档差、跨已知编码等明确证据比较，证据不足仍不自动判定。带受支持语言标签的外挂字幕计入有字幕证据/档位；文件名含 sample 的样片也参与身份冲突检查。
- TMDB/Bangumi 双源季号/集数核对：`auto` 模式且两源都给出明确可比的季号/集数时，若季号或集数不一致，相关目录、根文件组或文件保持原目标并标待确认（季数证据冲突），不自动改目标位置；字段缺失或无法比较时不新增拦截。
- 预检发现视频或字幕目标占用/大小写别名，整个该次视频字幕组合不开始改名；Linux也保守拒绝Windows大小写别名。可明确判定未提交的后续失败，使用原有父/子WAL补偿已经完成的该组合动作；EIO/超时、日志不确定或补偿不完整必须停止人工核对，不能声称组合操作原子化。此前完成的目录改名/其他组合不属于这次自动补偿，仍须按完整原始日志审核回滚。
- 目标分量仅保留一个名称处理实现：既有非法标点替换仍用下划线，合法名字不改写；空/点名、控制字符、尾随点空格、Windows设备名、过长分量和越出处理根目录的目标拒绝并记录原因，不自动截短、编造名字或把清理结果当合并许可。分量采用保守255 UTF-8字节及255 UTF-16码元上限，不代表全路径、SMB或Windows长路径已验收。规则依据 [Windows命名约定](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file)。

这些预检用于规划阶段；实际 Windows 改名/回滚已由句柄绑定原语约束源对象、祖先目录与目标不覆盖，并通过上述 Windows 发布验收，Linux 仍依赖现有路径原语（F4 Linux 适配未完成）。句柄绑定不能排除跨主机/非协作远程写者或绕过本机重定向器共享模式的并发写入。最小源码仍是四个`.py`，没有新增参数、依赖或独立用户入口。

## 局部字形兼容：不是完整繁简转换或同作品证明

主脚本内置的是逐字符、单次的有限兼容表。`戀→恋`可使`恰如細語般的戀歌`的转换结果成为`恰如细语般的恋歌`；未知字仍原样保留，不引入OpenCC、分词或整段短语转换。查询API/现有标准目录优先保留其显示名，不保证全量官方简体。upgrade新增系列仍沿用原始来源目录/发布名，**不会因为补字就批量改旧目录或把现名自动改成简体**。

部分调用仅生成有损比较键，`clean_name`及传统API失败回退/单集目录归集则可能把局部转换结果用于新目录名。因此必须先预览并保留原路径/WAL，不能把转换后相同当成作品/季集相同。多个合格目标或拟生成落点发生直接字形折叠碰撞时，会以`conversion_identity_collision`留审，不按遍历顺序/原样更近者自动挑选；源单集目录的不同原始基础名折叠成一名也不直接合并。普通单一候选仍沿用已有启发式，碰撞检查不证明内容身份，也不替代年份/篇章/季号等保护。

**仍有已知语言局限**：保留的旧单字规则会将`乾坤`变为`干坤`、`著作`变为`着作`、`覆面系NOISE`变为`复面系NOISE`；这些不是正确中文承诺。本批不靠全局例外短语猜语境，也不普遍替换其他疑似缺字。`彊→疆`保留既有Bâan样本兼容，不改成`强`，更不是全局近形字匹配许可。需要语境/身份判断的调整单独留待有词例、显示名策略及碰撞审计的范围；不要据此批量修现有库。

Windows 句柄绑定已接入 `file_safety.py` 并通过 Windows 发布验收；Linux 的 F4 句柄/竞态适配尚未完成。

## 📦 快速开始

以下是调用形式；默认只预览，实际执行前请先审核清单并做好备份。示例目录须换为一次性合成夹具或你自己的已备份目录。
```powershell
# Python（Windows CMD/PowerShell；路径含空格须引用）
python anime_renamer.py
python anime_renamer.py --path ".\合成数据\来源"
python anime_renamer.py upgrade --from ".\合成数据\来源" --to ".\合成数据\目标"
# Windows EXE（实际文件名依构建而定；当前 Windows 发布版已通过发布验收）
.\anime_renamer.exe
.\anime_renamer.exe upgrade --from ".\合成数据\来源" --to ".\合成数据\目标"
```
Linux使用`python3 anime_renamer.py`进入同一菜单；CLI示例为`python3 anime_renamer.py upgrade --from "./合成数据/来源" --to "./合成数据/目标"`。WindowsEXE不能在Linux运行。所有带路径示例默认预览，不带`--execute`/`--yes`。

## ✨ 功能特点

- 🌐 **双源搜索**：TMDB（默认优先，Plex/Emby/Jellyfin 标准源）+ Bangumi（国内动漫数据库）
- 📁 **标准刮削格式**：`动漫名 (年份)/Season N/动漫名 SxxExx.ext`
- 🎬 **智能季数识别**：中文数字/罗马数字/阿拉伯数字/「x之章」
- 🔍 **Romaji 支持**：日语罗马音文件名自动匹配到正确中文名
- 📦 **智能归集**：API 搜不到时自动归集到罗马音/英文名文件夹
- 🔒 **安全预览**：命令行默认只预览，必须加 `--execute` 才改文件；可用 `--rollback` 按操作日志回滚
- 🎞️ **片源比对升级**：`upgrade` 命令按集比较新下载与已有库的画质，更好的片源可逆替换进库，旧片源归档到刮削目录外
- 🛡️ **冲突检测**：V2 版本文件自动加 `_2` 后缀，不覆盖
- ⚡ **依赖简单**：仅需 `requests`，Windows/Linux 通用
- 🧠 **元数据缓存**：TMDB/Bangumi 成功响应默认缓存 7 天，重复预览更快；可用 `ANIME_RENAMER_CACHE_TTL=0` 关闭、`ANIME_RENAMER_CACHE_DIR` 指定目录；只保存响应数据和时间，不保存 API Key 或请求参数原文（详见 CLI_USAGE）
- 🌍 **跨语言过滤**：防止英文搜索词被匹配到完全无关的中文结果
- 📜 **完整版权声明**：运行时显示版权和免责声明

## 🖥️ 交互界面

无参数且输入、输出均为终端时：
```text
动漫批量重命名工具 v3.12.11
1. 传统重命名  2. 片源质量比对升级  0. 取消（默认）
请选择（默认0）:
```

- **1传统重命名**：保留版权说明、数据源/代理、季数开关、合并、年份、特别篇等原配置。媒体目录必填，不再默认指向任何真实盘符；配置默认预览。选择执行仍须最后明确输入`y`/`yes`，直接回车取消。
- **2片源升级**：填写来源、目标库；默认沿用CLI默认值（归档自动选取、ffprobe自动查找、`follow`布局），默认预览。高级设置仅收集已有`--archive`/`--ffprobe`/`--dest-layout`；显式归档即使预览也会写审核报告。选择执行后仍由共享CLI在规划后要求明确确认，不自动附加`--yes`。
- 路径可含中文、空格和反斜线；可粘贴一对平衡外层引号，不按shell解码，也不展开`$变量`/`%变量%`/`~`。相对路径仍相对启动工作目录，不假定EXE目录。
- 默认取消；必填路径留空/EOF取消、Ctrl+C返回130；无效选项/不平衡引号/控制字符停止，不猜操作。输入或输出被管道/文件重定向时，无参数入口直接安全退出0，不消费脚本输入；自动化须显式用CLI。执行中中断不自动恢复，保留原WAL及子日志。
- 回滚仍使用主入口`--rollback`，默认预览；菜单不复制回滚逻辑。菜单不绕过已有多集/身份/季数/字幕/命名审核。

**验证边界**：Windows 发布版已通过 2026-12-17 Windows 发布验收：源码全量合成测试 685 项（`OK (skipped=5)`）、Windows EXE 主/upgrade 帮助与无参数非 TTY、真实 CMD/Windows PowerShell 宿主帮助与非 TTY、Windows ConPTY 伪控制台（isatty=True，脚本驱动）TTY 菜单取消/传统重命名预览/upgrade 菜单取消、本地 NTFS 与 NFS/SMB 挂载一次性合成目录经 EXE 的传统执行/回滚（确认提示输入 y，未用 `--yes`）及回滚后文件哈希恢复、真实 2 系列小批 upgrade 只读预览与真实 qB 只读查询。上述验收以合成夹具和只读预览为主，未执行真实媒体写入或真实全库预览；TTY 由伪控制台脚本驱动而非人工物理窗口；Linux 端 F4 适配、真实长路径/冻结 WAL 回退/并发目标拒绝/跨主机非协作写者/旧未签名探针等边界仍按打包指南说明，不宣称全部极端环境实测。四入口共用源码不等于四入口结果相同；Windows 验收不等同于 Linux 安全保证。

## 🎞️ 片源质量比对升级

把已经（或即将）整理好的新下载，与已有媒体库按集比对，只在新片明显更好时复制过去。旧片源不会被删除，而是归档到库外，可用同一套 `--rollback` 撤回去。

```powershell
# 下列 Y:\ / Z:\ / D:\app\... 只是路径写法示例，请换成你自己的目录；不是本工具的固定配置
# 预览（默认，不改视频）
python anime_renamer.py upgrade --from Y:\backups\downloads --to Z:\backups\downloads\anime

# 指定归档目录和 ffprobe 后实际执行（会再确认一次；自动化可加 --yes）
python anime_renamer.py upgrade --from Y:\backups\downloads --to Z:\backups\downloads\anime --archive Z:\backups\downloads\anime_replaced\manual --ffprobe D:\app\ffprobe.EXE --execute

# 回滚预览，再执行回滚（不删除：新视频、外挂字幕和同名压缩包搬到 rolled_back_new/，旧片源、旧字幕和旧附件还原到库内）
python anime_renamer.py --rollback "Z:\backups\downloads\anime_replaced\20261118_221500\upgrade_ops_20261118_221500.jsonl"
python anime_renamer.py --rollback "Z:\backups\downloads\anime_replaced\20261118_221500\upgrade_ops_20261118_221500.jsonl" --execute
```

评分原则（保守，不是「HEVC/265 带字幕就一定赢」）：

- 分辨率占绝对主导：2160 > 1440 > 1080 > 720 > 480。720p HEVC 默认不能覆盖已有 1080p AVC
- 同分辨率才比较：片源提示（remux/BluRay > WEB-DL > WEBRip）、编码（AV1/HEVC 优于 AVC）、10bit、软字幕（外挂或内封，中文加分；仅硬字幕弱于软字幕）、音轨
- 必须有明显分差才替换；探测失败、集数不确定、同分辨率体积异常偏小或分差接近时，保留目标库原片
- 预览会打印编码、分辨率、字幕、音轨和作出决定的理由，并在扫描目标库、匹配系列和探测画质时输出进度
- 外传/OAD/剧场版标记只在标题本身像同一作品时才待确认，不会把无关系列整库列入理由
- 带「贰 / 叁之章 / 汪 / razbliuto / 新·」等篇章、衍生、续作或重制标记的目录不自动并进另一文件夹；残留 `_1` 与仅标点不同的别名仍可匹配同一系列
- 没有视频的音频专辑目录会被跳过。预览不计算整文件哈希，哈希校验留到 `--execute`
- 提供 `--qb-url`（或环境变量 `QB_URL`）时，upgrade 也会排除 qB 未下载完的来源：来源视频、已映射字幕或同词干 zip/rar/7z 附件被报告未下载完（或存在 `.!qB` 信号）时该项标待确认，不自动新增/替换；检查启用但失败时，带来源视频的非待确认项保守留审。未配置 qB 时保持原行为；密码建议用环境变量，不写入日志或清单

目录结构按目标库里每一部已有的布局走：

- 已有 Season 子目录：跟随该系列现有写法（`Season 1` 或 `Season 01`），不批量改名
- 扁平（中文名下直接是视频）：保持扁平，不新建 `Season 01`；补缺集时使用「系列名 SxxEyy.ext」
- 两种都有（混合）：标记待确认，不自动执行
- 目标库还没有的新系列：默认标准 Season NN（可用 `--dest-layout flat` 改为扁平）

替换已有集时保留目标库现有文件名；来源外挂字幕会映射到该词干并保留 `.chs.ass` 等语言后缀。回滚时，新复制进库的视频和字幕都会搬到 `rolled_back_new/`，旧字幕随旧片源还原；未改动的其他集字幕保持不动。默认归档位置在目标库同级：`<目标库父目录>/<库名>_replaced/<时间戳>/`（例如目标库是 `Z:\backups\downloads\anime` 时，示意为 `Z:\backups\downloads\anime_replaced\<时间戳>\`；在飞牛/Plex/Jellyfin 刮削根目录外）。来源与目标常在不同磁盘，执行时先复制再校验 SHA-256，不能直接 rename。同名 zip/rar/7z 附件会随视频复制和归档，回滚时一并搬入 rolled_back_new/ 或随旧片还原；它们只作附件，不计入有字幕证据。

## 📂 输出结构

下面的盘符与目录名仅为示意，请换成你自己的处理根。

```
Y:\backups\downloads\
├── 间谍过家家 (2022)\
│   ├── Season 01\
│   │   ├── 间谍过家家 S01E01.mkv
│   │   └── 间谍过家家 S01E02.mkv
│   ├── Season 02\
│   │   └── 间谍过家家 S02E01.mkv
│   └── Season 00\          ← 特别篇/剧场版
│       └── 间谍过家家 S00E01.mkv
├── 鬼灭之刃 (2019)\
└── Honzuki no Gekokujou S04\  ← 未匹配的归集文件夹
    └── [保留原始文件名]
```

## 📚 文档与当前安全边界
- [CLI_USAGE.md](CLI_USAGE.md)：当前参数、调用、审核输出和执行/回滚风险。
- [PACKAGING_GUIDE.md](PACKAGING_GUIDE.md)：构建、模块/外部ffprobe、冻结路径、WindowsEXE与shell兼容验收；Linux使用Python脚本。
- [CHANGELOG.md](CHANGELOG.md) / [CHANGELOG_ARCHIVE.md](CHANGELOG_ARCHIVE.md)：版本变更和完整历史，包括迁出的README历史/旧功能矩阵；历史描述不能替代当前指南。
- 默认预览；身份/季数冲突及不支持证据只待确认。正确季数不是作品身份、绝对集号映射、下载完成或执行许可。审核后还须单独确认实际执行。
- 无参数终端菜单可选传统重命名/upgrade；Windows 发布版已通过 ConPTY 伪控制台（脚本驱动，isatty=True）TTY 菜单/预览取消及 CMD/Windows PowerShell 宿主帮助与非 TTY 检查，验收记录见 PACKAGING_GUIDE.md。Linux F4 适配尚未完成，不声称四入口均已同等验收；伪控制台脚本驱动不等于人工物理窗口视觉认证。
- Python嵌入更新摘要今后只留最新5次，旧条目完整迁入历史文档；不删功能注释/帮助/版权，不改造原日期。文档同步是维护当前说明，不是各文件重复复制更新日志。

## 📄 开源协议

本项目使用 **MIT License**。详见 [LICENSE](LICENSE) 文件。

选择 MIT 的原因：
- ✅ 最宽松的开源协议，允许自由使用、修改、分发
- ✅ GitHub 上最流行的协议，社区接受度最高
- ✅ 与脚本中的免责声明兼容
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

### Windows 句柄绑定改名与旧研究材料
`validation/` 是此前 v3 研究材料（**不随本源码包提供**，不是运行依赖）：依赖注入契约原型、独立 mock 测试和旧 Windows 本地探针，不代表当前实现。当前 Windows 执行/回滚已在 `file_safety.py` 中接入句柄绑定不覆盖改名原语，未使用这些研究材料；最小源码包仍是上述四个 `.py`，EXE 不捆绑研究材料。

当前 Windows 使用源对象与祖先目录句柄绑定的内核不覆盖改名，并支持 128 位 `FileIdInfo` 优先、明确不支持时显式回退 64 位 `BHFI` 身份；句柄绑定不可用、身份不符或结果不确定时拒绝或停止人工审核，不回退路径式改名。Linux 仍使用路径式 `renameat2`，Linux F4 适配尚未完成。Windows 发布版已通过源码单测、本地 NTFS 与 NFS/SMB 挂载合成目录探测，以及 2026-12-17 Windows 发布验收（ConPTY 伪控制台 TTY、CMD/PowerShell 宿主、本地 NTFS 与 NFS/SMB 合成夹具经 EXE 执行/回滚、WAL 原生身份读回等；详见 PACKAGING_GUIDE.md）；NFS/SMB 跨主机/非协作写者与真实媒体库执行不在此保证内。旧 `validation/WINDOWS_HANDLE_DESIGN.md` 仅属历史材料，不随本源码包提供。

## 多集与篇章：为什么现在会要求人工确认
- `S01E01-E02`、`S01E01E02`、明确的 `01-02` / `01~02` 等不能压成单集；本版本只识别有依据的多集/歧义标记，不拆视频、不转换偏移、不凭名称证明内容。upgrade 将来源列为 `needs_review`，`multi_episode` 原因会进入JSON/CSV/Markdown。目标库有这类文件时，匹配系列的新增/替换也留审，避免当作缺集。其他独立可识别来源文件仍可规划；预览仍非执行许可。
- 传统命令也不能用顺序号、默认季号、散片归集、字幕同步、后缀清理或父目录改名绕过：包含明确多集文件的源目录先整体留审，不改名/合并；递归预检会增加目录I/O，尚未在真实NAS测性能。目录读取失败同样拒绝该容器的自动处理。
- 旧目录查找与upgrade共享“具名篇章”负证据；例如不能将“赛马娘 芦毛灰姑娘 第2部分”并到“赛马娘 (2021)”。旧单集目录的模糊预合并会为显式篇章留审，并禁止把不同/缺失原始季号的组先并掉。相同完整篇章标题的匹配保留；这不证明其集数映射或画质胜出。
- 未统一所有旧/新匹配逻辑；传统目录年份仍可容许相差一年，upgrade仍拒绝已知年份不一致。保留已有别名/cour规则，不新增模糊自动匹配。未识别的命名不等于已验证单集，数字标题也可能需要人工审核。
当前为 Windows 发布版 v3.12.11：Windows 句柄绑定已接入并通过 2026-12-17 Windows 发布验收（见 PACKAGING_GUIDE.md「Windows 发布验收记录」）。Linux F4 适配尚未完成，Linux 源码模式仍使用路径式 `renameat2`；旧未签名探针、跨主机/非协作远程写者、真实媒体库执行等边界仍按本文与打包指南说明，不宣称全部极端环境实测。`validation/`保留的是此前v3研究材料（不随本源码包提供，不是运行依赖），不代表当前实现；其“运行时未改动”说明只描述当时v3，而非本批F2/F3。

## 单集目录预合并的原始证据与整组留审

单集目录预合并在建目标目录/移动任何组内条目前，递归检查原始视频路径、原系列根与祖先目录季号；不使用清理后的目标名重取身份。冲突、不支持季标或扫描不可用时整个受影响组留审。再以原字幕归属检查及合并后的名称空间拒绝视频/字幕同名、大小写别名、目录/文件碰撞、合并新增的字幕主人或未知版本后缀；不独立给视频/字幕加`_2`。正常无碰撞组合仍调用既有视频字幕/WAL后端，普通非媒体文件保留原后缀行为。

实际 Windows 改名/回滚另由句柄绑定原语约束源对象与祖先目录，但目录预检本身不是句柄绑定，也不能排除跨主机/非协作远程写者；Windows 发布验收已通过，Linux F4 适配尚未完成。

## 退出码与 SP / 特别篇扫描边界（Windows 发布版）

- 传统CLI缺失/非目录根或参数未给处理路径返回2，已记录媒体操作失败返回1，正常完成返回0；CLI/菜单传播，取消/EOF=0、Ctrl+C=130。待确认不是运行失败，0也不保证每项已处理或报告全部写成。
- upgrade按根下系列扫描：SP/SPS资源子目录（包括系列内嵌套）排除；根自身叫SP不等于过滤根，根散片不按系列索引。无可升级系列时可有根级needs_review摘要，混合计划不逐个报告被排除文件。
- 传统重命名作品内季度遍历跳过资源SP/SPS，但根下SP仍可能是作品候选，资源子树也可能随父目录改名。不能把“跳过逐文件规范”理解成永不搬动。
- Specials/Season00与无额外负证据的明确S00仍走既有规则；文件名带SP/OVA/特别篇可能special_or_side留审。没有扩大扫描或自动编号。

当前为 Windows 发布版 v3.12.11，Windows 句柄绑定已接入并通过 Windows 发布验收；Linux F4 适配尚未完成，当前发布版未执行真实媒体库全库预览，真实库执行前请先小批预览并备份

## 本版本：常见字幕后缀与整组留审明细

字幕携带新增**显式命名别名**：SC/TC、JPSC/JPTC（不分大小写）及有限简体/繁体、简日/繁日中文标签；原后缀大小写与拼写保留，不转码、不推定字幕内容或作品身份。未知版本/数字后缀、视频归属及大小写碰撞仍拒绝。精确清单、组合边界与依据见 CLI_USAGE 同名节。

upgrade 整组留审仍计**一条动作**；现有计划/待确认 CSV 新增来源覆盖状态、完整路径列表、组ID与详细库存列；现有审核 Markdown 逐文件列原来源目录、完整路径、描述ID、原拒绝原因及触发字幕/枚举错误。JSON保留原字段并增补同样证据。complete 只表示本次按原扫描范围完成枚举，不代表全部物理文件、原子快照、下载完成或媒体完整。单集选片/胜者行未增补全组库存，显示 not_collected；不能把清单当整个来源库的完整文件清册。

当前为 Windows 发布版 v3.12.11，四个运行模块/唯一用户入口不变；Windows 句柄绑定已接入并通过 Windows 发布验收，Linux F4 适配尚未完成。
