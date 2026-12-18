# 动漫批量重命名工具 — 命令行参数完整说明

## 单一用户入口与所需文件
只使用`anime_renamer.py`作为源码入口：无参数终端菜单选择传统重命名或片源升级，带参数运行CLI；片源升级使用`python anime_renamer.py upgrade ...`。同目录另需`quality_upgrade.py`（比较/执行）、`upgrade_review.py`（审核导出）和`file_safety.py`（共享不覆盖/WAL/回滚）。内部模块不单独运行。无参数upgrade与显式子命令共享解析/规划/执行确认，不启动另一个解释器；主帮助成功不证明完整部署。

源码运行需要Python与requests；仅运行可安装 `python -m pip install "requests>=2.31.0"`。当前requirements.txt还含PyInstaller构建依赖，普通用户不必为运行安装它。缺主依赖或缺少启动即导入的`file_safety.py`会启动失败，主帮助也无法显示；缺`quality_upgrade.py`会令upgrade导入失败，缺`upgrade_review.py`可能到后续清单/导出阶段才报错。主帮助成功不是完整安装验证。最小文件表见README；三个内部模块的用途、调用关系与输出见README「仓库内容」。从 GitHub 上此前的单文件版本升级时，要一起带上四个`.py`。

Windows单文件EXE从相同主入口构建，内部模块/requests已捆绑，不需额外运行或携带`.py`；外部ffprobe不捆绑。未找到ffprobe时不做已有集自动替换，仍可能规划缺集；不要误读为内容已验证。实际命令见下文，构建/分发见PACKAGING_GUIDE。

## 使用者需要自备什么（对照）
- **源码运行**：Python 3.8+、requests>=2.31.0、四个 .py 同目录。查中文名需要能访问 TMDB 和/或 Bangumi；可选 --proxy。
- **TMDB Key**：可选。不填时可用 Bangumi。仅强制 --source tmdb 时才需要 Key。
- **ffprobe**：传统重命名不需要；upgrade 画质比较需要（PATH 或 --ffprobe）。找不到时不自动替换已有集。不必为运行本工具单独准备 ffmpeg。
- **qBittorrent**：完全可选，见下方 --qb-*。
- **EXE 用户**：不必自备 Python/requests/四个源码文件；仍需自备外部 ffprobe（若用 upgrade 画质比较）。
- 下文命令里的 Y:\、Z:\、D:\app\ffprobe.EXE、/mnt/... 等均为**路径写法示例**，请换成你自己的目录。

## 参数列表

| 参数 | 简写 | 必填 | 作用 | 示例 |
|------|------|------|------|------|
| `--path` | `-p` | 处理文件时必填 | 动漫文件夹路径 | `--path "Y:\anime"` |
| `--key` | `-k` | ❌ | TMDB API Key（也可设环境变量 `TMDB_API_KEY`；不会被打印或写入日志） | `--key "你的密钥"` |
| `--test` | `-t` | ❌ | 预览模式（默认就是预览，保留以兼容旧用法） | `--test` |
| `--execute` | | ❌ | 实际执行重命名或回滚（默认只预览，不改文件） | `--execute` |
| `--yes` | `-y` | ❌ | 与 `--execute` 一起使用时跳过确认提示 | `--execute --yes` |
| `--rollback` | | 回滚时必填 | 按 JSONL 操作日志回滚（默认预览） | `--rollback "rename_ops_20261116_221500.jsonl"` |
| `--source` | `-s` | ❌ | 数据源：`auto`(默认) / `tmdb` / `bangumi` | `--source tmdb` |
| `--proxy` | | ❌ | HTTP/SOCKS5 代理地址；`socks5://` 需另装 PySocks，见下文「`--proxy`」 | `--proxy "http://127.0.0.1:7890"` |
| `--qb-url` | | ❌ | qBittorrent Web 地址；不提供则完全不做未下载完检查 | `--qb-url "http://主机:端口"` |
| `--qb-username` | | ❌ | qB 用户名（环境变量 `QB_USERNAME`）；免认证可不填 | `--qb-username "admin"` |
| `--qb-password` | | ❌ | qB 密码（建议用环境变量 `QB_PASSWORD`）；不会写入日志或计划 | （见环境变量说明） |
| `--qb-save-path` | | ❌ | qB（容器内）保存根，如 `/downloads`（环境变量 `QB_SAVE_PATH`） | `--qb-save-path "/downloads"` |
| `--qb-local-root` | | ❌ | 本机看到的、与 qB 保存根对应的同一目录；留空＝本次处理根 | `--qb-local-root "D:\downloads"` |

另有独立子命令 `upgrade`（片源质量比对升级），参数见下方专节。重命名与升级都默认只预览，真正改文件必须加 `--execute`。
表中示例路径只是写法示范，不是固定配置。

## 参数详解

### `--path` / `-p`
- 处理文件时必填，指定要处理的动漫文件夹路径
- 支持 Windows 和 Linux 路径格式
- 也支持位置参数（直接写路径，不加 `--path`），兼容旧用法
- 与 `--rollback` 一起用时不需要路径

### `--key` / `-k`
- 可选，TMDB API Key
- 优先顺序：命令行 `--key` > 环境变量 `TMDB_API_KEY` > 脚本内占位符
- 不填时，auto 模式自动使用 Bangumi 数据源（无需 Key）
- 密钥不会被打印，也不会写入日志或源码
- TMDB Key 申请地址：https://www.themoviedb.org/settings/api

### `--test` / `-t` 与 `--execute`
- **默认就是预览模式**，只输出计划并写日志，不实际修改文件
- `--test` 仍可用，效果与默认预览相同，方便兼容旧命令
- 确认预览无误后，加上 `--execute` 才会实际重命名
- `--execute` 时会再确认一次；自动化场景可加 `--yes` 跳过确认
- 不能同时使用 `--test` 和 `--execute`

### `--rollback`
- 读取某次运行生成的 `rename_ops_时间戳.jsonl`，按相反顺序撤消当时成功的实际操作
- 默认只预览回滚计划；确认后再加 `--execute`（可加 `--yes`）
- 若原路径已经存在文件，会跳过该项，**不会覆盖**
- **不会删除视频文件**；对当时删掉的空目录，回滚时会重建空目录
- 也可回滚 `upgrade` 产生的 `upgrade_ops_时间戳.jsonl`：复制进去的新视频、外挂字幕（如 `.chs.ass`）和同名 zip/rar/7z 附件会搬到归档目录下的 `rolled_back_new/`，再把归档里的旧片源、旧字幕和旧附件搬回目标库。若当前目标文件哈希与日志不一致则跳过该项，不会盲目覆盖


