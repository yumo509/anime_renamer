# 打包指南 — 将 Python 脚本打包为 EXE

本文档详细说明如何将 `anime_renamer.py` 打包为独立的 Windows `.exe` 文件。

## 前置条件

打包（生成 EXE）与「普通使用者只跑整理」不是同一套自备清单。普通运行见 README「使用者需要自备什么」与 CLI_USAGE。

### 打包者需要自备
1. Python 3.8+：[python.org](https://www.python.org/downloads/)（源码与本指南按 3.8+ 编写）
2. 四个源码文件同目录：anime_renamer.py、quality_upgrade.py、upgrade_review.py、file_safety.py
3. 构建依赖：PyInstaller（以及运行依赖 requests）。可用 pip install -r requirements.txt（其中固定 requests==2.34.2 与 pyinstaller==6.22.3；完整传递依赖见 constraints.txt），推荐按锁定版本安装：`python -m pip install -r requirements.txt -c constraints.txt`，或分别安装。
4. 可选：可信 UPX 可执行文件（体积压缩）；不是 pip 依赖，不需要压缩可省略。
5. 不要把真实 TMDB Key、qB 密码或私人路径写进将要分发的源码/资源。

### Windows
1. 安装 Python 3.8+：[python.org](https://www.python.org/downloads/)
2. 安装依赖：
   ```powershell
   pip install -r requirements.txt -c constraints.txt
   ```
   或手工安装直接依赖：pip install "requests==2.34.2" "pyinstaller==6.22.3"（未锁定传递依赖；完整锁定见 constraints.txt）

### Linux (飞牛NAS/Debian/Ubuntu)
```bash
sudo apt update && sudo apt install python3 python3-pip -y
python3 -m pip install -r requirements.txt -c constraints.txt
```

### 发给最终用户时还要说明什么
- 单文件 Windows EXE：用户一般不必再装 Python / requests / 四个 .py。
- **ffprobe 仍需用户自备**（若使用 upgrade 画质比较）：不打进 EXE；用 --ffprobe 或 PATH。找不到时不自动替换已有集。
- TMDB Key、代理、qB Web UI 均为可选，与源码版相同。
- 元数据缓存默认写入用户缓存目录（Windows `%LOCALAPPDATA%\anime_renamer\cache\metadata`，Linux `$XDG_CACHE_HOME/anime_renamer/metadata` 或 `~/.cache/anime_renamer/metadata`）；可用 `ANIME_RENAMER_CACHE_DIR` 指定目录、`ANIME_RENAMER_CACHE_TTL=0` 关闭。缓存只保存响应数据与写入时间，不保存 API Key、密码或请求参数原文，可删除。
- 代理若使用 `socks5://`，源码运行需额外安装 PySocks，可用 `python -m pip install "requests[socks]"` 或 `python -m pip install PySocks`；HTTP/HTTPS 代理不需要这项。未安装时请求会失败并提示缺少 SOCKS 支持的依赖，搜索时显示为「TMDB 搜索出错」或「Bangumi 搜索出错」。`requirements.txt` 不含这项可选依赖。单文件 Windows EXE 同样使用打包时带入的依赖，不能靠事后对 Python 执行 pip 安装来补上 PySocks；当前 GitHub 打包工作流也不安装 PySocks。详见 CLI_USAGE 的「`--proxy`」。
- 下文命令中的 Y:\、Z:\、C:\upx、D:\app\ffprobe.EXE 等是路径示例，不是固定部署位置。


---

## 构建输入与发给用户的成品不是同一套文件
- **源码运行**：同目录保留`anime_renamer.py`、`quality_upgrade.py`、`upgrade_review.py`、`file_safety.py`，另有兼容Python与requests。只调用主脚本；内部模块不用单独启动。文件角色/最小依赖见README与CLI_USAGE。
- **构建环境**：在上述源码基础上安装PyInstaller；当前`requirements.txt`固定`requests==2.34.2`与`pyinstaller==6.22.3`，`constraints.txt`进一步锁定全部传递依赖版本，工作流实际执行`python -m pip install -r requirements.txt -c constraints.txt`。`tests/`、`testdata/`、CI配置与local_backups只用于开发/验证，不是使用者运行EXE所需文件，也不会进入EXE或Release ZIP。
- **单文件WindowsEXE成品**：只需所构建EXE即可载入Python运行时、requests及三个内部模块；不要求终端用户再安装Python/PyInstaller或附带四个源码文件。建议另附LICENSE和操作说明，但不把开发环境、整个仓库或本地备份分发出去。
- 建议在构建命令/工作流中显式写出`--hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety`，便于核对；这不是必要条件。真正的必要条件是打包目录中四个源码文件都在：开发环境实测，四个脚本都在时，即使不写这些`--hidden-import`，EXE仍包含`file_safety`、`quality_upgrade`、`upgrade_review`；只有仓库或打包目录里缺少对应的`.py`时，EXE才会缺模块。入口是`anime_renamer.py`。缺`file_safety`时主帮助也会失败，报`No module named 'file_safety'`；缺其他内部模块时可能主帮助仍可显示，却在upgrade导入或清单导出时失败。因此发布前要实际隔离预览/沙盒，而不只验`--help`或构建返回码。
- **GitHub 仓库提交源码/文档/配置/测试与工作流，不提交 `dist/` 或预编译 EXE**。`tests/`、`testdata/`、`constraints.txt` 等只用于源码测试与 CI，不会被 PyInstaller 打包进 EXE，也不会进入 Release ZIP。`.github/workflows/build-exe.yml` 只在推送`v`开头的标签，或在Actions页面手动触发时运行；当前工作流使用 Python `3.13.12` 与锁定依赖（`requirements.txt` + `constraints.txt`），全部 Actions 固定到完整 commit SHA，顶层权限只读、仅构建发布 job 拥有 `contents: write`；在 PyInstaller 命令中显式写出 `--hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety`，并在打包后执行 EXE 冒烟（主帮助/upgrade 帮助/非 TTY 无参数/一次性合成 upgrade 默认预览与来源哈希不变检查，不执行媒体修改）。它只打包该提交里已有的文件，因此发布提交必须包含四个`.py`；随后生成 `动漫批量重命名工具_Windows_x64.zip`，上传 Actions Artifact，并在标签触发时附加到 GitHub Release。`.github/workflows/test.yml` 在 `push` 到 `main`、Pull Request 或手动触发时以 Windows / Ubuntu 矩阵运行 `tests/` 源码单元测试，权限只读、不构建或发布 EXE。三个内部模块的用途见README「仓库内容」。
- `ffprobe`不在单文件EXE内：部署画质比较时另装/另放可信的ffprobe，并用既有`--ffprobe`传绝对路径或在PATH可查找。缺少它时已有集不自动替换，但缺集仍可规划；不能视为已经验证片源。
- 文件名取决于`--name`：本指南手工例为`anime_renamer.exe`，现有Windows工作流名为`动漫批量重命名工具.exe`，调用时用实际文件名。输出/归档放持久可写路径，不放冻结解包目录，也不要放进源码仓库；不要把API密钥写入发布包。
- 2026-12-17 Windows 发布验收已在 Windows 上完成；Linux F4 已在 Linux 源码模式接入并通过真实 Linux 合成测试（本地 xfs/tmpfs 与 SMB/CIFS；NFS 仅预览、执行/改名拒绝），记录见下文「Linux F4 适配与验证记录（2026-12-17）」；v3.13.0 进一步固定直接构建依赖（`requests==2.34.2`、`pyinstaller==6.22.3`）、工作流 Python `3.13.12` 并增加构建后 EXE 冒烟，见「v3.13.0 构建硬化与本地验证记录（2026-12-18）」；v3.13.1 新增跨平台测试工作流与仓库内回归测试、`constraints.txt` 传递依赖锁定、Actions commit SHA 固定与最小权限，见「v3.13.1 自动化测试门禁与发布工程加固记录（2026-12-18）」；v3.13.2 新增 `upgrade` 续作/季号身份误判防护、`sequel_mark_guard` 原因码与 10 项合成回归测试，见「v3.13.2 续作/季号身份护栏与本地验证记录（2026-12-19）」。本地隔离构建的 EXE 仅作构建/验收证据，**不随仓库提交**；GitHub Actions 发布时按上述工作流重新构建 ZIP，实际产物哈希以 Actions/Release 为准。下方 Linux 打包步骤仅是参考，未构建/验收 Linux 冻结二进制；Windows EXE 不能在 Linux 直接运行。

## Windows 打包步骤

### 1. 准备依赖
```powershell
pip install requests pyinstaller
```

### 2. 打包命令

**单文件 EXE（推荐，方便分发）：**
主入口直接依赖 `file_safety.py`，片源升级依赖 `quality_upgrade.py`，审核导出功能依赖 `upgrade_review.py`。打包时请在项目根目录执行，并建议显式写出隐藏导入，便于核对三个内部模块被收进 EXE：

```powershell
pyinstaller --onefile --console --name "anime_renamer" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety anime_renamer.py
```

脚本方式运行时，需把 `quality_upgrade.py`、`upgrade_review.py`、`file_safety.py` 与 `anime_renamer.py` 放在同一目录。

**带图标（可选）：**
```powershell
pyinstaller --onefile --console --icon=icon.ico --name "anime_renamer" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety anime_renamer.py
```

**减小体积（可选）：**
需要另行准备可信UPX可执行程序；它不是通过同名pip包安装的构建依赖。本次未验UPX，未使用它构建；不需要压缩就省略此选项。
```powershell
pyinstaller --onefile --console --name "anime_renamer" --upx-dir="C:\upx" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety anime_renamer.py
```

### 3. 输出位置
打包完成后，EXE 文件位于：
```
dist\anime_renamer.exe
```

### 4. 测试
```powershell
# 交互模式
.\dist\anime_renamer.exe

# 命令行模式
.\dist\anime_renamer.exe --path "Y:\Downloads" --test

# 片源比对升级预览（不改视频）
.\dist\anime_renamer.exe upgrade --from "Y:\Downloads" --to "Z:\Anime"
# 预览会输出匹配进度，且不会对视频做整文件哈希；真正复制校验需加 --execute
```

---

## Linux 打包步骤

### 打包命令
```bash
pyinstaller --onefile --console --name "anime_renamer" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety anime_renamer.py
```

### 输出位置
```
dist/anime_renamer
```

### 运行
```bash
# 交互模式
./dist/anime_renamer

# 命令行模式
./dist/anime_renamer --path "/mnt/downloads" --test
```

---

## 命令行参数说明

打包后的 EXE 支持非交互式运行：

| 参数 | 简写 | 说明 | 示例 |
|------|------|------|------|
| `--path` | `-p` | 动漫文件夹路径（处理文件时必填，回滚无需） | `--path "Y:\anime"` |
| `--key` | `-k` | TMDB API Key | `--key "abc123..."` |
| `--test` | `-t` | 预览模式（默认就是预览，此参数兼容旧用法） | `--test` |
| `--execute` | | 实际执行重命名或回滚 | `--execute` |
| `--yes` | `-y` | 与 `--execute` 一起使用时跳过确认 | `--execute --yes` |
| `--rollback` | | 按 JSONL 操作日志回滚（默认预览） | `--rollback "rename_ops_....jsonl"` |
| `--source` | `-s` | 数据源：auto/tmdb/bangumi | `--source tmdb` |
| `--proxy` | | 代理地址 | `--proxy "http://127.0.0.1:7890"` |

### 使用示例

```powershell
# 预览模式
.\anime_renamer.exe --path "Y:\Downloads" --test

# 确认预览无误后实际执行（Key 建议用环境变量 TMDB_API_KEY）
.\anime_renamer.exe --path "Y:\Downloads" --source tmdb --execute --yes

# 使用代理
.\anime_renamer.exe --path "Y:\Downloads" --test --proxy "http://127.0.0.1:7890"
```

---

## 常见问题

### Q: 打包后 EXE 太大（>30MB）？
A: 单文件包自带解释器和运行依赖。可在干净隔离构建环境减少无关依赖；可选UPX须另备程序并独立验证，不承诺固定体积，不必额外安装pipenv。

### Q: 杀毒软件误报？
A: PyInstaller 打包的 EXE 有时会被误报。不要盲目关闭杀毒或加入白名单；先核验构建来源与SHA-256，并向安全厂商提交误报复核。

### Q: 中文乱码？
A: 先区分实际控制台与管道/重定向；Python的PEP528控制台通道不等于文件字节流，PowerShell也可能再次编码。优先使用程序直接生成的UTF-8/BOM审核文件并核对宿主设置；不要盲目全局强制UTF-8或修改代码页。验证范围见下文。

### Q: 缺少 requests 模块？
A: PyInstaller 会自动打包依赖。如果报错，确保打包前 `pip install requests` 已安装。

## 源码与 EXE 一致性验收
- 源码单测通过不等于冻结EXE验证通过。每次涉及功能或CLI的改动，应以实际构建出的EXE另测主帮助、upgrade帮助及专用沙盒；报告源码与EXE结果，不伪称未做的构建。
- 标准入口仍为 `anime_renamer.py`；三个内部模块均显式收集，无新增资源文件/运行时别名字典。审核CSV/Markdown由捆绑的upgrade_review生成；不支持不存在的 `--version` 测试参数。`--help` 标题显示版本。
- `ffprobe` 是外部程序，不包含在EXE中；路径以 `--ffprobe` 显式传入，不依赖冻结临时目录或当前目录猜测。本地例为 `D:\app\ffprobe.EXE`。程序目录、源/目标/归档请使用绝对路径，归档不得落在媒体目标库内。
- 冻结程序可能解包到临时目录；不要把输入、输出或回滚归档放入 `_MEIPASS`，不要假定启动工作目录等于EXE目录。现有路径参数显式传递，不改变默认预览/安全确认。
- 安全命令见CLI_USAGE.md的源码/EXE对应示例；真实媒体执行/回滚必须另行审核授权。沙盒执行回滚只作用于临时构造的视频与字幕。

### v3.13.2 续作/季号身份护栏与本地验证记录（2026-12-19）
- 防护与文档：`quality_upgrade.py` 新增 `_audit_sequel_mark_identity` 等保守身份护栏并在 `plan_upgrade` 中把三类非 `needs_review` 条目（含 add/replace/keep/skip_same）降级为 `needs_review`：来源或目标系列目录名含续作/季号标记却被当作独立系列映射到默认第 1 季（`Season 01`/`S01`）；来源无标记基础标题遇到目标库续作目录（即使同时存在基础目标目录；双方已知年份冲突除外）；计划作为新系列入库时遇到目标库同名/基础标题续作目录。仅降级为待确认，不改 `dst_series`/`dest_final`、不自动合并或重定向、不创建新目录、不查询 TMDB，既有 `needs_review` 原因不覆盖；命中写 `identity_evidence`（`kind="sequel_mark_guard"`、`guard_cases`、原始标记、相关目标目录、`original_action`、`original_reason`），理由以“续作季号标记待确认（sequel_mark_guard）”开头。`upgrade_review.py` 的 `reason_code` 新增 `续作季号标记待确认` → `sequel_mark_guard`，预览待确认构成汇总新增“续作标记/季号待确认”。新增 `tests/test_upgrade_sequel_mark_guard.py`（10 项合成测试）；版本号、内嵌最新 5 条更新历史、`CHANGELOG.md`、`README.md`、`CLI_USAGE.md`、本指南、测试版本断言与 `.github/workflows/build-exe.yml` 冒烟版本断言同步 `v3.13.2`；`constraints.txt` 注释版本同步；`file_safety.py` 与布局/字幕/附件/qB/质量评分逻辑未改。
- 本地候选构建（仅验证证据，不提交仓库）：按工作流参数在隔离目录构建成功（Python 3.13.12、PyInstaller 6.22.3）；候选产物 `动漫批量重命名工具.exe`，11,504,550 字节，SHA256 `74B90316ECE68B68A74F9FC7E0D893442C2271CC8D7C6A0FB6644647D1147DF9`；构建清单 `Analysis-00.toc` 确认 `quality_upgrade`、`upgrade_review`、`file_safety` 均已打入。仅本地验收证据，不提交；Release 实际产物以 GitHub Actions 构建结果为准。
- 本地候选 EXE 冒烟：`--help`、`upgrade --help`、非 TTY 无参数均退出 0、stderr 0，`--help` 可见 `v3.13.2`、`upgrade --help` 可见 `--qb-url`，无 Traceback；一次性合成 `upgrade --archive` 默认预览 `新增 1`/`待确认 0`、来源哈希不变、目标无写入、无 Traceback；额外合成护栏预览（`合成标记 贰` + 普通 `合成正常 (2026)`）manifest `mode=preview`、计数 `needs_review 1 / add 1`、标记条目 `reason_code=sequel_mark_guard` 与 `guard_cases=["standalone_sequel_mark_season1"]`、普通系列保持 `add`、目标无写入、无 `--execute`/`--yes`/qB 参数，未执行媒体修改。
- 全量源码合成测试：Windows `Ran 708 tests in 44.788s` / `OK (skipped=18)`（原 698 + 新增 10）；Linux xfs `/tmp` `Ran 708 tests in 16.177s` / `OK (skipped=18)`；Linux tmpfs `/dev/shm` `Ran 708 tests in 15.061s` / `OK (skipped=18)`（Ubuntu 24.04.1 LTS、Python 3.12.3、glibc 2.39 环境记录）。只读合成 CLI 六场景（含标记独立目录/新系列、base+续作共存、仅续作目录、普通 add、显式第二季 add）在护栏实现工作区计数 `needs_review 4 / add 2`、夹具整树前后不变；初版两次合成冒烟失败与报告草稿失败件作为内部证据保留，不随发布。
- 兼容与边界：本版仅增加名称门禁，不查询 TMDB、不做内容鉴定、不自动归一化或合并旧目录；显式可解析且映射匹配季号的来源/目标与普通系列保持原行为；基础标题仅遇目标库续作目录且既有 `match_series` 已判 `distinct` 的条目保留原理由（仍为 `needs_review`）。`v3.13.1`/`v3.13.0`/`v3.12.11` 标签与 Release 保持冻结、不移动；本地验证未触碰真实媒体、未执行真实 upgrade/回滚或全库预览；真实媒体执行仍需预览、审核与备份，不能以本版验证或护栏命中/放行代替人工判断。

### v3.13.1 自动化测试门禁与发布工程加固记录（2026-12-18）
- 测试入仓与跨平台工作流：仓库新增 `tests/`（31 个测试文件，共 698 项，含 13 项 Linux F4 测试；非对应平台按条件跳过）及 `testdata/traditional_mapping_pre_tc.txt`（仅历史繁简映射对照测试所需）；测试只使用临时目录与合成夹具，不访问真实媒体、真实凭据或内网环境，也不进入 EXE 或 Release ZIP。`.gitignore` 同步不再忽略 `tests/` 与 `testdata/`；新增 `.gitattributes`（`* -text`）让 Git 跨平台检出保持原始换行/字节，避免 Windows 检出把 LF 转成 CRLF 导致 `testdata` 哈希与文档换行漂移。新增 `.github/workflows/test.yml`：`push` 到 `main`、`pull_request`、`workflow_dispatch` 触发，`windows-latest` / `ubuntu-24.04` 矩阵（固定 Ubuntu 24.04：GitHub `ubuntu-latest` 已漂移到 26.04，而 setup-python 的 Python `3.13.12` 预构建工具链当前只提供 22.04/24.04，固定 24.04 才能与构建 Python 版本一致；该问题由首次推送 main 的测试运行发现并在打标签前修复），Python `3.13.12`，运行 `python -X utf8 -B -m unittest discover -s tests -v`；权限仅 `contents: read`，不构建或发布 EXE。
- 首次 GitHub Runner 兼容修复（打标签前由 `main` 测试运行发现）：除固定 `ubuntu-24.04` 外，`tests/test_subtitle_group_inventory.py` 的相对路径用例改为在临时根目录内取相对路径，修复 GitHub Windows Runner 工作区（D:）与 `TEMP`（C:）跨盘符时 `os.path.relpath` 抛 `ValueError`；新增 `.gitattributes`（`* -text`）修复 Windows 检出自动把测试对照文件转为 CRLF 造成 SHA-256 校验失败。本地同步后定点重跑 `test_subtitle_group_inventory`/`test_traditional_mapping_audit`/`test_season_evidence`/`test_safety`/`test_quality_upgrade` 共 194 项 `OK (skipped=3)`。
- 依赖与 Actions 锁定：新增 `constraints.txt` 锁定全部 12 个直接/传递依赖（`requests==2.34.2`、`pyinstaller==6.22.3` 及 10 个传递依赖，与 Python 3.13.12 验证构建环境一致）；两个工作流统一执行 `python -m pip install -r requirements.txt -c constraints.txt` 并将 pip 固定 `25.3`；Actions 全部固定到完整 commit SHA（`actions/checkout` v4.4.0、`actions/setup-python` v5.6.0、`actions/upload-artifact` v4.6.2、`softprops/action-gh-release` v2.6.2）。打包工作流顶层权限收窄为 `contents: read`，仅构建发布 job 需要 `contents: write`；`v*` 标签/手动触发、构建后 EXE 冒烟、ZIP/Artifact/Release 流程保持。
- 本地候选构建（仅验证证据，不提交仓库）：按工作流参数在隔离目录构建成功（Python 3.13.12、PyInstaller 6.22.3）；最终候选产物 `动漫批量重命名工具.exe`，11,501,756 字节，SHA256 `1A4D87D8FF6693EB5A8B550D392F36D9B0AACEF67640A1FCBC733BD2FA2DA702`；构建清单确认 `quality_upgrade`、`upgrade_review`、`file_safety` 均已打入。此前候选（11,500,613 字节 `6EFF79BD…3D2D98C`）仅在 `anime_renamer.py` 内嵌更新说明的 Ubuntu 运行器文字修正前构建，已保留为 attempt1 证据，不随发布。
- 本地候选冒烟：`--help`、`upgrade --help`、非 TTY 无参数均退出 0、stderr 0（可见 `v3.13.1` 与 `--qb-url`）；一次性合成 `upgrade --archive` 默认预览 `新增 1`/`待确认 0`、来源哈希不变、目标无写入、无 Traceback，未执行媒体修改。
- 全量源码合成测试：Windows `Ran 698 tests in 45.227s` / `OK (skipped=18)`；Linux xfs `/tmp` `Ran 698 tests in 17.599s` / `OK (skipped=18)`；Linux tmpfs `/dev/shm` `Ran 698 tests in 17.023s` / `OK (skipped=18)`；本地全新虚拟环境按 `requirements.txt` + `constraints.txt` 安装并升级 pip 25.3 后，`pip freeze` 与锁定 12 项完全一致（仅依赖顶层与传递版本，无额外包）。
- 隐私与兼容：文档/注释中的历史示例路径统一改为通用占位路径（如 `Y:\Downloads`、`Z:\Anime`）；`file_safety.py`、`upgrade_review.py` 与 `v3.13.0` 逐字节一致，`quality_upgrade.py` 仅模块文档字符串的示例路径脱敏、可执行代码未改；`anime_renamer.py` 的 v3.13.1 内嵌更新说明包含 Ubuntu 24.04 运行器修正。以上为本地验证与首次 main 推送发现项的修复记录；实际 Actions 测试与 Release 产物以 GitHub Actions 运行结果为准；未执行真实媒体写入、未构建 Linux 冻结二进制。

### v3.13.0 构建硬化与本地验证记录（2026-12-18）
- 构建依赖固定：`requirements.txt` 固定 `requests==2.34.2` 与 `pyinstaller==6.22.3`；GitHub Actions 工作流固定 Python `3.13.12` 与固定依赖，保留显式三个 `--hidden-import`，并在 PyInstaller 打包后增加「构建后 EXE 冒烟检查」步骤（主 `--help` 版本检查、`upgrade --help` 的 `--qb-url` 检查、非 TTY 无参数安全退出、一次性合成 `upgrade --archive` 默认预览校验退出码/无 Traceback/来源哈希不变/目标无写入；不执行媒体修改）。该版本发布时仍只在 `v*` 标签或手动触发时构建 ZIP 上传 Actions Artifact/Release，仓库不提交 EXE/测试/构建产物（`v3.13.1` 起回归测试纳入仓库用于 CI，仍不进入 EXE/Release ZIP）。
- 本地候选构建（仅验证证据，不提交仓库）：按工作流参数在隔离目录构建成功（Python 3.13.12、PyInstaller 6.22.3）；产物 `动漫批量重命名工具.exe`，11,500,787 字节，SHA256 `34416732FF9F879186EBC51D6ECCF05CB4027468A8F567576B830BB628250989`；构建清单确认 `quality_upgrade`、`upgrade_review`、`file_safety` 均已打入。
- 本地候选冒烟：`--help`、`upgrade --help`、非 TTY 无参数均退出 0、stderr 0（可见 `v3.13.0` 与 `--qb-url`）；一次性合成 `upgrade` 默认预览 `新增 1`/`待确认 0`、来源哈希不变、未执行复制/媒体修改。
- 全量源码合成测试：Windows `Ran 698 tests in 42.274s` / `OK (skipped=18)`；Linux xfs `/tmp` `Ran 698 tests in 17.134s` / `OK (skipped=18)`；Linux tmpfs `/dev/shm` `Ran 698 tests in 13.992s` / `OK (skipped=18)`（含新增 Linux F4 测试 13 项；非 Linux 平台按平台跳过；原有 685 项 Windows 测试通过）。
- 边界：以上为发布前本地验证；Release 产物以 GitHub Actions 实际构建与本页记录的下载验证为准；Linux 仍只验证源码模式，未构建/发布 Linux 冻结二进制；真实媒体执行仍建议先预览、审核清单并备份。

### 当前 Windows 发布版的构建与基础运行检查（2026-12-17）
> 以下为 `v3.12.11` Windows 发布版的历史构建记录；`v3.13.0`/`v3.13.1`/`v3.13.2` 本地候选与构建硬化见上文对应小节。
- 用四个脚本按工作流参数 `-F -c --clean --name "动漫批量重命名工具" --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety` 在隔离目录构建成功（Python 3.13.12、PyInstaller 6.22.3）；构建清单确认 `quality_upgrade`、`upgrade_review`、`file_safety` 都已打入 EXE。
- 产物：`动漫批量重命名工具.exe`，11,485,063 字节，SHA256 `369EF0A8BE7494B6A857C8B87ECFD691D4FCE3B0E61CCF65D0878B1575D61F61`（对应含 2026-12-17 元数据响应缓存、预检计划实体相对路径修复、upgrade qB 未下载完选项，以及 F4 等既有规则的当前四脚本）。
- 在 Windows 上经子进程重定向流检查：`--help` 退出码 0（可见中文标题、v3.12.11 与主参数）、`upgrade --help` 退出码 0（可见 `--qb-url`/`--qb-save-path` 等新增选项）、无参数且输入输出非 TTY 退出码 0 并打印安全停止提示；源码与 EXE 各用一次性合成目录（含视频、`.chs.ass`、`.zip`、`.fonts.7z`）以不可用本地代理做离线默认预览，退出码 0，媒体哈希不变，计划/日志包含 `S01E01.mkv`、`S01E01.chs.ass`、`S01E01.zip`、`S01E01.fonts.7z`，预检计划实体路径均位于处理根内，只在合成处理根内生成日志/清单/计划文件（未加 `--execute`，未触碰真实媒体）。
- EXE 另用一次性合成来源/空目标做 upgrade 预览：未配置 qB 时为新增（新增 1、待确认 0）；通过环境变量配置本地假 qB 服务并报告来源视频进度 50% 时转为待确认（新增 0、待确认 1），密码未出现在输出/审核文件；通过命令行 `--qb-url`/`--qb-save-path`/`--qb-local-root` 指向不可用地址时保守降级为待确认并显示 `qB 未完成检查失败（连接失败）`。三次均退出码 0、来源哈希不变、未执行复制/归档。
- 以上为基础构建/启动与只读合成预览检查；完整 Windows 发布验收见下一节。Linux F4 已接入并通过 Linux 源码合成测试（见「Linux F4 适配与验证记录（2026-12-17）」），未覆盖边界见该节与文末说明。

### Windows 发布验收记录（2026-12-17）
> 以下为 `v3.12.11` Windows 发布版的历史验收记录；`v3.13.0` 的 Linux F4 与构建硬化验证见「Linux F4 适配与验证记录（2026-12-17）」及「v3.13.0 构建硬化与本地验证记录（2026-12-18）」；`v3.13.1` 见「v3.13.1 自动化测试门禁与发布工程加固记录（2026-12-18）」；`v3.13.2` 见「v3.13.2 续作/季号身份护栏与本地验证记录（2026-12-19）」。
- 全量源码合成测试：`Ran 685 tests` / `OK (skipped=5)`（含元数据缓存、计划相对路径、upgrade qB 排除及既有规则；该版本发布时测试未入库，`v3.13.1` 起回归测试纳入仓库用于 CI，仍不进入 EXE/Release ZIP）。
- 当前发布 EXE（`动漫批量重命名工具.exe`，11,485,063 字节，SHA256 `369EF0A8BE7494B6A857C8B87ECFD691D4FCE3B0E61CCF65D0878B1575D61F61`）：主 `--help`、`upgrade --help`、无参数非 TTY 安全退出退出码 0；真实 `cmd.exe` 与 Windows PowerShell 宿主下主帮助/upgrade 帮助（GBK 解码可见 `v3.12.11` 与 `--qb-url`）及非 TTY 无参数检查 6 项退出码 0、stderr 0。
- 真实 Windows ConPTY 伪控制台（isatty=True，脚本驱动）：无参数主菜单取消、菜单 `1` 传统重命名预览（跳过 Key、Bangumi + 不可用本地代理离线；生成计划/日志，媒体哈希不变、无 Traceback）、菜单 `2` upgrade 菜单留空取消，均退出码 0。
- 传统 EXE 执行/回滚（一次性合成夹具；确认提示出现后提交 `y`，**未使用 `--yes`**；本地 NTFS、`Y:` NFS 挂载合成目录、`Z:` SMB 挂载合成目录各 7 个文件）：执行后 7/7 媒体重命名为规范集名且字节内容哈希保持；回滚预览、回滚执行、再次回滚预览均退出码 0、stderr 0、无 Traceback；回滚预览 7 成功/0 跳过/0 出错，回滚执行 7 成功/0 跳过/0 出错，再次回滚预览 0 成功/7 跳过/0 出错；回滚后原 7 文件路径与内容哈希全部恢复、无残留媒体（根内仅保留日志/清单/回滚日志）。WAL 7 条 rename result 全部 ok、0 失败（不含设计上 `ok=False` 的 intent 记录）；源/目标原生身份后端本地与 Z 为 `file_id_128`、Y 为 `bhfi64`；重命名方法本地 `FileRenameInfoEx`、Y/Z 为 `FileRenameInfo`；`rollback_ops` 16 条记录全部成功。
- 真实只读数据验证：修复后的完整递归快照工具对选定 4 个真实目录（2 个来源系列、2 个目标系列）完成执行前后快照，全部 `complete=True`、无变化；Y 根顶层 2821→2821、Z 根顶层 477→477 无变化。当前 EXE 对 2 个真实来源系列做小批 upgrade 默认预览（无 `--execute`），退出 0、耗时 8.16 秒，扫描 2 个来源系列与 477 个目标目录，计划 3 新增/2 保留/0 待确认；真实 ffprobe 比较分差 15 < 替换门槛 18 时保留目标原片；真实 qB 只读查询 3,058 个未完成文件（其中视频 2 个）无错误，完整来源系列未被误降级。
- **验收边界**：以上以一次性合成夹具和只读真实预览为主，未执行真实媒体写入或真实媒体库全库预览；TTY 为 ConPTY 伪控制台脚本驱动，不是人工物理键盘/肉眼窗口视觉认证；Linux F4 已在 Linux 源码模式接入并通过真实 Linux 合成测试（见「Linux F4 适配与验证记录（2026-12-17）」；其残余边界与 NFS 仅预览/执行拒绝策略另见该节）；长路径、冻结 WAL 回退目录不可用、并发目标拒绝、跨主机/非协作远程写者、旧 `validation/` 未签名探针等边界仍按本文各处说明，不因本轮验收而宣称全部极端环境实测。真实媒体执行仍建议先预览、审核清单并备份。

### Linux F4 适配与验证记录（2026-12-17）

- 实现：`file_safety.py` 新增 Linux fd 绑定原语，用于文件/目录改名、副本临时文件发布、回滚/恢复反向改名、直接 `rename_noreplace` 与 `rmdir_empty`。逐级 `openat(O_PATH|O_DIRECTORY|O_NOFOLLOW)` 打开并核对祖先目录 fd；源/临时文件以 `O_PATH` 与 `O_RDONLY|O_NOFOLLOW|O_NONBLOCK` 核对 `dev/ino`、类型、元数据与 SHA-256；使用绑定父目录 fd 调用 `renameat2(RENAME_NOREPLACE)`，成功后从目标父目录 fd 读回目标身份、源项消失、文件大小/哈希及祖先路径链；失败或不符按 `NativeRenameRefused`/`NativeRenameUncertain` 处理，结果不确定即写 WAL 并停止人工审核。WAL 结果新增 `native_rename_method='renameat2_noreplace'`，Linux 复用既有 `dev/ino/hash/tree` 身份字段，不写 Windows 专用原生身份字段；旧日志仍按既有规则兼容。
- 不回退/失败关闭：libc/原始 syscall 均不可用，或 `RENAME_NOREPLACE` 返回 `EINVAL/ENOSYS/ENOTSUP` 的文件系统/内核，明确拒绝执行，不回退普通 rename 或 link+unlink；WAL/日志不可写时仍在变更前停止。NFS 挂载仅支持预览，执行改名/复制发布/回滚被拒绝；若需在 NAS 上执行，建议在 NAS 本机本地文件系统运行。
- Linux 验证环境（合成夹具；不触碰真实媒体）：Ubuntu 24.04.1 LTS、内核 6.8.0-51-generic、Python 3.12.3、glibc 2.39；探针在 `/`（xfs）、`/dev/shm`（tmpfs）、临时 SMB/CIFS（SMB 3.0）与临时 NFSv4.1 挂载上运行：xfs/tmpfs 13/13 通过；SMB/CIFS 12/13 通过（唯一非关键 `/proc/self/fd` 重开在 cifs 返回 EINVAL，实现不依赖 procfs）；NFSv4.1 的 `renameat2` 相关测试全部返回 EINVAL（按失败关闭拒绝）。
- 全量源码合成测试：Linux xfs `/tmp`：`Ran 698 tests` / `OK (skipped=18)`；Linux tmpfs `/dev/shm`：`Ran 698 tests` / `OK (skipped=18)`；Windows：`Ran 698 tests` / `OK (skipped=18)`（含新增 Linux F4 测试 13 项；非 Linux 平台按平台跳过；原有 685 项 Windows 测试通过）。SMB 挂载上新增 Linux F4 测试 13/13 通过；全量旧测试中的部分 CIFS 平台假设差异（目录名/权限等）不作为 Linux F4 失败项。
- Linux 源码 CLI 合成验收（一次性合成夹具，确认提示经 stdin 输入 `y`，未使用 `--yes`）：传统重命名预览媒体不变 → 执行 7 个媒体/字幕/附件文件按规范集名重命名且原内容哈希保留 → 回滚预览（7 成功/0 跳过/0 出错）→ 回滚执行（确认后恢复原 7 文件路径与内容）→ 再次回滚预览（0 成功/7 跳过/0 出错）；`upgrade` 预览不复制 → 执行复制新片（来源不变、目标内容一致）→ 回滚执行移除新副本且来源保持；各步骤退出码 0、无 Traceback，WAL 的 rename/copy 结果均为 `ok` 且 `native_rename_method='renameat2_noreplace'`、无 Windows 专用原生身份字段。
- 支持范围：Linux 本地文件系统（xfs 已验证、tmpfs 已验证；ext4/btrfs 按内核支持）与已验证 SMB/CIFS 挂载；NFS 挂载仅支持预览，执行改名/复制发布/回滚被拒绝。
- 残余边界（必须保留）：同父目录源 basename 在最后一次源项检查与 `renameat2` 之间被非协作写者替换，或同 inode 被原地改写时，Linux 无 Windows 等价的强制删除共享/按句柄改名保证，无法提交前阻止；系统只能经目标 fd 身份/内容读回检测并停止人工审核，不自动补偿。`rmdir_empty` 同样只能在本地/已支持挂载上做 fd 绑定与替换检测。跨主机/非协作远程写者、目录内成员非原子冻结、崩溃/断电事务原子性不在保证内。本 Linux F4 变更随 `v3.13.0` 发布；已发布 `v3.12.11` 标签保持冻结、不移动。
### 仓库内隔离构建示例（不改全局Python）
既有Windows基线曾验证Python3.13.12、PyInstaller6.22.3；当前 Windows 发布版已在同一组合上重新构建并完成 Windows 发布验收（见上文「当前 Windows 发布版的构建与基础运行检查」与「Windows 发布验收记录（2026-12-17）」）。构建/缓存均可放local_backups，不发布或改系统配置。这里的local_backups只用于构建环境与缓存；媒体归档仍应放在源码仓库外。
```powershell
python -m venv .\local_backups\build_env
.\local_backups\build_env\Scripts\python.exe -m pip install requests pyinstaller
$env:PYINSTALLER_CONFIG_DIR = "$PWD\local_backups\build_env\pyinstaller_cache"
.\local_backups\build_env\Scripts\python.exe -m PyInstaller --onefile --console --clean --noconfirm --name anime_renamer --hidden-import quality_upgrade --hidden-import upgrade_review --hidden-import file_safety --distpath .\local_backups\frozen\dist --workpath .\local_backups\frozen\build --specpath .\local_backups\frozen anime_renamer.py
.\local_backups\frozen\dist\anime_renamer.exe --help
.\local_backups\frozen\dist\anime_renamer.exe upgrade --help
```
构建选项属于PyInstaller而非anime_renamer新增CLI。实际EXE应另做构造文件沙盒验证，包括序数季、身份待确认、CSV和字幕回滚，不以源码单测或构建退出码冒充冻结验收。

### 已知Windows宿主环境与验证边界（历史基线参考）
以下是既有基线的宿主兼容性参考；当前 Windows 发布验收记录见上一节：
- Windows10.0.19044.6456，CMD活动代码页936（只查询、未改），WindowsPowerShell5.1.19041.6456；未安装/未验PowerShell7。Python3.13.12、PyInstaller6.22.3。
- 源码及WindowsEXE在CMD、WindowsPowerShell的主帮助退出码均0，中文标题/版本在捕获管道中完整；CMD还验证upgrade帮助，脚本/EXE路径含中文与空格。PowerShell另验原始Process输出流写文件，区分宿主再编码。
- 源码与EXE既有无参数交互流程均以默认预览配置并取消，Linux脚本亦验同流程；不访问API或媒体。该历史基线的菜单尚无upgrade；当前 Windows 发布版的 ConPTY 伪控制台 TTY 菜单/预览取消与 upgrade 菜单取消见上文「Windows 发布验收记录（2026-12-17）」，本段只作历史宿主环境参考。WindowsEXE不是Linux可执行文件；Linux使用Python脚本。
- 这些是隐藏子进程的管道/文件验证，不是对所有附着控制台、字体、WindowsTerminal或OEM宿主的视觉认证。不能由PowerShell通过推定CMD通过；也不能假定PowerShell的`>`/管道不再编码。媒体审核文件由程序显式UTF-8/UTF-8-BOM写出更可靠。
- 不全局修改chcp、注册表、用户/系统编码或电源网络设置；不为测试添加CLI参数。PEP528控制台与重定向字节流是不同通道，不能用盲目强制字节编码代替验证。

## 运行产物与疑难清单（源码/EXE 相同口径）
- 传统重命名收尾会在**处理根目录内**写 rename_log.txt、rename_ops_*.jsonl，以及 difficult_review_<时间戳>.txt（与日志同级）。
- 清单口径与 CLI_USAGE「少量疑难待确认清单」一致；无符合口径项时仍生成文件，内容说明本轮没有此类项。
- 打包本身不改变这些输出位置；不要把处理根示例盘符写死进发布说明。

## 文件安全模块与冻结日志验收
`file_safety.py`仅用标准库，负责传统/upgrade共用的不覆盖文件提交、持久意图/结果及保守回滚，不新增资源/CLI参数。遗漏该模块会使主入口导入即失败。建议构建命令和CI显式写出它的`--hidden-import`；真正必要条件是打包时四个`.py`都在，不能只复制主脚本打包。

当前 Windows 发布版已通过一次性合成夹具的实际 EXE 执行/回滚验收（见上文「Windows 发布验收记录（2026-12-17）」）。首选日志目录不可用时落入持久用户目录、冻结资源路径回退等边界仍按以下规则处理：冻结资源路径`_MEIPASS`即使可写也不是有效WAL位置；回退为`%LOCALAPPDATA%\anime_renamer\journals`，实际路径以日志打印为准。若两处都不可安全写入，应在媒体变更前失败。仅mock frozen标志或Linux源码通过，不证明冻结路径边界已被实测。

门禁不是 Windows 共享锁，也不阻止下载器写入。Windows 执行/回滚已使用句柄绑定原名（源对象与祖先目录句柄），并经本地/Y/Z 合成夹具执行/回滚验证；SMB/NFS 跨主机/非协作写入边界不在保证内。

不要用旧EXE/旧脚本执行含新恢复会话的WAL：旧版本不识别相关门禁/子日志封存。保留本次来源、版本和整组日志；当前 Windows 发布版 EXE 已完成 Windows 发布验收，但真实媒体执行仍建议先预览、审核清单并备份。

## 句柄研究材料与当前句柄绑定实现
`validation/` 是此前研究材料，不随本源码包提供，不是运行依赖，也不是新增媒体处理入口。旧 `validation/handle_contract.py` 与 `validation/manual_windows/` 仍是历史契约/本地探针，不代表当前实现；当前 `file_safety.py` 已内置 Windows 句柄绑定改名原语（源句柄/祖先目录句柄绑定、内核不覆盖改名、改名后身份读回、128 位优先与 64 位显式回退）以及 Linux fd 绑定改名原语（目录 fd 链、源/临时 fd 身份与哈希、renameat2(RENAME_NOREPLACE)、改名后读回与失败关闭），并随 EXE 打包。运行依赖仍是主入口加三个内部模块（含 `file_safety.py`），不新增 pip 构建依赖或 hidden-import 项。当前 Windows 发布版已重建并通过 Windows 发布验收；Linux F4 已接入并通过 Linux 源码合成测试（见「Linux F4 适配与验证记录（2026-12-17）」）。

独立历史探针需 Windows PowerShell 与可用的系统 .NET C# 编译能力；缺少时停止，不修改执行策略、不安装组件。当时 Linux 源码验证环境无 PowerShell/.NET/C# 编译器，因此探针源未编译、实际 Win32 ABI 未验收；mock 与 Linux 测试不能替代。当前本地 NTFS、NFS 与 SMB 挂载合成探测及 Windows 发布验收中的合成执行/回滚已通过，但仍不证明真实 SMB/NAS 多客户端并发、长路径、跨卷、目录树或所有冻结恢复边界；详见上文与验证包说明。

## 多集/篇章拒绝规则的打包边界
共享纯规则位于原有`anime_renamer.py`，`quality_upgrade.py`从同一入口模块导入；`upgrade_review.py`只序列化原因，不决定执行。没有新增模块/资源/依赖/参数，不需要新增hidden-import，也不应分开启动这些模块。最小源码分发与现有onefile隐藏导入保持四文件/三内部模块结构。

当前 Windows 发布版的构建与验收状态见上文「当前 Windows 发布版的构建与基础运行检查」及「Windows 发布验收记录（2026-12-17）」；独立逻辑 mock 与基础帮助检查不能代替 Windows 发布验收。Windows F4 句柄绑定已接入并在源码合成测试、共享目录探测及 Windows 发布验收的合成执行/回滚中通过；Linux F4 已接入并通过 Linux 本地 xfs/tmpfs 与 SMB/CIFS 合成测试（NFS 仅预览/执行拒绝，见「Linux F4 适配与验证记录（2026-12-17）」）。后续扩展验收时，仍建议在一次性合成夹具中检查：多集来源留审、目标多集阻止缺集/替换、传统默认/顺序/父目录/字幕路径无改动，以及旧finder篇章拒绝与原季号分区；不能以 `--help` 或 Linux 通过代替这些验收。此前原生探针仍未签名、未运行；RemoteSigned 限制未解除，不提供绕过策略或改装载体的方法。

## 特别篇/字幕与目标分量的源码及冻结验收

共享字幕规划、名称分量验证和传统组合改名位于`anime_renamer.py`；`quality_upgrade.py`调用同一字幕/目标验证，`upgrade_review.py`导出对应待确认原因，`file_safety.py`继续提供同一不覆盖/WAL/回滚后端（Windows 已改用句柄绑定原语），未加入新运行模块/依赖，前述四模块构建输入与hidden-import配置不变；源码必须携带四文件，onefile用户不单独运行/分发内部模块，ffprobe仍为外部工具，不能把验证材料当运行依赖。

后续扩展回归/更严格发布验收仍应在全新合成沙盒分别验证：已有Specials的实际重命名与字幕；规范视频`_2`/`_3`清理和多语言字幕；任一字幕目标占用时视频不先改；设备名/尾点/大小写别名/越界拒绝；完整父子WAL的组合补偿、正常回滚及重复回滚。未知提交/损坏WAL不得自动补偿。不得用真实库、共享媒体路径或全局设置变更代替沙盒。

当前 Windows 发布版已通过上文「Windows 发布验收记录（2026-12-17）」中的 ConPTY TTY 菜单、CMD/Windows PowerShell 宿主检查、本地 NTFS 与 NFS/SMB 挂载合成目录经 EXE 的执行/回滚及重复回滚预览（确认提示输入 `y`，未用 `--yes`）。Linux F4 已通过 Linux 源码合成测试（见「Linux F4 适配与验证记录（2026-12-17）」）；SMB/NAS 多客户端并发写入、冻结持久 WAL 边界、更严格沙盒边界与旧未签名探针仍按本文限制说明，不因本轮验收而宣称全部实测。此前未签名探针的宿主策略阻断没有解除，也不以其他宿主/封装绕过。

## 内置字形兼容表的分发与验收

局部逐字表和折叠碰撞检查仍内置`anime_renamer.py`，`quality_upgrade.py`静态导入共享检查，`upgrade_review.py`导出原因；不新增运行模块、OpenCC/pip依赖、外部字典资源或CLI参数。四模块及现有hidden-import构建输入不变，不添加`--add-data`来捆绑测试数据。`testdata/traditional_mapping_pre_tc.txt`只是原表历史/回归夹具，不是源码运行或onefile用户所需文件；它不随本源码包提供。

冻结/发布验收还应继续以一次性合成目录核对`戀`、原始路径记录、转换碰撞留审及传统回退目录改名/回滚；本 Windows 发布版已通过上述 Windows 发布验收，但未把真实媒体库执行或全部极端边界列为实测；Linux F4 已在 Linux 源码支持范围内通过合成测试，其残余边界见「Linux F4 适配与验证记录（2026-12-17）」，既有权限/签名限制未解除，不以其他宿主或封装绕过。已知`乾/著/覆`语境局限及其他非协作/跨主机写者边界仍在，真实媒体执行仍建议先预览、审核清单并备份。

## 无参数菜单与四入口验收

同一个`anime_renamer.py`无参数时在TTY显示传统重命名/upgrade/取消菜单，带参数仍走原CLI；upgrade菜单仅构造既有参数列表，同进程调用`quality_upgrade.run_upgrade_cli`，执行确认仍为原共享门禁，无`--yes`自动注入。没有新增模块/资源/依赖/CLI开关，四源码/三个内部模块及现有hidden-import不变；必须保留`--console`，`--windowed`/无控制台启动不支持交互，不提供隐藏后台执行替代。缺质量模块时菜单upgrade导入失败而不是静默降级。

当前调用形式（不是要求现在运行）：
```bat
:: Windows CMD：带空格可执行路径加双引号
python anime_renamer.py
".\程序目录\anime_renamer.exe"
".\程序目录\anime_renamer.exe" upgrade --help
```
```powershell
# Windows PowerShell：& 调用带空格路径
python anime_renamer.py
& ".\程序目录\anime_renamer.exe"
& ".\程序目录\anime_renamer.exe" upgrade --help
```
Linux使用`python3 anime_renamer.py`或`python3 anime_renamer.py upgrade --help`，不是运行WindowsEXE。完整参数/合成路径例见CLI_USAGE；回滚仍用主入口`--rollback`。菜单必填来源/目标，无实际媒体默认路径；默认取消、默认预览，显式执行后再次确认。输入/输出任一重定向时无参数安全退出不消费输入，自动化用CLI；测试交互须真实附着控制台，隐藏管道不能冒充TTY覆盖。

标准流保留解释器/宿主选择的encoding及stdin行为，不设置PYTHONIOENCODING、不修改代码页；仅stdout/stderr不可编码字符采用`backslashreplace`可见转义。依据[PEP528](https://peps.python.org/pep-0528/)，Windows控制台的Unicode通道和重定向文件流不同；PowerShell可能再编码输出，不能保证任意宿主无乱码。源码已有Linux真实PTY及UTF-8/CP936文本包装流模拟，另有frozen元数据模拟；当前 Windows 发布版已另通过真实 CMD/Windows PowerShell 宿主帮助/非 TTY 检查与 ConPTY 伪控制台 TTY 菜单验收（见上文「Windows 发布验收记录（2026-12-17）」），但仍不是人工物理窗口视觉认证，也不保证任意 OEM/Windows Terminal 字体或宿主编码显示。

当前 Windows 发布版 EXE 已重建并完成上述 Windows 发布验收（含 ConPTY 脚本驱动 TTY 与 CMD/PowerShell 宿主检查）；Linux F4 已在 Linux 源码模式接入并通过合成测试（见「Linux F4 适配与验证记录（2026-12-17）」）。

## 单集目录预合并的冻结验收要求

原季号/字幕碰撞检查内置主脚本，只新增标准库stat使用，不新增运行模块、pip依赖、资源、CLI开关或hidden-import。四源码/三个内部模块及现有console构建命令不变；缺模块不得靠帮助成功判定部署完整。

后续合法Windows环境仍须分别验源码与实际EXE：原S01目录含S02文件、深层季号冲突/扫描拒绝、视频或字幕碰撞、大小写别名与跨扩展名同词干均在mkdir前整组留审；字幕先枚举与视频先枚举结果一致；正常非碰撞目录组合执行/回滚及重复回滚；被拒绝容器不能被后续处理/清理移动。只在一次性合成目录验证，不用真实库。

预检和共享WAL不是源句柄绑定或跨文件原子事务；Windows 句柄绑定与 Linux fd 绑定均已接入并通过各自合成验收，现有权限/签名限制仍未解除，不运行或改装被阻断探针。


## 本候选的退出码与资源扫描验收范围

仍以主入口`anime_renamer.py`打包，内部三模块及既有hidden-import/依赖不变；不增加运行脚本或新开关。传统run现在返回0/1/2并由CLI/交互菜单传播，缺失/非目录根或传统参数未给路径为2，记录的媒体操作失败为1；取消/EOF=0、Ctrl+C=130、upgrade既有契约不变。外部旧helper返回None仍按成功兼容，不把任意False/待确认当失败。

SP范围的逐入口表与例子见CLI_USAGE同名章节：upgrade根子目录与嵌套资源SP/SPS被排除，根自身叫SP不等于过滤根；传统重命名的资源跳过主要发生在作品的季度遍历，顶层作品候选/父容器搬动不是同一承诺。Specials/Season00与明确S00可走既有流程，文件名含SP/OVA/特别篇仍可能special_or_side留审。此次只说明和回归这些现有边界，未扩大扫描。冻结打包不得偷偷改变这些范围。

Windows 发布版已通过 CMD/PowerShell 宿主检查、ConPTY 伪控制台 TTY 与本地/Y/Z 合成执行回滚（见上文「Windows 发布验收记录（2026-12-17）」）；Linux/CP936 历史模拟不能替代这些实测；Linux F4 的验证范围与残余边界见「Linux F4 适配与验证记录（2026-12-17）」，签名/目录授权等边界仍按说明保留。

## 字幕别名与组级来源明细的发布验收

file_safety.py 的共享/WAL 契约不变（Windows 已接入句柄绑定），四模块源码及既有 hidden-import 要求不变。

Windows 发布验收已通过；Linux F4 支持范围、残余边界与既有权限/签名、跨主机写入等边界说明见「Linux F4 适配与验证记录（2026-12-17）」及文末说明