### 少量疑难待确认清单
- 传统重命名每次收尾（save_log）都会在**处理根目录内**写入 difficult_review_<时间戳>.txt（与同目录的 rename_log.txt 同级），并把全文摘录进 rename_log.txt。不是写到处理根的上一级。
- 没有符合口径的项时，清单文件仍会生成，内容为「（本轮没有符合口径的少量疑难项）」。
- 主要收录判断不确定的身份/合并类待确认：续作标记不一致（sequel_mark_identity）、篇章身份（named_part_identity）、作品匹配（title_mismatch）、作品容器（side_work_container）、季数证据冲突（season_evidence_conflict）、季数重划分（season_repartition_review）等。
- **兜底收录（与代码一致，不是新逻辑）**：原因文案括号内的未知原因码，若包含 identity / mismatch / container，且未被下方排除列表挡住，也会进入清单（例如「字形转换后名称碰撞（conversion_identity_collision）」）。文档只说明现有行为，不因此改代码。
- 明确规则留审不进入该清单：同集较差版本、qB 未下完、系列目录续作规则留审等。
- 目录范围与单集身份待确认（episode_container_ambiguous）也不进入：该类通常数量很大，更像整季打包范围留下的规则待确认，不是少量身份疑难。多集标记待确认（multi_episode）与 legacy_dependency_review 暂不列入。
- 整夹待确认会列出夹内视频；同名字幕与同名 zip/rar/7z（含字体包）列在对应视频下。字体包只作跟随记录，**不作为「有字幕」证据**。
- 若待确认日志只写了文件名（例如部分季数证据冲突），清单会在处理根下按同名唯一匹配补全完整路径并列出跟随文件；找不到或同名不唯一时写明「无法定位」，不编造路径。
- 按原因分组计数；单类视频数 ≤ 40 视为少量并写「为什么不处理 / 判断 / 建议用户手动核对」；超过则标「反复出现」，仍列出。脚本不会在交互模式里停下来询问处理。

### 持久日志、中断与回滚限制
- CLI参数、默认预览和执行确认不变。执行操作的JSONL先独占创建，媒体/字幕变化前写意图并fsync，完成后追加结果；退出/中断不截断日志、不自动恢复。文件名含时间戳和/或唯一标识，使用实际打印的完整路径，不手猜日志名。
- 日志优先放传统处理根目录或upgrade归档；安全创建失败时回退用户持久目录：Windows `%LOCALAPPDATA%\anime_renamer\journals`，Linux `$XDG_STATE_HOME/anime_renamer/journals`（默认`~/.local/state`）。不会使用`_MEIPASS`或任意启动工作目录作默认回退；已有同名日志拒绝覆盖。文本摘要不是持久JSONL的替代品。
- JSONL兼容读取旧结果记录和新意图/阶段/结果。旧copy/rename记录缺少所有权证据，只能审核，不能自动移动当前文件；这是一项有意收紧的回滚兼容性限制。不要删除旧日志或伪造字段使其通过。
- 任一未完成意图、截断/损坏记录或提交后未知状态使整份日志只供人工恢复审核；先保留媒体、归档、staging、私有临时文件及相关补偿/回滚日志。状态不明时不执行自动补偿；发生可判定失败时，补偿同样写独立持久日志，并在主日志中关联。EIO/超时/断连不因一次路径查询看似未变就被当作未提交。
- 完整新日志的回滚也不覆盖现存路径；仅搬动身份/内容仍符合记录的文件。已修改、外来同字节替代文件及目录成员变化均拒绝；检查输出中的skip/review/error，不能只看进程退出。review/error返回非零，skip仍可能返回零。
- 副本通过目标旁独占临时文件校验后不覆盖发布；失败临时文件保留。仅复制支持不同卷；改名/恢复旧文件要求同卷且系统提供支持的不覆盖原语，否则拒绝。Windows 上源/临时文件发布、回滚与恢复共用句柄绑定原语：锁住源对象与祖先目录句柄、核对身份/哈希后由内核不覆盖改名并在改名后读回；优先 128 位文件 ID，明确不支持时显式回退 64 位卷序列号+文件索引并记录身份后端，句柄绑定不可用或结果不确定时失败即停/人工审核，不退回路径式改名。Linux 上源/临时文件发布、回滚与恢复也使用 fd 绑定原语：逐级打开并核对源/目标祖先目录 fd，源/临时文件用 O_PATH/O_RDONLY fd 核对身份、元数据与 SHA-256，经绑定父目录 fd 调用 renameat2(RENAME_NOREPLACE) 并在改名后按目标 fd 读回；不支持 RENAME_NOREPLACE 的文件系统/内核（如 NFS 返回 EINVAL）明确拒绝且不回退普通 rename。Linux 残余窗口：同父目录源 basename 在最后一次检查后被替换/原地改写时无法提交前阻止，只能改名后按目标 fd 身份与内容读回检测并停止人工审核（详见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）。不承诺任意敌对并发、跨主机/NFS 远程写者、跨卷恢复或突然断电下的事务原子性；不自动清理不明文件。

### 恢复会话与审核副本
- `--rollback`仍是同一入口/参数。父WAL会追加恢复意图与完成记录，原始记录不截断；子日志保存可逆操作，父日志记录完成时的子日志身份/内容证据。原始日志文件及所在目录必须可写，否则拒绝实际回滚；不能透明改用另一份独立父日志绕开状态。
- `<父日志>.recovery.lock`仅协调同一原始日志的恢复调用。崩溃、未知提交、子日志缺失/损坏/被替换、父记录修订未完成或门禁清理失败均需人工审核。下一次从原日志或副本进入都会检查原始会话；不得自动删“过期锁”或猜成功。
- `save_jsonl`生成的审核副本只有在操作证据与原始日志一致、原始日志及其子日志可验证时才关联使用；缺少原始上下文的裸结果列表不能实际回滚。保留原始日志、子日志、归档和门禁，副本不能替代整组证据。
- 普通确定失败的回滚仍可能逐项报告后继续处理其他可核验记录；upgrade字幕失败也可能在本整束守卫补偿前继续后续字幕。日志/提交不确定则立即停止。不要把“部分成功”或退出0的skip理解成全部恢复。
- 旧rmdir记录仅在有有效原始日志上下文且原目录缺失时重建空目录，不覆盖现有对象；与缺所有权的旧copy/rename审核策略不同。跨盘/跨卷改名恢复仍不支持，返回结构化错误而非commonpath盘符异常；已开始但未成功完成的恢复会留待人工审核。
- 这不是对下载器/其他整理器的全库互斥。Windows 执行/回滚已改用句柄绑定改名，不再依赖末次路径检查与改名之间的路径解析；NFS 等经重定向器挂载时，本机句柄共享模式只对经同一重定向器的本地句柄可见，不能证明能阻止 NAS 本机或另一主机直接写入。新日志与回执记录源/目标原生身份（身份后端、卷号、文件 ID）；回滚如发现原生身份证据缺失（旧日志）仍按既有所有权/哈希规则处理，证据损坏或不符则拒绝或转人工审核。Windows 发布版已通过本地 NTFS 与 NFS/SMB 挂载合成目录的执行/回滚验收（见 PACKAGING_GUIDE.md）；Linux F4 已接入并在本地 xfs/tmpfs 与 SMB/CIFS 挂载合成验证中通过，NFS 挂载因客户端不支持 renameat2 带 flag 仅可预览、执行/改名按失败关闭拒绝（详见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）。Linux 同父目录源 basename 最终瞬间替换/原地改写只能提交后检测停审；跨主机/并发写者不在保护保证内，真实媒体执行仍建议先预览、审核清单并备份。

### `--source` / `-s`
- 可选值：`auto`（默认）、`tmdb`、`bangumi`
- `auto`：TMDB 优先，失败回退 Bangumi
- `tmdb`：仅用 TMDB（需要 `--key` 或环境变量）
- `bangumi`：仅用 Bangumi（无需 Key）

### `--proxy`
- 可选，HTTP 或 SOCKS5 代理
- 格式：`http://IP:端口` 或 `socks5://IP:端口`
- 使用 `socks5://` 代理需要额外安装 PySocks，可用 `python -m pip install "requests[socks]"` 或 `python -m pip install PySocks`；HTTP/HTTPS 代理不需要这项。未安装 PySocks 时，`socks5://` 请求会失败，并提示缺少 SOCKS 支持的依赖（Missing dependencies for SOCKS support）；搜索时会显示「TMDB 搜索出错」或「Bangumi 搜索出错」并按未搜到处理，看起来像搜索出错。PySocks 是可选项，不在 `requirements.txt` 中，`pip install -r requirements.txt` 不会安装它。单文件 Windows EXE 使用打包时带入的依赖，不能靠事后对 Python 执行 pip 安装来补上 PySocks；当前 `requirements.txt` 和 GitHub 打包工作流都不安装 PySocks。

### qBittorrent 未下载完检查（全部可选）
- 默认不启用：未提供 `--qb-url` / 环境变量 `QB_URL` / 脚本常量时，**完全不做** qB 判断，也不请求 qB，所有文件按原有逻辑处理。
- 适用入口：传统重命名与 `upgrade` 均支持同名 `--qb-*` 参数；配置优先级为 命令行参数 > 环境变量 > 脚本内常量（发布用源码中的常量应保持为空，不要写入真实地址或密码）。交互菜单的 upgrade 会读取环境变量/常量配置。
- `--qb-url` / `QB_URL`：Web UI 地址，需以 `http://` 或 `https://` 开头。
- `--qb-username` / `QB_USERNAME`、`--qb-password` / `QB_PASSWORD`：需要登录时填写；同局域网免认证可不填。密码建议用环境变量，避免出现在命令历史；密码不会写入日志、计划、清单或变更记录。
- `--qb-save-path` / `QB_SAVE_PATH`：qB 侧（例如容器内）看到的保存根。
- `--qb-local-root` / `QB_LOCAL_ROOT`：本机看到的同一目录；留空时传统重命名用本次处理根、upgrade 用本次 `--from` 目录做路径对应。
- 传统重命名（既有行为）：qB 报告进度小于 1 的视频，或磁盘存在 `<文件名>.!qB` 的对应文件，该视频及其同名字幕/zip/rar/7z 相关动作标 `blocked_review`，不改目标路径、不搬移；包含该文件的文件夹搬移或同动作的其他文件一并留审。qB 连接失败时不中断，只保留磁盘 `.!qB` 信号，其余文件按原有逻辑处理。
- `upgrade`：启用后，来源视频、已映射的同集外挂字幕或同词干 zip/rar/7z 附件被 qB 报告未下载完，或对应磁盘位置存在同名 `.!qB`，或同目录同视频词干但最终名尚未出现的 `.!qB` 字幕/附件（qB 报告或磁盘信号）命中时，该条目改为 `needs_review`，原因以 `qB 未下载完，不自动处理` 开头并带相对路径、进度/磁盘信号和原计划，不自动新增/替换；未命中的条目保持原计划。若已配置但检查失败（地址非 http/https、连接/登录/超时、返回格式异常等），所有带来源视频的非 `needs_review` 条目保守降级为 `needs_review` 并写明检查失败，已有其他待确认条目保持原理由；不把状态未知当作已完成。未配置时不请求 qB，行为与原来一致。
- 附加信号：若 qB 开启「为不完整文件添加扩展名 .!qB」，磁盘上出现该后缀时传统重命名和 upgrade 都会视为未下完。
- 这不是下载完成的证明：即使未启用 qB 检查，预览/执行也不保证文件内容完整。

### 元数据响应缓存（可选环境变量）
- TMDB 与 Bangumi 的成功 JSON 响应会缓存在进程内存和本机磁盘，同一查询在有效期内跨运行复用，减少反复预览同一媒体库时的网络等待；失败/重试中的错误响应不缓存。仅影响元数据查询，不缓存媒体、扫描结果、哈希或 qB 状态，不改变预览/执行判断与文件操作。
- `ANIME_RENAMER_CACHE_DIR`：指定缓存目录；未设置时 Windows 用 `%LOCALAPPDATA%\anime_renamer\cache\metadata`，Linux 用 `$XDG_CACHE_HOME/anime_renamer/metadata`（未设置 `XDG_CACHE_HOME` 时用 `~/.cache/anime_renamer/metadata`）。请放在可写的非媒体目录，不要把媒体或归档放进去。
- `ANIME_RENAMER_CACHE_TTL`：缓存有效期（秒），默认 604800（7 天）；设为 `0` 关闭内存与磁盘缓存，每次都请求网络；无效值回退到默认值。
- 隐私与安全：缓存键为作用域、URL 及除 `api_key` 等敏感字段外参数的 SHA-256 哈希；缓存文件只保存响应数据与写入时间，不保存 API Key、密码、请求参数或路径原文。写入使用临时文件原子替换；读取返回副本，调用方修改不影响缓存。
- 缓存内容可能随时间过期；遇到新番或改名数据不一致时可将 `ANIME_RENAMER_CACHE_TTL` 设为 `0` 或换用/清空缓存目录（只删缓存目录，不删媒体）。

---

## Python 环境下调用

```powershell
# 默认就是预览，不会改文件
python anime_renamer.py --path "Y:\Downloads"

# --test 仍然可用（与默认预览相同）
python anime_renamer.py --path "Y:\Downloads" --test

# 位置参数兼容（旧用法）
python anime_renamer.py "Y:\Downloads"

# 确认预览无误后，实际执行（会再确认一次）
python anime_renamer.py --path "Y:\Downloads" --execute

# 自动化执行（跳过确认）
python anime_renamer.py --path "Y:\Downloads" --execute --yes

# 使用 TMDB（Key 建议放环境变量，不要写进脚本）
# PowerShell: $env:TMDB_API_KEY = "你的密钥"
python anime_renamer.py --path "Y:\Downloads" --source tmdb

# 回滚预览，再执行回滚
python anime_renamer.py --rollback "Y:\Downloads\rename_ops_20261116_221500.jsonl"
python anime_renamer.py --rollback "Y:\Downloads\rename_ops_20261116_221500.jsonl" --execute

# Linux / NAS 环境
python3 anime_renamer.py --path "/mnt/nas/downloads"

# 使用代理
python anime_renamer.py --path "Y:\anime" --proxy "http://127.0.0.1:7890"
```

---

## `upgrade` 子命令（片源质量比对升级）

把来源目录中的番剧按集与目标库比对，只在新片明显更好时复制过去，并把旧片源归档到刮削根目录外。与重命名命令分开，默认只预览，**不加 `--execute` 不会改来源或目标库里的视频**。

| 参数 | 必填 | 作用 | 示例 |
|------|------|------|------|
| `--from` | ✅ | 新下载 / 来源目录 | `--from "Y:\Downloads"` |
| `--to` | ✅ | 已归档的目标库目录 | `--to "Z:\Anime"` |
| `--archive` | ❌ | 旧片源归档根目录。默认在目标库同级的 `<库名>_replaced/<时间戳>/`。归档目录应放在源码仓库外面 | `--archive "Z:\Anime_replaced\manual"` |
| `--ffprobe` | ❌ | ffprobe 可执行文件路径（默认自动查找） | `--ffprobe "D:\app\ffprobe.EXE"` |
| `--dest-layout` | ❌ | 仅影响目标库还没有的新系列：默认`follow`（新系列为标准Season NN）、`season`（同为标准Season NN）或`flat`（扁平）。已有系列始终跟随其现有布局 | `--dest-layout flat` |
| `--qb-url` | ❌ | 可选：qBittorrent Web 地址（也可用环境变量 `QB_URL`）；启用来源未下载完检查，不提供则完全跳过 | `--qb-url "http://主机:端口"` |
| `--qb-username` / `--qb-password` | ❌ | qB 登录用户名/密码（环境变量 `QB_USERNAME` / `QB_PASSWORD`）；免认证局域网可不填；密码不写入日志或清单 | `--qb-username "admin"` |
| `--qb-save-path` / `--qb-local-root` | ❌ | qB 保存根与本机对应目录（环境变量 `QB_SAVE_PATH` / `QB_LOCAL_ROOT`）；`--qb-local-root` 留空＝本次 `--from` 目录 | `--qb-save-path "/downloads"` |
| `--test` / `-t` | ❌ | 显式预览（默认即预览），不得与`--execute`同时使用 | `--test` |
| `--execute` | ❌ | 实际执行复制与归档（默认只预览） | `--execute` |
| `--yes` / `-y` | ❌ | 与 `--execute` 一起使用时跳过确认 | `--execute --yes` |

### 评分与布局（摘要）

- 分辨率优先：720p HEVC 默认不能覆盖 1080p AVC。同分辨率才比较片源提示、编码、10bit、软字幕和音轨
- 分差不够、探测失败、集数不明或疑似劣质转码时，保留目标库原片。预览会打印编码、分辨率、字幕、音轨和理由，并在扫描、匹配和探测时输出进度
- 已有 Season 目录的系列保持其 `Season 1` / `Season 01` 写法；扁平系列保持扁平，不新建 Season 01；混合结构待确认，不自动执行
- 替换已有集时保留目标库现有文件名；扁平系列补缺集时使用「系列名 SxxEyy.ext」
- 跨盘（如 Y: → Z:）在 `--execute` 时复制并校验 SHA-256，不用 rename。预览不计算整文件哈希。不删除视频或字幕
- 外传/OAD/剧场版只在标题像同一作品时才待确认；篇章/衍生/续作/重制标题、只共享系列前缀的不同作品，以及「第N部分」「追忆篇」等具名篇章，不自动并进另一文件夹。残留 `_1` / 「 1」在目标库没有主目录时并入去掉后缀的新系列名。全角/半角年份括号同等识别；仅标点/年份不同的其他同名目标也要检查：含同集或不可识别视频则待确认，不因主候选更近就忽略冲突，也不物理合并。没有视频的音频专辑或空目录会被跳过；视频扫描最深 4 层
- 来源外挂字幕映射到目标视频词干，保留 `.chs` / `.cht` / `.zh-Hans` 等标记；目标库已有同路径字幕会先归档。回滚包含这些新字幕。同词干（或同词干加标签）的 zip/rar/7z 附件随视频复制/归档/回滚，但不计入字幕证据
- 续作/季号身份护栏（v3.13.2）：来源或目标系列目录名命中续作季号标记（`Ⅱ`/`II`/`贰`/`貳`/`弐`/`第N季`/`S2`/`Season N`/`2nd Season` 等且季号≥2）但被当作独立系列映射到默认第 1 季（`S01`/`Season 01`）；或来源为无标记基础标题、目标库存在“基础标题 + 续作后缀”的带标记目录（双方已知年份冲突除外；即使目标库同时存在基础目标目录也拦截）；或计划为新系列时遇到目标库同名/基础标题续作目录 → 相关自动条目（含 add/replace/keep/skip_same）转 `needs_review`，理由以「续作季号标记待确认（sequel_mark_guard）」开头，`reason_code=sequel_mark_guard`，不自动合并、不改目标或重定向、不创建新系列目录；既有 `needs_review` 原因不被覆盖。该护栏仅为保守名称门禁，不查询 TMDB、不证明内容身份，显式匹配季号（如 `第二季`→`Season 02`）与普通系列行为不变

### 调用示例

```powershell
# 预览（默认）
python anime_renamer.py upgrade --from "Y:\Downloads" --to "Z:\Anime"

# 预览并排除 qB 未下载完的来源（地址/路径为示例；密码建议用环境变量 QB_PASSWORD）
python anime_renamer.py upgrade --from "Y:\downloads" --to "Z:\anime" --qb-url "http://主机:端口" --qb-save-path "/downloads" --qb-local-root "Y:\downloads"

# 实际执行（会再确认一次）
python anime_renamer.py upgrade --from "Y:\Downloads" --to "Z:\Anime" --execute

# 自动化执行，并指定归档目录
python anime_renamer.py upgrade --from "Y:\Downloads" --to "Z:\Anime" --archive "Z:\Anime_replaced\manual" --execute --yes

# 回滚预览 / 执行回滚
python anime_renamer.py --rollback "Z:\Anime_replaced\20261118_221500\upgrade_ops_20261118_221500.jsonl"
python anime_renamer.py --rollback "Z:\Anime_replaced\20261118_221500\upgrade_ops_20261118_221500.jsonl" --execute
```

---

## EXE 文件（打包后）调用

```powershell
# 默认预览
.\anime_renamer.exe --path "Y:\Downloads"

# 实际执行
.\anime_renamer.exe --path "Y:\Downloads" --execute --yes

# 回滚
.\anime_renamer.exe --rollback "Y:\Downloads\rename_ops_20261116_221500.jsonl"

# 片源比对升级预览
.\anime_renamer.exe upgrade --from "Y:\Downloads" --to "Z:\Anime"
```

---

## 交互模式

以下仅说明入口形式；Windows 发布版已通过 ConPTY 伪控制台（isatty=True，脚本驱动）TTY 菜单检查，Linux F4 已接入（见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）。输入、输出都须是终端：
```bat
:: Windows CMD：Python / Windows 发布版 EXE
python anime_renamer.py
.\anime_renamer.exe
```
```powershell
# Windows PowerShell：带空格的EXE路径使用 &
python anime_renamer.py
& ".\程序目录\anime_renamer.exe"
```
```bash
# Linux只运行Python源码，不运行WindowsEXE
python3 anime_renamer.py
```

首菜单为`1=传统重命名 / 2=片源质量比对升级 / 0=取消`，直接回车取消。传统配置项保留；媒体根路径改为必填，无隐含真实盘符。传统默认预览，执行的最终确认须明确`y`/`yes`，空输入取消。

选择2依次输入来源、目标；设置默认1（沿用CLI）：`--archive`为空、`--ffprobe`为空、`--dest-layout=follow`，模式默认预览。选高级设置2可填写已有归档/ffprobe路径和`follow/season/flat`，不新增参数；显式归档在预览也写审核报告。选执行2只等价于传入`--execute`，**不传`--yes`，不关闭确认**；可自动执行项存在时，规划后仍由既有共享执行门禁询问，直接回车/EOF不执行。没有自动项时直接返回，和CLI相同。

菜单传递参数列表而非shell命令；中文/空格/反斜线路径原样传递，可去掉一对平衡外层引号。不展开环境变量或`~`，不按PowerShell/CMD转义语法解释；相对路径相对当前工作目录。无效选项/不平衡引号/控制字符停止返回2；必填路径空/配置阶段EOF取消返回0，Ctrl+C返回130。无参数输入或输出不是TTY时立即返回0且不消费输入；不要把答案管道喂给菜单，使用既有显式CLI。操作中断保留所有WAL/归档并人工审核，不自动恢复。

菜单不增加回滚入口；仍用`--rollback`共享日志/所有权检查，默认预览。四种前端是同一业务/安全后端；**Windows 发布版已通过 ConPTY 伪控制台 TTY 菜单/预览取消、真实 CMD/Windows PowerShell 宿主帮助与非 TTY、以及本地 NTFS/NFS/SMB 合成目录执行/回滚验收（见 PACKAGING_GUIDE.md「Windows 发布验收记录（2026-12-17）」）**；CP936 编码流和 frozen 标志模拟仍不能替代人工物理终端视觉认证；Linux F4 已接入并通过 Linux 源码合成测试（本地 xfs/tmpfs 与 SMB/CIFS；NFS 仅预览/执行拒绝，见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）。

---

## 打包为 EXE

```powershell
pip install requests pyinstaller
pyinstaller --onefile --console --name "anime_renamer" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety anime_renamer.py
# EXE 输出在 dist\anime_renamer.exe
```

详见 `PACKAGING_GUIDE.md`。

## 审核输出与安全边界
显式指定 `--archive`（预览建议把归档目录放在源码仓库外面，例如 `..\anime_renamer_archive\manual_preview`）时生成全部计划/待确认/替换CSV、新增分组CSV及完整Markdown。CSV为UTF-8 BOM，防公式前缀；JSON保留原文。来源/目标系列、候选目标、reason_code、identity_evidence与描述ID用于追溯；audit_id不是文件哈希。续作/季号护栏命中时 `reason_code=sequel_mark_guard`，`identity_evidence` 记录 `guard_cases`、原始标记、相关目标目录及原动作/原理由。

新系列沿用当前目录/发布名，不是TMDB官方命名。具名副标题/篇章不得仅因共享系列前缀而并入短标题；干净中文文件作品名与系列身份冲突时只待确认，不猜目标。多个完整同名的年份/标点变体目标不自动合并。

临时下载证据、同轮/多文件/跨标点目标冲突保留审核；失败探测不自动放行。预览不改媒体、不做整文件哈希，新增集预览不逐个ffprobe；size/mtime、探测及哈希均不能证明下载完成或视频内容。预览清单不嵌入规划状态与目标库存，真实执行日志保留；local_backups下归档会更新latest指针，不删旧日志。

执行/回滚须另行审核授权。复制先进入归档staging并逐视频/字幕核验自身SHA-256，之后才归档旧片；出错尝试补偿，失败候选保留供人工核查。无跨进程独占锁，不保证崩溃/断电或竞态下跨文件原子性；勿盲目重跑，并为staging预留空间。

## 季数证据与待确认原因
- 正确且有边界的英语序数季数1–99可识别：`Show 4th Season - 01(73).mkv` 为S04E01；不自动转换括号绝对集号。`4rd Season`、`4thSeason`、`100th Season`等可信不支持标记对应 `season_marker_unsupported`。
- 文件、子季目录、系列根目录可靠显式季号不一致对应 `season_evidence_conflict`，不默认S01或用猜测覆盖。`S02E01 - The 4th Season` 的集标题不覆盖S02；无显式季号的cour不猜季数。
- `无职转生 第二季/无职转生 - 01.mkv` 可由根目录补成S02E01；S00明确特别篇桶可与根的正片季并存，实际子季目录冲突仍待确认。
- 序数解析将旧同集候选拆为不同季时保留 `season_repartition_review`，不静默提升旧质量审核；季数正确不证明同作品、集号映射或质量赢家。
- `filename_series_conflict` 表示可辨识文件标题与来源/目标身份矛盾；`new_target_identity_conflict` 表示拟新建完整同名变体目标冲突。未触发规则不代表内容或下载已经核验。
- TMDB/Bangumi 双源核对：`auto` 模式且两方都返回明确可比的季号/集数时，若季号或集数不一致，在目录、根文件组及逐文件身份处理前保持原目标并标 `season_evidence_conflict`（季数证据冲突），不自动改目标位置；单源、字段缺失或无法比较不新增拦截。

## 源码 / EXE 对应调用
以下均只读帮助或默认预览，不执行媒体写入；替换路径后仍须人工审核清单。打包模块/构建命令及ffprobe外置要求见PACKAGING_GUIDE.md。
```powershell
python anime_renamer.py --help
.\dist\anime_renamer.exe --help
python anime_renamer.py upgrade --help
.\dist\anime_renamer.exe upgrade --help
.\dist\anime_renamer.exe upgrade --from "Y:\Downloads" --to "Z:\Anime" --archive "..\anime_renamer_archive\manual_preview" --ffprobe "D:\app\ffprobe.EXE"  # 路径均为示例
```
上文「EXE 文件（打包后）调用」「交互模式」和本节示例中的 `anime_renamer.exe` 只是文件名示例。从 GitHub Release 下载的文件名是 `动漫批量重命名工具.exe`，调用时换成实际文件名。GitHub 仓库只提交源码与 `.github/workflows/build-exe.yml`，不包含预编译 EXE；Release/Actions Artifact 中的 EXE 由工作流在推送 `v*` 标签或手动触发时自动构建。
不要使用不存在的 `--version` 参数；帮助标题含VERSION。新增或修改实际调用必须同时维护本文件、README与相应打包示例，注明默认预览/归档/回滚风险，源码和EXE分别验收。

仓库内`python -m venv`/`python -m PyInstaller`构建调用、`--distpath/--workpath/--specpath`及对应EXE帮助验证详见PACKAGING_GUIDE.md“仓库内隔离构建示例”；它们不是本工具新增参数。源码和EXE功能/选项须同步维护与分别验收。


## Windows shell与前端兼容
CMD含空格的可执行路径用双引号；PowerShell调用带空格的可执行路径时使用调用运算符 `&`。两种shell须分别验证，不把PowerShell通过当成CMD通过。重定向/管道可能由宿主再编码，中文审核文件优先使用程序直接生成的UTF-8/BOM导出。

Windows/CMD/PowerShell 历史宿主环境、源码/EXE 覆盖范围、原始流捕获和验证边界统一见 PACKAGING_GUIDE.md“已知 Windows 宿主环境与验证边界（历史基线参考）”、“当前 Windows 发布版的构建与基础运行检查”及“Windows 发布验收记录（2026-12-17）”。Windows 发布版 EXE 已通过主帮助/upgrade 帮助、非 TTY、真实 CMD/Windows PowerShell 宿主帮助与非 TTY、ConPTY 伪控制台 TTY 菜单与本地/Y/Z 合成执行/回滚验收；Linux 使用 Python 脚本，Linux F4 已接入并通过 Linux 源码合成测试（见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）。

文档分工：本文件记录当前调用/参数/风险；PACKAGING_GUIDE记录构建/运行/EXE兼容；版本历史只进CHANGELOG.md/CHANGELOG_ARCHIVE.md。新增或改变调用须立即协调两指南及README，不重复追加发布流水账。

## 开发审核附录：旧句柄验证包（非当前实现）
当前 `file_safety.py` 已接入 Windows 句柄绑定生产分支并通过 Windows 发布验收，也已接入 Linux fd 绑定分支并通过 Linux 合成测试（见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」）；跨主机/非协作远程写者不在绑定保证内。

以下仅供后续审核通过后，在新建的本地一次性目录中解压**独立验证包**时使用；当前不要求用户运行，不能在真实仓库/媒体目录执行。CMD 单条命令：
```bat
powershell.exe -NoProfile -File ".\Run-Validation.ps1"
```
Windows PowerShell 单条命令（子进程结束，不退出原交互窗口）：
```powershell
& powershell.exe -NoProfile -File ".\Run-Validation.ps1"
```
详细前提/退出码/保留日志见 `validation/manual_windows/README.md`（该验证包不随本源码包提供）。探针无参数、只建立新的合成夹具，不自动恢复/清理；策略或编译失败即停止，不提供绕过命令。原生探针/CMD/PowerShell 均未在 Linux 源码验证环境（开发环境）实测；JSON/事件文件显式 UTF-8，不能把它当主机显示或重定向管道编码已验证。

## 当前保守拒绝规则：多集与具名篇章
现有主入口/参数不变，不增加强制跳过审核开关。`S01E01-E02`、`S01E01E02`及明确的短数字范围进入待确认；不会自动取首集/末集、拆分、偏移或合并。upgrade审核导出的`reason_code=multi_episode`与原始文件路径/`audit_id`可追踪；文件内同时有明确季号冲突时保留原季号冲突优先原因。

来源多集单独留审；目标有多集待确认则其匹配系列的新增/替换全部留审。传统入口在父/季度目录改名或合并前保护整个源容器，不能通过默认编号、归集/字幕/后缀清理再次搬动被拒绝文件；读取失败也不按安全空目录处理。独立字幕同步不会为已识别多集视频改名。

旧finder不再用清理后的短名绕过原目录“第N部分/具名篇章”证据；相关拒绝记录含`named_part_identity`及源/目标标题。旧单集目录预合并对显式篇章要求人工确认，对原始季号不同或有缺项的分组也拒绝先合并。相同完整篇章标题不因此禁止匹配。只是窄范围的负证据共用，非所有匹配规则完全一致；传统±1年与upgrade已知年份必须一致的区别保留。

这些规则不能证明下载完成/内容身份。Windows 句柄绑定已接入并通过 Windows 发布验收（一次性合成夹具与只读真实预览，见 PACKAGING_GUIDE.md）；真实媒体执行仍请先预览、审核清单并备份；Linux F4 已接入（见 PACKAGING_GUIDE.md「Linux F4 适配与验证记录（2026-12-17）」），真实 SMB/NAS 多客户端并发边界与旧探针签名/执行政策验收不在本轮范围内。不要为此改策略或另换载体运行探针。

只在目录名上的`[01-12]`可能代表整季打包，不等同于单个视频包含多集；视频名预检不据此全部拒绝。但旧“单集目录预合并”不能把这种范围目录当已知单集，记录`episode_container_ambiguous`后留审。

## 特别篇、后缀清理与字幕拒绝的当前行为

仍从主入口运行传统预览/执行、upgrade或回滚，不需要分别运行内部模块，也没有新增CLI开关。已有特别篇目录的执行会真正改视频及字幕；“不跨目录移动”不等于“只预览”。`Season *` 内仅规范 `SxxEyy_2` 至 `_99` 视频参与末尾清理，任意文档和数字标题保持原名。

字幕按精确词干和受支持的常见语言/标记关联（如`chs`、`cht`、`jpn`、`eng`、`zh-Hans`、`en.forced`、`chs&jpn`）；不明版本/来源后缀留审。`sidecar_tag_ambiguous`表示无法安全识别后缀，`sidecar_owner_ambiguous`表示字幕存在其他视频归属；upgrade对受影响系列给待确认项，传统保留该视频组合。`unsafe_component`/`unsafe_component_collision`表示不安全目标分量、越界或别名碰撞。主帮助能打开不代表这些执行/回滚已验收。

同集多版本优选补充：受支持语言标签外挂字幕（如 `.chs.ass`、`.chs&cht.ass`）计入有字幕证据与档位；同编码码率差达到 2× 时先按码率决定，码率同档时字幕档优先于编码小差距；字幕档未知不阻止其他明确证据比较，其余证据不足仍不自动判定。zip/rar/7z 附件随视频跟随但不计入字幕证据。

预检发现组合任一目标占用即不开始该组合；明确未提交的中途失败才用父/子WAL补偿已完成动作。未知提交或补偿未完成仍停止，不继续下一组合，不自动清理日志/锁或私有临时文件。补偿只覆盖本次视频字幕组合，不会自动撤销此前已完成的目录改名/其他文件，亦不是多文件ACID保证。执行/回滚及所有普通非协作并发写者风险仍受上文安全边界约束；Windows 发布版与 Linux F4 源码已通过各自合成验收，真实媒体执行仍请先预览、审核清单并备份。

## 局部字形折叠与碰撞留审

字形兼容不是完整繁简转换，不新增CLI参数。传统回退/归集目录名可能经有限逐字折叠；upgrade新增目录仍沿用原始发布名，不自动改旧库。比较键不等于显示名或同作品证明。

`conversion_identity_collision`保留原始候选/来源路径，表示多个物理或拟生成名称直接折叠成同名，拒绝据此选目标/合并或另建平行别名目录；根目录预检读失败也拒绝继续该组（`conversion_identity_scan_failed`）。原有年份、具名篇章、别名、S00、季号冲突及多集保护不因此放开。该规则并非消灭所有模糊匹配歧义；单一候选仍是既有启发式。

`乾/著/覆`等语境问题未修成完整语言转换，旧结果仍可能不正确；`彊→疆`仅保留已有兼容。当前限制及示例见README，不要因补一个字就批量改现有目录。原始WAL、备份及真实媒体执行前先预览/审核/备份的安全要求继续有效。

## 预合并拒绝与回滚边界

单集目录预合并在建目标目录/移动任何组内条目前，递归检查原始视频路径、原系列根与祖先目录季号；不使用清理后的目标名重取身份。冲突、不支持季标或扫描不可用时整个受影响组留审。再以原字幕归属检查及合并后的名称空间拒绝视频/字幕同名、大小写别名、目录/文件碰撞、合并新增的字幕主人或未知版本后缀；不独立给视频/字幕加`_2`。正常无碰撞组合仍调用既有视频字幕/WAL后端，普通非媒体文件保留原后缀行为。

实际 Windows 改名/回滚另由句柄绑定原语约束源对象与祖先目录；Linux 改名/回滚由目录 fd 链与源 fd 绑定约束，但同样不能排除跨主机/非协作远程写者；目录预检本身不是句柄绑定。

这些是传统入口默认单集目录合并的安全检查，无新开关、强制放行参数或独立命令。`premerge_collision`、`premerge_sidecar_identity`及原季号/扫描原因连同原路径保留在审核信息；重新启动不意味着可跳过核对。其余调用、默认预览及共享执行确认不变。

## 退出码与 SP / 特别篇扫描边界（Windows 发布版）

`0` 也不代表全部条目已处理、报告全部写成或可以忽略已记录的安全边界与跨主机写入限制。

下表描述**现有范围，不是新增扫描支持**：

| 入口/位置 | 当前行为 |
|---|---|
| upgrade的`--from`/`--to`根 | 下一层目录作为系列候选；根自身叫SP不构成过滤，但根内直接视频不按系列索引。不要把只放散片的SP目录当作已整理的来源库。 |
| upgrade根的直接子目录`SP`/`SPS` | 大小写不敏感的资源名排除，不作为系列候选；普通`SP作品`/`sp-extra`不因SP前缀自动排除。隐藏目录、既有系统忽略目录和`*_replaced`另有原规则。 |
| upgrade系列内的嵌套`SP`/`SPS`/Fonts等 | 递归视频扫描跳过这些资源目录；不逐文件输出待确认、不给其中视频自动编号。若整轮没有可升级系列，既有逻辑可能给出来源根级`needs_review`摘要；混合有效系列时，不保证为每个排除目录/文件各列一行。递归深度参数4，不是无限扫描。 |
| 传统重命名处理根 | 根自身名称不作全局资源排除；根散片走原根视频流程。根的直接子目录SP仍可能被当作品候选并触发元数据搜索，不能套用upgrade的根子目录排除规则。 |
| 传统重命名作品内的季度遍历 | `process_season_folders`先跳过SP/SPS/Fonts等资源目录；深层`has_video_files`仍可能看到SP内视频。**跳过逐文件规范不等于保护整个路径永不移动**：作品容器仍可能随既有改名/合并带走资源子树。 |
| 传统重命名作品内`Specials`/`Special`/`Season 00`/`Season00`/`S00` | 不是上述SP资源名；走既有特别篇目录规范及字幕组合，默认目录名Season 00。执行不是只打印；原季号/多集/身份/碰撞保护仍有效。 |
| upgrade的Specials/Season00与S00文件 | 这些目录可扫描，但目录名不是全部内容自动归S00的授权。明确且无其他负证据的`测验作品 S00E01.mkv`可索引为S00E01；不凭Specials目录给未知文件猜编号。 |
| 文件名带`SP01`、OVA、`特别篇`等特殊标记 | upgrade先按既有`special_or_side`保守留审，即使同名还写S00；传统可生成SP编号文件名也不代表upgrade会自动接受。作品标题碰巧含这些标记也可能留审，当前不是完整语义消歧。 |

例：`来源库/测验作品/Season 00/测验作品 S00E01.mkv`可在upgrade预览为S00新增；`来源库/测验作品/SP/测验作品 S00E01.mkv`的SP子树不索引；`特别篇样本 S00E01.mkv`仍可能因文件名标记留审。不要为追求自动处理直接批量改名/挪目录来绕过此边界；请先人工核对身份与真实预览。

当前版本为 v3.13.2（Windows + Linux）。v3.13.2 为 `upgrade` 续作/季号身份误判防护维护版：新增保守名称护栏与 `sequel_mark_guard` 原因码，对含续作/季号标记却被当独立 S01、基础标题遇目标库续作目录、计划新系列遇同名/基础标题续作目录的自动条目转待确认，不自动合并/重定向、不查 TMDB；新增 10 项合成回归测试，全量 708 项通过。Windows 文件安全沿用 v3.12.11 发布验收的句柄绑定实现与记录；Linux F4 已通过 Linux 本地 xfs/tmpfs 与 SMB/CIFS 合成测试，NFS 挂载仅支持预览、执行/改名拒绝。跨主机/非协作远程写入与 Linux 残余 basename/原地改写边界仍不在保证内。

## 常见字幕后缀与整组留审明细（Windows 发布版）

### 显式规则与依据
- 原来的有限语言集合保留：`en eng zh chi zho chs cht ja jpn ko kor fr fra fre de deu ger es spa pt por ru rus it ita ar ara vi vie th tha id ind ms msa may nl nld dut pl pol tr tur uk ukr cs ces cze da dan fi fin sv swe no nor nb nob nn nno el ell gre he heb hi hin hu hun ro ron rum bg bul ta tam te tel fa fas per ur urd bn ben`。已有语言后可跟至多两个由2/4字母或3数字构成的连字符分段，如 zh-Hans-CN；是既有语法约束，不是完整BCP47/IANA验证。
- 新增完整字面别名（Latin 不分大小写）：`sc tc jpsc jptc 简体 簡體 繁体 繁體 简体中文 簡體中文 繁体中文 繁體中文 简日 簡日 繁日 简日双语 簡日雙語 繁日双语 繁日雙語`。不做繁简表转换或任意中文字串匹配。
- 原有标记保留：`forced sdh cc default signs songs commentary`。点号分隔的每段必须单独合格，如 `.SC.forced.ass`、`.zh-Hans.简日双语.ass`；不允许空段。
- `&` / `+` 可连接原语言集合，或新增的 `sc tc 简体 簡體 繁体 繁體 简体中文 簡體中文 繁体中文 繁體中文`，例如 `.SC&TC.ass`、`.chs&jpn.ass`、`.SC+ja.ass`。不把 flags 或本已双语的 jpsc/jptc 等再自动组合作新复合标记；`.jpsc&jptc.ass` 暂留审。连字符地区扩展不自动用于新别名，如 `.sc-CN.ass` 不接受。
- `.v2`、`.01`、`.BD`、未知词、`.SC_unknown`、`.chs..forced`、`.forced+SC`、`.[SC]` 等仍有明确歧义拒绝；不开放任意字母、数字、括号或下划线正则。
- 视频词干仍须精确对应；E01不抓E010或另一版本。任何同目录视频的竞争归属（含 casefold 负证据）、拟定字幕目标 casefold 碰撞均拒绝；别名不会覆盖此保护。既有命名/WAL/未知结果不补偿规则不变。

这些仅是**发布文件后缀惯例的有限识别**。SC 在ISO 639可表示撒丁语，不能用此别名推断真实语言、字幕文本、MKV轨道语言或作品对应关系；程序不会重写后缀、嵌入语言元数据，也没有修改画质评分公式。新识别意味着此前仅因这些已认可标签而整组留审的计划可能恢复原有add/replace资格，仍须满足全部身份/碰撞/质量条件，不能视为实际执行许可。

公开依据（本批读取，非字幕内容鉴定）：[2026字幕后缀讨论](https://bbs.acgrip.com/thread-13385-1-1.html)明确记载SC/TC、jpsc/jptc及简体/繁体/简日/繁日惯例；[fnOS命名文章§2.4](https://mister-kin.github.io/post-articles/2025-12/video-scraping-renaming-for-fnos-v2/)给出sc/tc、chs&jpn并提示SC与ISO代码冲突。中文全称及正体字形采用上列逐字允许表，不据此声称完整中文/语言规范。

### 整组留审的覆盖含义

- 不增动作/不虚增待确认计数；既有 src_video 等字段及含义不变。CSV在旧列尾追加 `source_group_id source_coverage source_files source_inventory`；按列名的旧消费者可忽略新增列，硬编码列数的消费者需适配。既有5种审核导出文件数量不变，没有新增CLI开关。
- 每个适用的系列/根级拒绝附一份来源视频枚举，合并组含 primary 与 extra_sources、原始来源目录及相对路径。目标字幕触发的拒绝列明其路径、相关视频与来源/目标归属。既有Markdown增加逐文件表，不只藏JSON；CSV的source_files是JSON路径列表，source_inventory是JSON结构明细。
- complete=本次按现有upgrade资源/点目录/扩展与深度4策略枚举结束；incomplete=已有部分结果但有错误或原规划扫描失败；failed=错误下未收集到视频。原扫描失败即使后续诊断读到文件，也不宣称本轮覆盖完整。错误和原拒绝理由分别保留，不因补收集错误改成自动动作。
- 来源明细只记录所见路径/元数据，不对字节做整库哈希，不保证与先前/后续规划同一时刻。描述ID不是内容哈希或操作系统文件身份；同路径被替换仍可能有同一描述ID。
- 不扩SP/资源排除或递归深度；系列前身份/布局守卫也有同范围详情。正常逐视频行、同集多来源的代表/胜者及其他不适用条目为not_collected，**未实现整个库的所有候选/未选来源库存**。单看src_video路径差集仍不可断言漏扫、物理丢失或下载中。
枚举是只读报告功能，不改变句柄绑定/跨主机非协作写者边界；Windows 发布验收范围及 Linux F4 支持范围与残余边界见 PACKAGING_GUIDE.md，不因新增只读明细而扩大保证。

来源详情使用绝对**逻辑路径**，保留链接/`..`的原访问语义，不为显示好看而改指向；不是解析到唯一物理对象的身份。所见size/mtime仅为本次stat元数据，描述ID只对应路径/来源范围。完整明细不截断；大组CSV单元格可能受表格软件显示限制，现有Markdown逐文件表仍完整列出。组级补收集增加目录/stat读取和报告体积，不做整库内容哈希；它不是一致性快照。
