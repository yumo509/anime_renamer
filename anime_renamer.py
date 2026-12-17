#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动漫批量重命名工具 v3.13.1 - 适配飞牛NAS / Plex / Emby / Jellyfin 刮削

版权声明 / Copyright:
  (c) 2026 yumo509. All rights reserved.
  作者: yumo509 <yumo509@foxmail.com>
  本脚本由 AI 辅助生成，经人工反复调试和验证。

免责声明 / Disclaimer:
  本脚本仅供个人学习、研究和合法使用。使用者应遵守当地法律法规，
  仅对合法获取的视频资源进行整理。作者不对因使用本脚本而产生的任何
  直接或间接损失承担责任，包括但不限于文件丢失、数据损坏、误重命名等。
  使用本脚本即表示您已阅读并同意以上条款。

功能：
  1. 从 TMDB / Bangumi 查询中文显示名（非完整简体或作品身份保证）
  2. 按 "动漫名 (年份)/Season N/动漫名 S0NE0M.ext" 标准格式重命名
  3. 支持预览模式（先看效果，确认后再执行）
  4. 自动识别季数和集数（支持罗马数字、多种命名格式）
  5. 支持常见视频格式：mkv, mp4, avi, mov, wmv, flv, webm, ts, m4v
  6. 支持代理访问（HTTP/HTTPS/SOCKS5）
  7. 支持单集文件夹智能合并
  8. 特别篇自动归类到 Season 00 文件夹（标准 S00E01 格式）
  9. 请求优化（重试机制、请求间隔、超时控制）
  10. 智能匹配校验，避免匹配错误（原名比对、多维度验证）
  11. 文件夹名可选带年份，减少同名匹配错误
  12. PV/OP/ED 等宣传视频自动识别
  13. 独立的 upgrade 命令：按集比对来源与目标库画质，可逆替换/补缺



v3.13.1 更新内容：
#### 自动化测试门禁与发布工程加固
- GitHub 仓库新增 tests/ 与 testdata/ 回归测试，并新增 .github/workflows/test.yml：push main、Pull Request 或手动触发时在 windows-latest 与 ubuntu-latest 上使用 Python 3.13.12 运行单元测试（测试只在临时目录使用合成夹具，不构建/发布 EXE，不触碰真实媒体）。
- constraints.txt 固定全部传递依赖版本；打包与测试工作流统一按 constraints.txt 安装并将 pip 固定 25.3；GitHub Actions 全部固定到完整 commit SHA；打包工作流顶层权限收窄为 contents: read，仅构建发布 job 需要 contents: write，保留 v* 标签/手动触发、构建后 EXE 冒烟、ZIP/Artifact/Release 流程。
- 运行逻辑与文件安全实现不变（file_safety.py、upgrade_review.py 与 v3.13.0 逐字节一致；quality_upgrade.py 仅模块文档字符串示例路径脱敏，可执行代码未改），版本号同步 v3.13.1、文档与工作流冒烟版本断言更新；文档/注释示例路径统一改为通用路径。

v3.13.0 更新内容：
#### Linux F4：fd 绑定改名、复制发布、回滚与 rmdir
- Linux 新增目录 fd 链 + 源/临时 fd 身份/哈希 + renameat2(RENAME_NOREPLACE) 前后读回，覆盖改名、副本临时文件发布、回滚/恢复反向改名、直接 rename_noreplace 与 rmdir_empty；结果不确定按失败关闭写 WAL 并停止人工审核；不写 Windows 专用原生身份字段，WAL 结果记录 native_rename_method='renameat2_noreplace'。
- 不支持 RENAME_NOREPLACE 的文件系统/内核（如 NFS 返回 EINVAL）明确拒绝、不回退普通 rename/link+unlink；Linux 残余边界：同父目录源 basename 最终瞬间替换/原地改写只能提交后检测停审，跨主机/非协作远程写者不在保证内。
- 已在 Ubuntu 24.04.1 LTS 本地 xfs/tmpfs 与 SMB/CIFS 合成环境验证；NFS 挂载仅预览、执行拒绝；Linux/Windows 全量合成测试 698 项（OK，skipped=18，含 13 项 Linux F4 测试）；Linux 源码 CLI 合成验收（确认提示输入 y，未用 --yes）覆盖传统执行/回滚与 upgrade 复制/回滚。
#### 发布工程加固与文档
- requirements.txt 固定 requests==2.34.2 与 pyinstaller==6.22.3，GitHub Actions 固定 Python 3.13.12 并增加打包后 EXE 冒烟（帮助、非 TTY 无参数、一次性合成 upgrade 默认预览与来源哈希不变，不执行媒体修改）。
- README/CLI_USAGE/PACKAGING_GUIDE/CHANGELOG 同步 v3.13.0、Linux F4 支持范围/残余边界与 NFS 策略；Windows 文件安全后端与 v3.12.11 验收记录保持兼容冻结。

v3.12.11 更新内容：
- 未发布 HOLD：同级目录续作标记不一致（含一边有一边无、季号集合不同）时，两侧目录均原地待确认，不改名、不移动文件、不改用对方标题。
- 未发布 HOLD：TMDB/Bangumi 双源季号/集数核对。auto 模式且两源都返回明确可比的季/集数据时，季号或集数不一致会在目录、根文件组及逐文件身份入口保持目标不变并标待确认（季数证据冲突）；缺少可比字段时不新增拦截。
- 未发布 HOLD：同词干 zip/rar/7z 附件跟随。传统视频字幕组合、预合并与季度合并，以及 upgrade 的复制、归档和回滚都会携带同名压缩包；压缩包（含字体包）只作附件，不作为有字幕证据。
- 未发布 HOLD：同集多版本优选调整。同编码双方码率已知且达到 2× 档差时先按码率决定；码率同档时字幕档优先于编码小差距；字幕档未知不再阻止码率档差、跨已知编码等明确证据比较，证据不足仍不自动判定。带受支持语言标签的外挂字幕计入有字幕证据/档位；文件名含 sample 的样片也参与身份冲突判断。
- 未发布 HOLD：少量疑难待确认清单（只记录）。传统重命名每次收尾在处理根目录内写入 difficult_review_<时间戳>.txt（与 rename_log.txt 同级）并摘录进 rename_log；无符合口径项时文件内容为「（本轮没有符合口径的少量疑难项）」。判断不确定的身份/合并类留审（续作标记不一致、篇章身份、作品匹配、作品容器、季数证据冲突等）按原因分组；括号内未知原因码含 identity/mismatch/container 且未被排除列表挡住时也会收录（如 conversion_identity_collision）。整夹待确认列出夹内视频及同名字幕/zip/rar/7z（字体包跟随列出但不作为有字幕证据）。明确较差版本、qB 未下完、系列目录续作规则留审、目录范围与单集身份待确认（整季打包类，数量大）、多集标记与 legacy_dependency_review 不列入。日志仅有文件名时在处理根下按唯一同名补全路径，找不到或同名不唯一则写明无法定位、不编造。单类视频数≤40 视为少量并写分析；超过标「反复出现」仍列出。无交互询问、不阻塞运行。不改落点与合并判断。不写死作品名或用户路径。
- 未发布 HOLD：可选的 qBittorrent 未下载完检查（既有行为，本条仅补记录）。仅在提供 --qb-url、环境变量 QB_URL 或脚本常量 QB_WEB_URL 时启用；未配置时跳过，不判断下载状态。启用后，qB 报告进度小于 1 的文件，或磁盘上存在 <文件名>.!qB 的对应文件，视为未下完：该视频及其同名字幕/zip/rar/7z 相关动作标 blocked_review，不改目标路径，执行时不搬移；包含该文件的文件夹搬移或同动作的其他文件一并留审。检查在续作零散归档之前执行。qB 连接失败时不中断，只保留磁盘 .!qB 信号。这些留审不列入少量疑难清单。未启用或未命中都不代表文件已下载完成。
- 未发布 HOLD：同级目录合并前比较双方续作标记（Ⅱ/II/贰/第N季/S2 等，沿用 sequel_season_marks）。标记不一致时不自动合并、不改用对方标题，源系列目录原地待确认；两边都无标记或标记相同则保持原同作品合并。目录名 _2/_3 冲突后缀不是续作标记。不写死作品名。
- 未发布 HOLD：预览 finish 在重建逻辑视图前，将依赖已非 planned 前置动作的 planned 动作（含间接依赖）标为 not_attempted_dependency，与执行时依赖未成功则跳过一致；不改目标路径，不用 reject 株连。典型场景：系列目录改名因续作路径留审后，依赖它的建季目录/并入/后续改名在预览不再显示 planned。状态改写不改变实体 final：重建逻辑视图时同样纳入这些动作，实体 final 仍按节点 logical 计算，与改写前预览一致。
- 未发布 HOLD：系列目录内续作已原地待确认后，若系列目录改名（如补年份）会改变这些文件的完整路径，则该目录改名也标 blocked_review；不经 reject 过宽株连。与此类续作无关的普通目录改名不受影响。
- 先处理高把握的自动归档：标准中文目录、明确集号、能对上目录别名的拉丁发行名、已验证的 OAD 正片归位与不覆盖 _2。拉丁文件名不能确认属于当前目录时，不再因“别名没加载成功”而默认留在该目录；仅在别名有把握对上库中已识别的另一部时改规划，否则待确认。检索命中当前目录名但文件名对不上已知别名时同样留审。不把具体英文片名写死。未放宽碰撞/整季打包/多集/篇章留审。仍为未发布 HOLD。
- 文件有明确正片季号时，不进入带 OAD/OVA/剧场版标记的目录；可归入已有正片目录。文件名检索到的作品与所在目录明显不是同一部时，不并进该目录（可归入库中已有对应系列，否则待确认）。季数证据冲突说明未按任一方自动改季号。未放宽碰撞/整季打包/多集/篇章留审。仍为未发布 HOLD。

- 交付前小修：传统run明确返回2（缺失/非目录根）、1（已记录媒体操作失败）、0（其余正常完成），CLI/交互传播；传统参数未给根为2，None返回的旧helper兼容。取消/EOF/130、upgrade、帮助与既有审核拒绝语义不改。
- 明确SP资源目录与Specials/Season00、文件名special_or_side的legacy/upgrade现有边界及根级摘要差异；不扩大扫描、不改编号/身份保护、不增加模块/参数。仅Linux合成复测，未发布3.12.11及F4/Windows/SMB/EXE门槛保留。
#### NAS-6 F4/F5：文件提交与持久日志（候选，待 Windows/EXE 验收）
- 传统改名/upgrade 共用 file_safety.py：内核级不覆盖改名；副本先写目标旁独占临时文件、校验后不覆盖发布。不支持的文件系统/跨卷改名拒绝，不用覆盖式退路；跨卷复制仍可经目标旁临时文件完成。
- 媒体/字幕操作前追加并 fsync 意图，完成后追加结果；日志或提交结果不确定时立即停止，不截断旧日志。冻结回退日志位于用户持久状态目录，拒绝 _MEIPASS；部分提交/截断日志只供人工审核，不猜成功或自动恢复。
- 回滚先核对文件身份/内容，再以相同不覆盖原语撤销；复制的新文件可逆搬入 rolled_back_new。缺所有权证据的旧日志仍可读取但只供审核，不盲目搬动当前文件；未知提交状态不自动补偿。
- 恢复会话在原始父WAL追加意图，关联并封存子日志；回滚及补偿（包括父记录修订）全部完成后才追加完成结果。每份父日志使用独占恢复门禁；不完整/损坏/缺失子日志或遗留门禁须人工审核，不自动清理。此门禁不排斥下载器等非协作写者。
- 归档绑定规划时的文件身份/时间戳与已有视频哈希，不把预检后出现的新目标接纳为原片。EIO/超时/断连即使来源路径看似未变也作为提交不确定停止；不新增Windows原生句柄适配，来源最终路径竞态仍未解决。
- 不新增 CLI 参数，不变更匹配/季数/作品审核。仅构造文件可执行/回滚测试；Linux通过不代表Windows、NAS文件系统、EXE或突然断电均已验证。


#### NAS-6 F2/F3：多集与篇章身份拒绝规则（后续候选，未发布）
- 共享保守预检识别 S01E01-E02、S01E01E02、明确短数字范围等多集证据，保留 multi_episode 待确认原因；不拆分、不取首/末集、不猜偏移。正常版本号、年份/日期、常见分辨率/编码/发布哈希及显式单集后的普通集标题不据此推为多集。
- upgrade 来源多集不进入确定单集索引；目标库存在多集待确认时，本系列新增/替换均留审，不能把未索引的多集文件当空集位。执行预检再次拒绝已识别多集的旧/手工构造条目。
- 传统入口在顺序编号、特别篇、散片归集、单集文件夹预合并、父/季度目录改名、字幕同步与后缀清理前保护多集；含该证据的源容器保持原状，目录预检读取失败不当作空目录。此名称预检不是原子文件系统绑定。
- 抽取到主入口的共享 named_part_identity 负证据用于旧 finder 与 upgrade：相近作品标题的第N部分/具名篇章不能被短标题或清理后的备用名覆盖。旧单集文件夹预合并保留原季号分区，显式篇章目录要求人工确认；相同完整篇章标题仍可匹配。未整体替换匹配算法，原有年份策略差异仍在。
- 不新增模块、依赖、CLI 参数或 Windows 原生后端；保留五条源头历史及完整归档。F4/F5 源路径竞态、Windows/SMB/EXE 与未签名探针门槛仍未关闭，Linux/模拟通过不构成可用于真实媒体的发布认证。

#### NAS-6 F6/F7/F8：特别篇执行、单一分量策略与字幕组合（后续候选，未发布）
- F6：分离预览与跨目录移动；已有Specials/Season 00执行会原地重命名视频及配套字幕，而非只打印。预览仍不改媒体，已有S00/多集/季号与篇章拒绝保护保留。
- F8：仅规范Season目录视频的冲突后缀参与清理；共享精确词干、常见语言/标记及其他视频归属检查，不碰任意文档/数字标题，不把版本/来源后缀当语言。组合目标冲突先留审，明确未提交的后续失败以既有父子WAL补偿；未知结果停止，不能宣称多文件原子性或整轮自动回退。
- F7：合并重复sanitize_filename，保留实际生效的下划线标点策略及安全名；拒绝空/点/设备/控制/尾点空格/过长分量，构造落点检查根内包含和大小写别名。清理后的名称不能成为合并授权，初始名称发生分量替换的证据不被同级目录名覆盖。upgrade也在规划和执行前验证目标，不仅修helper。
- 无新参数、模块或依赖；README/CLI_USAGE/PACKAGING_GUIDE只说明当前操作/分发/验收，历史集中在此处。未修改繁简表、交互菜单、Windows原生后端；F4竞态、Windows/SMB/EXE与签名限制仍开放，候选不得直接用于真实媒体执行。

#### NAS-6 字形表与受影响注释（后续候选，未发布）
- 按实际AST复核2076字面量条目/998键/451同值重复键，无冲突值；移除1078次冗余出现并保留原键首次顺序、611个identity项及25个当前逐字循环不会命中的多字符identity键。完整原字面量保存在testdata供历史/回归，非运行资源。
- 仅新增实证缺字`戀→恋`，得到999个唯一键；不修改其他旧键值、不启用短语/上下文转换或新依赖。保留`彊→疆`的既有Bâan兼容；`乾/著/覆`已知语境错误明确延期，不宣称完整繁简转换。
- 追踪比较键与传统clean_name输出路径，校正受影响注释/官方简体保证和8相对10“更严格”的错误说法（不改阈值）。转换相等不授予合并许可；多个合格物理目标、源单集基础名或拟生成落点的直接折叠碰撞留审，保留原始路径，不按首项/更近原样挑选。
- upgrade新系列仍沿用现名；现有年份/篇章/季号/S00/多集/碰撞/WAL保护保留。无新增CLI参数、运行模块或构建资源；F4竞态及Windows/SMB/EXE、权限/签名门槛未关闭。

#### NAS-6 无参数升级菜单与标准流（后续候选，未发布）
- 无参数TTY入口增加传统重命名/upgrade/取消选择；upgrade仅收集现有CLI参数并在同一进程调用共享解析/规划/执行与确认，不拼shell、不启动解释器、不自动传--yes。回滚仍用原主入口，不复制业务或WAL逻辑。
- 菜单默认取消、模式默认预览；来源/目标及传统媒体目录必填，不预填真实盘符。保留传统配置与默认值，执行最终确认改为明确y/yes；无效/EOF/Ctrl+C安全停止，无参数非TTY不消费输入、不启动操作。
- 标准流保留宿主encoding/stdin与PEP528行为，不设置PYTHONIOENCODING或代码页；stdout/stderr不可编码字符仅以backslashreplace可见转义。仅Linux源码/PTY、CP936文本流及frozen元数据模拟验证，不构成Windows控制台或EXE验证。
- 无新增CLI开关、运行模块、依赖或资源，四文件源码/既有hidden-import不变。F4普通非协作写者竞态及Windows/SMB/EXE、权限/签名门槛仍阻断发布；运行版本保持未发布3.12.11。

#### NAS-6 I1/I2：预合并原始季证据与字幕碰撞（后续候选，未发布）
- 单集目录组在mkdir/移动前递归检查原始视频与原系列/祖先季证据，扫描不可用或冲突整组留审，不采纳清理后身份；同次运行拒绝状态保护原容器及后续清理/改名入口。
- 在原字幕归属与拟合并名称空间检查视频/字幕碰撞、别名及新增/多重字幕归属，歧义组不开始；不再独立给媒体/字幕分配后缀。正常无碰撞组合复用既有bundle/WAL/补偿，非媒体文件原有后缀行为保留。
- 修正README旧“没有交互菜单”矛盾；无新参数、模块或依赖，latest5与归档不变。仅Linux合成验收，不宣称整组原子、完全繁简/身份或内容保证；F4竞态、Windows/SMB/EXE及权限/签名仍开放，版本保持未发布3.12.11。

v3.12.10 更新内容：
#### NAS-5 季数证据（不放宽作品身份）
- 支持有词元边界、正确英语后缀的 1st/2nd/3rd/4th…99th Season（含常见空白/点/下划线/短横分隔），文件名和系列内季度目录使用一致证据；年份/编码/单词子串不推成季数。
- 显式 SxxEyy、Season N、第N季/期、罗马季数与序数季数冲突，或出现可信但格式/范围不支持的序数标记，升级保持待确认并给专用原因码，不静默默认S01。集标题后的季数文字不当作新证据；系列根目录显式季号可补缺，冲突即待确认；cour不猜偏移。
- 只修季数，不转换绝对集数/季内集数，不确认作品内容/下载完成，不重定向主系列或衍生作；转生史莱姆日记两拼写的18项仍须身份审核。同轮/标点/多文件/失败探测/字幕与回滚保护保留。
- 传统改名在任何父目录改名/合并前做季数冲突预检，防止未知季数被顺序编号/目录缺省掩盖；目标库含显式季数冲突/不支持文件时，不能当空集位新增或替换。
- 源码/EXE分别验收；构建文档与现有工作流显式包含quality_upgrade和upgrade_review（当时的表述；现在的组成是主入口加三个内部模块，含后来加入的file_safety.py）；ffprobe外置，未新增CLI参数或资源依赖。
- 源脚本嵌入更新历史今后只保留最新5个版本；旧15段摘要逐字迁入 CHANGELOG_ARCHIVE.md，现有完整版本顺序/日期不改，不删功能注释/帮助。加入轻量完整性回归。

- NAS-5 F1补充：`无职转生 第二季/无职转生 - 01.mkv` 用根目录可靠季号得到S02E01；根/子季目录/文件显式冲突待确认，S00作为明确特别篇桶保留。序数修正若把旧同集候选拆成不同季，保持 `season_repartition_review`，不将旧质量待确认静默升为自动项；不改绝对/相对编号，不猜作品身份。


v3.12.9 更新内容：
#### NAS-3 身份防护（只收紧，不自动合并）
- 仅把“干净中文作品名 SxxEyy”作为文件标题证据；若与实际来源系列或目标系列不能按既有规则认作同一作品，新增/替换降为待确认，保留原计划及结构化证据，不重定向到猜测的作品。修复一家之主目录内小林家的龙女仆被新增为一家之主的问题。普通发布组/罗马字/编码标签/带集标题文件不据此猜作品身份；此规则不能验证内容。
- 多个拟新增目标仅完整标题年份/标点/空白不同，所有自动新增降为身份待确认。保留季度/篇章/副标题文字，不做模糊前缀合并，不选目录、不物理合并，即使集数互补也需人工核对。身份不确定不等于已证明同作品。
- 防护保留已知 cour 双向身份、相同词干且显式季数一致的“第二季/S02”写法，不增加系列自动匹配权限。
- 现有同轮/标点/多文件/年份等审核优先保留；新防护只降级自动新增/替换。审核导出追加 identity_evidence 与两个专用原因码，记录原动作/原理由及候选。


源脚本仅保留最新5次更新；完整历史见 CHANGELOG.md 与 CHANGELOG_ARCHIVE.md。

"""

import copy
import os
import re
import sys
import time
import json
import hashlib
import uuid
import shutil
import subprocess
import difflib
import requests
from pathlib import Path
from typing import Optional, Tuple, List, Dict

VERSION = "v3.13.1"


# ============== v2.3.1 跨平台兼容处理 ==============
import platform
import stat
import locale

# 1. Python3源码默认UTF-8；标准流编码由解释器/宿主选择

# 2. 保留宿主编码；仅脚本启动时配置不可表示字符的输出回退
def _configure_stdio(streams=None):
    """保留宿主编码与 PEP528 控制台行为；不可表示的输出字符改用转义。
    不修改代码页、stdin 编码或 PYTHONIOENCODING。被重定向的 CP936
    流保持 CP936；不可表示字符变成可见的 ASCII 转义。
    """
    for stream in (streams if streams is not None else (sys.stdout, sys.stderr)):
        try:
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="backslashreplace")
        except (AttributeError, OSError, ValueError):
            pass


# 3. 跨平台文件名非法字符清理
INVALID_FILENAME_CHARS = {
    'Windows': ['\\', '/', ':', '*', '?', '"', '<', '>', '|'],
    'Linux': ['/'],
    'Darwin': ['/', ':']
}
class NameConversionReview(ValueError):
    """不同的实际路径/计划名称在部分字形表下折叠成同名。"""


class UnsafeComponentError(ValueError):
    """不安全的目标路径分量，或有歧义的视频/字幕组合。"""


def validate_filename_component(name: str) -> str:
    reason = ""
    if not isinstance(name, str) or not name or name in {".", ".."} or not name.strip():
        reason = "empty/dot component"
    elif name != name.rstrip(" ."):
        reason = "trailing dot/space aliases another Windows name"
    elif any(ord(char) < 32 or ord(char) == 127 for char in name):
        reason = "control character"
    elif re.search(r'[<>:"/\\|?*]', name):
        reason = "path separator or Windows-reserved character"
    elif re.fullmatch(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".", 1)[0].rstrip(" ."), re.I):
        reason = "reserved Windows device name"
    else:
        try:
            if len(name.encode("utf-8")) > 255 or len(name.encode("utf-16-le")) // 2 > 255:
                reason = "component exceeds conservative portable length limit"
        except UnicodeError:
            reason = "invalid Unicode component"
    if reason:
        raise UnsafeComponentError(f"unsafe_component: {reason}: {name!r}")
    return name


def validate_destination(root: Path, destination: Path, *, source_context=None) -> Path:
    """同时检查词法包含与解析后的包含关系；这是预检，不是原子竞态防护。"""
    root, destination = Path(root).absolute(), Path(destination).absolute()
    try:
        relative = destination.relative_to(root)
    except ValueError:
        raise UnsafeComponentError(f"unsafe_component: destination outside processing root: {destination}")
    cursor = root
    for component in relative.parts:
        validate_filename_component(component)
        if (source_context.is_dir(cursor) if source_context is not None else cursor.is_dir()):
            try:
                peers = source_context.entries(cursor) if source_context is not None else list(cursor.iterdir())
            except OSError as exc:
                raise UnsafeComponentError(f"unsafe_component: 预检扫描失败: {cursor}: {exc}") from exc
            for peer in peers:
                if peer.name.casefold() == component.casefold() and peer.name != component:
                    raise UnsafeComponentError(f"unsafe_component_collision: portable case alias: {peer}")
        cursor = cursor / component
    try:
        observed = source_context.destination_locator(destination) if source_context is not None else destination
        observed.resolve().relative_to(root.resolve())
    except (ValueError, OSError, RuntimeError) as exc:
        raise UnsafeComponentError(f"unsafe_component: destination escapes resolved processing root: {destination}") from exc
    return destination


def sanitize_filename(filename: str) -> str:
    """保留既有的下划线替换策略；拒绝有歧义的不安全名称。

    早先被遮蔽的实现使用 '-' 加裁剪/回退；实际运行时使用 '_'。
    不要静默切换该策略，也不要折叠非法标题。
    """
    if (not isinstance(filename, str) or not filename or filename in {".", ".."}
            or filename != filename.rstrip(" .") or any(ord(c)<32 or ord(c)==127 for c in filename)
            or re.match(r"^(?:[A-Za-z]:|[/\\])", filename)
            or any(p in {".", ".."} for p in re.split(r"[/\\]", filename))):
        raise UnsafeComponentError(f"unsafe_component: unsafe title/path input: {filename!r}")
    return validate_filename_component(re.sub(r'[<>:"/\\|?*]', '_', filename))


def _review_unsafe_components(method):
    """报告不安全分量/字形折叠碰撞，不使用命名回退。"""
    from functools import wraps
    @wraps(method)
    def checked(self, *args, **kwargs):
        if self.recorder.halted:
            raise JournalError("recorder halted; no further media planning/mutation")
        context = getattr(self, "_legacy_context", None)
        previous = set(context.scope) if context is not None else None
        if context is not None and args:
            node = context.node(args[0])
            if node is not None:
                context.scope = set(node["roots"])
        try:
            return method(self, *args, **kwargs)
        except (UnsafeComponentError, NameConversionReview) as exc:
            self._record_review(args[0] if args else self.root_path, str(exc))
            return None
        finally:
            if context is not None:
                context.scope = previous
    return checked

# ==================================================

# ============== 文件操作记录与回滚 ==============

_SECRET_VALUES = set()
_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:api[_-]?key|access_token|token|password|secret|auth)=)([^&\s#]+)"
)

def _register_secret(value: str) -> None:
    """记住密钥，供后续日志/异常文本脱敏。"""
    if not value:
        return
    value = str(value).strip()
    if value and value != "你的TMDB_API_KEY":
        _SECRET_VALUES.add(value)


def _redact(text) -> str:
    """从日志/异常文本中移除 API Key 与查询参数中的密钥。"""
    if text is None:
        return ""
    text = str(text)
    text = _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", text)
    secrets = set(_SECRET_VALUES)
    env_key = (os.environ.get("TMDB_API_KEY") or "").strip()
    if env_key and env_key != "你的TMDB_API_KEY":
        secrets.add(env_key)
    try:
        if TMDB_API_KEY and TMDB_API_KEY != "你的TMDB_API_KEY":
            secrets.add(TMDB_API_KEY)
    except NameError:
        pass
    for secret in secrets:
        if secret and secret in text:
            text = text.replace(secret, "[REDACTED]")
    return text


def _pause_before_exit() -> None:
    """仅在交互式控制台等待回车；绝不阻塞管道或日志运行。"""
    try:
        stdin_tty = sys.stdin is not None and sys.stdin.isatty()
        stdout_tty = sys.stdout is not None and sys.stdout.isatty()
        if not stdin_tty or not stdout_tty:
            return
        input("\n按回车键退出...")
    except (EOFError, OSError, KeyboardInterrupt):
        return


def _iter_dir(path: Path) -> List[Path]:
    """列出目录；目录不存在时返回空列表（预览不会创建它）。"""
    try:
        path = Path(path)
        if not path.is_dir():
            return []
        return list(path.iterdir())
    except (FileNotFoundError, OSError):
        return []


def resolve_tmdb_key(explicit: str = "") -> str:
    """命令行 > 环境变量 > 脚本占位符。不打印密钥内容。"""
    key = ""
    if explicit and explicit != "你的TMDB_API_KEY":
        key = explicit
    else:
        env_key = (os.environ.get("TMDB_API_KEY") or "").strip()
        if env_key and env_key != "你的TMDB_API_KEY":
            key = env_key
        elif TMDB_API_KEY and TMDB_API_KEY != "你的TMDB_API_KEY":
            key = TMDB_API_KEY
    if key:
        _register_secret(key)
    return key


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """按块计算文件 SHA-256，供跨盘复制校验与回滚核对。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def unique_path(path: Path) -> Path:
    """若路径已存在，在词干后加 _2、_3…，绝不覆盖已有文件。"""
    path = Path(path)
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 2
    while True:
        candidate = parent / f"{stem}_{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


# 共享后端；兼容 API 仍保留在现有主入口模块中。
from file_safety import (SafeRecorder, JournalError, load_records, rollback_records,
                         persistent_journal_dir, journal_name, rename_noreplace, lexists, RecoverySession)


class FileOpRecorder(SafeRecorder):
    def __init__(self, dry_run=True, journal_path=None):
        super().__init__(dry_run, journal_path, hasher=lambda p: file_sha256(p), redact=_redact)


def load_ops_file(path):
    return load_records(path)


def recovery_session(parent, journal_path=None):
    return RecoverySession(parent, journal_path, lambda p: file_sha256(p), _redact)


def rollback_from_ops(ops, dry_run=True, journal_path=None, parent_journal=None, recovery_session=None):
    return rollback_records(ops, dry_run, lambda p: file_sha256(p), _redact, journal_path, parent_journal, recovery_session)


def run_rollback(log_path: str, dry_run: bool = True) -> int:
    ops = load_ops_file(Path(log_path))
    print("=" * 60)
    print(f"动漫批量重命名工具 {VERSION}")
    print(f"回滚日志: {log_path}")
    print(f"模式: {'预览' if dry_run else '执行'}")
    print("=" * 60)
    origin = getattr(ops, 'journal_path', None) or Path(log_path)
    if Path(origin).absolute() != Path(log_path).absolute():
        print(f"审核副本关联原始持久日志: {origin}")
    results = rollback_from_ops(ops, dry_run=dry_run, journal_path=Path(origin).parent / journal_name("rollback_ops"), parent_journal=origin)
    ok = sum(1 for _, st, _ in results if st in ("ok", "preview"))
    skipped = sum(1 for _, st, _ in results if st == "skip")
    errors = sum(1 for _, st, _ in results if st == "error")
    for rec, st, detail in results:
        kind = rec.get("kind") or rec.get("op")
        print(f"  [{st}] {kind}: {detail}")
    print("=" * 60)
    print(f"  成功/预览: {ok}  跳过: {skipped}  出错: {errors}")
    if dry_run:
        print("这是预览模式，没有实际修改任何文件。确认后请加上 --execute 执行回滚。")
    return 1 if errors or any(st == "review" for _, st, _ in results) else 0


# ============== 配置区域 ==============

# TMDB API Key - 请到 https://www.themoviedb.org/settings/api 申请
# 也可以使用公共 API Key（仅供测试，建议自己申请）
TMDB_API_KEY = "你的TMDB_API_KEY"

# TMDB API 基础地址
TMDB_BASE_URL = "https://api.themoviedb.org/3"

# Bangumi API 基础地址（国内动漫数据库，访问速度快，无需 API Key）
BANGUMI_BASE_URL = "https://api.bgm.tv"

# 支持的视频扩展名
VIDEO_EXTENSIONS = {'.mkv', '.mp4', '.avi', '.mov', '.wmv', '.flv', '.webm', '.ts', '.m4v'}

AUDIO_EXTENSIONS = {'.flac', '.mp3', '.wav', '.m4a', '.aac', '.ogg', '.wma', '.ape', '.tta', '.alac', '.dsf', '.dff', '.opus', '.aiff', '.aif'}

# 支持的字幕扩展名（视频重命名时同步改名）
SUBTITLE_EXTENSIONS = {'.ass', '.srt', '.sup', '.ssa', '.sub', '.vtt', '.pgs', '.smi', '.idx'}

# 语言设置
TMDB_LANGUAGE = "zh-CN"

# 是否识别简单数字结尾作为季数（如 "动漫名 2" 识别为第2季）
# 注意：开启后可能会有误判（如 "86 -不存在的战区-" 会被误判为第86季）
# 默认关闭，运行时可选择开启
RECOGNIZE_TRAILING_NUMBER_AS_SEASON = False

# 代理设置（留空表示不使用代理）
# 格式: "http://127.0.0.1:7890" 或 "socks5://127.0.0.1:7890"
PROXY = ""

# 请求间隔（秒），避免请求过快被封禁
REQUEST_DELAY = 0.3

# 重试次数
MAX_RETRIES = 3

# 请求超时时间（秒）
REQUEST_TIMEOUT = 30

# 元数据 HTTP 响应缓存（可选环境变量：ANIME_RENAMER_CACHE_DIR 指定目录，
# ANIME_RENAMER_CACHE_TTL 指定秒数，设为 0 关闭缓存）。
# 仅缓存成功响应；键为脱敏后的请求哈希，不保存 API Key、密码或请求参数原文。
METADATA_CACHE_TTL = 7 * 24 * 3600
_METADATA_SENSITIVE_PARAMS = {"api_key", "access_token", "token", "password", "secret"}


def metadata_cache_dir() -> Path:
    raw = (os.environ.get("ANIME_RENAMER_CACHE_DIR") or "").strip()
    if raw:
        p = Path(raw).expanduser()
        return p if p.is_absolute() else Path.cwd() / p
    if os.name == "nt":
        default = Path.home() / "AppData" / "Local"
        base = Path(os.environ.get("LOCALAPPDATA") or default)
        if not base.is_absolute():
            base = default
        return base / "anime_renamer" / "cache" / "metadata"
    default = Path.home() / ".cache"
    base = Path(os.environ.get("XDG_CACHE_HOME") or default)
    if not base.is_absolute():
        base = default
    return base / "anime_renamer" / "metadata"


def metadata_cache_ttl() -> int:
    raw = (os.environ.get("ANIME_RENAMER_CACHE_TTL") or "").strip()
    if not raw:
        return METADATA_CACHE_TTL
    try:
        return max(0, int(raw))
    except ValueError:
        return METADATA_CACHE_TTL


def _metadata_cache_key(scope: str, url: str, params) -> str:
    clean = {}
    for key, value in sorted((params or {}).items(), key=lambda kv: str(kv[0])):
        if str(key).lower() in _METADATA_SENSITIVE_PARAMS:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[str(key)] = value
        else:
            clean[str(key)] = str(value)
    payload = json.dumps({"s": scope, "u": str(url), "p": clean}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _metadata_cache_read(key: str, ttl: int):
    if ttl <= 0:
        return None
    try:
        path = metadata_cache_dir() / key[:2] / f"{key}.json"
        if not path.is_file():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return None
        ts = payload.get("ts")
        if not isinstance(ts, (int, float)) or (time.time() - ts) > ttl:
            return None
        return payload.get("data")
    except Exception:
        return None


def _metadata_cache_write(key: str, data, ttl: int) -> None:
    if ttl <= 0:
        return
    tmp = None
    try:
        folder = metadata_cache_dir() / key[:2]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{key}.json"
        tmp = folder / f"{key}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"ts": time.time(), "data": data}, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        try:
            if tmp is not None and tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def _cached_get_json(session, scope: str, url: str, params, memory_cache: dict):
    """带内存/磁盘缓存与原有重试行为的 JSON GET；返回副本避免调用方污染缓存。"""
    ttl = metadata_cache_ttl()
    key = _metadata_cache_key(scope, url, params)
    if ttl > 0:
        if key in memory_cache:
            return copy.deepcopy(memory_cache[key])
        cached = _metadata_cache_read(key, ttl)
        if cached is not None:
            memory_cache[key] = cached
            return copy.deepcopy(cached)
    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            data = response.json()
            if ttl > 0:
                memory_cache[key] = copy.deepcopy(data)
                _metadata_cache_write(key, memory_cache[key], ttl)
            return data
        except requests.exceptions.Timeout:
            if attempt < MAX_RETRIES - 1:
                print(f"    [!] 请求超时，正在重试 ({attempt + 1}/{MAX_RETRIES})...")
                time.sleep(2 ** attempt)
            else:
                raise
        except requests.exceptions.ConnectionError as e:
            if attempt < MAX_RETRIES - 1:
                print(f"    [!] 连接错误，正在重试 ({attempt + 1}/{MAX_RETRIES})...")
                time.sleep(2 ** attempt)
            else:
                raise
        except Exception as e:
            raise
    return None

# 数据源优先级：tmdb, bangumi, auto（先试 TMDB，失败再试 Bangumi）
# 建议：TMDB 是 Plex/Emby/Jellyfin/飞牛 默认刮削源，优先使用
DATA_SOURCE_PRIORITY = "tmdb"

# 是否启用单集文件夹智能合并
# 开启后，会自动识别同一系列的单集文件夹并合并
ENABLE_SINGLE_EPISODE_FOLDER_MERGE = True

# 特别篇命名格式：
#   "s00e01" - 标准格式，S00E01（推荐，兼容 Plex/Emby/Jellyfin/飞牛）
#   "sp"     - SP01 格式
SPECIAL_EPISODE_NAMING = "s00e01"

# 第0季（特别篇）文件夹名：
#   "Season 00" - 标准格式（推荐）
#   "Specials"   - 别名格式
SEASON_00_FOLDER_NAME = "Season 00"

# 文件夹名是否包含年份
# 开启后格式：动漫名 (年份)，如 "龙族 (2022)"
# 可以大幅减少同名作品匹配错误
INCLUDE_YEAR_IN_FOLDER = True

# 名称相似度阈值（0-1）
# 搜索结果与原名称相似度低于此值时，会警告或跳过
# 防止「龙族」匹配到「权力的游戏前传：龙族」这类错误
NAME_SIMILARITY_THRESHOLD = 0.3

# 短关键词最小长度
# 当搜索不到结果时，使用更短关键词搜索的最小长度
# 防止太短的关键词（如 "Made in"）匹配到完全不相关的结果
MIN_SHORT_KEYWORD_LENGTH = 10

# 原名相似度阈值（0-1）
# 比较搜索结果的原名（original_name）和用户文件名的原名
# 对于日文/罗马音名称，这是更准确的匹配校验方式
ORIGINAL_NAME_SIMILARITY_THRESHOLD = 0.4

# 是否启用低置信度结果警告
# 当匹配置信度低时，会明确标记，建议用户手动确认
ENABLE_LOW_CONFIDENCE_WARNING = True

# Bangumi 连续失败阈值
# 当 Bangumi 连续失败次数达到此值时，自动降级到 TMDB
BANGUMI_FAIL_THRESHOLD = 5

# TMDB/Bangumi 搜索结果中需要过滤的特别内容关键词
SPECIAL_CONTENT_KEYWORDS = [
    'OVA', 'OAD', 'OAV', '特别篇', '特別篇', '番外篇', '番外',
    '剧场版', '劇場版', '电影版', '電影版', 'Movie', 'Film',
    'SP', 'Special', 'Omake', 'Extra', 'Bonus',
    'Drama CD', '舞台剧', '舞台',
    '总集篇', '總集篇', '特典',
    'PV', 'CM', 'Preview',
]

# ======================================


def roman_to_int(roman: str) -> Optional[int]:
    """罗马数字转整数"""
    roman_numerals = {
        'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5,
        'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10,
        'XI': 11, 'XII': 12
    }
    return roman_numerals.get(roman.upper())


def calculate_similarity(str1: str, str2: str) -> float:
    """计算两个字符串的相似度（0-1）"""
    # 先转小写
    str1 = str1.lower()
    str2 = str2.lower()
    
    # 使用 difflib 计算相似度
    return difflib.SequenceMatcher(None, str1, str2).ratio()


# 部分旧版单字兼容表，不是语言学权威。
# 同值重复项按首次出现顺序去重；原始字面量保存在
# testdata/traditional_mapping_pre_tc.txt（仅测试/历史用，不是运行资源）。
# 保留 identity 项和 25 个不会命中的多字符键，以兼容字典 API。
TRADITIONAL_TO_SIMPLIFIED = {
    '徹': '彻', '龍': '龙', '鳳': '凤', '族': '族', '書': '书', '畫': '画',
    '從': '从', '邊': '边', '領': '领', '開': '开', '麵': '面', '騎': '骑',
    '來': '来', '時': '时', '說': '说', '國': '国', '會': '会', '對': '对',
    '發': '发', '經': '经', '線': '线', '點': '点', '電': '电', '腦': '脑',
    '學': '学', '習': '习', '體': '体', '個': '个', '為': '为', '無': '无',
    '與': '与', '興': '兴', '產': '产', '業': '业', '關': '关', '門': '门',
    '間': '间', '聞': '闻', '見': '见', '讀': '读', '寫': '写', '話': '话',
    '語': '语', '文': '文', '這': '这', '那': '那', '哪': '哪', '裡': '里',
    '後': '后', '前': '前', '現': '现', '在': '在', '將': '将', '要': '要',
    '過': '过', '去': '去', '進': '进', '出': '出', '回': '回', '起': '起',
    '走': '走', '跑': '跑', '跳': '跳', '吃': '吃', '喝': '喝', '玩': '玩',
    '樂': '乐', '喜': '喜', '歡': '欢', '愛': '爱', '恨': '恨', '想': '想',
    '念': '念', '思': '思', '考': '考', '知': '知', '道': '道', '認': '认',
    '識': '识', '記': '记', '憶': '忆', '忘': '忘', '得': '得', '到': '到',
    '夜': '夜', '歌': '歌', '聲': '声', '音': '音', '劇': '剧', '場': '场',
    '版': '版', '權': '权', '限': '限', '製': '制', '作': '作', '行': '行',
    '播': '播', '放': '放', '映': '映', '質': '质', '量': '量', '數': '数',
    '字': '字', '節': '节', '集': '集', '季': '季', '章': '章', '篇': '篇',
    '部': '部', '卷': '卷', '冊': '册', '頁': '页', '張': '张', '片': '片',
    '長': '长', '短': '短', '大': '大', '小': '小', '多': '多', '少': '少',
    '高': '高', '低': '低', '快': '快', '慢': '慢', '新': '新', '舊': '旧',
    '好': '好', '壞': '坏', '美': '美', '醜': '丑', '善': '善', '惡': '恶',
    '真': '真', '假': '假', '強': '强', '彊': '疆', '弱': '弱', '輕': '轻',
    '重': '重', '硬': '硬', '軟': '软', '冷': '冷', '熱': '热', '溫': '温',
    '涼': '凉', '凍': '冻', '冰': '冰', '火': '火', '水': '水', '風': '风',
    '雲': '云', '雨': '雨', '雪': '雪', '雷': '雷', '光': '光', '影': '影',
    '色': '色', '彩': '彩', '黑': '黑', '白': '白', '紅': '红', '黃': '黄',
    '藍': '蓝', '綠': '绿', '紫': '紫', '灰': '灰', '棕': '棕', '粉': '粉',
    '橙': '橙', '天': '天', '地': '地', '山': '山', '河': '河', '海': '海',
    '湖': '湖', '江': '江', '樹': '树', '木': '木', '花': '花', '草': '草',
    '鳥': '鸟', '獸': '兽', '蟲': '虫', '魚': '鱼', '貝': '贝', '蝦': '虾',
    '蟹': '蟹', '馬': '马', '牛': '牛', '羊': '羊', '豬': '猪', '狗': '狗',
    '貓': '猫', '雞': '鸡', '鴨': '鸭', '鵝': '鹅', '面': '面', '外': '外',
    '內': '内', '中': '中', '上': '上', '下': '下', '左': '左', '右': '右',
    '東': '东', '西': '西', '南': '南', '北': '北', '頭': '头', '尾': '尾',
    '手': '手', '腳': '脚', '身': '身', '心': '心', '眼': '眼', '耳': '耳',
    '鼻': '鼻', '口': '口', '舌': '舌', '牙': '牙', '齒': '齿', '髮': '发',
    '眉': '眉', '鬍': '胡', '須': '须', '臉': '脸', '頸': '颈', '胸': '胸',
    '背': '背', '腰': '腰', '肚': '肚', '腿': '腿', '臂': '臂', '指': '指',
    '甲': '甲', '骨': '骨', '肉': '肉', '血': '血', '汗': '汗', '淚': '泪',
    '尿': '尿', '便': '便', '屁': '屁', '夢': '梦', '睡': '睡', '眠': '眠',
    '醒': '醒', '吞': '吞', '咽': '咽', '吐': '吐', '咳': '咳', '嗽': '嗽',
    '喘': '喘', '氣': '气', '息': '息', '呼吸': '呼吸', '喊': '喊', '叫': '叫',
    '哭': '哭', '笑': '笑', '怒': '怒', '罵': '骂', '打': '打', '殺': '杀',
    '死': '死', '活': '活', '生': '生', '病': '病', '痛': '痛', '傷': '伤',
    '醫': '医', '藥': '药', '治': '治', '療': '疗', '錢': '钱', '財': '财',
    '寶': '宝', '金': '金', '銀': '银', '銅': '铜', '鐵': '铁', '鋼': '钢',
    '鋁': '铝', '鉛': '铅', '鋅': '锌', '錫': '锡', '鎳': '镍', '鉻': '铬',
    '車': '车', '輪': '轮', '船': '船', '飛': '飞', '機': '机', '槍': '枪',
    '炮': '炮', '彈': '弹', '炸': '炸', '弓': '弓', '箭': '箭', '刀': '刀',
    '劍': '剑', '矛': '矛', '盾': '盾', '盔': '盔', '鎧': '铠', '戰': '战',
    '爭': '争', '軍': '军', '兵': '兵', '帥': '帅', '校': '校', '尉': '尉',
    '士': '士', '敵': '敌', '友': '友', '我': '我', '你': '你', '他': '他',
    '她': '她', '它': '它', '們': '们', '誰': '谁', '什': '什', '麼': '么',
    '怎': '怎', '樣': '样', '幾': '几', '許': '许', '每': '每', '各': '各',
    '別': '别', '另': '另', '其': '其', '餘': '余', '之': '之', '的': '的',
    '了': '了', '嗎': '吗', '呢': '呢', '吧': '吧', '啊': '啊', '呀': '呀',
    '哦': '哦', '嗯': '嗯', '唉': '唉', '哎': '哎', '喲': '哟', '啦': '啦',
    '囉': '啰', '嘛': '嘛', '也': '也', '還': '还', '又': '又', '再': '再',
    '才': '才', '就': '就', '都': '都', '全': '全', '總': '总', '共': '共',
    '只': '只', '僅': '仅', '單': '单', '獨': '独', '雙': '双', '兩': '两',
    '二': '二', '三': '三', '四': '四', '五': '五', '六': '六', '七': '七',
    '八': '八', '九': '九', '十': '十', '百': '百', '千': '千', '萬': '万',
    '億': '亿', '零': '零', '第': '第', '號': '号', '碼': '码', '一': '一',
    '旁': '旁', '角': '角', '落': '落', '處': '处', '所': '所', '方': '方',
    '區': '区', '域': '域', '家': '家', '鄉': '乡', '村': '村', '鎮': '镇',
    '縣': '县', '市': '市', '省': '省', '州': '州', '街': '街', '路': '路',
    '巷': '巷', '弄': '弄', '樓': '楼', '層': '层', '室': '室', '房': '房',
    '屋': '屋', '窗': '窗', '牆': '墙', '壁': '壁', '頂': '顶', '底': '底',
    '板': '板', '磚': '砖', '瓦': '瓦', '石': '石', '沙': '沙', '泥': '泥',
    '土': '土', '塵': '尘', '煙': '烟', '霧': '雾', '空': '空', '太': '太',
    '陽': '阳', '月': '月', '星': '星', '辰': '辰', '日': '日', '晝': '昼',
    '晚': '晚', '朝': '朝', '暮': '暮', '晨': '晨', '昏': '昏', '曉': '晓',
    '暗': '暗', '明': '明', '亮': '亮', '陰': '阴', '晴': '晴', '霜': '霜',
    '露': '露', '雹': '雹', '閃': '闪', '颱': '台', '颶': '飓', '暴': '暴',
    '洪': '洪', '災': '灾', '難': '难', '禍': '祸', '福': '福', '吉': '吉',
    '凶': '凶', '險': '险', '危': '危', '安': '安', '穩': '稳', '定': '定',
    '動': '动', '靜': '静', '止': '止', '停': '停', '留': '留', '住': '住',
    '居': '居', '游': '游', '泳': '泳', '爬': '爬', '立': '立', '站': '站',
    '坐': '坐', '臥': '卧', '躺': '躺', '覺': '觉', '看': '看', '望': '望',
    '觀': '观', '察': '察', '聽': '听', '嚐': '尝', '嘗': '尝', '嗅': '嗅',
    '摸': '摸', '觸': '触', '碰': '碰', '撞': '撞', '擊': '击', '敲': '敲',
    '拍': '拍', '推': '推', '拉': '拉', '提': '提', '舉': '举', '投': '投',
    '扔': '扔', '丟': '丢', '撿': '捡', '拾': '拾', '抓': '抓', '握': '握',
    '拿': '拿', '置': '置', '擺': '摆', '設': '设', '計': '计', '算': '算',
    '加': '加', '減': '减', '乘': '乘', '除': '除', '等': '等', '於': '于',
    '是': '是', '非': '非', '不': '不', '否': '否', '錯': '错', '有': '有',
    '沒': '没', '實': '实', '虛': '虚', '滿': '满', '粗': '粗', '細': '细',
    '寬': '宽', '窄': '窄', '厚': '厚', '薄': '薄', '深': '深', '淺': '浅',
    '急': '急', '緩': '缓', '遲': '迟', '早': '早', '先': '先', '老': '老',
    '年': '年', '歲': '岁', '分': '分', '秒': '秒', '鐘': '钟', '錶': '表',
    '候': '候', '春': '春', '夏': '夏', '秋': '秋', '冬': '冬', '暖': '暖',
    '寒': '寒', '暑': '暑', '度': '度', '濕': '湿', '乾': '干', '燥': '燥',
    '潮': '潮', '虹': '虹', '霞': '霞', '芒': '芒', '照': '照', '射': '射',
    '反': '反', '折': '折', '吸': '吸', '收': '收', '散': '散', '傳': '传',
    '遞': '递', '送': '送', '達': '达', '轉': '转', '彎': '弯', '曲': '曲',
    '直': '直', '橫': '横', '豎': '竖', '斜': '斜', '正': '正', '歪': '歪',
    '倒': '倒', '床': '床', '穿': '穿', '戴': '戴', '脫': '脱', '衣': '衣',
    '服': '服', '褲': '裤', '裙': '裙', '鞋': '鞋', '襪': '袜', '帽': '帽',
    '子': '子', '巾': '巾', '帶': '带', '袖': '袖', '袋': '袋', '包': '包',
    '裹': '裹', '裝': '装', '飾': '饰', '品': '品', '物': '物', '件': '件',
    '隻': '只', '條': '条', '根': '根', '支': '支', '塊': '块', '團': '团',
    '堆': '堆', '群': '群', '批': '批', '組': '组', '隊': '队', '班': '班',
    '排': '排', '連': '连', '營': '营', '師': '师', '旅': '旅', '官': '官',
    '民': '民', '人': '人', '男': '男', '女': '女', '孩': '孩', '童': '童',
    '兒': '儿', '嬰': '婴', '幼': '幼', '爺': '爷', '奶': '奶', '父': '父',
    '母': '母', '爸': '爸', '媽': '妈', '爹': '爹', '娘': '娘', '兄': '兄',
    '弟': '弟', '姐': '姐', '妹': '妹', '哥': '哥', '姊': '姊', '叔': '叔',
    '伯': '伯', '舅': '舅', '姑': '姑', '姨': '姨', '嬸': '婶', '嫂': '嫂',
    '媳': '媳', '婦': '妇', '夫': '夫', '妻': '妻', '孫': '孙', '祖': '祖',
    '輩': '辈', '代': '代', '世': '世', '親': '亲', '戚': '戚', '朋': '朋',
    '伴': '伴', '侶': '侣', '情': '情', '感': '感', '意': '意', '懷': '怀',
    '牽': '牵', '掛': '挂', '擔': '担', '憂': '忧', '慮': '虑', '愁': '愁',
    '苦': '苦', '悲': '悲', '哀': '哀', '悅': '悦', '愉': '愉', '舒': '舒',
    '暢': '畅', '通': '通', '順': '顺', '利': '利', '運': '运', '幸': '幸',
    '祥': '祥', '如': '如', '願': '愿', '理': '理', '志': '志', '向': '向',
    '目': '目', '標': '标', '劃': '划', '策': '策', '略': '略', '術': '术',
    '法': '法', '辦': '办', '做': '做', '踐': '践', '執': '执', '完': '完',
    '成': '成', '功': '功', '敗': '败', '失': '失', '勝': '胜', '贏': '赢',
    '輸': '输', '獲': '获', '取': '取', '給': '给', '予': '予', '贈': '赠',
    '受': '受', '接': '接', '納': '纳', '拒': '拒', '絕': '绝', '斷': '断',
    '續': '续', '繼': '继', '結': '结', '束': '束', '畢': '毕', '果': '果',
    '最': '最', '終': '终', '始': '始', '初': '初', '以': '以', '當': '当',
    '即': '即', '刻': '刻', '趕': '赶', '緊': '紧', '忙': '忙', '匆': '匆',
    '慌': '慌', '平': '平', '謹': '谨', '慎': '慎', '注': '注', '神': '神',
    '警': '警', '惕': '惕', '戒': '戒', '備': '备', '防': '防', '範': '范',
    '護': '护', '保': '保', '守': '守', '衛': '卫', '禦': '御', '抵': '抵',
    '抗': '抗', '鬥': '斗', '競': '竞', '比': '比', '賽': '赛', '技': '技',
    '選': '选', '拔': '拔', '挑': '挑', '擇': '择', '票': '票', '決': '决',
    '判': '判', '裁': '裁', '審': '审', '案': '案', '事': '事', '問': '问',
    '題': '题', '答': '答', '應': '应', '解': '解', '覆': '复', '疑': '疑',
    '相': '相', '信': '信', '任': '任', '賴': '赖', '猜': '猜', '測': '测',
    '估': '估', '衡': '衡', '稱': '称', '積': '积', '容': '容', '密': '密',
    '速': '速', '壓': '压', '力': '力', '率': '率', '效': '效', '例': '例',
    '倍': '倍', '合': '合', '同': '同', '似': '似', '類': '类', '像': '像',
    '若': '若', '因': '因', '此': '此', '故': '故', '而': '而', '且': '且',
    '並': '并', '況': '况', '何': '何', '更': '更', '用': '用', '但': '但',
    '可': '可', '然': '然', '卻': '却', '著': '着', '隨': '随', '序': '序',
    '次': '次', '依': '依', '按': '按', '據': '据', '般': '般', '常': '常',
    '基': '基', '本': '本', '原': '原', '則': '则', '際': '际', '表': '表',
    '名': '名', '義': '义', '論': '论', '示': '示', '顯': '显', '證': '证',
    '闡': '阐', '釋': '释', '講': '讲', '註': '注', '翻': '翻', '譯': '译',
    '英': '英', '言': '言', '詞': '词', '句': '句', '段': '段', '籍': '籍',
    '紙': '纸', '筆': '笔', '墨': '墨', '硯': '砚', '跡': '迹', '圖': '图',
    '視': '视', '頻': '频', '戲': '戏', '漫': '漫', '卡': '卡', '元': '元',
    '遊': '游', '器': '器', '唱': '唱', '舞': '舞', '蹈': '蹈', '藝': '艺',
    '演': '演', '員': '员', '導': '导', '編': '编', '監': '监', '剪': '剪',
    '輯': '辑', '錄': '录', '攝': '摄', '燈': '灯', '化': '化', '妝': '妆',
    '具': '具', '景': '景', '佈': '布', '特': '特', '期': '期', '調': '调',
    '配': '配', '幕': '幕', '軸': '轴', '制': '制', '格': '格', '式': '式',
    '辨': '辨', '幀': '帧', '軌': '轨', '附': '附', '種': '种', '縮': '缩',
    '刮': '刮', '削': '削', '媒': '媒', '務': '务', '命': '命', '夾': '夹',
    '系': '系', '統': '统', '徑': '径', '位': '位', '儲': '储', '存': '存',
    '盤': '盘', '固': '固', '態': '态', '械': '械', '網': '网', '絡': '络',
    '享': '享', '磁': '磁', '碟': '碟', '陣': '阵', '列': '列', 'RAID': 'RAID',
    '份': '份', '援': '援', '鏡': '镜', '增': '增', '差': '差', '異': '异',
    '步': '步', '自': '自', '某': '某', '檔': '档', '管': '管', '資': '资',
    '源': '源', '瀏': '浏', '覽': '览', '訪': '访', '控': '控', '端': '端',
    '隱': '隐', '藏': '藏', '協': '协', '議': '议', 'SMB': 'SMB', 'CIFS': 'CIFS',
    'NFS': 'NFS', 'FTP': 'FTP', 'SFTP': 'SFTP', 'WebDAV': 'WebDAV', 'DLNA': 'DLNA', 'UPnP': 'UPnP',
    'Plex': 'Plex', 'Emby': 'Emby', 'Jellyfin': 'Jellyfin', '匹': '匹', '準': '准', '確': '确',
    '誤': '误', '智': '智', '能': '能', '清': '清', '垃': '垃', '圾': '圾',
    '符': '符', '布': '布', 'v2': 'v2', 'v3': 'v3', 'PV': 'PV', 'OP': 'OP',
    'ED': 'ED', 'SP': 'SP', 'OVA': 'OVA', 'OAD': 'OAD', 'NC': 'NC', 'NCOP': 'NCOP',
    'NCED': 'NCED', 'CM': 'CM', '預': '预', '告': '告', '絮': '絮', '刪': '删',
    'C': 'C', '評': '评', '簡': '简', '繁': '繁', '羅': '罗', '港': '港',
    '台': '台', '陸': '陆', '戀': '恋',
}


def traditional_to_simplified(text: str) -> str:
    """Single-pass partial character compatibility, NOT complete Traditional conversion.

    Not context/phrase aware: legacy 乾/著/覆 can be linguistically wrong; 彊→疆
    is an existing Baan compatibility, not general variant-character permission.
    Multi-character dictionary keys are inert. Used by comparison AND clean_name
    output paths: equal converted text never proves work/episode identity.
    """
    result = []
    for char in text:
        result.append(TRADITIONAL_TO_SIMPLIFIED.get(char, char))
    return ''.join(result)


def name_conversion_collision_issue(entries, focus=None):
    """拒绝被该字形表折叠成同名的不同拼写/位置，不处理模糊标题匹配。

    entries=(原始标签/路径, 原始显示名)；在审核记录中保留两者的原始值。
    不剥离年份/篇章，也不据此确认单一候选的作品身份。
    """
    groups = {}
    focus_key = traditional_to_simplified(focus) if focus is not None else None
    for label, original in entries:
        key = traditional_to_simplified(original)
        if not key or (focus_key is not None and key != focus_key):
            continue
        group = groups.setdefault(key, {})
        group[str(label)] = original
    conflicts = [group for group in groups.values() if len(group) > 1 and len(set(group.values())) > 1]
    if conflicts:
        labels = sorted({label for group in conflicts for label in group})
        return "字形转换后名称碰撞（conversion_identity_collision），不能据此合并/选择目标: " + "、".join(labels)
    return ""


# 半角或全角括号中的 19xx/20xx，例如 Title (2023) / Title（2023）
YEAR_PAREN_RE = re.compile(r"[\(\uff08](19\d{2}|20\d{2})[\)\uff09]")
YEAR_PAREN_STRIP_RE = re.compile(r"\s*[\(\uff08](?:19|20)\d{2}[\)\uff09]")
CANONICAL_FOLDER_RE = re.compile(
    r"^(?P<title>.+?)\s*[\(\uff08](?P<year>19\d{2}|20\d{2})[\)\uff09](?P<suffix>(?:_\d+|\s+\d{1,2}))?$"
)
CONFLICT_SUFFIX_RE = re.compile(r"(?:_\d+|\s+\d{1,2})$")
SPINOFF_MARKER_RE = re.compile(
    r"(外传|外傳|剧场版|劇場版|映画|电影版|OVA|OAD|领主的养女|領主的養女)"
)

ASSET_FOLDER_NAMES = {
    "fonts", "font", "extra", "extras", "bonus", "bonuses",
    "scans", "scan", "cds", "cd", "credits", "menu", "menus",
    "ncop", "nced", "pv", "cm", "iv", "sps", "sp", "artwork",
    "jacket", "jackets", "graphics", "bc", "intermission",
    "trailers", "trailer", "booklet", "booklets", "samples", "sample",
    "nfo", "info", "advert", "adverts", "promo", "promos", "ads",
    "commentary", "commentaries", "interview", "interviews",
}

ANTHOLOGY_TITLE_RE = re.compile(
    r"(动画系列|動畫系列|剧场动画系列|劇場動畫系列|pok[eé]toon|anthology)",
    re.I,
)


def split_conflict_suffix(name: str):
    """拆出冲突后缀：`_1`/`_2` 或末尾空格加 1～2 位数字（如「(2026) 1」「标题 1」）。"""
    text = (name or "").strip()
    if not text:
        return text, ""
    match = CANONICAL_FOLDER_RE.fullmatch(text)
    if match:
        suffix = match.group("suffix") or ""
        core = text[: len(text) - len(suffix)].rstrip() if suffix else text
        return core, suffix
    m = CONFLICT_SUFFIX_RE.search(text)
    if not m:
        return text, ""
    core = text[: m.start()].rstrip()
    if not core:
        return text, ""
    return core, m.group(0)


def strip_conflict_suffix(name: str) -> str:
    """去掉目标冲突留下的 _1/_2 或「 1」「 2」后缀。"""
    return split_conflict_suffix(name)[0]


def strip_season_token(name: str) -> str:
    """去掉标题里的「第N季 / Sxx」，避免把季数写进作品名。"""
    text = re.sub(r"\s*第[一二三四五六七八九十\d]+\s*季\s*", " ", name or "")
    text = re.sub(r"\s*\bS(?:eason)?\s*\d{1,2}\b\s*", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def parse_canonical_folder(name: str):
    """解析「中文名 (年份)」或带冲突后缀的「中文名 (年份)_1 / (年份) 1」。返回 (title, year, suffix) 或 None。"""
    if not name:
        return None
    match = CANONICAL_FOLDER_RE.fullmatch(name.strip())
    if not match:
        return None
    title = match.group("title").strip()
    if not title:
        return None
    return title, int(match.group("year")), match.group("suffix") or ""


def cjk_chars(text: str) -> str:
    return "".join(re.findall(r"[\u4e00-\u9fff]", text or ""))


def extract_year_from_folder_name(name: str):
    """从目录名中提取年份，兼容半角/全角括号及「Title (2023)_1」「Title（2023） 1」。"""
    parsed = parse_canonical_folder(name or "")
    if parsed:
        return parsed[1]
    core = strip_conflict_suffix(name or "")
    parsed = parse_canonical_folder(core)
    if parsed:
        return parsed[1]
    match = YEAR_PAREN_RE.search(name or "")
    return int(match.group(1)) if match else None


def strip_year_parens(text: str) -> str:
    """去掉标题中半角或全角括号年份，例如 (2023) / （2023）。"""
    return YEAR_PAREN_STRIP_RE.sub(" ", text or "")


def is_leftover_suffixed_name(name: str) -> bool:
    return bool(split_conflict_suffix(name)[1])


def is_distinct_side_work(name_a: str, name_b: str) -> bool:
    """一部带外传/剧场版/领主的养女等标记，另一部没有时，视为不能直接并进同一目录。"""
    def markers(text: str):
        return set(SPINOFF_MARKER_RE.findall(traditional_to_simplified(text or "")))
    left, right = markers(name_a), markers(name_b)
    return bool(left - right) or bool(right - left)


def is_canonical_named_folder(name: str) -> bool:
    """已经是带年份的中文标准目录名（允许残留 _N 或「 1」后缀）。"""
    parsed = parse_canonical_folder(name)
    if not parsed:
        return False
    return len(cjk_chars(parsed[0])) >= 2


def is_clean_chinese_title(name: str) -> bool:
    """看起来已经是干净的中文标题（不是发布组打包名）。"""
    if not name or "[" in name or "]" in name:
        return False
    parsed = parse_canonical_folder(name)
    core = parsed[0] if parsed else strip_conflict_suffix(name)
    core = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", core).strip()
    if re.search(r"(1080p|720p|2160p|web-?rip|web-?dl|bdrip|hevc|x264|x265)", core, re.I):
        return False
    return len(cjk_chars(core)) >= 3


def normalize_title_for_compare(name: str) -> str:
    """有损启发式比较键：折叠部分字形、年份/季号/标点。

    不是生成的显示名，也不证明作品/集身份；保留原始值。
    """
    text = traditional_to_simplified(name or "")
    text = strip_conflict_suffix(text)
    text = strip_year_parens(text)
    text = re.sub(r"(?:19|20)\d{2}", " ", text)
    text = re.sub(r"第[一二三四五六七八九十\d]+\s*季", " ", text)
    text = re.sub(r"\bS(?:eason)?\s*\d{1,2}\b", " ", text, flags=re.I)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip().lower()


def similarity_for_match(query: str, candidate: str) -> float:
    """比较有损比较键；相似度阈值不能确立作品身份。"""
    left = normalize_title_for_compare(query)
    right = normalize_title_for_compare(candidate)
    if not left or not right:
        return 0.0
    return calculate_similarity(left, right)


def titles_are_same_work(name_a: str, name_b: str) -> bool:
    """旧版启发式关系判断，不证明是同一作品，也不授予合并许可。"""
    if not name_a or not name_b:
        return False
    left = normalize_title_for_compare(name_a)
    right = normalize_title_for_compare(name_b)
    if not left or not right:
        return False
    if left == right:
        return True
    cjk_a, cjk_b = cjk_chars(left), cjk_chars(right)
    if cjk_a and cjk_b:
        if cjk_a == cjk_b or "".join(sorted(cjk_a)) == "".join(sorted(cjk_b)):
            if len(cjk_a) >= 3:
                return True
        if len(cjk_a) >= 3 and cjk_a in cjk_b:
            return True
        if len(cjk_b) >= 3 and cjk_b in cjk_a:
            return True
        inter = len(set(cjk_a) & set(cjk_b))
        # 两边都要大部分重合，避免「异世界悠闲农家」因共同前缀并进另一部「异世界悠闲…」
        set_a, set_b = set(cjk_a), set(cjk_b)
        if (
            len(set_a) >= 4
            and len(set_b) >= 4
            and inter >= 4
            and inter / len(set_a) >= 0.7
            and inter / len(set_b) >= 0.7
        ):
            return True
    ratio = calculate_similarity(left, right)
    if ratio >= 0.72:
        if not cjk_a or not cjk_b or len(set(cjk_a) & set(cjk_b)) >= 3:
            return True
    return False


def is_anthology_title(name: str) -> bool:
    return bool(name and ANTHOLOGY_TITLE_RE.search(name))


def is_asset_folder_name(name: str) -> bool:
    """字体、扫图、特典等非季度资源目录。"""
    if not name:
        return False
    core = re.sub(r"[_\-]+", " ", name).strip().lower()
    if core in ASSET_FOLDER_NAMES:
        return True
    if re.fullmatch(r"(fonts?|extras?|scans?|bonus(es)?)", core):
        return True
    return False


def folder_search_query(folder_name: str) -> str:
    """生成 API 搜索词：去掉冲突后缀和年份，避免干扰匹配。"""
    parsed = parse_canonical_folder(folder_name or "")
    if parsed:
        return clean_name(parsed[0])
    core = strip_conflict_suffix(folder_name or "")
    core = re.sub(r"\s*\((?:19|20)\d{2}\)", " ", core)
    core = strip_conflict_suffix(core)
    return clean_name(core)



def clean_name(name: str, *, convert_traditional: bool = True) -> str:
    """旧版元数据清理；默认的部分字形折叠可能进入输出路径。

    convert_traditional=False 保留字符证据供碰撞审核；
    它不是 CLI 开关、新分词器，也不保证官方命名。
    """
    if not name:
        return "未命名动漫"
    
    result = name
    
    # 移除常见的方括号内容（垃圾标记）
    def is_trash_bracket(content: str) -> bool:
        """判断方括号内容是否是垃圾标记"""
        if not content.strip():
            return True
        
        content_lower = content.lower()
        
        # 中文垃圾关键词（只要匹配到一个就判定为垃圾）
        chinese_trash_keywords = [
            '简繁', '外挂', '内挂', '内嵌', '字幕', '音轨',
            '简繁外挂', '简繁内挂', '简繁字幕', '简繁内嵌',
            '繁体', '简体', '繁简', '繁体内嵌', '简体内嵌',
            '双语', '双音轨', '多音轨', '国日双语', '粤日双语',
            '国语', '粤语', '日语', '英语', '中字', '中英',
            '高清', '超清', '1080p', '720p', '2160p', '4k', '8k',
            'bdrip', 'bluray', 'webrip', 'web-dl', 'hdrip', 'dvdrip', 'hdtv',
            'x264', 'x265', 'h264', 'h265', 'hevc', 'avc', '10bit', '8bit',
            'aac', 'ac3', 'dts', 'flac', 'mp3', 'opus',
            'chs', 'cht', 'jpn', 'eng', 'chinese', 'japanese', 'english',
            'gb', 'big5', 'sub', 'dub', 'dual',
            'mkv', 'mp4', 'avi', 'mov',
            'tv全集', '全集',
            'raws', 'fansub', 'subs', 'ass', 'srt', 'ssa',
        ]
        
        for keyword in chinese_trash_keywords:
            if keyword in content_lower:
                return True
        
        # 包含 & 符号或 @ 符号（通常是多个字幕组合作）
        if '&' in content or '@' in content:
            return True
        
        # 包含特殊符号且无空格的短内容（发布组特征）
        if len(content) <= 15 and not ' ' in content:
            if any(c in content for c in '-_#@&.³²⁰¹⁴⁵⁶⁷⁸⁹'):
                return True
        
        # 集数范围标记（如 "01-12 Fin", "第07-08集"）
        if re.search(r'\d{1,3}\s*[-~到至]\s*\d{1,3}', content):
            return True
        if re.search(r'第\s*\d{1,3}\s*[-~到至]\s*\d{1,3}\s*集', content):
            return True
        
        # 纯十六进制字符（哈希值/校验和）
        if re.match(r'^[0-9a-fA-F]+$', content) and len(content) >= 6:
            return True
        
        # 分辨率模式：数字x数字（如 1920x1080, 1440x1080i, 1280x720）
        if re.search(r'\d{3,4}\s*[x×]\s*\d{3,4}', content_lower):
            return True
        
        # 温度标记（如 21°C、1080p、4K 等包含数字+单位的内容）
        if re.search(r'\d+\s*°[CF]', content) or re.search(r'\d+\s*℃', content) or re.search(r'\d+\s*℉', content):
            return True
        
        # "Up to" + 数字 + 单位 的模式（发布组标记）
        if re.search(r'up\s*to\s*\d+', content_lower):
            return True
        
        # 不包含中文时，纯英文缩写（3-7字符）通常是发布组
        # 8+ 字符的英文单词大概率是动漫名（如 Mechanical, Chainsmoker）
        # 但 camelCase 的 8-12 字符词通常是发布组（如 LoliHouse, ReinForce）
        if not re.search(r'[\u4e00-\u9fff]', content):
            if 3 <= len(content) <= 7 and content.isalpha():
                # 排除一些常见的动漫词汇
                common_anime_words = ['anime', 'movie', 'ova', 'oad', 'special', 'sp']
                if content_lower not in common_anime_words:
                    return True
            # 8-12 字符纯字母 + camelCase → 发布组
            if 8 <= len(content) <= 12 and content.isalpha():
                if re.search(r'[a-z][A-Z]', content):
                    return True
        
        return False
    
    # 处理方括号
    def replace_bracket(match):
        content = match.group(1)
        if is_trash_bracket(content):
            return ' '
        else:
            # 不是垃圾，保留内容但去掉方括号，前后加空格防止粘连
            return ' ' + content + ' '
    
    result = re.sub(r'\[([^\]]+)\]', replace_bracket, result)
    
    # 移除圆括号中的垃圾内容（如第三季、第二季等季数标记，后面会单独处理）
    # 先保留，后面统一处理
    
    # 移除集数范围：01-12, 00 & 25-36, 01-24TV全集 等
    result = re.sub(r'\b\d{1,3}\s*[-~到至]\s*\d{1,3}\s*(?:Fin|END|完结|完)?\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b\d{1,3}\s*&\s*\d{1,3}[-~到至]\d{1,3}\b', ' ', result)
    result = re.sub(r'\b\d{1,3}\s*\+\s*SP\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b\d{1,3}\s*\+\s*SP\s*\d+\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'TV全集', ' ', result, flags=re.IGNORECASE)
    # 移除孤立的 "00 &" 残留（如 "00 & 25-36" 清理后剩 "00 &"）
    result = re.sub(r'\b0{1,2}\s*&\s*', ' ', result)
    # 移除 [第07-08集] 清理后可能的残留
    result = re.sub(r'\b第\s*\d{1,3}\s*[-~到至]\s*\d{1,3}\s*集\b', ' ', result)
    
    # 移除季数标记
    result = re.sub(r'\b\d+(st|nd|rd|th)\s+Season\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\bSeason\s+\d+\b', ' ', result, flags=re.IGNORECASE)
    # 支持 S01, S1, S205 等格式（S205 = 第2季第05集）
    result = re.sub(r'\bS\d{2,3}\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\bS\d\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'第[一二三四五六七八九十百千\d]+季', ' ', result)
    
    # 移除罗马数字季数（如 Season II, II 等）
    result = re.sub(r'\bSeason\s+[IVXLCDM]+\b', ' ', result, flags=re.IGNORECASE)
    
    # 移除 SP、特别篇、OVA、OAD 等标记（这些是特别篇标记，后面会单独处理）
    result = re.sub(r'\bSP\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\bSpecial\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'特别篇|特別篇', ' ', result)
    result = re.sub(r'番外篇|番外', ' ', result)
    result = re.sub(r'\bOVA\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\bOAD\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'剧场版|劇場版', ' ', result)
    result = re.sub(r'电影版|電影版', ' ', result)
    result = re.sub(r'\bMovie\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\bFilm\b', ' ', result, flags=re.IGNORECASE)
    
    # 移除开头日期格式：2024.09.04
    result = re.sub(r'^\d{4}\.\d{2}\.\d{2}', ' ', result)
    
    # 移除分辨率和编码等标记（不在方括号里的）
    result = re.sub(r'\b\d{3,4}[pi]\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b\d+k\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b(bluray|bdrip|webrip|web-dl|hdrip|dvdrip|hdtv)\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b(x264|x265|h264|h265|hevc|avc|av1|10bit|8bit|mpeg)\b', ' ', result, flags=re.IGNORECASE)
    result = re.sub(r'\b(aac|ac3|dts|flac|mp3|opus)\b', ' ', result, flags=re.IGNORECASE)
    # 移除 MPEG-2, Audio-7 等技术标记
    result = re.sub(r'\b(mpeg|audio)\s*[-.]?\s*\d+\b', ' ', result, flags=re.IGNORECASE)
    
    # ========== v1.9 新增：清理开头发布组名称 ==========
    # 常见模式：Studio GreenTea ..., orion origin ..., Nekomoe kissaten ... 等
    def clean_leading_groups(text):
        """清理开头的发布组名称"""
        # 常见发布组关键词（只要开头包含这些词，就判定为发布组）
        leading_group_keywords = [
            'studio', 'origin', 'nekomoe', 'kissaten', 'sweetsub', 'loli',
            'beansub', 'fzsd', 'sakurato', 'himejoshi', 'prejudice',
            'team', 'group', 'raws', 'fansub', 'subs', 'greentea',
            'orion', 'anime', 'sub', 'dub',
        ]
        
        words = text.split(' ', 4)  # 最多取前4个单词
        cleaned_words = []
        found_anime_start = False
        group_words_count = 0  # 统计连续的发布组词汇数量
        
        for i, word in enumerate(words[:4]):
            word_clean = word.strip('_').lower()
            
            # 如果已经找到动漫名称的开头，保留剩余的词
            if found_anime_start:
                cleaned_words.append(word)
                continue
            
            # 检查是否是发布组关键词
            is_group = False
            for kw in leading_group_keywords:
                if kw in word_clean:
                    is_group = True
                    break
            
            if is_group:
                # 是发布组词汇，跳过
                group_words_count += 1
                continue
            
            # 不是发布组关键词
            # 只有当前面已经有至少一个发布组词汇时，才认为这是动漫名称的开头
            # 否则（第一个词就不是发布组关键词），直接返回原文，避免误删
            if group_words_count == 0:
                # 第一个词就不是发布组，说明整个名称可能不是发布组开头的
                # 直接返回原文，避免误删
                return text
            
            # 前面有发布组词汇，现在这个词应该是动漫名称的开头
            found_anime_start = True
            cleaned_words.append(word)
        
        # 加上剩余的词
        if len(words) > 4:
            cleaned_words.extend(words[4:])
        
        result = ' '.join(cleaned_words).strip()
        
        # 如果清理后太短（可能误删了），返回原文
        if len(result) < 5:
            return text
        
        return result
    
    # 只对明显包含发布组模式的名称进行清理
    # 检测方法：开头有多个纯英文单词，且整体名称较长
    words_at_start = result.split(' ', 4)[:4]
    english_words_at_start = sum(1 for w in words_at_start if w and w.replace('_', '').isalpha())
    
    if english_words_at_start >= 2 and len(result) > 20:
        result = clean_leading_groups(result)
    
    # ========== v1.9 新增：清理末尾的集数数字 ==========
    # 只在名称较长时清理，避免误删动漫名称中的数字
    if len(result) > 15:
        # 匹配末尾的空格 + 1-2位数字（如 "... 10", "... 01"）
        result = re.sub(r'\s+\d{1,2}$', ' ', result)
        # 匹配末尾直接跟数字的情况（如 "...Minai01"）
        result = re.sub(r'(\D)\d{2}$', r'\1', result)
    
    # ========== v1.9 新增：清理 v2, v3 等版本标记 ==========
    # 支持 02v2, v2, v3 等格式
    result = re.sub(r'\d+v\d+', ' ', result, flags=re.IGNORECASE)  # 02v2 格式
    result = re.sub(r'\bv\d\b', ' ', result, flags=re.IGNORECASE)  # v2 格式
    result = re.sub(r'\s+v\d+$', ' ', result, flags=re.IGNORECASE)  # 末尾 v2 格式
    
    # 清理多余的空格和特殊字符
    result = re.sub(r'[\s\-_]+', ' ', result)
    result = result.strip(' -_·.')
    
    # 如果清理后为空，使用原名称的前几个字符
    if not result:
        # 尝试从原名称中提取有意义的部分
        clean = re.sub(r'[\[\](){}<>]', ' ', name)
        clean = re.sub(r'[^\w\u4e00-\u9fff]', ' ', clean)
        clean = clean.strip()
        if clean:
            result = clean[:50]
        else:
            result = "未命名动漫"
    
    
    # ========== v2.1.7 新增：最终清理 ==========
    # 清理空括号
    for _ in range(3):
        result = re.sub(r"\(\s*\)", " ", result)
        result = re.sub(r"\[\s*\]", " ", result)
    # 清理 PV/CM 标记
    result = re.sub(r"\bPV\b", " ", result, flags=re.IGNORECASE)
    result = re.sub(r"\bCM\b", " ", result, flags=re.IGNORECASE)
    # 清理括号内的技术参数
    result = re.sub(r"\([^)]*(?:WEB|AV1|AVC|HEVC|H\.?264|1080|720|2160|AAC|MP3|x\d{3})[^)]*\)", " ", result, flags=re.IGNORECASE)
    result = re.sub(r"\([^)]*\d{3,4}\s*[x×]\s*\d{3,4}[^)]*\)", " ", result, flags=re.IGNORECASE)
    # 清理元数据标签：年齡限制版、仅限港澳台地区 等
    result = re.sub(r'[（(]\s*(?:年齡限制版|年龄限制版|僅限港澳台地區|仅限港澳台地区|僅限台灣|仅限台湾)\s*[）)]', ' ', result)
    result = re.sub(r'\s*(?:年齡限制版|年龄限制版|僅限港澳台地區|仅限港澳台地区|僅限台灣|仅限台湾)\s*', ' ', result)
    
    # 再次清理多余空格
    result = re.sub(r"[\s\-_]+", " ", result)
    result = result.strip(" -_·")
    
    # 旧版部分字形折叠不仅用于比较，也可能进入生成名称。
    # False 模式保留字符证据供碰撞检查；不提供 CLI 开关。
    if convert_traditional:
        result = traditional_to_simplified(result)
    
    return result.strip()



def season_marker_evidence(text: str, filename: bool = False) -> Tuple[List[int], List[str]]:
    """有边界的显式季号声明证据，不是作品身份或集号偏移证据。

    文件名中位于集号标记之后的序数/Season-N 文字属于集标题，
    不是季数元数据。多个规范 SxxEyy 编号仍视为冲突。
    错误序数后缀、不支持的范围或粘连/复数标记按失败即停处理。
    """
    values, issues = [], []
    ordinal_spans = []
    canonical = r"(?<![A-Za-z0-9])S(\d{1,2})EP?\d{1,3}(?![A-Za-z0-9])"
    matches = list(re.finditer(canonical, text, re.I))
    values.extend(int(m.group(1)) for m in matches)
    scope = text
    if filename:
        boundaries = [m.start() for m in matches]
        for pattern in (r"(?<![A-Za-z0-9])(?:EP?|Episode)[ ._-]*\d{1,3}(?![A-Za-z0-9])",
                        r"第\s*\d{1,3}\s*集", r"\[\d{1,3}(?:v\d+)?\]",
                        r"[-–—][ \t]*\d{1,3}(?:v\d+)?(?![A-Za-z0-9])"):
            boundaries.extend(m.start() for m in re.finditer(pattern, text, re.I))
        if boundaries:
            scope = text[:min(boundaries)]
    for m in re.finditer(r"(?<![A-Za-z0-9])(\d+)(st|nd|rd|th)([ ._\-]*)(Seasons?)(?![A-Za-z0-9])", scope, re.I):
        ordinal_spans.append(m.span())
        digits, suffix, separator, word = m.groups(); n = int(digits)
        expected = 'th' if 11 <= n % 100 <= 13 else {1:'st',2:'nd',3:'rd'}.get(n % 10, 'th')
        if not (1 <= n <= 99 and not digits.startswith('0') and suffix.lower() == expected and separator and word.lower() == 'season'):
            issues.append(m.group(0))
        else:
            values.append(n)
    for m in re.finditer(r"(?<![A-Za-z0-9])Season[ ._]*(\d+)(?![A-Za-z0-9])", scope, re.I):
        if any(a <= m.start() < b for a, b in ordinal_spans):
            continue  # 这里的 Season 词元属于序数季数短语
        n = int(m.group(1))
        if len(m.group(1)) > 2 or not 0 <= n <= 99:
            issues.append(m.group(0))
        else:
            values.append(n)
    for m in re.finditer(r"(?<![A-Za-z0-9])S(\d{1,2})(?![A-Za-z0-9])", scope, re.I):
        values.append(int(m.group(1)))
    for m in re.finditer(r"第\s*([零一二三四五六七八九十百千\d]+)\s*[季期]", scope):
        n = 0 if m.group(1) == '零' else _extract_season_from_folder_legacy(m.group(0).replace('期','季'))
        if n is None or not 0 <= n <= 99:
            issues.append(m.group(0))
        else:
            values.append(n)
    for pattern in (r"(?<![A-Za-z0-9])Season[ ._\-]+([IVXLCDM]+)(?![A-Za-z0-9])",
                    r"(?<![A-Za-z0-9])([IVXLCDM]+)[ ._\-]+Season(?![A-Za-z0-9])"):
        for m in re.finditer(pattern, scope, re.I):
            n = roman_to_int(m.group(1).upper())
            if n is None or not 1 <= n <= 99:
                issues.append(m.group(0))
            else:
                values.append(n)
    # 这两种写法原本已由目录架构支持。
    for m in re.finditer(r"(?<![A-Za-z0-9])(Second|Third)[ ._\-]+Season(?![A-Za-z0-9])", scope, re.I):
        values.append({'second':2, 'third':3}[m.group(1).lower()])
    return sorted(set(values)), list(dict.fromkeys(issues))


def multi_episode_review_issue(filename: str) -> str:
    """可识别的多集证据，不是范围拆分器或内容证明。

    只有集号形式的链/范围，或末尾/括号内的短数字范围才符合条件。
    显式单集编号会屏蔽其后的普通标题文字。
    年份、ISO 日期、分辨率、编码和十六进制发布哈希不算集号。
    """
    name = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|ts|m4v|ass|ssa|srt|vtt)$", "", str(filename), flags=re.I)
    head = r"(?<![a-z0-9])(?:S\d{1,2})?E[P]?\d{1,3}(?:v\d+)?"
    tail = r"(?:\s*[-~～–—+&]\s*(?:S\d{1,2})?E[P]?\d{1,3}|E[P]?\d{1,3}|[-~～–—]\d{1,3})(?:v\d+)?(?![a-z0-9\-])"
    explicit = re.search(head + tail, name, re.I)
    ids = list(re.finditer(r"(?<![a-z0-9])S\d{1,2}E[P]?\d{1,3}(?!\d)", name, re.I))
    if explicit or len(ids) > 1:
        evidence = explicit.group(0) if explicit else " / ".join(m.group(0) for m in ids)
        return "多集标记待确认（multi_episode）：" + evidence
    # 显式单集标识之后的集标题里出现范围，不算多集元数据。
    if ids:
        return ""
    cleaned = re.sub(r"(?<!\d)(?:19|20)\d{2}[-_.]\d{1,2}[-_.]\d{1,2}(?!\d)", " DATE ", name)
    patterns = [
        r"第\s*(\d{1,3})\s*[-~～–—]\s*(\d{1,3})\s*[集话話]",
        r"(?<![\w])(?:\[|【|\()?([0-9]{1,3})\s*[-~～–—]\s*([0-9]{1,3})(?:v\d+)?(?=$|[\]】)）]|\s*[\[【（(]|\s+(?:\d{3,4}p|WEB(?:Rip|-DL)?|BluRay|BDRip|HEVC|AVC|x26[45])\b|_\d{1,2}$)",
    ]
    resolutions = {240,360,480,540,576,720,1080,1440,2160,4320}
    for pattern in patterns:
        for match in re.finditer(pattern, cleaned):
            if int(match.group(1)) in resolutions or int(match.group(2)) in resolutions:
                continue
            return "多集标记待确认（multi_episode）：" + match.group(0)
    return ""


_NAMED_PART_EVIDENCE_RE = re.compile(r"(?:第[一二三四五六七八九十百零\d]+部分|第[一二三四五六七八九十百零\d]+部(?!分)|(?:追忆|回忆|总集|特别|纪念|回顾)篇)(?![a-zA-Z0-9\u4e00-\u9fff])")


def named_part_identity_review_issue(left: str, right: str) -> str:
    """共享负证据；只有篇章词本身绝不能确立作品关系。"""
    def text(value):
        return traditional_to_simplified(strip_year_parens(strip_conflict_suffix(value or "")))
    def compact(value):
        return re.sub(r"[\W_]+", "", value, flags=re.UNICODE).lower()
    a, b = text(left), text(right)
    if not a or not b or compact(a) == compact(b):
        return ""
    if not (_NAMED_PART_EVIDENCE_RE.search(a) or _NAMED_PART_EVIDENCE_RE.search(b)):
        return ""
    base_a, base_b = _NAMED_PART_EVIDENCE_RE.sub("", a).strip(), _NAMED_PART_EVIDENCE_RE.sub("", b).strip()
    if base_a and base_b and (compact(base_a) == compact(base_b) or titles_are_same_work(base_a, base_b)):
        return f"篇章作品身份待确认（named_part_identity）：{left} / {right}，不自动合并"
    return ""


def season_review_issue(filename: str, directories=(), series_name="") -> str:
    """传统改名路径共用的、无副作用的失败即停预检。"""
    multi = multi_episode_review_issue(filename)
    if multi:
        return multi
    if is_special_episode(filename):
        return ""
    values, issues = season_marker_evidence(filename, filename=True)
    evidence = [f"文件名={values}"] if values else []
    for directory in directories:
        claimed, invalid = season_marker_evidence(directory)
        values.extend(claimed); issues.extend(invalid)
        if claimed:
            evidence.append(f"目录 {directory}={claimed}")
    if series_name:
        root_claims, root_issues = season_marker_evidence(series_name)
        issues.extend(root_issues)
        # S00 是任意编号系列中明确的特别篇桶。
        if 0 not in values:
            values.extend(root_claims)
            if root_claims:
                evidence.append(f"系列根目录 {series_name}={root_claims}")
    if issues:
        return "季数标记不支持：" + "、".join(dict.fromkeys(issues))
    if len(set(values)) > 1:
        return "季数证据冲突（未按其中任一方自动改季号）：" + "；".join(evidence)
    return ""


def extract_season_and_episode(filename: str) -> Tuple[Optional[int], Optional[int]]:
    """保留旧版集号规则；拒绝互相矛盾的显式季号声明。"""
    if multi_episode_review_issue(filename) or is_special_episode(filename):
        return None, None
    values, issues = season_marker_evidence(filename, filename=True)
    if issues or len(values) > 1:
        return None, None  # 传统重命名不得把冲突默认成 S01
    season, episode = _extract_season_and_episode_legacy(filename)
    return (values[0] if values else season), episode


def _extract_season_and_episode_legacy(filename: str) -> Tuple[Optional[int], Optional[int]]:
    """
    从文件名提取季数和集数
    返回 (season, episode)，如果提取不到返回 (None, None)
    v2.1.7 修复：支持[01]方括号集数格式，支持00集
    """
    name = filename
    
    # 0. 如果是特别篇，不提取正片集数
    if is_special_episode(filename):
        return None, None
    
    found_season = None
    found_episode = None
    
    # ========== 第一阶段：在原始名称上提取，不做任何清理 ==========
    
    # 1. SxxExx 格式（最标准的格式，如 S01E05, S2E12）
    match = re.search(r'[Ss](\d{1,2})[Ee][Pp]?(\d{1,3})', name)
    if match:
        return int(match.group(1)), int(match.group(2))
    
    # 1.5 S205 格式（S + 三位数字，第1位是季数，后2位是集数，如 S205 = S2E05）
    match = re.search(r'[Ss](\d)(\d{2})\b', name)
    if match:
        s = int(match.group(1))
        e = int(match.group(2))
        if 1 <= s <= 10 and 0 <= e <= 200:
            return s, e
    
    # 1.6 单独 Sxx 格式（如 S2, S04，表示季数）
    match = re.search(r'\bS(\d{1,2})\b', name)
    if match:
        found_season = int(match.group(1))
    

    # v2.1.7: 中文数字季数（第x季/第x期/第二季/第三季）
    cn_num_map = {"一":1, "二":2, "三":3, "四":4, "五":5, "六":6, "七":7, "八":8, "九":9, "十":10}
    cn_season_match = re.search(r"第?\s*([一二三四五六七八九十]|\d{1,2})\s*[季期]", name)
    if cn_season_match:
        num_str = cn_season_match.group(1)
        season_num = cn_num_map.get(num_str, int(num_str) if num_str.isdigit() else None)
        if season_num:
            found_season = season_num

    # 1.7 方括号里的集数（非常常见的格式：[01], [12]）
    # 这必须在清理方括号之前做！
    for bracket_match in re.finditer(r'\[(\d{1,3})\]', name):
        num = int(bracket_match.group(1))
        if 0 <= num <= 200 and num not in {1080, 720, 2160, 480, 576}:
            found_episode = num
            break
    
    # 2. Season xx Episode xx 格式
    match = re.search(r'Season\s*(\d{1,2}).*?Episode\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1)), int(match.group(2))
    
    # 3. 单独 Season xx 格式（只有季数）
    match = re.search(r'(?<![A-Za-z0-9])Season[ ._]*(\d{1,2})(?![A-Za-z0-9])', name, re.IGNORECASE)
    if match:
        found_season = int(match.group(1))
    
    # 4. 罗马数字季数（如 Season II, 2nd Season）
    roman_match = re.search(r'(?:Season\s+)?(I{1,3}|IV|V|VI{0,3}|IX|X|XI{0,2})(?:st|nd|rd|th)?\s+Season', name, re.IGNORECASE)
    if not roman_match:
        roman_match = re.search(r'Season\s+(I{1,3}|IV|V|VI{0,3}|IX|X|XI{0,2})', name, re.IGNORECASE)
    if roman_match:
        season_num = roman_to_int(roman_match.group(1).upper())
        if season_num:
            found_season = season_num
    
    # 1.8 「名称 N - 集数」格式的季数识别（如 "碧藍之海 3 - 01"）
    # 必须在 early return 之前执行，否则集数先被提取后季数会丢失
    if found_season is None:
        match = re.search(r'[\s\-_！!！。，,.]+(\d{1,2})\s*[-–—]\s*\d{1,3}', name)
        if match:
            num = int(match.group(1))
            if 2 <= num <= 10:
                found_season = num
    
    # 如果已经在原始名称中找到了季数和集数，直接返回
    if found_season is not None and found_episode is not None:
        return found_season, found_episode
    if found_episode is not None and found_season is None:
        return None, found_episode
    
    # ========== 第二阶段：清理干扰内容后提取 ==========
    name_clean = name
    
    # 清理版本号（v2, v3 等），但保留前面的集数数字（如 02v2 → 02）
    name_clean = re.sub(r'(\d+)v\d+', r' \1 ', name_clean, flags=re.IGNORECASE)
    # 清理单独的 v2/v3（前面没有数字的）
    name_clean = re.sub(r'\bv\d+\b', ' ', name_clean, flags=re.IGNORECASE)
    
    # 清理技术术语中的数字（MPEG-2, H.264, AAC2.0, AVC1 等）
    name_clean = re.sub(r'\b(MPEG|H\.?)\s*[-.]?\s*\d+\b', ' ', name_clean, flags=re.IGNORECASE)
    name_clean = re.sub(r'\b(AAC|AC3|DTS|FLAC|OPUS)\s*[-.]?\s*\d+(?:\.\d+)?\b', ' ', name_clean, flags=re.IGNORECASE)
    name_clean = re.sub(r'\bAudio\s*[-.]?\s*\d+\b', ' ', name_clean, flags=re.IGNORECASE)
    
    # 清理方括号里的内容（技术参数：分辨率、码率、发布组等），但保留纯数字方括号（集数）
    def _clean_bracket(match):
        content = match.group(1)
        if content.strip().isdigit():
            return match.group(0)  # 纯数字方括号保留（集数）
        return ' '  # 其他方括号清理掉
    name_clean = re.sub(r'\[([^\]]*)\]', _clean_bracket, name_clean)
    
    # 清理括号里的版本标记（如 (v2)）
    name_clean = re.sub(r'\([^)]*v\d[^)]*\)', ' ', name_clean, flags=re.IGNORECASE)
    
    # 5. Exx / EPxx 格式（有集数无明确季数）
    match = re.search(r'\b[Ee][Pp]?(\d{1,3})\b', name_clean)
    if match:
        ep = int(match.group(1))
        if found_season:
            return found_season, ep
        return None, ep
    
    # 6. 中文「第xx集」格式
    match = re.search(r'第\s*(\d{1,3})\s*集', name_clean)
    if match:
        ep = int(match.group(1))
        if found_season:
            return found_season, ep
        return None, ep
    
    # 7. 纯数字开头：01.xxx 或 001 xxx
    match = re.match(r'^(\d{1,3})[\s._\-]', name_clean)
    if match:
        num = int(match.group(1))
        if 0 <= num <= 200 and num not in {1080, 720, 2160, 480, 576}:
            if found_season:
                return found_season, num
            return None, num
    
    # 8. 优先匹配横杠/空格后面的数字（通常是集数，如 "- 01", " 01", "- 00"）
    # 要求数字前面是分隔符，且数字在文件名末尾附近
    match = re.search(r'[-–—_\s]+(\d{1,3})\s*$', name_clean)
    if match:
        num = int(match.group(1))
        if 0 <= num <= 200 and num not in {1080, 720, 2160, 480, 576}:
            if found_season:
                return found_season, num
            return None, num
    
    # 9. v2.1.7: 横杠/空格后面的数字（不在末尾，但有明显分隔符）
    # 从后往前匹配，优先取后面的集数，避免匹配名称中间的数字（如"從 0 位"）
    matches = list(re.finditer(r'[-–—_\s]+(\d{1,3})\b', name_clean))
    for match in reversed(matches):
        num_str = match.group(1)
        num = int(num_str)
        # 单个0不是有效集数（只有00才是），跳过
        if num == 0 and len(num_str) == 1:
            continue
        if 0 <= num <= 200 and num not in {1080, 720, 2160, 480, 576}:
            if found_season:
                return found_season, num
            return None, num
    
    # 10. v2.1.7: 末尾独立的数字（如 "Crown Handler 04"）
    matches = list(re.finditer(r'\b(\d{1,3})\s*$', name_clean))
    for match in reversed(matches):
        num_str = match.group(1)
        num = int(num_str)
        if num == 0 and len(num_str) == 1:
            continue
        if 1 <= num <= 200 and num not in {1080, 720, 2160, 480, 576}:
            if found_season:
                return found_season, num
            return None, num
    
    # 如果只找到了季数
    if found_season:
        return found_season, None
    
    return None, None

def extract_season_from_folder(folder_name: str) -> Optional[int]:
    """显式且一致的季号声明优先于旧版目录名启发式。"""
    values, issues = season_marker_evidence(folder_name)
    if issues or len(values) > 1:
        return None
    return values[0] if values else _extract_season_from_folder_legacy(folder_name)


def _extract_season_from_folder_legacy(folder_name: str) -> Optional[int]:
    """从文件夹名提取季数"""
    name = folder_name
    
    # 1. Season 2, Season 02 格式
    match = re.search(r'(?<![A-Za-z0-9])Season[ ._]*(\d{1,2})(?![A-Za-z0-9])', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # 2. S02, S2 格式
    match = re.search(r'\bS(\d{1,2})\b', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # 3. 第2季, 第二季 格式
    match = re.search(r'第\s*([一二三四五六七八九十百千\d]+)\s*季', name)
    if match:
        num_str = match.group(1)
        # 中文数字转阿拉伯数字
        chinese_nums = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
                       '六': 6, '七': 7, '八': 8, '九': 9, '十': 10, '百': 100, '千': 1000}
        if num_str.isdigit():
            return int(num_str)
        elif num_str in chinese_nums:
            return chinese_nums[num_str]
        else:
            # 处理复杂的中文数字（如 "二十一"）
            try:
                result = 0
                temp = 0
                for char in num_str:
                    if char in chinese_nums:
                        val = chinese_nums[char]
                        if val >= 10:
                            if temp == 0:
                                temp = 1
                            result += temp * val
                            temp = 0
                        else:
                            temp = val
                result += temp
                if result > 0:
                    return result
            except:
                pass
    
    # 5. 罗马数字季数（Season II, III 等）
    match = re.search(r'Season\s+([IVXLCDM]+)', name, re.IGNORECASE)
    if match:
        roman = match.group(1)
        season = roman_to_int(roman)
        if season:
            return season
    
    # 6. The Second Raid 等特殊季数命名
    special_season_patterns = [
        (r'The\s+Second\s+Raid', 2),
        (r'Second\s+Season', 2),
        (r'Third\s+Season', 3),
        (r'Final\s+Season', None),  # 最终季，不确定具体季数
    ]
    for pattern, season in special_season_patterns:
        if re.search(pattern, name, re.IGNORECASE):
            if season:
                return season
    
    # 7. 简单数字结尾（可选）
    if RECOGNIZE_TRAILING_NUMBER_AS_SEASON:
        # 匹配名称末尾的数字（前面有空格或分隔符）
        match = re.search(r'[\s\-_](\d{1,2})$', name)
        if match:
            num = int(match.group(1))
            # 排除一些常见的误判情况
            if 2 <= num <= 10:  # 合理的季数范围
                # 进一步检查：前面的内容看起来像动漫名称（不是纯数字）
                prefix = name[:match.start()].strip()
                if prefix and not prefix.isdigit():
                    return num
    
    # 8. x之章 格式（如 參之章 = 第3章, 第二章 = 第2章）
    cn_num_map2 = {"一":1, "二":2, "三":3, "四":4, "五":5, "六":6, "七":7, "八":8, "九":9, "十":10,
                  "零":0, "壹":1, "贰":2, "參":3, "叁":3, "肆":4, "伍":5, "陆":6, "柒":7, "捌":8, "玖":9}
    match = re.search(r'([一二三四五六七八九十零壹贰叁參肆伍陆柒捌玖\d]+)\s*之\s*[章篇部]', name)
    if match:
        num_str = match.group(1)
        if num_str.isdigit():
            return int(num_str)
        elif num_str in cn_num_map2:
            return cn_num_map2[num_str]
    
    # 9. 名称后跟数字-集数 格式（如 "GRAND BLUE 碧藍之海 2 - 01"）
    match = re.search(r'[\s\-_！!！。，,.]+(\d{1,2})\s*[-–—]\s*\d{1,3}', name)
    if match:
        num = int(match.group(1))
        if 2 <= num <= 10:
            return num
    
    return None


def is_special_episode(filename: str) -> bool:
    """判断是否为特别篇/SP/OVA/OAD等特殊集"""
    name = Path(filename).stem.lower()
    
    special_keywords = [
        r'\bsp\b',
        r'\bsp\d',  # SP01, SP02 等
        r'\bspecial\b',
        r'\bspecial\d',  # Special01, Special1 等
        r'特别篇', r'特別篇',
        r'番外篇', r'番外',
        r'\bova\b',
        r'\bova\d',  # OVA1, OVA2 等
        r'\boad\b',
        r'\boad\d',  # OAD1, OAD2 等
        r'剧场版', r'劇場版',
        r'电影版', r'電影版',
        r'\bmovie\b',
        r'\bfilm\b',
        r'\bop\b', r'\bed\b',
        r'\bop\d', r'\bed\d',  # OP1, ED1, OP01, ED01 等
        r'\bncop\b', r'\bnced\b',
        r'\bpreview\b', r'\bpv\b',
        r'\bcm\b',
        r'mv', r'music video',  # v2.1.7: MV/音乐视频
        # v2.1.7 新增：更多剧场版/OVA关键词
        r'crown handler',  # Princess Principal 剧场版系列
        r'\bchapter\b',  # 章节（剧场版分章）
        r'第[一二三四五六七八九十\d]+章',  # 第1章、第2章等
        r'\boav\b',  # OAV（OVA的旧称）
        r'\bomake\b',  # 特典/花絮
        r'\bextra\b',  # 额外篇
        r'\bbonus\b',  # 特典
        r'劇場', r'映画',  # 日文剧场版
        r'\bdrama\b',  # Drama CD（广播剧 CD）
        r'\bcd\b',  # CD特典
    ]
    
    for pattern in special_keywords:
        if re.search(pattern, name):
            return True
    
    # v2.1.7: - 00 第0话/预告是特别篇
    if re.search(r'[-–—_\s.]+00(?:\b|\[|\(|\s)', name):
        return True
    return False


# 仅规范本地身份；_N 作为保留证据，不当作集号。
_CANONICAL_SPECIAL_RE = re.compile(r"(?<![A-Za-z0-9])S00E(\d{1,3})(_\d+)?$", re.IGNORECASE)


def extract_special_number(filename: str) -> Optional[int]:
    """优先读取规范 S00E，其次读取既有本地特别篇编号形式。"""
    name = Path(filename).stem
    canonical = _CANONICAL_SPECIAL_RE.search(name)
    if canonical:
        return int(canonical.group(1))
    
    # SP 后面的数字
    match = re.search(r'SP\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # Special 后面的数字
    match = re.search(r'Special\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # OVA/OAD 后面的数字
    match = re.search(r'O[AV]A\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # 特别篇第xx集
    match = re.search(r'特别篇\s*第?\s*(\d{1,3})', name)
    if match:
        return int(match.group(1))
    
    # Crown Handler / Chapter 后面的数字（如 Crown Handler 04, Chapter 3）
    match = re.search(r'(?:Crown\s*Handler|Chapter)\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # Movie/Film 后面的数字
    match = re.search(r'(?:Movie|Film)\s*(\d{1,3})', name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    
    # 末尾横杠/空格+数字
    match = re.search(r'[-–—_\s]+(\d{1,3})\s*$', name)
    if match:
        num = int(match.group(1))
        if 1 <= num <= 100:
            return num
    
    return None


def is_video_file(filename: str) -> bool:
    """判断是否为视频文件"""
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


def is_audio_file(filename: str) -> bool:
    """判断是否为音频文件（升级来源时用于跳过无视频的专辑目录）。"""
    return Path(filename).suffix.lower() in AUDIO_EXTENSIONS


def is_subtitle_file(filename: str) -> bool:
    """判断是否为字幕文件"""
    return Path(filename).suffix.lower() in SUBTITLE_EXTENSIONS


# ---------------------------------------------------------------------------
# 传统原地重命名：同一集多个视频版本的优选（容器扩展名与目录 _2/_3 不参与）
# ---------------------------------------------------------------------------
_HEVC_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:HEVC|H\.?\s*265|H265|X265)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_AVC_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:AVC|H\.?\s*264|H264|X264|264)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_AV1_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])AV1(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_RES_TOKEN_RE = re.compile(
    r"(?<!\d)(2160|1440|1080|720|576|480)P\b|(?<!\d)4K\b",
    re.IGNORECASE,
)
_BIT_DEPTH_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(10|8)\s*BIT(?![A-Za-z0-9])|HI10P",
    re.IGNORECASE,
)
_BILINGUAL_SUB_RE = re.compile(
    r"(?:SRT|ASS)X2|CHS\s*&\s*CHT|CHT\s*&\s*CHS|GB\s*&\s*BIG5|BIG5\s*&\s*GB|"
    r"简繁|繁简|双语|雙語",
    re.IGNORECASE,
)
_GB_SUB_RE = re.compile(
    r"(?<![A-Za-z0-9&])(?:GB|CHS|JPSC|SC)(?![A-Za-z0-9&])|简体|簡體|简中|簡中",
    re.IGNORECASE,
)
_BIG5_SUB_RE = re.compile(
    r"(?<![A-Za-z0-9&])(?:BIG5|CHT|JPTC|TC)(?![A-Za-z0-9&])|繁体|繁體|繁中",
    re.IGNORECASE,
)
_SAMPLE_FOLDER_RE = re.compile(r"样片|樣本|样本|(?<![A-Za-z0-9])sample(?![A-Za-z0-9])", re.IGNORECASE)
# 同编码下整体码率达到对方两倍才视为「明显更高」；非用户阈值，仅作保守启发。
DUPLICATE_BITRATE_DOMINANCE_RATIO = 2.0
_CODEC_RANK = {"av1": 3, "hevc": 2, "avc": 1}


def parse_release_quality_tags(name: str) -> dict:
    """从发行文件名解析分辨率/编码/位深/字幕档。

    编码：HEVC、H.265、h265、x265 一律视为 hevc；AVC、H.264、h264、x264，以及单独的 264，都视为 avc。
    文件名未写 10bit 时位深记为未知，绝不因此把 HEVC 降成 AVC，也不当成 8bit。
    字幕档：双语(SRTx2/ASSx2/CHS&CHT 等)=3，GB/简体=2，Big5/繁体=1；无法识别则为未知。
    has_subtitles：仅在有明确字幕档标记时为 True；文件名无法证明「完全无字幕」时保持未知。
    """
    text = str(name or "")
    info = {
        "resolution": None,
        "codec": None,
        "bit_depth": None,
        "subtitle_tier": None,
        "has_subtitles": None,
        "bitrate_kbps": None,
    }
    rm = _RES_TOKEN_RE.search(text)
    if rm:
        if rm.group(0).upper().endswith("K"):
            info["resolution"] = 2160
        else:
            info["resolution"] = int(rm.group(1))
    if _AV1_TOKEN_RE.search(text):
        info["codec"] = "av1"
    elif _HEVC_TOKEN_RE.search(text):
        info["codec"] = "hevc"
    elif _AVC_TOKEN_RE.search(text):
        info["codec"] = "avc"
    bm = _BIT_DEPTH_TOKEN_RE.search(text)
    if bm:
        token = bm.group(0).upper()
        if "HI10" in token or (bm.group(1) == "10"):
            info["bit_depth"] = 10
        elif bm.group(1) == "8":
            info["bit_depth"] = 8
    if _BILINGUAL_SUB_RE.search(text):
        info["subtitle_tier"] = 3
        info["has_subtitles"] = True
    elif _GB_SUB_RE.search(text):
        info["subtitle_tier"] = 2
        info["has_subtitles"] = True
    elif _BIG5_SUB_RE.search(text):
        info["subtitle_tier"] = 1
        info["has_subtitles"] = True
    return info


def merge_duplicate_version_quality(filename: str, overrides: Optional[dict] = None) -> dict:
    """合并文件名标记与可选探测覆盖。覆盖里的位深/码率/字幕以探测为准；编码仍兼容 hevc 别名。"""
    info = parse_release_quality_tags(filename)
    ov = dict(overrides or {})
    if ov.get("resolution"):
        info["resolution"] = int(ov["resolution"])
    codec = ov.get("codec")
    if codec:
        c = str(codec).lower().replace(".", "")
        if c in {"hevc", "h265", "x265", "hev1", "hvc1"} or "265" in c:
            info["codec"] = "hevc"
        elif c in {"avc", "h264", "x264", "avc1"} or "264" in c:
            info["codec"] = "avc"
        elif c in {"av1", "av01"}:
            info["codec"] = "av1"
        else:
            info["codec"] = c
    if ov.get("bit_depth") not in (None, "", 0, "0"):
        try:
            info["bit_depth"] = int(ov["bit_depth"])
        except (TypeError, ValueError):
            pass
    if "subtitle_tier" in ov and ov.get("subtitle_tier") is not None:
        info["subtitle_tier"] = int(ov["subtitle_tier"])
        info["has_subtitles"] = True
    if "has_subtitles" in ov and ov.get("has_subtitles") is not None:
        info["has_subtitles"] = bool(ov["has_subtitles"])
        if info["has_subtitles"] is False:
            info["subtitle_tier"] = None
    if ov.get("bitrate_kbps") not in (None, ""):
        try:
            info["bitrate_kbps"] = float(ov["bitrate_kbps"])
        except (TypeError, ValueError):
            pass
    return info


def _duplicate_path_str(path) -> str:
    """把 Windows 反斜杠规范成 /，便于在 Linux 上回放仍按层级拆路径。"""
    return str(path or "").replace("\\", "/")


def _duplicate_as_path(path) -> Path:
    return Path(_duplicate_path_str(path))


def normalize_duplicate_probe_path_key(path) -> str:
    """探测覆盖索引键：反斜杠规范化 + casefold，对齐 Y:\\... 与 Y:/...。"""
    return _duplicate_path_str(path).casefold()


def _exact_subtitle_sidecar_present(video_path) -> bool:
    p = _duplicate_as_path(video_path)
    stem = p.with_suffix("")
    for ext in (".ass", ".srt", ".ssa", ".vtt"):
        if Path(str(stem) + ext).is_file():
            return True
    return False


def _sidecar_subtitle_evidence(video_path) -> tuple:
    """返回 (subtitle_tier|None, has_subtitles|None)。

    复用共享字幕归属/允许标签检查；带 .chs/.chs&cht/简体/繁体 等受支持标签的
    外挂字幕也能作为有字幕证据并推断档位；未知或歧义标签保持未知/不猜测。
    """
    p = _duplicate_as_path(video_path)
    try:
        plans = matching_subtitle_plan(p, p)
    except (UnsafeComponentError, OSError):
        plans = []
    if not plans:
        return (None, True) if _exact_subtitle_sidecar_present(p) else (None, None)
    tags = []
    for src, _dst, _kind in plans:
        src_p = _duplicate_as_path(src)
        if src_p.stem == p.stem:
            tags.append("")
        elif src_p.stem.startswith(p.stem + "."):
            tags.append(src_p.stem[len(p.stem) + 1:])
        else:
            tags.append(src_p.stem)
    simp = trad = bilingual = False
    for tag in tags:
        low = tag.casefold()
        if any(marker in low for marker in (
            "双语", "雙語", "srtx2", "assx2", "简繁", "繁简",
            "chs&cht", "cht&chs", "gb&big5", "big5&gb", "sc&tc", "tc&sc",
        )):
            bilingual = True
        if any(marker in low for marker in ("简体", "簡體", "简中", "簡中", "jpsc", "zh-hans", "chi-hans")):
            simp = True
        if any(marker in low for marker in ("繁体", "繁體", "繁中", "big5", "jptc", "zh-hant", "chi-hant")):
            trad = True
        if re.search(r"(?:^|[.&+\-_ ])(?:gb|chs|sc)(?:$|[.&+\-_ ])", low):
            simp = True
        if re.search(r"(?:^|[.&+\-_ ])(?:cht|tc)(?:$|[.&+\-_ ])", low):
            trad = True
    if bilingual or (simp and trad):
        return 3, True
    if simp:
        return 2, True
    if trad:
        return 1, True
    return None, True


def _duplicate_sidecar_subtitle_present(video_path) -> bool:
    """原始视频旁若存在受支持外挂字幕（含语言标签），可作为「有字幕」证据。"""
    return _sidecar_subtitle_evidence(video_path)[1] is True


def _classify_probe_subtitle_tier(subtitle_quality, subtitle_tracks) -> tuple:
    """由探测结果推断 (subtitle_tier|None, has_subtitles|None)。

    看不到字幕轨时两者都保持未知，绝不把「无内嵌轨」写成 has_subtitles=False。
    能判出双语/简体/繁体时写入档次并 has_subtitles=True；
    看得到轨但无法分档时仅 has_subtitles=True。
    """
    tracks = list(subtitle_tracks or [])
    quality = str(subtitle_quality or "").strip()
    if quality in {"简繁双语", "双语", "SRTx2", "ASSx2"} or "双语" in quality:
        return 3, True
    if quality in {"GB/简体", "简体", "CHS", "GB"} or quality.startswith("GB"):
        return 2, True
    if quality in {"Big5/繁体", "繁体", "CHT", "Big5"} or "繁体" in quality or "繁體" in quality:
        return 1, True
    if tracks:
        classes = []
        for t in tracks:
            if isinstance(t, dict):
                classes.append(str(t.get("class") or t.get("title") or t.get("language") or ""))
            else:
                classes.append(str(t))
        blob = " ".join(classes).lower()
        has_gb = any(x in blob for x in ("gb/简体", "简体", "简日", "chs", "jpsc", "zh-hans", "chi-hans"))
        has_big5 = any(x in blob for x in ("big5", "繁体", "繁體", "繁日", "cht", "jptc", "zh-hant", "chi-hant"))
        if (has_gb and has_big5) or "双语" in blob or "srtx2" in blob or "assx2" in blob:
            return 3, True
        if has_gb:
            return 2, True
        if has_big5:
            return 1, True
        return None, True  # 有轨但无法分档
    # 无轨：保持未知（不要 True/False）
    return None, None


def duplicate_probe_candidate_to_overrides(candidate: dict) -> dict:
    """把已保存的探测候选（probe_results_final.json 的 candidates[]）转成 merge 覆盖。

    仅补充分辨率/编码/位深/码率，以及确实看到的字幕轨。
    subtitle_count=0 时不写 has_subtitles。
    """
    ov = {}
    if not isinstance(candidate, dict):
        return ov
    height = candidate.get("height")
    if height in (None, "", 0, "0"):
        res = candidate.get("resolution")
        if isinstance(res, str) and res.lower().endswith("p"):
            try:
                height = int(res[:-1])
            except ValueError:
                height = None
        elif res not in (None, ""):
            height = res
    if height not in (None, "", 0, "0"):
        try:
            ov["resolution"] = int(height)
        except (TypeError, ValueError):
            pass
    codec_raw = candidate.get("codec_raw") or candidate.get("codec") or ""
    if codec_raw:
        ov["codec"] = str(codec_raw)
    bd = candidate.get("bit_depth")
    if bd not in (None, "", 0, "0"):
        try:
            ov["bit_depth"] = int(bd)
        except (TypeError, ValueError):
            pass
    br = candidate.get("video_bitrate_bps")
    if br in (None, "", 0, "0"):
        br = candidate.get("overall_bitrate_bps")
    if br not in (None, "", 0, "0"):
        try:
            ov["bitrate_kbps"] = float(br) / 1000.0
        except (TypeError, ValueError):
            pass
    tier, has_subs = _classify_probe_subtitle_tier(
        candidate.get("subtitle_quality"),
        candidate.get("subtitle_tracks"),
    )
    # 仅在确实看到轨时写入；无轨保持未知，避免 merge 把 has_subtitles=True 且无档写成「有字幕但档未知」
    if tier is not None:
        ov["subtitle_tier"] = tier
        ov["has_subtitles"] = True
    elif has_subs is True:
        ov["has_subtitles"] = True
    # has_subs is None → 不写入
    return ov


def load_duplicate_probe_overrides_index(probe_data) -> dict:
    """从探测 JSON（或已解析 dict）建立 original 路径 → 覆盖 的索引。"""
    if isinstance(probe_data, (str, Path)):
        with open(probe_data, "r", encoding="utf-8") as f:
            probe_data = json.load(f)
    index = {}
    groups = []
    if isinstance(probe_data, dict):
        groups = probe_data.get("groups") or []
    elif isinstance(probe_data, list):
        groups = probe_data
    for g in groups:
        for cand in (g.get("candidates") or []):
            original = cand.get("original") or cand.get("resolved_path")
            if not original:
                continue
            if cand.get("probe_ok") is False:
                continue
            ov = duplicate_probe_candidate_to_overrides(cand)
            if ov:
                index[normalize_duplicate_probe_path_key(original)] = ov
    return index


def probe_duplicate_media_overrides(path, ffprobe=None) -> dict:
    """对单个原始视频做只读 ffprobe，返回可交给 merge_duplicate_version_quality 的覆盖。

    找不到 ffprobe 或文件不可读时返回空 dict。看不到字幕轨时不把 has_subtitles 写成 False。
    """
    try:
        from quality_upgrade import resolve_ffprobe
    except Exception:
        resolve_ffprobe = None
    p = _duplicate_as_path(path)
    # 外挂正面证据（含受支持语言标签；不推断无字幕）
    try:
        sidecar_tier, sidecar_has = _sidecar_subtitle_evidence(p)
    except Exception:
        sidecar_tier, sidecar_has = None, None
    sidecar = bool(sidecar_has is True)

    def _with_sidecar(overrides):
        result = dict(overrides or {})
        if sidecar:
            result["has_subtitles"] = True
            if sidecar_tier is not None:
                old_tier = result.get("subtitle_tier")
                if old_tier is None:
                    result["subtitle_tier"] = sidecar_tier
                else:
                    a_tier, b_tier = int(old_tier), int(sidecar_tier)
                    if {a_tier, b_tier} == {1, 2}:
                        result["subtitle_tier"] = 3
                    else:
                        result["subtitle_tier"] = max(a_tier, b_tier)
        return result
    exe = ffprobe
    if exe is None and resolve_ffprobe is not None:
        try:
            exe = resolve_ffprobe()
        except Exception:
            exe = None
    if exe is None:
        return _with_sidecar({})
    if not p.is_file():
        return _with_sidecar({})
    cmd = [
        str(exe), "-v", "error", "-show_format", "-show_streams",
        "-print_format", "json", str(p),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=60,
        )
    except Exception:
        return _with_sidecar({})
    if proc.returncode != 0:
        return _with_sidecar({})
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return _with_sidecar({})
    fmt = data.get("format") or {}
    height = None
    codec_raw = None
    bit_depth = None
    video_br = None
    tracks = []
    for stream in data.get("streams") or []:
        typ = stream.get("codec_type")
        if typ == "video" and codec_raw is None:
            codec_raw = stream.get("codec_name") or ""
            try:
                height = int(stream.get("height") or 0) or None
            except (TypeError, ValueError):
                height = None
            # 位深：bits_per_raw_sample / pix_fmt 粗判
            try:
                bprs = stream.get("bits_per_raw_sample")
                if bprs not in (None, "", 0, "0"):
                    bit_depth = int(bprs)
            except (TypeError, ValueError):
                pass
            pix = str(stream.get("pix_fmt") or "").lower()
            if bit_depth is None and "p10" in pix:
                bit_depth = 10
            try:
                br = stream.get("bit_rate")
                if br not in (None, "", 0, "0"):
                    video_br = int(br)
            except (TypeError, ValueError):
                pass
        elif typ == "subtitle":
            tags = stream.get("tags") or {}
            tracks.append({
                "codec": stream.get("codec_name"),
                "language": tags.get("language") or tags.get("LANGUAGE"),
                "title": tags.get("title") or tags.get("TITLE"),
                "class": None,
            })
    overall_br = None
    try:
        if fmt.get("bit_rate") not in (None, "", 0, "0"):
            overall_br = int(fmt.get("bit_rate"))
    except (TypeError, ValueError):
        pass
    # 给 tracks 补粗分类，复用 _classify_probe_subtitle_tier
    for t in tracks:
        blob = " ".join(str(x) for x in (t.get("language"), t.get("title")) if x)
        low = blob.lower()
        if any(x in low for x in ("简繁", "双语", "srtx2", "assx2", "chs&cht", "cht&chs")):
            t["class"] = "简繁双语"
        elif any(x in low for x in ("简体", "简日", "chs", "jpsc", "gb", "zh-hans")):
            t["class"] = "GB/简体"
        elif any(x in low for x in ("繁体", "繁體", "繁日", "cht", "jptc", "big5", "zh-hant")):
            t["class"] = "Big5/繁体"
    cand = {
        "height": height,
        "codec_raw": codec_raw,
        "bit_depth": bit_depth,
        "video_bitrate_bps": video_br,
        "overall_bitrate_bps": overall_br,
        "subtitle_tracks": tracks,
        "subtitle_quality": None,
        "subtitle_count": len(tracks),
    }
    # 若两轨分别简/繁，质量记双语
    classes = [t.get("class") for t in tracks if t.get("class")]
    if "简繁双语" in classes or (
        "GB/简体" in classes and "Big5/繁体" in classes
    ):
        cand["subtitle_quality"] = "简繁双语"
    elif "GB/简体" in classes:
        cand["subtitle_quality"] = "GB/简体"
    elif "Big5/繁体" in classes:
        cand["subtitle_quality"] = "Big5/繁体"
    ov = duplicate_probe_candidate_to_overrides(cand)
    return _with_sidecar(ov)


def _duplicate_series_folder_name(path) -> str:
    p = _duplicate_as_path(path)
    parent = p.parent
    if re.match(r"^Season\s*\d{1,2}$", parent.name or "", re.IGNORECASE):
        return parent.parent.name if parent.parent else parent.name
    return parent.name


def series_directory_under_root(path, root) -> Optional[str]:
    """处理根（downloads）下第一层系列目录名。

    文件直接放在处理根下、没有系列目录时返回 None，不把处理根本身当成系列目录。
    路径分隔符统一成 /，便于 Linux 上回放 Windows 计划路径。
    """
    ps = _duplicate_path_str(path)
    rs = _duplicate_path_str(root).rstrip("/")
    if not ps or not rs:
        return None
    prefix = rs + "/"
    if ps.casefold().startswith(prefix.casefold()):
        rest = ps[len(rs) + 1:]
    elif ps.casefold() == rs.casefold():
        return None
    else:
        # 运行时多为 Path.relative_to；跨盘符/前缀对不上时再试 pathlib
        try:
            rel = _duplicate_as_path(path).relative_to(_duplicate_as_path(root))
            rest = str(rel).replace("\\", "/")
        except Exception:
            return None
    parts = [p for p in rest.replace("\\", "/").split("/") if p and p not in (".",)]
    if len(parts) < 2:
        return None
    return parts[0]


def sample_source_dest_mismatch(src_series: Optional[str], dst_series: Optional[str]) -> bool:
    """源系列目录带样片/样本/sample，且目标系列目录不带时返回 True。

    反向（目标带样片、源不带）返回 False；任一侧缺失系列目录时返回 False。
    """
    if not src_series or not dst_series:
        return False
    return bool(_SAMPLE_FOLDER_RE.search(src_series)) and (not bool(_SAMPLE_FOLDER_RE.search(dst_series)))


_SEASON_DIR_NAME_RE = re.compile(r"^Season\s*(\d{1,2})(?:_\d+)?$", re.IGNORECASE)
_SEQUEL_ROMAN_CHARS = {"Ⅰ": 1, "Ⅱ": 2, "Ⅲ": 3, "Ⅳ": 4, "Ⅴ": 5}
_SEQUEL_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6}
# 同名压缩包可随视频归档；不把压缩包当成「有字幕」的证据（也可能是字体包）。
SEQUEL_BUNDLE_ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z"}


def is_bundle_archive_file(filename: str) -> bool:
    """同名字幕/字体压缩包附件扩展名（只作跟随，不作为有字幕证据）。"""
    return Path(filename).suffix.lower() in SEQUEL_BUNDLE_ARCHIVE_EXTENSIONS


def strip_release_brackets_for_sequel(stem: str) -> str:
    """去掉文件名里的方括号标签（字幕组等），再检测续作标记，避免误读标签内容。"""
    text = re.sub(r"\[[^\]]*\]", " ", str(stem or ""))
    return re.sub(r"\s+", " ", text).strip()


def sequel_season_marks(text: str):
    """从目录名或去标签后的文件名中提取续作季号标记，返回 [(原文, 季号), ...]。

    只认明确续作记号：罗马数字 Ⅱ+、独立 II/III/IV、贰/貳、第N季/期、
    2nd Season、Season N、S2/S02 等（N≥2）。不把 S01E264 这类集号当续作。
    """
    s = str(text or "")
    out = []
    for ch, n in _SEQUEL_ROMAN_CHARS.items():
        for _ in range(s.count(ch)):
            out.append((ch, n))
    for m in re.finditer(r"(?<![A-Za-z])(IV|III|II)(?![A-Za-z\d])", s):
        out.append((m.group(1), {"II": 2, "III": 3, "IV": 4}[m.group(1)]))
    for m in re.finditer(r"第\s*([一二三四五六\d])\s*[季期]", s):
        v = m.group(1)
        out.append((m.group(0), _SEQUEL_CN_NUM.get(v) or int(v)))
    for m in re.finditer(r"(?<![\dA-Za-z])(\d)(?:nd|rd|th|st)\s*Season", s, re.IGNORECASE):
        out.append((m.group(0), int(m.group(1))))
    for m in re.finditer(r"(?<![A-Za-z])Season\s*0?(\d)(?!\d)", s, re.IGNORECASE):
        out.append((m.group(0), int(m.group(1))))
    for m in re.finditer(r"(?<![A-Za-z\d])S0?([2-9])(?![\dA-Za-z])", s):
        out.append((m.group(0), int(m.group(1))))
    for ch in "贰貳弐":
        for _ in range(s.count(ch)):
            out.append((ch, 2))
    for ch in "叁参":
        for _ in range(s.count(ch)):
            out.append((ch, 3))
    seen = set()
    result = []
    for mark, num in out:
        key = (mark, num)
        if key in seen:
            continue
        seen.add(key)
        result.append((mark, num))
    return result


def max_sequel_season_number(text: str) -> Optional[int]:
    """文本中最大的续作季号；没有 ≥2 的标记时返回 None。"""
    nums = [n for _, n in sequel_season_marks(text) if n and n >= 2]
    return max(nums) if nums else None



def sequel_mark_numbers(text: str):
    """续作标记对应的季号集合（仅 ≥2）；无续作标记时为空集。

    目录名冲突后缀（_2/_3 等）不是续作标记：调用方应对已去掉冲突后缀的名称，
    或依赖 sequel_season_marks 本身不会把裸 _2 认成续作。
    """
    return {n for _, n in sequel_season_marks(text) if n and n >= 2}


def sequel_marks_disagree(name_a: str, name_b: str) -> bool:
    """两边续作标记不一致：一方有一方无，或双方季号集合不同。

    两边都没有标记，或两边是同一组续作季号 → False（允许按原同作品逻辑继续）。
    """
    if not name_a or not name_b:
        return False
    return sequel_mark_numbers(name_a) != sequel_mark_numbers(name_b)


def sequel_mark_identity_review_issue(left: str, right: str) -> str:
    """同级合并前的续作标记负证据：不一致则不得自动合并/改用对方标题。"""
    if not left or not right:
        return ""
    if not sequel_marks_disagree(left, right):
        return ""
    return (
        f"续作标记不一致（sequel_mark_identity）：{left} / {right}，"
        f"不自动合并"
    )


def _positive_int_value(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _title_explicit_seasons(text: str):
    """返回文字中明确出现的季号集合与非法标记标志；不猜测未写明的季号。"""
    if not text:
        return set(), False
    values, issues = season_marker_evidence(str(text))
    seasons = {int(v) for v in values if int(v) >= 0}
    seasons.update(sequel_mark_numbers(str(text)))
    return seasons, bool(issues)


def dual_source_season_metadata_issue(tmdb_result, bangumi_result, query_text: str = "") -> str:
    """在 TMDB 与 Bangumi 都提供明确可比的季/集元数据时做保守交叉核对。

    只有双方都给出明确数据并且发现季号/集数不一致时才返回原因；
    字段缺失、格式不支持或无法唯一确定季号时不下结论，保持原有行为。
    """
    if not isinstance(tmdb_result, dict) or not isinstance(bangumi_result, dict):
        return ""
    raw_seasons = tmdb_result.get("seasons")
    if not isinstance(raw_seasons, (list, tuple)) or not raw_seasons:
        return ""
    tmdb_seasons = {}
    for entry in raw_seasons:
        if not isinstance(entry, dict):
            continue
        try:
            season_no = int(entry.get("season_number"))
        except (TypeError, ValueError):
            continue
        tmdb_seasons[season_no] = _positive_int_value(entry.get("episode_count"))
    if not tmdb_seasons:
        return ""
    bgm_eps = _positive_int_value(bangumi_result.get("episode_count"))
    if bgm_eps is None:
        bgm_eps = _positive_int_value(bangumi_result.get("eps"))
    if bgm_eps is None:
        bgm_eps = _positive_int_value(bangumi_result.get("total_episodes"))
    query_seasons, query_invalid = _title_explicit_seasons(query_text)
    bgm_seasons = set()
    bgm_invalid = False
    for key in ("name", "name_cn", "original_name"):
        values, invalid = _title_explicit_seasons(bangumi_result.get(key) or "")
        bgm_seasons.update(values)
        bgm_invalid = bgm_invalid or invalid
    if query_invalid or bgm_invalid:
        return ""
    if query_seasons and bgm_seasons and query_seasons != bgm_seasons:
        return (
            "季数证据冲突（TMDB/Bangumi 双源季号不一致："
            f"查询/目录={sorted(query_seasons)}，Bangumi={sorted(bgm_seasons)}；"
            "不自动改目标位置）"
        )
    candidates = set(query_seasons) | set(bgm_seasons)
    if len(candidates) > 1:
        return (
            "季数证据冲突（TMDB/Bangumi 双源季号不一致或无法唯一确定："
            f"{sorted(candidates)}；不自动改目标位置）"
        )
    season_no = next(iter(candidates)) if candidates else 1
    if season_no not in tmdb_seasons:
        return (
            "季数证据冲突（TMDB/Bangumi 双源季号不一致："
            f"TMDB 未列出第{season_no}季，Bangumi 侧对应第{season_no}季或默认第1季；"
            "不自动改目标位置）"
        )
    tmdb_eps = tmdb_seasons.get(season_no)
    if bgm_eps is not None and tmdb_eps is not None and bgm_eps != tmdb_eps:
        return (
            "季数证据冲突（TMDB/Bangumi 双源集数不一致："
            f"第{season_no}季 TMDB={tmdb_eps} 集，Bangumi={bgm_eps} 集；"
            "不自动改目标位置）"
        )
    return ""


def season_directory_number_under_root(path, root) -> Optional[int]:
    """目标/来源路径在处理根下的 Season NN 目录号；没有则返回 None。"""
    ps = _duplicate_path_str(path)
    rs = _duplicate_path_str(root).rstrip("/")
    if not ps or not rs:
        return None
    prefix = rs + "/"
    if ps.casefold().startswith(prefix.casefold()):
        rest = ps[len(rs) + 1:]
    elif ps.casefold() == rs.casefold():
        return None
    else:
        try:
            rel = _duplicate_as_path(path).relative_to(_duplicate_as_path(root))
            rest = str(rel).replace("\\", "/")
        except Exception:
            return None
    parts = [p for p in rest.replace("\\", "/").split("/") if p and p not in (".",)]
    # 最后一段通常是文件名，目录段里找 Season NN
    scan = parts[:-1] if len(parts) >= 2 else parts
    for part in scan:
        m = _SEASON_DIR_NAME_RE.match(part)
        if m:
            return int(m.group(1))
    return None


def filename_explicit_sxx_numbers(stem: str):
    """文件名里显式的 SxxEyy 季号列表（用于识别 S00 特典等）。"""
    return [
        int(m.group(1))
        for m in re.finditer(r"(?<![A-Za-z\d])S(\d{1,2})E\d", str(stem or ""), re.IGNORECASE)
    ]


def path_is_directly_under_root(path, root) -> bool:
    """路径是否为处理根下的直接文件（没有系列目录）。"""
    ps = _duplicate_path_str(path)
    rs = _duplicate_path_str(root).rstrip("/")
    if not ps or not rs:
        return False
    prefix = rs + "/"
    if ps.casefold().startswith(prefix.casefold()):
        rest = ps[len(rs) + 1:]
    else:
        try:
            rel = _duplicate_as_path(path).relative_to(_duplicate_as_path(root))
            rest = str(rel).replace("\\", "/")
        except Exception:
            return False
    parts = [p for p in rest.replace("\\", "/").split("/") if p and p not in (".",)]
    return len(parts) == 1


def sequel_loose_archive_hit(original, destination, root) -> bool:
    """散落在处理根下、文件名带续作标记、计划目标季目录为 Season 01 → 应文件夹归档。"""
    if series_directory_under_root(original, root) is not None:
        return False
    if not path_is_directly_under_root(original, root):
        return False
    if season_directory_number_under_root(destination, root) != 1:
        return False
    stem = strip_release_brackets_for_sequel(_duplicate_as_path(original).stem)
    return max_sequel_season_number(stem) is not None


def sequel_series_folder_review_hit(original, destination, root) -> bool:
    """已在系列目录内：源系列目录名带续作标记、目标季目录 Season 01 → 原地待确认。

    文件名显式 S00 时排除（特典进 Season 00 通常目标也不是 Season 01）。
    """
    src_series = series_directory_under_root(original, root)
    if not src_series:
        return False
    if max_sequel_season_number(src_series) is None:
        return False
    if season_directory_number_under_root(destination, root) != 1:
        return False
    if any(n == 0 for n in filename_explicit_sxx_numbers(_duplicate_as_path(original).stem)):
        return False
    return True


def sequel_loose_archive_destination(original, root):
    """零散续作归档目标：<处理根>/<原始文件名去扩展名>/<原始文件名>。"""
    orig = _duplicate_as_path(original)
    root_p = _duplicate_as_path(root)
    return root_p / orig.stem / orig.name


def is_sequel_bundle_sidecar(video_stem: str, other_path) -> bool:
    """同名外挂字幕或同名 zip/rar/7z（字幕或字体包都跟随归档）。"""
    other = _duplicate_as_path(other_path)
    ext = other.suffix.lower()
    if ext not in SUBTITLE_EXTENSIONS and ext not in SEQUEL_BUNDLE_ARCHIVE_EXTENSIONS:
        return False
    stem = other.stem
    if stem == video_stem:
        return True
    if stem.startswith(video_stem + "."):
        return True
    return False



# --- BEGIN difficult_review_list 辅助函数（插入） ---
# 少量疑难待确认清单：只收录判断不确定的身份/合并类留审。
# 明确规则留审（同集较差版本、qB 未下完、系列目录续作规则留审等）不列入。
# 目录范围与单集身份待确认（episode_container_ambiguous）也不列入：数量通常很大，
# 更像整季打包范围留下的规则待确认，不是少量身份疑难。
# 多集标记待确认（multi_episode）与 legacy_dependency_review 暂不列入（原因口径未收紧到疑难）。
# 按原因分组计数；单类视频数不超过 DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD
# 视为「少量」并逐项写分析；超过则标「反复出现」，仍列出，不当成可略过的少数情况。
# 不新增交互询问，不阻塞运行。整夹待确认会展开夹内视频及同名跟随文件。
# 日志若只写文件名：在处理根下按同名唯一匹配补全路径；0 个或多个同名则写明无法定位，不编造路径。

DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD = 40

# (code, 标题关键字或括号码) —— 命中且未被排除规则挡住时计入疑难清单
_DIFFICULT_REVIEW_CODE_HINTS = (
    ("sequel_mark_identity", "续作标记不一致"),
    ("named_part_identity", "篇章作品身份待确认"),
    ("title_mismatch", "作品匹配待确认"),
    ("side_work_container", "作品容器待确认"),
    ("season_repartition_review", "季数重划分待确认"),
    ("season_evidence_conflict", "季数证据冲突"),
)

# 明确规则留审 / 暂不纳入疑难清单的原因（即使文案里也有「待确认」）
_DIFFICULT_REVIEW_EXCLUDE_HINTS = (
    "duplicate_version_inferior",
    "duplicate_keep",
    "同集较差版本",
    "同集多版本身份存疑，跳过优选",  # 优选跳过说明，不是疑难清单主体
    "qb_incomplete",
    "qB 未下载完",
    "未下载完",
    "sample_src_dest",
    "源样片目标正片",
    "续作系列目录待确认",
    "续作系列目录改名待确认",
    "sequel_series_dir_rename_hold",
    "sequel_series_folder",
    "阶段提案已阻止",
    "阶段提案未尝试",
    # 整季打包等范围规则待确认：数量大，不作为少量身份疑难
    "episode_container_ambiguous",
    "目录范围与单集身份待确认",
    # 暂不纳入：多集标记与仅写「原实体/分组被拒绝」的依赖留审
    "multi_episode",
    "多集标记待确认",
    "legacy_dependency_review",
)


def difficult_review_category(issue: str):
    """若 issue 属于判断不确定的疑难项，返回 (code, label)；否则返回 None。

    不写死作品名。先排除明确规则留审，再按已知原因码/标题匹配。
    """
    if not issue:
        return None
    text = str(issue)
    low = text.casefold()
    for hint in _DIFFICULT_REVIEW_EXCLUDE_HINTS:
        if hint.casefold() in low or hint in text:
            return None
    for code, label in _DIFFICULT_REVIEW_CODE_HINTS:
        if code in text or label in text:
            return (code, label)
    # 括号内原因码：……（some_code）：……
    m = re.search(r"[（(]([a-z][a-z0-9_]{2,})[）)]", text)
    if m:
        code = m.group(1)
        for known, label in _DIFFICULT_REVIEW_CODE_HINTS:
            if code == known:
                return (known, label)
        # 未知但像身份/匹配类（已被排除列表挡住的原因不会走到这里）
        if any(k in code for k in ("identity", "mismatch", "container")):
            return (code, code)
    return None


def difficult_review_analysis(code: str, issue: str):
    """通用分析文案：为什么不自动处理 / 判断 / 建议。不写死作品名。"""
    templates = {
        "sequel_mark_identity": (
            "同级目录标题相近，但续作标记不一致；自动合并会把文件改到错误作品目录。",
            "按既有规则不自动合并、不改用对方标题；相关文件留在原系列目录待确认。",
            "请用户手动辨别这些文件应归属哪一部作品/哪一季目录，再决定是否搬移或改名。",
        ),
        "named_part_identity": (
            "具名篇章/部分标记与更短系列前缀不能自动视为同一落点。",
            "身份证据不足或不允许自动并进该前缀目录；保持待确认。",
            "请用户核对篇章与主目录关系后，再手动整理。",
        ),
        "title_mismatch": (
            "文件名检索到的作品与所在/目标目录无法可靠认作同一部。",
            "不自动并进该目录；保留待确认。",
            "请用户核对作品身份后再手动处理。",
        ),
        "side_work_container": (
            "文件与带 OAD/OVA/剧场版等标记的容器关系无法自动确定。",
            "不自动进入该容器（或不能仅凭现有证据留下）。",
            "请用户确认正片/外传归属后手动处理。",
        ),
        "season_repartition_review": (
            "季号重划分证据冲突或会打散既有同集关系。",
            "不自动改季号或重分区。",
            "请用户核对季号证据后手动处理。",
        ),
        "season_evidence_conflict": (
            "多处季数证据冲突。",
            "未按其中任一方自动改季号。",
            "请用户核对季号后手动处理。",
        ),
    }
    why, judgment, suggestion = templates.get(
        code,
        (
            "现有自动规则无法在不误伤的前提下决定落点。",
            issue or "保持待确认，不改名/合并。",
            "请用户手动核对作品身份、季号与目标目录后再处理。",
        ),
    )
    return why, judgment, suggestion


def iter_difficult_review_videos(path):
    """列出路径下（或自身）的视频文件；目录则递归。只读，不改落点。"""
    p = Path(path)
    out = []
    try:
        if p.is_file() and is_video_file(p.name):
            return [p]
        if not p.exists():
            return []
        if p.is_dir():
            for item in sorted(p.rglob("*")):
                try:
                    if item.is_file() and is_video_file(item.name):
                        out.append(item)
                except OSError:
                    continue
    except OSError:
        return []
    return out


def list_difficult_review_sidecars(video_path):
    """同目录同名外挂字幕与同名 zip/rar/7z（含字体包）。字体包不算有字幕证据。"""
    video = Path(video_path)
    parent = video.parent
    stem = video.stem
    found = []
    try:
        if not parent.is_dir():
            return found
        for other in sorted(parent.iterdir()):
            try:
                if not other.is_file():
                    continue
                if other == video:
                    continue
                if is_sequel_bundle_sidecar(stem, other):
                    found.append(other)
            except OSError:
                continue
    except OSError:
        return found
    return found


def build_difficult_review_basename_index(root_path, max_depth: int = 4):
    """处理根下按文件名索引视频路径（只读）。用于日志仅有文件名时补全。

    不写死作品名。深度默认覆盖「系列/Season xx/文件」。
    返回 dict[name] -> list[str 路径]。
    """
    index = {}
    if root_path is None:
        return index
    root = Path(root_path)
    try:
        if not root.exists() or not root.is_dir():
            return index
    except OSError:
        return index

    def walk(cur: Path, depth: int):
        if depth > max_depth:
            return
        try:
            for item in cur.iterdir():
                try:
                    if item.is_file():
                        if is_video_file(item.name):
                            index.setdefault(item.name, []).append(str(item))
                    elif item.is_dir():
                        name = item.name
                        if name in {".git", "__pycache__", ".cache", "node_modules"}:
                            continue
                        walk(item, depth + 1)
                except OSError:
                    continue
        except OSError:
            return

    walk(root, 0)
    return index


def resolve_difficult_review_path(path, root_path=None, basename_index=None, path_hints=None):
    """尽量把日志里的路径补成可定位的完整路径；找不到或无法唯一确定则说明原因。

    返回 (resolved_path: Path, locate_note: str|None, located: bool)
    - located=True：路径指向现有文件或目录，可用于展开/列跟随文件
    - located=False：保持原路径字符串语义，locate_note 说明无法定位（不编造）
    path_hints: 可选 dict[文件名] -> 候选完整路径列表（例如来自已保存计划）；
      仅当候选路径当前仍存在时才采用；多个现存候选同样视为无法唯一确定。
    """
    raw = str(path or "").strip()
    if not raw:
        return Path("."), "无法定位完整路径：日志路径为空", False
    p = Path(raw)
    try:
        if p.exists():
            return p, None, True
    except OSError:
        pass

    name = p.name
    candidates = []

    if root_path is not None and name:
        try:
            cand = Path(root_path) / name
            if cand.exists():
                candidates.append(str(cand))
        except OSError:
            pass

    if path_hints and name in path_hints:
        for hint in path_hints.get(name) or []:
            try:
                hp = Path(hint)
                if hp.exists():
                    candidates.append(str(hp))
            except OSError:
                continue

    if basename_index is not None and name in basename_index:
        candidates.extend(basename_index.get(name) or [])

    uniq = []
    seen = set()
    for c in candidates:
        key = str(Path(c))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)

    if len(uniq) == 1:
        resolved = Path(uniq[0])
        note = None
        if str(resolved) != raw:
            note = "已按处理根下唯一同名（或仍存在的计划路径）补全完整路径"
        return resolved, note, True
    if len(uniq) == 0:
        if p.parent == Path(".") or (not p.is_absolute() and len(p.parts) == 1):
            return p, (
                "无法定位完整路径：日志仅有文件名，处理根下未找到同名文件"
                "（已保存计划中的路径若已不存在也不会编造）"
            ), False
        return p, "无法定位完整路径：给定路径当前不存在，且处理根下无唯一同名可补全", False
    return p, (
        f"无法定位完整路径：日志仅有文件名，处理根下（或计划提示）存在多个同名（{len(uniq)} 个），"
        "无法唯一确定，不编造路径"
    ), False


def build_difficult_review_entries(
    review_items,
    root_path=None,
    basename_index=None,
    path_hints=None,
):
    """由 [(path, issue), ...] 生成按原因分组的疑难清单结构。

    review_items 中的 path 可以是文件或整夹。整夹会展开为夹内视频。
    若路径无法定位，仍列出原路径并写明原因，不编造落点。
    返回 list[dict]: code, label, issue_samples, minority, video_count,
    folder_count, videos[list of {path, sidecars, source_folder, note}]
    """
    if basename_index is None and root_path is not None:
        basename_index = build_difficult_review_basename_index(root_path)

    groups = {}  # 码点 -> 字典
    for raw_path, issue in review_items:
        cat = difficult_review_category(issue)
        if not cat:
            continue
        code, label = cat
        g = groups.get(code)
        if g is None:
            g = {
                "code": code,
                "label": label,
                "issue_samples": [],
                "folders": set(),
                "videos": [],
                "seen_videos": set(),
            }
            groups[code] = g
        if issue and issue not in g["issue_samples"] and len(g["issue_samples"]) < 5:
            g["issue_samples"].append(str(issue))

        path, locate_note, located = resolve_difficult_review_path(
            raw_path,
            root_path=root_path,
            basename_index=basename_index,
            path_hints=path_hints,
        )

        is_dir = False
        if located:
            try:
                is_dir = path.is_dir()
            except OSError:
                is_dir = False

        if located and is_dir:
            g["folders"].add(str(path))
            videos = iter_difficult_review_videos(path)
            for vp in videos:
                key = str(vp)
                if key in g["seen_videos"]:
                    continue
                g["seen_videos"].add(key)
                note = "因系列/容器目录整夹待确认一并列出，请用户手动辨别"
                try:
                    rel = vp.relative_to(path)
                    if len(rel.parts) >= 2 and rel.parts[0].lower().startswith("season"):
                        note = (
                            f"位于 {rel.parts[0]}；因上级系列目录整夹待确认一并跳过/列出，"
                            f"非单独对该文件做了另一套身份判定"
                        )
                except (ValueError, OSError):
                    pass
                if locate_note:
                    note = f"{locate_note}；{note}"
                g["videos"].append({
                    "path": str(vp),
                    "sidecars": [str(s) for s in list_difficult_review_sidecars(vp)],
                    "source_folder": str(path),
                    "note": note,
                })
            continue

        if located:
            videos = iter_difficult_review_videos(path)
            if not videos and is_video_file(path.name):
                videos = [path]
            for vp in videos:
                key = str(vp)
                if key in g["seen_videos"]:
                    continue
                g["seen_videos"].add(key)
                parent = str(vp.parent)
                g["folders"].add(parent)
                note = "单项待确认，请用户手动辨别"
                if locate_note:
                    note = f"{locate_note}；{note}"
                g["videos"].append({
                    "path": str(vp),
                    "sidecars": [str(s) for s in list_difficult_review_sidecars(vp)],
                    "source_folder": parent,
                    "note": note,
                })
            continue

        # 无法定位：仍记录，便于用户对照日志；不编造跟随文件
        key = str(path)
        if key in g["seen_videos"]:
            continue
        g["seen_videos"].add(key)
        parent = str(path.parent) if path.parent != Path(".") else "(未定位)"
        g["folders"].add(parent)
        g["videos"].append({
            "path": str(path),
            "sidecars": [],
            "source_folder": parent,
            "note": locate_note or "无法定位完整路径",
        })

    result = []
    for code, g in sorted(groups.items(), key=lambda kv: kv[0]):
        vcount = len(g["videos"])
        fcount = len(g["folders"])
        minority = vcount <= DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD
        why, judgment, suggestion = difficult_review_analysis(
            code, g["issue_samples"][0] if g["issue_samples"] else ""
        )
        result.append({
            "code": code,
            "label": g["label"],
            "issue_samples": list(g["issue_samples"]),
            "minority": minority,
            "video_count": vcount,
            "folder_count": fcount,
            "why": why,
            "judgment": judgment,
            "suggestion": suggestion,
            "videos": g["videos"],
        })
    return result


def format_difficult_review_report(entries, meta=None):
    """纯文本清单，便于日志旁阅读。"""
    meta = meta or {}
    lines = []
    lines.append("少量疑难待确认清单")
    lines.append(f"生成时间: {meta.get('time') or time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"模式: {meta.get('mode') or '预览'}")
    lines.append(f"版本: {meta.get('version') or VERSION}")
    if meta.get("root"):
        lines.append(f"处理根: {meta['root']}")
    lines.append(
        "口径: 只收录判断不确定的身份/合并疑难项；"
        "明确较差版本、qB 未下完、系列目录续作规则留审等不列入。"
        "目录范围与单集身份待确认（episode_container_ambiguous）不列入："
        "该类通常数量很大，更像整季打包范围留下的规则待确认，不是少量身份疑难。"
        "多集标记待确认（multi_episode）与 legacy_dependency_review 暂不列入。"
        f"按原因分组计数；单类视频数 ≤ {DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD} 视为少量并逐项写分析；"
        "超过则标「反复出现」，仍列出，不当成可略过的少数情况。"
        "整夹待确认会列出夹内视频；同名字幕与同名 zip/rar/7z（含字体包）列在对应视频下"
        "（字体包不作为有字幕的证据）。"
        "若日志仅有文件名：在处理根下按同名唯一匹配补全路径并列出跟随文件；"
        "找不到或同名不唯一则写明无法定位，不编造路径。"
        "无交互询问，不阻塞运行。"
    )
    lines.append("=" * 60)
    if not entries:
        lines.append("（本轮没有符合口径的少量疑难项）")
        lines.append("")
        return "\n".join(lines) + "\n"

    total_v = sum(e["video_count"] for e in entries)
    lines.append(f"原因类数: {len(entries)}；视频合计: {total_v}")
    lines.append("")
    for e in entries:
        kind = "少量疑难" if e["minority"] else "反复出现（不再当作少数情况略过）"
        lines.append(f"## 原因: {e['label']}（{e['code']}）")
        lines.append(f"分类: {kind}（{e['video_count']} 个视频 / {e['folder_count']} 个目录）")
        lines.append(f"为什么不自动处理: {e['why']}")
        lines.append(f"判断: {e['judgment']}")
        lines.append(f"建议: {e['suggestion']}")
        if e.get("issue_samples"):
            lines.append(f"日志原文样例: {e['issue_samples'][0]}")
        lines.append("")
        by_folder = {}
        for v in e["videos"]:
            by_folder.setdefault(v.get("source_folder") or "(unknown)", []).append(v)
        for folder, videos in sorted(by_folder.items(), key=lambda kv: kv[0]):
            lines.append(f"### 目录: {folder}")
            for v in videos:
                lines.append(f"- 视频: {v['path']}")
                if v.get("note"):
                    lines.append(f"  说明: {v['note']}")
                if v.get("sidecars"):
                    for s in v["sidecars"]:
                        lines.append(f"  - 跟随: {s}")
                else:
                    lines.append("  - 跟随: （无同名字幕/压缩包）")
            lines.append("")
        lines.append("-" * 40)
        lines.append("")
    return "\n".join(lines) + "\n"
# --- END difficult_review_list 辅助函数 ---



# ============== qBittorrent 未下载完检查（可选） ==============
# 默认不配置、不启用：未提供 qB 地址时完全不做 qB 判断，所有文件按原有逻辑处理。
# 配置来源优先级：命令行参数 > 环境变量 > 此处常量。
#   地址：      --qb-url         / 环境变量 QB_URL        / QB_WEB_URL
#   用户名：    --qb-username    / 环境变量 QB_USERNAME    / QB_USERNAME
#   密码：      --qb-password    / 环境变量 QB_PASSWORD    / QB_PASSWORD（不要把真实密码写进将要发布的代码）
#   qB 保存根： --qb-save-path   / 环境变量 QB_SAVE_PATH   / QB_SAVE_PATH（qB 容器内的保存根，如 /downloads）
#   本地对应根：--qb-local-root  / 环境变量 QB_LOCAL_ROOT  / QB_LOCAL_ROOT（本机看到的同一目录；留空＝本次处理根）
# 支持 qB 的两种访问方式：需要登录（/api/v2/auth/login 取 cookie）和同局域网免认证。
# 密码只用于登录请求，不写入日志、计划文件或变更记录。
QB_WEB_URL = ""
QB_USERNAME = ""
QB_PASSWORD = ""
QB_SAVE_PATH = ""
QB_LOCAL_ROOT = ""
# 单次 qB 请求超时（秒），连接与读取都受限，避免预览卡住
QB_API_TIMEOUT = 5
# 附加信号：qB 开启「为不完整的文件添加扩展名 .!qB」时，磁盘上会出现 <文件名>.!qB
QB_INCOMPLETE_SUFFIX = ".!qb"


def _qb_pick_config(cli_value, env_name: str, const_value) -> Tuple[str, str]:
    """按 命令行 > 环境变量 > 脚本常量 取一个 qB 配置值，返回 (值, 来源)。空白视为未提供。"""
    if cli_value is not None and str(cli_value).strip():
        return str(cli_value).strip(), "命令行"
    env_value = os.environ.get(env_name)
    if env_value is not None and str(env_value).strip():
        return str(env_value).strip(), "环境变量"
    if const_value is not None and str(const_value).strip():
        return str(const_value).strip(), "脚本常量"
    return "", ""


def resolve_qb_settings(cli: Optional[dict] = None) -> dict:
    """汇总 qB 未下载完检查的配置；不打印、不记录密码。"""
    cli = cli or {}
    url, url_src = _qb_pick_config(cli.get("url"), "QB_URL", QB_WEB_URL)
    username, _ = _qb_pick_config(cli.get("username"), "QB_USERNAME", QB_USERNAME)
    password, _ = _qb_pick_config(cli.get("password"), "QB_PASSWORD", QB_PASSWORD)
    save_path, _ = _qb_pick_config(cli.get("save_path"), "QB_SAVE_PATH", QB_SAVE_PATH)
    local_root, _ = _qb_pick_config(cli.get("local_root"), "QB_LOCAL_ROOT", QB_LOCAL_ROOT)
    return dict(url=url.rstrip("/"), url_source=url_src, username=username, password=password,
                save_path=save_path, local_root=local_root)


def _qb_posix_parts(text) -> List[str]:
    return [p for p in str(text or "").replace("\\", "/").split("/") if p and p != "."]


def qb_relative_under_save_root(torrent_save_path, file_name, qb_save_root) -> Optional[str]:
    """qB 中某文件相对 qB 保存根的相对路径（/ 分隔）；不在保存根下或含 .. 时返回 None。

    文件完整路径 = 种子 save_path + 文件 name（name 可能含子目录）。
    qb_save_root 为空时，退化为直接使用文件 name（即假定种子都直接保存在与本地根对应的目录）。
    """
    name = str(file_name or "").replace("\\", "/")
    if name.startswith("/"):
        full_parts = _qb_posix_parts(name)
    else:
        full_parts = _qb_posix_parts(torrent_save_path) + _qb_posix_parts(name)
    if ".." in full_parts:
        return None
    root_parts = _qb_posix_parts(qb_save_root)
    if root_parts:
        if len(full_parts) <= len(root_parts):
            return None
        if [p.casefold() for p in full_parts[:len(root_parts)]] != [p.casefold() for p in root_parts]:
            return None
        rel_parts = full_parts[len(root_parts):]
    else:
        rel_parts = _qb_posix_parts(name)
    return "/".join(rel_parts) if rel_parts else None


def qb_relative_to_local_path(relative, local_root) -> Path:
    """把相对路径拼到本地对应根下（本地为 Windows 盘符路径时同样适用）。"""
    parts = _qb_posix_parts(relative)
    base = str(local_root)
    sep = "\\" if ("\\" in base and "/" not in base) or re.match(r"^[A-Za-z]:", base) else "/"
    base = base.rstrip("/\\")
    return Path(base + sep + sep.join(parts)) if parts else Path(base)


def qb_local_path_to_relative(path, local_root) -> Optional[str]:
    """本地路径相对本地对应根的相对路径（/ 分隔，保留大小写）；不在其下返回 None。"""
    ps = _duplicate_path_str(path)
    rs = _duplicate_path_str(local_root).rstrip("/")
    if not ps or not rs:
        return None
    if not ps.casefold().startswith((rs + "/").casefold()):
        return None
    rel = ps[len(rs) + 1:]
    return rel or None


def format_qb_progress_percent(progress) -> str:
    """进度小数转百分比文字，如 0.978 → 97.8%。"""
    try:
        pct = float(progress) * 100.0
    except (TypeError, ValueError):
        return "未知"
    text = f"{pct:.1f}".rstrip("0").rstrip(".")
    return f"{text}%"


def strip_qb_incomplete_suffix(name: str) -> str:
    """去掉文件名末尾的 .!qB（大小写不敏感）。"""
    text = str(name or "")
    if text.casefold().endswith(QB_INCOMPLETE_SUFFIX):
        return text[: -len(QB_INCOMPLETE_SUFFIX)]
    return text


def fetch_qb_incomplete_files(settings: dict):
    """只读查询 qB：返回 (未完成文件列表, 错误说明)。出错时列表为空、错误说明非空。

    未完成文件列表元素：dict(relative=相对 qB 保存根的路径, progress=进度或 None, state=种子状态)。
    支持免认证与登录两种方式；登录失败时若接口本身可读（免认证）仍继续。密码不写入日志。
    """
    base = settings["url"]
    username = settings.get("username") or ""
    password = settings.get("password") or ""
    if password:
        _register_secret(password)
    timeout = (QB_API_TIMEOUT, QB_API_TIMEOUT)
    session = requests.Session()
    # 局域网内的 qB 不走系统/环境代理，避免代理导致连不上
    session.trust_env = False
    login_error = None
    try:
        if username or password:
            resp = session.post(
                base + "/api/v2/auth/login",
                data={"username": username, "password": password},
                headers={"Referer": base, "Origin": base},
                timeout=timeout,
            )
            body = (resp.text or "").strip()
            if resp.status_code == 403:
                login_error = "登录被拒绝（IP 可能已被 qB 封禁）"
            elif resp.status_code != 200 or body != "Ok.":
                login_error = "登录失败（用户名或密码不正确）"
        resp = session.get(base + "/api/v2/torrents/info", timeout=timeout)
        if resp.status_code in (401, 403):
            return [], login_error or "需要登录但未提供正确的用户名/密码"
        if resp.status_code != 200:
            return [], f"种子列表请求返回 HTTP {resp.status_code}"
        torrents = resp.json()
        if not isinstance(torrents, list):
            return [], "种子列表格式异常"
        incomplete = []
        for torrent in torrents:
            if not isinstance(torrent, dict) or not torrent.get("hash"):
                continue
            fresp = session.get(
                base + "/api/v2/torrents/files",
                params={"hash": torrent.get("hash")},
                timeout=timeout,
            )
            if fresp.status_code != 200:
                return [], f"文件列表请求返回 HTTP {fresp.status_code}"
            files = fresp.json()
            if not isinstance(files, list):
                return [], "文件列表格式异常"
            for f in files:
                if not isinstance(f, dict):
                    continue
                try:
                    progress = float(f.get("progress"))
                except (TypeError, ValueError):
                    continue
                if progress >= 1.0:
                    continue
                rel = qb_relative_under_save_root(
                    torrent.get("save_path"), f.get("name"), settings.get("save_path")
                )
                if rel is None:
                    continue
                incomplete.append(dict(
                    relative=rel,
                    progress=progress,
                    state=str(torrent.get("state") or ""),
                ))
        return incomplete, None
    except requests.exceptions.Timeout:
        return [], "连接超时"
    except requests.exceptions.ConnectionError:
        return [], "连接失败"
    except ValueError:
        return [], "返回内容不是有效 JSON"
    except requests.exceptions.RequestException as exc:
        return [], f"请求异常（{type(exc).__name__}）"
    except Exception as exc:  # 任何意外都不应中断预览
        return [], f"未预期错误（{type(exc).__name__}）"
    finally:
        try:
            session.close()
        except Exception:
            pass


def duplicate_version_identity_issue(path_a, path_b) -> Optional[str]:
    """样片对正片、或来源目录作品标题明显不是同一部时，不按画质重复优选。

    注意：全局 titles_are_same_work 偏宽（共同前缀也可能判同作），此处对目录名再用
    中文集合差异做一道收紧，避免把第1季/第2季标题目录当成同一集的两个版本。
    """
    fa = strip_year_parens(strip_conflict_suffix(_duplicate_series_folder_name(path_a)))
    fb = strip_year_parens(strip_conflict_suffix(_duplicate_series_folder_name(path_b)))
    if not fa or not fb:
        return None
    a_sample = bool(_SAMPLE_FOLDER_RE.search(fa) or _SAMPLE_FOLDER_RE.search(_duplicate_as_path(path_a).name))
    b_sample = bool(_SAMPLE_FOLDER_RE.search(fb) or _SAMPLE_FOLDER_RE.search(_duplicate_as_path(path_b).name))
    if a_sample != b_sample:
        return f"样片与正片身份不同，不按重复版本优选（{fa} / {fb}）"
    na = normalize_title_for_compare(fa)
    nb = normalize_title_for_compare(fb)
    if not na or not nb or na == nb:
        return None
    if is_distinct_side_work(fa, fb):
        return f"来源目录侧作品标记不同，不按重复版本优选（{fa} / {fb}）"
    part_issue = named_part_identity_review_issue(fa, fb)
    if part_issue:
        return f"来源目录篇章身份不同，不按重复版本优选（{fa} / {fb}）"
    ca, cb = set(cjk_chars(na)), set(cjk_chars(nb))
    if ca and cb:
        inter = len(ca & cb)
        union = len(ca | cb) or 1
        # 两边都有独有中文字，且整体重合偏低：多半是不同季/不同副标题目录
        if (ca - cb) and (cb - ca) and (inter / union) < 0.85:
            return f"来源目录作品名不一致，不按重复版本优选（{fa} / {fb}）"
    if cjk_chars(fa) and cjk_chars(fb) and not titles_are_same_work(fa, fb):
        return f"来源目录作品名不一致，不按重复版本优选（{fa} / {fb}）"
    return None


def duplicate_episode_group_key(dest_path) -> Optional[str]:
    """按目标季目录 + SxxEyy 归并同一集；忽略扩展名与集号后的 _2/_3 冲突后缀。"""
    dest = _duplicate_as_path(dest_path)
    stem = dest.stem
    m = re.search(r"(.*?)(S\d{1,2}E\d{1,3}(?:\.\d+)?)(?:_\d+)?$", stem, re.IGNORECASE)
    if not m:
        return None
    return str(dest.parent / f"{m.group(1)}{m.group(2)}").casefold()


def prefer_duplicate_video_version(a: dict, b: dict) -> Tuple[Optional[str], str]:
    """比较两个版本，返回 (\'a\'|\'b\'|None, 理由)。

    顺序：身份冲突由调用方先排除；此处假设已是同一集。
    1) 分辨率明显掉档 → 留高分辨率；
    2) 一方明确无字幕、另一方有字幕 → 留有字幕；
       「探测不到字幕轨且无外挂」不得当成无字幕，除非 overrides 明确 has_subtitles=False；
    3) 同编码且双方码率已知、达到明显档差（≥DUPLICATE_BITRATE_DOMINANCE_RATIO）→
       先留高码率，避免字幕档压过数倍码率差距；
    4) 同分辨率下两边字幕档都明确且不同 → 字幕档优先于编码小差距；
       一方字幕档明确、另一方未知且编码没有形成明确差异 → 不自动判定；
    5) 跨已知编码 → 留更高编码档（HEVC/AV1 优于 AVC）；编码未知 → 不自动判定；
    6) 同编码比已知位深；码率同档时不再由未知字幕档强行判定。
    扩展名与目录 _N 不参与比较。
    """
    def res(x):
        return x.get("resolution") or 0

    def codec_rank(x):
        return _CODEC_RANK.get(x.get("codec") or "", 0)

    def tier(x):
        t = x.get("subtitle_tier")
        return int(t) if t is not None else None

    ra, rb = res(a), res(b)
    if ra and rb and ra != rb:
        winner = "a" if ra > rb else "b"
        return winner, f"分辨率明显掉档，保留 {max(ra, rb)}p"

    ha, hb = a.get("has_subtitles"), b.get("has_subtitles")
    if ha is False and hb is True:
        return "b", "一方明确无字幕，保留有字幕的版本（字幕优先于编码）"
    if hb is False and ha is True:
        return "a", "一方明确无字幕，保留有字幕的版本（字幕优先于编码）"

    # 同编码且双方码率已知：明显档差的码率先于字幕档和编码小差异决定。
    ba, bb = a.get("bitrate_kbps"), b.get("bitrate_kbps")
    if (
        a.get("codec")
        and a.get("codec") == b.get("codec")
        and ba and bb and ba > 0 and bb > 0
    ):
        ratio = max(ba, bb) / min(ba, bb)
        if ratio >= DUPLICATE_BITRATE_DOMINANCE_RATIO:
            winner = "a" if ba > bb else "b"
            return winner, (
                f"同编码下码率明显更高（≥{DUPLICATE_BITRATE_DOMINANCE_RATIO:.1f}x，"
                f"{max(ba, bb):.0f} kbps 对 {min(ba, bb):.0f} kbps），"
                "码率档差优先于字幕档/编码小差异"
            )
    # 无法证明「完全无字幕」时，不把未知当成无字幕；两侧都当作「有字幕语境」进入后续比较
    ta, tb = tier(a), tier(b)
    if ta is not None and tb is not None and ta != tb and (not ra or not rb or ra == rb):
        winner = "a" if ta > tb else "b"
        return winner, "同分辨率下字幕档优先于编码小差距，保留更高字幕档"
    if (ta is not None) != (tb is not None):
        # 一方字幕档明确、另一方未知：
        # - 跨已知编码不同 → 不在此停，继续走编码档比较；
        # - 编码相同或编码未知 → 码率已在上面按档差比较过，剩余证据不足时不自动判定。
        ca0, cb0 = codec_rank(a), codec_rank(b)
        cross_known = bool(ca0 and cb0 and ca0 != cb0)
        if not cross_known:
            if not ca0 or not cb0:
                return None, "对侧编码未知，且一方字幕档明确、另一方字幕档未知，不自动判定"
            return None, "一方字幕档明确、另一方字幕档未知且编码没有形成明确差异，不自动判定"

    ca, cb = codec_rank(a), codec_rank(b)
    if ca and cb and ca != cb:
        winner = "a" if ca > cb else "b"
        return winner, "两边都有字幕语境下跨编码保留更高编码档（HEVC/AV1 优于 AVC）"
    # 对侧编码未知时不自动判定（t219u）：
    # 补探证明「编码未知」的一侧也可能是 HEVC-10bit，甚至双语（37 个因此被降级的文件中有 8 个是 HEVC-10bit，
    # 其中 2 个双语）。所以已知一侧即使是 HEVC/AV1，也不把编码未知的对侧标成较差；
    # 已知一侧是 AVC 时同样不自动判定。探测或文件名补齐对侧编码后，再按上面的跨编码规则比较。
    if (ca and not cb) or (cb and not ca):
        return None, "对侧编码未知，不自动判定"

    # 同编码：已知位深时 10bit 优于 8bit；一方未知则不把未知当 8bit
    da, db = a.get("bit_depth"), b.get("bit_depth")
    if a.get("codec") and a.get("codec") == b.get("codec") and da and db and da != db:
        winner = "a" if da > db else "b"
        return winner, "同编码下保留更高位深"

    return None, "证据不足，不自动优选"


def strip_spinoff_markers(name: str) -> str:
    """从标题中移除外传标记；不证明新的官方名称。"""
    text = traditional_to_simplified(name or "")
    text = SPINOFF_MARKER_RE.sub(" ", text)
    return re.sub(r"[\s_\-]+", " ", text).strip()


def container_has_spinoff_marker(name: str) -> bool:
    return bool(SPINOFF_MARKER_RE.search(traditional_to_simplified(name or "")))


def filename_has_main_series_season(filename: str) -> bool:
    """仅当文件名本身（不是目录名）带有唯一且明确的正片季号 >= 1 时为真。"""
    if is_special_episode(filename):
        return False
    values, issues = season_marker_evidence(filename, filename=True)
    if issues or len(set(values)) > 1:
        return False
    if values and min(values) >= 1:
        return True
    season, episode = extract_season_and_episode(filename)
    return season is not None and season >= 1 and episode is not None


def side_work_container_review_issue(src, dst) -> str:
    """正片系列文件不得规划进带 OAD/OVA/剧场版标记的容器。"""
    src, dst = Path(src), Path(dst)
    if not filename_has_main_series_season(src.name):
        return ""
    # 文件名本身带外传措辞时，归入该容器。
    if container_has_spinoff_marker(src.name):
        return ""
    containers = [dst.name, dst.parent.name]
    if re.match(r"(?i)season\s*\d{1,2}$", dst.parent.name):
        containers.append(dst.parent.parent.name)
    if any(container_has_spinoff_marker(part) for part in containers if part):
        return ("作品容器待确认（side_work_container）："
                "文件有明确正片季号，不能进入带 OAD/OVA/剧场版等标记的目录")
    return ""


def _rename_identity_review_issue(src, dst, directories=(), series=""):
    """传统视频组合与仅字幕辅助函数共用的负证据。"""
    src, dst = Path(src), Path(dst)
    issue = (season_review_issue(src.name, directories, series)
             or season_review_issue(dst.name, directories, series))
    source_claims, _ = season_marker_evidence(src.name, filename=True)
    target_claims, _ = season_marker_evidence(dst.name, filename=True)
    if not issue and source_claims and target_claims and set(source_claims) != set(target_claims):
        issue = f"季数证据冲突（未按其中任一方自动改季号）：文件={source_claims}；拟定名称={target_claims}"
    if not issue:
        issue = side_work_container_review_issue(src, dst)
    if not issue:
        # 作品证据止于规范集号；其后的标题不算篇章。
        marker = r"(?i)(?<![A-Za-z0-9])S\d{1,2}EP?\d{1,3}(?![A-Za-z0-9])"
        left, right = (re.split(marker, p.stem, maxsplit=1)[0] for p in (src, dst))
        if _NAMED_PART_EVIDENCE_RE.findall(left) != _NAMED_PART_EVIDENCE_RE.findall(right):
            issue = named_part_identity_review_issue(left, right)
    return issue


# 发布字幕后缀惯例；不做语言/内容检测，也不做 ISO 代码重映射。
SUBTITLE_LOCAL_ALIASES = frozenset({
    "sc", "tc", "jpsc", "jptc", "简体", "簡體", "繁体", "繁體",
    "简体中文", "簡體中文", "繁体中文", "繁體中文", "简日", "簡日", "繁日",
    "简日双语", "簡日雙語", "繁日双语", "繁日雙語",
})
SUBTITLE_COMPOUND_ALIASES = frozenset({
    "sc", "tc", "简体", "簡體", "繁体", "繁體",
    "简体中文", "簡體中文", "繁体中文", "繁體中文",
})


def _subtitle_review_error(code, item, video, **detail):
    explanation = {"sidecar_tag_ambiguous": "字幕标签不在显式允许表，不猜版本或语言",
                   "sidecar_owner_ambiguous": "字幕可能属于多个视频，需人工确认",
                   "bundle_collision": "字幕目标发生同名或大小写碰撞"}.get(code, "字幕待确认")
    error = UnsafeComponentError(f"{code}: {item}（{explanation}）")
    error.subtitle_evidence = dict(reason_code=code, subtitle_path=str(item),
                                   video_path=str(video), **detail)
    return error


def matching_subtitle_plan(video_src: Path, video_dst: Path, *, source_context=None):
    """单一的字幕精确词干/允许表引擎；可选传统来源视图，不推断内容。"""
    src, dst = Path(video_src), Path(video_dst)
    try:
        entries = source_context.entries(src.parent) if source_context is not None else list(src.parent.iterdir())
    except FileNotFoundError:
        if source_context is not None:
            raise
        return []
    is_file = source_context.is_file if source_context is not None else lambda p: p.is_file()
    if source_context is not None:
        # 原始同目录证据不可变，不能在逻辑合并后消失。
        original = source_context.original(src)
        matching_subtitle_plan(original, original)
    peers = [p for p in entries if is_file(p) and is_video_file(p.name) and p != src]
    flags = {"forced", "sdh", "cc", "default", "signs", "songs", "commentary"}
    languages = set("en eng zh chi zho chs cht ja jpn ko kor fr fra fre de deu ger es spa pt por ru rus it ita ar ara vi vie th tha id ind ms msa may nl nld dut pl pol tr tur uk ukr cs ces cze da dan fi fin sv swe no nor nb nob nn nno el ell gre he heb hi hin hu hun ro ron rum bg bul ta tam te tel fa fas per ur urd bn ben".split())
    def valid_tag(tag):
        if tag.casefold() in flags or tag.casefold() in SUBTITLE_LOCAL_ALIASES:
            return True
        language, *regions = tag.casefold().split("-")
        if language in languages and len(regions) <= 2:
            return all(re.fullmatch(r"(?:[a-z]{2}|[a-z]{4}|[0-9]{3})", part) for part in regions)
        compound = re.split(r"[&+]", tag.casefold())
        return len(compound) > 1 and all(part in languages or part in SUBTITLE_COMPOUND_ALIASES for part in compound)
    plans = []
    for item in sorted(entries):
        if not is_file(item) or not is_subtitle_file(item.name):
            continue
        if item.stem == src.stem:
            tag = ""
        elif item.stem.startswith(src.stem + "."):
            tail = item.stem[len(src.stem)+1:]
            if not tail or not all(valid_tag(part) for part in tail.split(".")):
                raise _subtitle_review_error("sidecar_tag_ambiguous", item, src, observed_tag=tail)
            tag = "." + tail
        else:
            continue
        owners = [peer for peer in peers if item.stem.casefold() == peer.stem.casefold()
                  or item.name.casefold().startswith(peer.stem.casefold() + ".")]
        if owners:
            raise _subtitle_review_error("sidecar_owner_ambiguous", item, src,
                                         competing_videos=[str(p) for p in owners])
        target = dst.parent / (dst.stem + tag + item.suffix)
        aliases = [str(p) for p, d, kind in plans if str(d).casefold() == str(target).casefold()]
        if aliases:
            raise _subtitle_review_error("bundle_collision", item, src,
                                         conflicting_subtitles=aliases, destination=str(target))
        plans.append((item, target, "subtitle"))
    return plans


def matching_archive_plan(video_src: Path, video_dst: Path, *, source_context=None):
    """匹配同词干（或同词干加标签）的 zip/rar/7z 附件，随视频一起移动。

    这里只匹配文件归属，不读取压缩包内容，也不把压缩包当作有字幕的证据。
    """
    src, dst = Path(video_src), Path(video_dst)
    try:
        entries = source_context.entries(src.parent) if source_context is not None else list(src.parent.iterdir())
    except FileNotFoundError:
        if source_context is not None:
            raise
        return []
    is_file = source_context.is_file if source_context is not None else lambda p: p.is_file()
    if source_context is not None:
        original = source_context.original(src)
        matching_archive_plan(original, original)
    peers = [p for p in entries if is_file(p) and is_video_file(p.name) and p != src]
    plans = []
    for item in sorted(entries):
        if not is_file(item) or item.suffix.lower() not in SEQUEL_BUNDLE_ARCHIVE_EXTENSIONS:
            continue
        if not (item.stem == src.stem or item.stem.startswith(src.stem + ".")):
            continue
        owners = [peer for peer in peers if item.stem.casefold() == peer.stem.casefold()
                  or item.stem.casefold().startswith(peer.stem.casefold() + ".")]
        if owners:
            raise UnsafeComponentError(f"asset_owner_ambiguous: {item}（同目录多个视频都可能拥有该附件）")
        tag = item.stem[len(src.stem):] if item.stem != src.stem else ""
        target = dst.parent / (dst.stem + tag + item.suffix)
        aliases = [str(p) for p, d, kind in plans if str(d).casefold() == str(target).casefold()]
        if aliases:
            raise UnsafeComponentError(f"bundle_collision: 多个附件目标同名（便携大小写别名）: {aliases}")
        plans.append((item, target, "archive"))
    return plans


def preflight_rename_pairs(pairs, *, source_context=None):
    """检查实际源文件或有条件的传统槽位；绝不授予原生执行许可。"""
    targets = set()
    for src, dst, kind in pairs:
        src, dst = Path(src).absolute(), Path(dst).absolute()
        validate_filename_component(dst.name)
        key = str(dst).casefold()
        if key in targets:
            raise UnsafeComponentError(f"bundle_collision: multiple sources target {dst}")
        targets.add(key)
        peers = (source_context.entries(dst.parent) if source_context.is_dir(dst.parent) else []) if source_context is not None else (dst.parent.iterdir() if dst.parent.is_dir() else [])
        for peer in peers:
            if peer.name.casefold() == dst.name.casefold() and peer.absolute() != src:
                raise UnsafeComponentError(f"bundle_collision: existing destination/portable case alias {peer}")
        if not (source_context.is_file(src) if source_context is not None else src.is_file()):
            raise UnsafeComponentError(f"bundle_source_missing: {src}")


def _rename_preflighted_pairs(recorder, pairs):
    """传统视频与字幕组合共用的 WAL/补偿实现。"""
    if recorder.halted:
        raise JournalError("recorder halted")
    start = len(recorder.ops)
    bundle_id = uuid.uuid4().hex
    for old, new, kind in pairs:
        if Path(old).absolute() == Path(new).absolute():
            continue
        if recorder.rename(old, new, kind, extra={"bundle_id": bundle_id}):
            if recorder.dry_run and kind == "subtitle":
                print(f"    [字幕同步] {Path(old).name} -> {Path(new).name}")
            continue
        successful = [r for r in recorder.ops[start:] if r.get("ok") and not r.get("skipped")]
        if successful and not recorder.dry_run:
            try:
                with recovery_session(recorder.journal_path) as session:
                    results = rollback_from_ops(successful, False, recovery_session=session)
                    for record, status, detail in results:
                        if status != "ok":
                            session.failed = True
                            raise JournalError("bundle compensation incomplete; manual review")
                        recorder.amend(record, ok=False, compensated=True, compensation=status, compensation_detail=detail)
            except JournalError:
                recorder.halted = True
                raise
        return False
    return True


def rename_matching_subtitles(video_src: Path, video_dst: Path, dry_run: bool = False, recorder=None):
    """独立的兼容同步入口；正常改名路径使用完整视频字幕组合。"""
    issue = _rename_identity_review_issue(video_src, video_dst, series=Path(video_src).parent.name)
    if issue:
        print(f"待确认: {video_src}（{issue}），不改名/同步字幕")
        return False
    pairs = matching_subtitle_plan(video_src, video_dst)
    preflight_rename_pairs(pairs)
    recorder = recorder if recorder is not None else FileOpRecorder(dry_run=dry_run)
    if dry_run and not recorder.dry_run:
        raise JournalError("dry-run requested with execute recorder; no bundle mutation allowed")
    return _rename_preflighted_pairs(recorder, pairs)



class TMDBClient:
    """TMDB API 客户端"""
    
    def __init__(self, api_key: str, proxy: str = ""):
        self.api_key = api_key
        _register_secret(api_key)
        self.base_url = TMDB_BASE_URL
        self.session = requests.Session()
        self._response_cache = {}
        
        # 设置代理
        if proxy:
            self.session.proxies = {
                "http": proxy,
                "https": proxy
            }
    
    def _make_request(self, url: str, params: dict) -> Optional[dict]:
        """带重试机制与元数据缓存的请求（缓存键不保存 API Key）。"""
        return _cached_get_json(self.session, "tmdb", url, params, self._response_cache)
    
    def search_tv(self, query: str) -> Optional[dict]:
        """搜索电视剧/动漫，返回最匹配的中文结果"""
        try:
            url = f"{self.base_url}/search/tv"
            params = {
                "api_key": self.api_key,
                "query": query,
                "language": TMDB_LANGUAGE,
                "include_adult": "false",
                "page": 1
            }
            data = self._make_request(url, params)
            
            results = data.get("results", []) if data else []
            if not results:
                # 如果中文搜索不到，试试日文原名（英文/罗马音）
                params["language"] = "ja-JP"
                data = self._make_request(url, params)
                results = data.get("results", []) if data else []
                if not results:
                    params["language"] = "en-US"
                    data = self._make_request(url, params)
                    results = data.get("results", []) if data else []
                    if not results:
                        return None
            
            # v2.1.7 新增：过滤外传/OVA/剧场版等结果（如果用户没搜这些）
            def is_special_content(name, original_name):
                """检查是否是外传/OVA/剧场版等特别内容"""
                name_lower = (name or '').lower()
                original_lower = (original_name or '').lower()
                for kw in SPECIAL_CONTENT_KEYWORDS:
                    kw_lower = kw.lower()
                    if kw_lower in name_lower or kw_lower in original_lower:
                        return True
                return False
            
            # 检查用户搜索词是否包含特别内容关键词
            query_has_special = any(kw.lower() in query.lower() for kw in SPECIAL_CONTENT_KEYWORDS)
            
            # 如果用户没搜特别内容，优先选择正片结果
            best_result = None
            if not query_has_special:
                # 先找不包含特别内容关键词的结果
                for r in results:
                    r_name = r.get('name', '')
                    r_original = r.get('original_name', '')
                    if not is_special_content(r_name, r_original):
                        best_result = r
                        break
            
            # 如果没找到正片结果，或者用户就是搜特别内容，用第一个结果
            if best_result is None:
                best_result = results[0]
            
            # 取最合适结果的详细信息
            tv_id = best_result["id"]
            return self.get_tv_details(tv_id)
            
        except Exception as e:
            print(f"    [!] TMDB 搜索出错: {_redact(e)}")
            return None
    
    def get_tv_details(self, tv_id: int) -> Optional[dict]:
        """获取电视剧/动漫详情"""
        try:
            url = f"{self.base_url}/tv/{tv_id}"
            params = {
                "api_key": self.api_key,
                "language": TMDB_LANGUAGE
            }
            data = self._make_request(url, params)
            if not data:
                return None
            
            # 获取中文名称
            name = data.get("name", "")
            original_name = data.get("original_name", "")
            number_of_seasons = data.get("number_of_seasons", 1)
            first_air_date = data.get("first_air_date", "")
            seasons = []
            for item in data.get("seasons") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    season_no = int(item.get("season_number"))
                except (TypeError, ValueError):
                    continue
                seasons.append({
                    "season_number": season_no,
                    "episode_count": _positive_int_value(item.get("episode_count")),
                    "air_date": item.get("air_date") or "",
                    "name": item.get("name") or "",
                })
            
            # 提取年份
            year = None
            if first_air_date:
                match = re.match(r'(\d{4})', first_air_date)
                if match:
                    year = int(match.group(1))
            
            # 别名始终取回，供文件名与目录的身份对照；中文名仍只在未翻译时改用 CN 别名。
            alt_titles = self.get_tv_alternative_titles(tv_id)
            if name == original_name and alt_titles:
                # 优先选中文
                for t in alt_titles:
                    if t.get("iso_3166_1") == "CN":
                        name = t.get("title", name)
                        break
            alternative_titles = []
            for t in alt_titles or []:
                title = (t.get("title") or "").strip() if isinstance(t, dict) else str(t).strip()
                if title and title not in alternative_titles:
                    alternative_titles.append(title)

            # 默认英文标题通常不在 "alternative" 标题列表里。
            # 获取一次以便文件名与目录别名检查保持保守，
            # 避免在只有 zh-CN/原始名称时错误放行。
            english_name = ""
            try:
                en_data = self._make_request(url, {
                    "api_key": self.api_key,
                    "language": "en-US",
                })
                if en_data:
                    english_name = (en_data.get("name") or "").strip()
            except Exception:
                english_name = ""
            if english_name and english_name not in alternative_titles:
                alternative_titles.append(english_name)
            
            return {
                "id": tv_id,
                "name": name,
                "original_name": original_name,
                "english_name": english_name,
                "number_of_seasons": number_of_seasons,
                "seasons": seasons,
                "first_air_date": first_air_date,
                "year": year,
                "overview": data.get("overview", ""),
                "alternative_titles": alternative_titles,
            }
        except Exception as e:
            print(f"    [!] 获取详情出错: {_redact(e)}")
            return None
    
    def get_tv_alternative_titles(self, tv_id: int) -> list:
        """获取别名列表"""
        try:
            url = f"{self.base_url}/tv/{tv_id}/alternative_titles"
            params = {"api_key": self.api_key}
            data = self._make_request(url, params)
            return data.get("results", []) if data else []
        except:
            return []


class BangumiClient:
    """Bangumi API 客户端（国内动漫数据库）"""
    
    def __init__(self, proxy: str = ""):
        self.base_url = BANGUMI_BASE_URL
        self.session = requests.Session()
        self._response_cache = {}
        self.session.headers.update({
            "User-Agent": "AnimeRenamer/1.8 (https://github.com/example/anime-renamer)",
            "Accept": "application/json"
        })
        
        # 设置代理
        if proxy:
            self.session.proxies = {
                "http": proxy,
                "https": proxy
            }
    
    def _make_request(self, url: str, params: dict = None) -> Optional[dict]:
        """带重试机制与元数据缓存的请求。"""
        return _cached_get_json(self.session, "bangumi", url, params or {}, self._response_cache)
    
    def search_anime(self, query: str) -> Optional[dict]:
        """搜索动漫，返回最匹配的中文结果（v2.1.9：遍历所有结果选相似度最高的）"""
        try:
            # 使用 v0 搜索 API
            url = f"{self.base_url}/search/subject/{requests.utils.quote(query)}"
            params = {
                "type": 2,  # 2 = 动画
                "responseGroup": "small",
                "start": 0,
                "max_results": 10
            }
            data = self._make_request(url, params)
            
            if not data:
                return None
            
            results = data.get("list", []) or data.get("items", [])
            if not results:
                return None
            
            # v2.1.9：遍历所有结果，计算相似度，选最匹配的
            best_match = None
            best_similarity = 0.0
            query_lower = query.lower()
            
            def is_special_content(name, original_name):
                """检查是否是外传/OVA/剧场版等特别内容"""
                name_lower = (name or '').lower()
                original_lower = (original_name or '').lower()
                for kw in SPECIAL_CONTENT_KEYWORDS:
                    kw_lower = kw.lower()
                    if kw_lower in name_lower or kw_lower in original_lower:
                        return True
                return False
            
            # 检查搜索词是否包含特别篇关键词
            query_has_special = any(kw.lower() in query_lower for kw in SPECIAL_CONTENT_KEYWORDS)
            
            for r in results:
                r_name_cn = (r.get("name_cn") or "").strip()
                r_name = (r.get("name") or "").strip()
                
                # 过滤特别篇结果（除非用户就是搜特别篇）
                if not query_has_special and is_special_content(r_name_cn, r_name):
                    continue
                
                # 计算相似度：和中文名、原名都比，取最高
                sim_cn = calculate_similarity(query_lower, r_name_cn.lower()) if r_name_cn else 0
                sim_original = calculate_similarity(query_lower, r_name.lower()) if r_name else 0
                sim = max(sim_cn, sim_original)
                
                if sim > best_similarity:
                    best_similarity = sim
                    best_match = r
            
            # 如果没找到合适的，用第一个结果（但后面会有相似度检查）
            if best_match is None:
                best_match = results[0]
                r_name_cn = (best_match.get("name_cn") or "").strip()
                r_name = (best_match.get("name") or "").strip()
                sim_cn = calculate_similarity(query_lower, r_name_cn.lower()) if r_name_cn else 0
                sim_original = calculate_similarity(query_lower, r_name.lower()) if r_name else 0
                best_similarity = max(sim_cn, sim_original)
            
            # v2.3.1：智能阈值判断
            # 如果所有结果相似度都是0，且搜索词没有专属长关键词（短词/通用词容易匹配错），返回None
            # 长罗马音搜索（如Botsuraku）即使和中/日名相似度0，也是正确结果，不返回None
            if best_similarity == 0:
                # 通用停用词，不算专属关键词
                stop_words = {'the', 'series', 'movie', 'special', 'extra', 'part', 'season', 'ova', 'oad', 'movie', 'film', 'and', 'that', 'this', 'with', 'from'}
                query_keywords = [w for w in query_lower.split() if len(w) > 2 and w not in stop_words]
                has_long_keyword = any(len(w) >= 5 for w in query_keywords)
                if not has_long_keyword:
                    return None
            
            # 取最佳结果的详细信息
            subject_id = best_match.get("id")
            if subject_id:
                return self.get_subject_details(subject_id)
            
            # 如果没有 id，直接用搜索结果
            return {
                "id": best_match.get("id"),
                "name": best_match.get("name_cn") or best_match.get("name", ""),
                "original_name": best_match.get("name", ""),
                "year": best_match.get("air_date", "")[:4] if best_match.get("air_date") else None,
                "summary": best_match.get("summary", "")
            }
            
        except Exception as e:
            print(f"    [!] Bangumi 搜索出错: {_redact(e)}")
            return None

    
    def get_subject_details(self, subject_id: int) -> Optional[dict]:
        """获取动漫详情"""
        try:
            url = f"{self.base_url}/v0/subjects/{subject_id}"
            data = self._make_request(url)
            if not data:
                return None
            
            name_cn = data.get("name_cn", "")
            name = data.get("name", "")
            air_date = data.get("air_date", "")
            episode_count = _positive_int_value(data.get("eps"))
            if episode_count is None:
                episode_count = _positive_int_value(data.get("total_episodes"))
            
            # 提取年份
            year = None
            if air_date:
                match = re.match(r'(\d{4})', air_date)
                if match:
                    year = int(match.group(1))
            
            # 优先用中文名
            display_name = name_cn if name_cn else name
            
            return {
                "id": subject_id,
                "name": display_name,
                "original_name": name,
                "name_cn": name_cn,
                "air_date": air_date,
                "year": year,
                "episode_count": episode_count,
                "eps": episode_count,
                "summary": data.get("summary", "")
            }
        except Exception as e:
            print(f"    [!] 获取详情出错: {_redact(e)}")
            return None


class _LegacyState:
    """运行期内的传统实体与条件意图，不是文件系统，也不是 WAL。

    原始证据不可变；逻辑位置可在规划期间推进；
    物理定位器只有在实际后端操作成功后才推进。
    不提供原子快照或并发源身份保证（F4）。
    """
    def __init__(self, owner):
        self.owner, self.root = owner, owner.root_path.absolute()
        self.nodes, self.actions, self.reservations, self.vacated = {}, [], {}, {}
        self.rejected, self.reasons, self.scope = set(), [], set()
        self.phase = "planning"
        self.initial = []
        self._scan(self.root)

    def _scan(self, path):
        mode = path.lstat().st_mode
        key = "source:" + str(path.relative_to(self.root))
        parts = path.relative_to(self.root).parts
        roots = {"source:" + parts[0]} if parts else set()
        node = dict(id=key, original=path, logical=path, physical=path, mode=mode,
                    roots=roots, visible=True, scan_error=None, created=False)
        self.nodes[key] = node
        self.initial.append(key)
        if stat.S_ISDIR(mode):
            try:
                entries = sorted(path.iterdir(), key=lambda p: (p.name.casefold(), p.name))
                for item in entries:
                    self._scan(item)
            except OSError as exc:
                node["scan_error"] = exc
        return node

    def node(self, path):
        path = Path(path).absolute()
        return next((n for n in self.nodes.values() if n["visible"] and n["logical"] == path), None)

    def entries(self, path):
        n = self.node(path)
        if n is None or not stat.S_ISDIR(n["mode"]):
            raise FileNotFoundError(str(path))
        if n["scan_error"] is not None:
            raise OSError(f"legacy_scan_incomplete: {n['original']}: {n['scan_error']}")
        return sorted((v["logical"] for v in self.nodes.values() if v["visible"]
                       and v["id"] != n["id"] and v["logical"].parent == n["logical"]),
                      key=lambda p: (p.name.casefold(), p.name))

    def descendants(self, path):
        return [n for n in self.nodes.values() if n["visible"] and
                (n["logical"] == path or path in n["logical"].parents)]

    def physical(self, path):
        n = self.node(path)
        if n is None or n["physical"] is None:
            raise OSError(f"legacy_source_unavailable: {path}")
        return n["physical"]

    def destination_locator(self, path):
        path = Path(path).absolute()
        for parent in [path, *path.parents]:
            n = self.node(parent)
            if n is not None and n["physical"] is not None:
                return n["physical"] / path.relative_to(parent)
        return path

    def mode(self, path):
        n = self.node(path)
        if n is None:
            raise FileNotFoundError(str(path))
        return n["mode"]

    def is_file(self, path):
        n = self.node(path)
        return n is not None and stat.S_ISREG(n["mode"]) and self.physical(path).is_file()

    def is_dir(self, path):
        n = self.node(path)
        return n is not None and stat.S_ISDIR(n["mode"])

    def original(self, path):
        n = self.node(path)
        return n["original"] if n is not None and n["original"] is not None else Path(path)

    def reserve(self, path, source=None):
        n = self.node(source) if source is not None else self.node(path)
        self.reservations[str(Path(path).absolute()).casefold()] = n["id"] if n else None

    def taken(self, path, source=None):
        path = Path(path).absolute()
        src = self.node(source) if source is not None else None
        key = str(path).casefold()
        for n in self.nodes.values():
            if n["visible"] and str(n["logical"]).casefold() == key:
                if n is not src or n["logical"] != path:
                    return True
        if key in self.reservations and (src is None or self.reservations[key] != src["id"]):
            return True
        return False

    def reject(self, path, reason):
        try:
            path = Path(path).absolute()
        except (TypeError, ValueError):
            return
        nodes = [n for n in self.nodes.values() if (n["visible"] and
                 (n["logical"] == path or path in n["logical"].parents)) or
                 (n["original"] is not None and
                 (n["original"] == path or path in n["original"].parents))]
        self.rejected.update(r for n in nodes for r in n["roots"])
        # 目标侧拒绝也归属于当前准备的源系列。
        self.rejected.update(self.scope)
        if nodes:
            self.reasons.append(dict(path=str(path), reason=reason, entity_ids=[n["id"] for n in nodes]))

    def held(self, path):
        n = self.node(path)
        return n is not None and bool(n["roots"] & self.rejected)

    def _action(self, kind, **fields):
        action = dict(id=len(self.actions), kind=kind, status="planned", dependencies=[], **fields)
        action["roots"].update(self.scope)
        group=getattr(self.owner, "_premerge_group_id", None)
        if group:
            action["premerge_group_id"]=group
        touched = set(action.get("entities", [])) | {action.get("parent")}
        action["dependencies"] = [a["id"] for a in self.actions if
            touched & (set(a.get("entities", [])) | {a.get("node")}) - {None}]
        self.actions.append(action)
        return action

    def mkdir(self, path, parents=False, exist_ok=False):
        path = Path(path).absolute()
        n = self.node(path)
        if n is not None:
            if not self.is_dir(path) or not exist_ok:
                raise UnsafeComponentError(f"bundle_collision: destination is not an available directory: {path}")
            return
        if not self.is_dir(path.parent):
            if not parents:
                raise FileNotFoundError(str(path.parent))
            self.mkdir(path.parent, parents=True, exist_ok=True)
        validate_destination(self.root, path, source_context=self)
        parent = self.node(path.parent)
        key = "planned-directory:" + str(path.relative_to(self.root)) + ":" + str(len(self.actions))
        n = dict(id=key, original=None, logical=path, physical=None, mode=stat.S_IFDIR,
                 roots=set(self.scope), visible=True, scan_error=None, created=True)
        self.nodes[key] = n
        self._action("mkdir", node=key, entities=[], parent=parent["id"], name=path.name,
                     source=None, destination=path, roots=set())

    def rename(self, pairs, bundle=False):
        sources = [self.node(src) for src, _, _ in pairs]
        if any(n is None or n["roots"] & self.rejected for n in sources):
            return False
        for src, dst, kind in pairs:
            validate_destination(self.root, dst, source_context=self)
            if self.taken(dst, src):
                raise UnsafeComponentError(f"bundle_collision: existing/planned destination {dst}")
        moves, entities, roots = [], set(), set()
        for (src, dst, kind), n in zip(pairs, sources):
            src, dst = Path(src).absolute(), Path(dst).absolute()
            if src == dst:
                continue
            if not self.is_dir(dst.parent):
                self.mkdir(dst.parent, parents=True, exist_ok=True)
            children = self.descendants(src)
            if stat.S_ISDIR(n["mode"]):
                for child in children:
                    if child["scan_error"] is not None:
                        raise OSError(f"legacy_scan_incomplete: {child['original']}")
            ids = [child["id"] for child in children]
            entities.update(ids)
            roots.update(r for child in children for r in child["roots"])
            parent = self.node(dst.parent)
            moves.append(dict(node=n["id"], parent=parent["id"], name=dst.name,
                              source=src, destination=dst, kind=kind, descendants=ids))
        if not moves:
            return True
        for move in moves:
            for parent in [move["destination"].parent, *move["destination"].parent.parents]:
                n = self.node(parent)
                if n is not None and parent != self.root:
                    n["roots"].update(roots)
                    roots.update(n["roots"])
            for key in move["descendants"]:
                self.nodes[key]["roots"].update(roots)
        action = self._action("bundle" if bundle else "rename", moves=moves,
                              entities=sorted(entities), roots=roots,
                              parent=moves[0]["parent"], source=moves[0]["source"],
                              destination=moves[0]["destination"])
        for move in moves:
            prior = self.vacated.get(str(move["destination"]).casefold())
            if prior is not None and prior not in action["dependencies"]:
                action["dependencies"].append(prior)
        self._logical_action(action)
        print("  [条件计划] " + " / ".join(f"{m['source']} -> {m['destination']}" for m in moves))
        return True

    def rmdir(self, path, kind):
        n = self.node(path)
        if n is None or self.held(path) or self.entries(path):
            return False
        self._action("rmdir", node=n["id"], entities=[n["id"]], parent=None,
                     source=Path(path), destination=None, roots=set(n["roots"]), rmdir_kind=kind)
        n["visible"] = False
        return True

    def _logical_action(self, action):
        for move in action.get("moves", []):
            src, dst = move["source"], move["destination"]
            oldkey = str(src).casefold()
            if self.reservations.get(oldkey) == move["node"]:
                self.reservations.pop(oldkey, None)
            self.vacated[oldkey] = action["id"]
            for n in self.descendants(src):
                n["logical"] = dst / n["logical"].relative_to(src)
                n["visible"] = True
            self.reserve(dst, dst)


    def _source_root_token(self, path):
        """处理根下路径的首段 source: 关联标记；无法相对根时返回 None。"""
        try:
            rel = Path(path).absolute().relative_to(self.root)
        except (TypeError, ValueError):
            return None
        if not rel.parts:
            return None
        return "source:" + rel.parts[0]

    def _original_nested_under_rejected_top(self, original):
        """源文件 original 是否位于已被留审的顶层目录之内（根下零散为 False）。"""
        try:
            rel = Path(original).absolute().relative_to(self.root)
        except (TypeError, ValueError):
            return False
        if len(rel.parts) < 2:
            return False
        return ("source:" + rel.parts[0]) in self.rejected

    def rebind_roots_after_sequel_loose_archive(self, action):
        """零散续作已成功改写到原名文件夹后，重算动作与源实体 roots。

        去掉只因曾经计划进旧目标系列而带上的关联。下列情况仍保留拦截所需关联：
        - 源文件 original 本就在留审顶层目录内；
        - 新目标路径首段仍在留审集合中。
        根下零散文件的原生 root：original 不在系列目录内时，从 rejected 移除（避免仅因临时逻辑位置被吸入而在 finish 时误拦）；不把其它节点上被污染的同名 root 当成「源仍在留审目录」。
        不无条件把 blocked_review 改回 planned；不写死作品名。
        """
        # 诊断标记 DIAG_ROOTSFIX_REBIND
        if action is None:
            return
        entity_keys = []
        seen = set()
        for key in list(action.get("entities") or []):
            if key not in seen:
                seen.add(key)
                entity_keys.append(key)
        for move in action.get("moves") or []:
            key = move.get("node")
            if key is not None and key not in seen:
                seen.add(key)
                entity_keys.append(key)
        if action.get("node") is not None and action["node"] not in seen:
            entity_keys.append(action["node"])

        new_action_roots = set()
        natives_maybe_unreject = set()

        def _dest_for_node(key, node):
            for move in action.get("moves") or []:
                if move.get("node") == key:
                    return move.get("destination")
            orig = node.get("original")
            if orig is not None:
                okey = str(Path(orig).absolute()).casefold()
                for move in action.get("moves") or []:
                    src = move.get("source")
                    if src is None:
                        continue
                    if str(Path(src).absolute()).casefold() == okey:
                        return move.get("destination")
            return action.get("destination")

        for key in entity_keys:
            node = self.nodes.get(key)
            if node is None:
                continue
            original = node.get("original")
            if original is None:
                # 规划中新建的目录节点：若其逻辑/目标首段仍留审则保留该标记
                logical = node.get("logical") or node.get("destination")
                token = self._source_root_token(logical) if logical is not None else None
                rebound = set()
                if token and token in self.rejected:
                    rebound.add(token)
                node["roots"] = rebound
                new_action_roots |= rebound
                continue

            native = self._source_root_token(original)
            dest = _dest_for_node(key, node)
            dest_token = self._source_root_token(dest) if dest is not None else None
            rebound = set()
            if native:
                rebound.add(native)
            if dest_token:
                rebound.add(dest_token)
            if self._original_nested_under_rejected_top(original) and native:
                rebound.add(native)
            node["roots"] = rebound
            new_action_roots |= rebound
            try:
                rel = Path(original).absolute().relative_to(self.root)
            except (TypeError, ValueError):
                rel = None
            if rel is not None and len(rel.parts) == 1 and native:
                natives_maybe_unreject.add(native)

        action["roots"] = set(new_action_roots)

        # 根下零散文件的原生 root：original 本就不在系列目录内。
        # 它出现在 rejected 里，通常只因计划阶段逻辑位置暂时落到已留审系列下
        # （reject 按 logical 吸入）。成功改写后从 rejected 去掉。
        # 同时从「不属于该原生 root 的」其它节点/动作 roots 上清除污染拷贝，
        # 否则 finish 会从仍指向旧系列的动作把这些标记再次传播进 rejected。
        for native in natives_maybe_unreject:
            self.rejected.discard(native)
            for n in self.nodes.values():
                orig = n.get("original")
                own = self._source_root_token(orig) if orig is not None else None
                if own == native:
                    continue
                roots = n.get("roots")
                if roots:
                    roots.discard(native)
            for other in self.actions:
                roots = other.get("roots")
                if not roots or native not in roots:
                    continue
                # 若该动作重算后的合法 roots 应包含此 native（其源文件就是它），保留
                keep = False
                for move in other.get("moves") or []:
                    src = move.get("source")
                    if src is None:
                        continue
                    if self._source_root_token(src) == native:
                        keep = True
                        break
                src_top = other.get("source")
                if src_top is not None and self._source_root_token(src_top) == native:
                    keep = True
                if not keep:
                    roots.discard(native)

    def finish(self):
        # 在任何实际 mkdir 或媒体移动前，先关闭系列/容器依赖。
        changed = True
        while changed:
            old = set(self.rejected)
            for a in self.actions:
                scopes = set(a["roots"])
                scopes.update(r for key in a.get("entities", []) for r in self.nodes[key]["roots"])
                if a.get("node"):
                    scopes.update(self.nodes[a["node"]]["roots"])
                a["roots"].update(scopes)
                if scopes & self.rejected:
                    self.rejected.update(scopes)
            changed = self.rejected != old
        for a in self.actions:
            if a["roots"] & self.rejected:
                a["status"] = "blocked_review"
                self.owner.changes.append(f"阶段提案已阻止: {a['source']} -> {a['destination']}（受管理后代/组依赖留审，未执行）")
        # 预览与执行对齐：执行只提交 planned，且任一依赖 status != succeeded 则标
        # not_attempted_dependency。预览阶段尚无 succeeded，故把「依赖已不是 planned」
        # 视为该前置不会成功（blocked_review/review/失败等），按动作创建顺序传播，
        # 从而覆盖间接依赖。不改 destination，不调用 reject()。
        # 仍为 planned 的无依赖动作（例如只删空目录的 rmdir）保持原样。
        dep_skipped = 0
        for a in self.actions:
            if a.get("status") != "planned":
                continue
            deps = a.get("dependencies") or []
            if any(self.actions[i].get("status") != "planned" for i in deps):
                a["status"] = "not_attempted_dependency"
                dep_skipped += 1
                self.owner.changes.append(
                    f"阶段提案未尝试(依赖未成功): {a.get('source')} -> {a.get('destination')}"
                    f"（依赖 {[self.actions[i].get('status') for i in deps]}，未执行）"
                )
        if dep_skipped:
            print(
                f"  依赖未成功：已将 {dep_skipped} 个动作标为 not_attempted_dependency"
                f"（预览与执行跳过语义一致；不改目标路径）"
            )
        # 重建已接受的逻辑视图，而不是虚构的物理回滚。
        self.reservations.clear()
        self.vacated.clear()
        for n in self.nodes.values():
            n["visible"] = not n["created"]
            if n["original"] is not None:
                n["logical"] = n["original"]
        for a in self.actions:
            # 预览中因依赖未成功而标为 not_attempted_dependency 的动作，改写状态前仍是
            # planned；重建逻辑视图时同样纳入，使节点 logical（实体 final 的依据）
            # 与改写状态前的预览一致。执行路径随后会重新复位 logical，不受影响。
            if a["status"] not in ("planned", "not_attempted_dependency"):
                continue
            if a["kind"] == "mkdir":
                self.nodes[a["node"]]["visible"] = True
                self.nodes[a["node"]]["logical"] = a["destination"]
            elif a["kind"] == "rmdir":
                self.nodes[a["node"]]["visible"] = False
            else:
                self._logical_action(a)
        self.planned_inventory = {n["id"]: str(n["logical"]) for n in self.nodes.values()
                                  if n["visible"] and stat.S_ISREG(n["mode"])}
        if self.owner.dry_run:
            self.phase = "preview_final"
            self._report_outcomes()
            return
        # 预测与已观察到的已提交状态分开；实际后端确认前，
        # 不给逻辑/物理节点赋予成功。
        self.phase = "committing"
        self.reservations.clear()
        self.vacated.clear()
        for n in self.nodes.values():
            n["visible"] = not n["created"]
            if n["original"] is not None:
                n["logical"] = n["original"]
        failed = set()
        for a in self.actions:
            if a["status"] != "planned":
                continue
            if (a["roots"] & failed or any(self.actions[i]["status"] != "succeeded"
                                          for i in a["dependencies"])):
                a["status"] = "not_attempted_dependency"
                continue
            wal_start = len(self.owner.recorder.ops)
            try:
                if a["kind"] == "mkdir":
                    parent = self.nodes[a["parent"]]["physical"]
                    if parent is None:
                        raise OSError("legacy_parent_unavailable")
                    dst = parent / a["name"]
                    validate_destination(self.root, dst)
                    dst.mkdir(exist_ok=False)
                    self.nodes[a["node"]]["physical"] = dst
                    self.nodes[a["node"]]["logical"] = dst
                    self.nodes[a["node"]]["visible"] = True
                    ok = True
                elif a["kind"] == "rmdir":
                    ok = self.owner.recorder.rmdir_empty(self.nodes[a["node"]]["physical"], a["rmdir_kind"])
                    if ok:
                        self.nodes[a["node"]]["visible"] = False
                else:
                    self._stage_descendant_dirs(a)
                    actual = []
                    for m in a["moves"]:
                        src = self.nodes[m["node"]]["physical"]
                        parent = self.nodes[m["parent"]]["physical"]
                        if src is None or parent is None:
                            raise OSError("legacy_locator_unavailable")
                        dst = parent / m["name"]
                        validate_destination(self.root, dst)
                        actual.append((src, dst, m["kind"]))
                    if a["kind"] == "bundle":
                        preflight_rename_pairs(actual)
                        ok = _rename_preflighted_pairs(self.owner.recorder, actual)
                    else:
                        src, dst, kind = actual[0]
                        ok = self.owner.recorder.rename(src, dst, kind)
                    if ok:
                        for old, new, _ in actual:
                            for n in self.nodes.values():
                                loc = n["physical"]
                                if loc is not None and (loc == old or old in loc.parents):
                                    n["physical"] = new / loc.relative_to(old)
                    if ok:
                        self._logical_action(a)
                a["wal_start"] = wal_start
                a["wal_end"] = len(self.owner.recorder.ops)
                a["status"] = "succeeded" if ok else "failed_definite"
                if not ok:
                    failed.update(a["roots"])
                    self.owner.errors += 1
                    self.owner.changes.append(f"计划执行失败: {a['source']} -> {a['destination']}，依赖不再尝试")
                    self._compensate_premerge_group(a)
            except JournalError:
                self.phase = "halted_unknown"
                a["status"] = "unknown_halted"
                for key in a.get("entities", []):
                    self.nodes[key]["physical_status"] = "unknown"
                for later in self.actions[a["id"]+1:]:
                    if later["status"] == "planned":
                        later["status"] = "not_attempted_halted"
                self._report_outcomes()
                raise
            except (OSError, UnsafeComponentError) as exc:
                a["wal_start"] = wal_start
                a["wal_end"] = len(self.owner.recorder.ops)
                a["status"] = "failed_definite"
                failed.update(a["roots"])
                self.owner.errors += 1
                self.owner.changes.append(f"计划执行失败: {a['source']}: {_redact(exc)}，依赖不再尝试")
                self._compensate_premerge_group(a)


        self.phase = "committed_with_failures" if failed else "committed"
        self._report_outcomes()

    def _compensate_premerge_group(self, failed_action):
        """只撤销同一预合并组中先前已确定成功的操作。

        不包含父目录改名及后续阶段。未知结果绝不进入此路径；
        身份/ctime/不覆盖仍是恢复规则。
        """
        group = failed_action.get("premerge_group_id")
        if not group or self.owner.recorder.dry_run:
            return
        peers = [prev for prev in self.actions
                 if prev.get("premerge_group_id") == group and prev.get("status") == "succeeded"]
        records = []
        for prev in peers:
            start, end = prev.get("wal_start"), prev.get("wal_end")
            if start is not None and end is not None:
                records.extend(self.owner.recorder.ops[start:end])
        self.owner._compensate_committed_records(records)
        for prev in peers:
            prev["status"] = "compensated_group"
            keys = list(prev.get("entities") or [])
            if prev.get("node"):
                keys.append(prev["node"])
            for key in keys:
                node = self.nodes.get(key)
                if not node:
                    continue
                if node.get("original") is not None:
                    node["physical"] = node["original"]
                    node["logical"] = node["original"]
                    node["visible"] = True
                elif prev["kind"] == "mkdir":
                    node["visible"] = False
                    node["physical"] = None

    def _report_outcomes(self):
        """便于人阅读的阶段意图/结果；这些明确不是 WAL 记录。"""
        for action in self.actions:
            note = (f"[legacy-plan #{action['id']} {action['status']} "
                    f"depends={action['dependencies']}] {action['kind']}: "
                    f"{action['source']} -> {action['destination']}")
            if action.get("staged_before_action") is not None:
                note += f"; empty-dir staged at {action['staging_physical_path']} before #{action['staged_before_action']}"
            self.owner.changes.append(note)
            print("  " + note)
            for move in action.get("moves", [])[1:]:
                self.owner.changes.append(f"  [legacy-plan #{action['id']} {move['kind']}] {move['source']} -> {move['destination']}")

    def _stage_descendant_dirs(self, parent_action):
        """在记录祖先身份前，先暂存归本次所有的空子目录。

        否则，在子项回滚留下新的空 Season 目录后，现有的保守目录树身份回滚
        会拒绝该父目录。这里只调整 mkdir 调度，不改变身份/WAL/恢复规则。
        失败/恢复时可能留下空目录：这是有意的，不把 mkdir 当事务。
        """
        for move in parent_action.get("moves", []):
            source = self.nodes[move["node"]]
            if not stat.S_ISDIR(source["mode"]):
                continue
            base = source["physical"]
            for candidate in self.actions[parent_action["id"] + 1:]:
                if candidate["kind"] != "mkdir" or candidate["status"] != "planned":
                    continue
                parent = self.nodes[candidate["parent"]]
                physical = parent["physical"]
                if physical is None or not (physical == base or base in physical.parents):
                    continue
                # 只移除有条件的祖先重定位前置条件：
                # 该目录在此步骤已有已观察到的物理来源。
                dependencies = [i for i in candidate["dependencies"] if not (
                    self.actions[i]["kind"] == "rename" and
                    candidate["parent"] in self.actions[i].get("entities", []))]
                if any(self.actions[i]["status"] != "succeeded" for i in dependencies):
                    continue
                candidate["planned_dependencies"] = list(candidate["dependencies"])
                candidate["dependencies"] = dependencies
                dst = physical / candidate["name"]
                validate_destination(self.root, dst)
                dst.mkdir(exist_ok=False)
                node = self.nodes[candidate["node"]]
                node.update(physical=dst, logical=dst, visible=True)
                candidate.update(status="succeeded", staging_physical_path=str(dst),
                                 staged_before_action=parent_action["id"])


class AnimeRenamer:
    """动漫重命名器"""
    
    def __init__(self, root_path: str, tmdb_api_key: str = "", dry_run: bool = True, 
                 proxy: str = "", data_source: str = "auto", 
                 include_year: bool = True, special_naming: str = "s00e01"):
        self.root_path = Path(root_path)
        self.dry_run = dry_run
        self.data_source = data_source
        self.include_year = include_year
        self.special_naming = special_naming
        
        # 初始化客户端
        self.tmdb_client = None
        if tmdb_api_key and tmdb_api_key != "你的TMDB_API_KEY":
            self.tmdb_client = TMDBClient(tmdb_api_key, proxy)
        elif self.data_source in ("tmdb", "auto"):
            # TMDB key 无效时自动切换为 Bangumi
            if self.data_source == "tmdb":
                print("⚠️  TMDB API Key 无效，自动切换为 Bangumi 数据源")
            self.data_source = "bangumi"
        
        self.bangumi_client = BangumiClient(proxy)
        
        # 缓存搜索结果
        self._name_cache: Dict[str, dict] = {}
        self._identity_search_memory: Dict[str, Optional[dict]] = {}
        
        # 统计
        self.folders_processed = 0
        self.folders_skipped = 0
        self.folders_renamed = 0
        self.files_renamed = 0
        self.errors = 0
        self.merged_folders = 0
        
        # 变更日志
        self.changes: List[str] = []
        self.log_stamp = time.strftime("%Y%m%d_%H%M%S") + "_" + __import__("uuid").uuid4().hex
        self.recorder = FileOpRecorder(dry_run=dry_run, journal_path=self.root_path / f"rename_ops_{self.log_stamp}.jsonl")
        self._legacy_context = None  # 仅在完整传统流程中启用
        self._premerge_review_blocks = {}  # 原始容器，仅本次运行
        self.planned_dests: set = set()
        self.folder_dest_map: Dict[str, Path] = {}
        self._accepted_source_final: Dict[str, Path] = {}
        self.preflight_plan = None
        self.final_stats = None

    def _legacy_mode(self, path):
        return self._legacy_context.mode(path) if self._legacy_context is not None else Path(path).lstat().st_mode

    def _legacy_fs(self, path, operation, *args, **kwargs):
        context, path = self._legacy_context, Path(path).absolute()
        if context is None:
            return getattr(path, operation)(*args, **kwargs)
        if operation == "exists":
            return context.node(path) is not None
        if operation == "is_file":
            return context.is_file(path)
        if operation == "is_dir":
            return context.is_dir(path)
        if operation == "is_symlink":
            n = context.node(path)
            return n is not None and stat.S_ISLNK(n["mode"])
        if operation == "iterdir":
            return context.entries(path)
        if operation == "resolve":
            return path  # 仅用于逻辑相等判断；包含关系另用实际路径定位器。
        if operation == "mkdir":
            return context.mkdir(path, *args, **kwargs)
        if operation == "rglob":
            return [n["logical"] for n in context.descendants(path) if n["logical"] != path
                    and n["logical"].match(args[0])]
        raise ValueError("unsupported legacy state operation: " + operation)

    def _record_review(self, path, issue):
        if self._legacy_context is not None:
            self._legacy_context.reject(path, issue)
        note = f"待确认: {path}（{issue}），不改名/合并"
        print("  " + note)
        self.changes.append(note)

    def _result_season_review_issue(self, result):
        return str(result.get("dual_source_season_issue") or "") if isinstance(result, dict) else ""

    def _premerge_review_issue(self, path):
        """不得移动被拒绝的原始容器、其内容或其祖先目录。"""
        if self._legacy_context is not None and self._legacy_context.held(path):
            return "legacy_dependency_review: original entity/group was refused"
        path = Path(path).absolute()  # 词法上的原始上下文，绝不重新采集身份
        for blocked, issue in getattr(self, "_premerge_review_blocks", {}).items():
            if path == blocked or blocked in path.parents or path in blocked.parents:
                return issue
        return ""

    def _refuse_premerge_group(self, folders, target, issue):
        issue = "premerge_review: " + issue
        for folder in [*folders, target]:
            self._premerge_review_blocks[Path(folder).absolute()] = issue
            if self._legacy_context is not None:
                self._legacy_context.reject(folder, issue)
        self._record_review(" / ".join(str(f) for f in folders), issue)

    def _premerge_group_preflight(self, folders, target):
        """在 mkdir 前读取原始祖先/清单；不声称源具有原子性。

        拒绝有歧义的媒体/字幕碰撞，不引入新的后缀策略。已知
        字幕随后只由既有视频字幕组合/WAL 辅助函数移动。
        """
        if self.recorder.halted:
            raise JournalError("recorder halted")
        inventory, videos, subtitles, owned = {}, {}, {}, set()
        scanned = set()
        try:
            validate_destination(self.root_path, target, source_context=self._legacy_context)
            for folder in [*folders, target]:
                if folder in scanned:
                    continue
                scanned.add(folder)
                try:
                    mode = self._legacy_mode(folder)
                except FileNotFoundError:
                    if folder == target and folder not in folders:
                        continue
                    raise
                if not stat.S_ISDIR(mode):
                    raise OSError(f"premerge_scan_failed: unsupported source/target directory: {folder}")
                pending = [folder]
                while pending:
                    current = pending.pop()
                    for item in list(self._legacy_fs(current, 'iterdir')):
                        mode = self._legacy_mode(item)  # 不可读/已消失不等于空目录
                        isdir = stat.S_ISDIR(mode)
                        if not (isdir or stat.S_ISREG(mode)):
                            raise OSError(f"premerge_scan_failed: unsupported entry: {item}")
                        relative = item.relative_to(folder)
                        key = tuple(part.casefold() for part in relative.parts)
                        previous = inventory.get(key)
                        if previous:
                            old_relative, old_item, old_dir = previous
                            media = any(is_video_file(p.name) or is_subtitle_file(p.name) or is_bundle_archive_file(p.name) for p in (item, old_item))
                            if relative != old_relative or isdir != old_dir or (not isdir and media):
                                return f"premerge_collision: {old_item} / {item} -> {target / relative}", set()
                        else:
                            inventory[key] = (relative, item, isdir)
                        if isdir:
                            pending.append(item)
                        elif is_video_file(item.name):
                            issue = season_review_issue(item.name, relative.parent.parts, folder.name)
                            if issue:
                                return f"{item}: {issue}", set()
                            videos[item] = relative
                        elif is_subtitle_file(item.name) or is_bundle_archive_file(item.name):
                            subtitles[item] = relative
            # 复用精确的受支持语言/版本和原始归属检查。
            for video, relative in videos.items():
                owned.update(src for src, _, _ in matching_subtitle_plan(video, target / relative))
                owned.update(src for src, _, _ in matching_archive_plan(video, target / relative))
            # 对合并后的命名空间采取保守负证据：孤立文件
            # 不得占用其他目录的视频，字幕也不得有第二个归属者。
            for subtitle, relative in subtitles.items():
                before = {v for v in videos if v.parent == subtitle.parent and
                          (subtitle.stem.casefold() == v.stem.casefold() or subtitle.name.casefold().startswith(v.stem.casefold() + "."))}
                after = {v for v, dest in videos.items() if dest.parent == relative.parent and
                         (relative.stem.casefold() == dest.stem.casefold() or relative.name.casefold().startswith(dest.stem.casefold() + "."))}
                if len(before) > 1 or before != after:
                    return f"premerge_sidecar_identity: {subtitle}; original/combined owners differ", set()
        except (OSError, UnsafeComponentError, ValueError) as exc:
            return f"premerge_scan_or_identity_refused: {_redact(exc)}", set()
        return "", owned

    def _multi_episode_tree_issue(self, folder):
        held = self._premerge_review_issue(folder)
        if held:
            return held
        pending = [Path(folder)]
        while pending:
            current = pending.pop()
            # 目录名 [01-12] 可能是一批独立的单集文件。
            # 只有视频文件名才能确立这种多文件内容预检。
            try:
                entries = list(self._legacy_fs(current, 'iterdir'))
            except OSError as exc:
                return f"多集预检扫描失败，不能确认目录安全：{current} ({_redact(exc)})"
            for item in entries:
                if self._legacy_fs(item, 'is_file') and is_video_file(item.name):
                    issue = multi_episode_review_issue(item.name)
                    if issue:
                        return f"{item}: {issue}"
                elif self._legacy_fs(item, 'is_dir') and not self._legacy_fs(item, 'is_symlink'):
                    pending.append(item)
        return ""

    def safe_rename(self, src: Path, dst: Path, kind: str, human: str = "") -> bool:
        """统一文件/目录改名入口：记录完整路径，禁止覆盖，预览时不落盘。"""
        held = self._premerge_review_issue(src) or self._premerge_review_issue(dst)
        if held:
            self._record_review(src, held)
            return False
        try:
            validate_destination(self.root_path, dst, source_context=self._legacy_context)
        except UnsafeComponentError as exc:
            self._record_review(src, str(exc))
            return False
        issue = self._multi_episode_tree_issue(src) if self._legacy_fs(Path(src), 'is_dir') else multi_episode_review_issue(Path(src).name)
        if issue:
            self._record_review(src, issue)
            return False
        try:
            ok = self._legacy_context.rename([(src, dst, kind)]) if self._legacy_context is not None else self.recorder.rename(src, dst, kind)
        except (OSError, UnsafeComponentError) as exc:
            self._record_review(src, str(exc))
            return False
        if ok:
            self._reserve_path(dst)
            if kind == "folder":
                self._remember_folder_dest(src, dst)
            self._remember_accepted_pairs([(src, dst, kind)])
        if ok and human:
            self.changes.append(human)
        if not ok:
            self.errors += 1
            last = self.recorder.ops[-1] if self.recorder.ops else {}
            err = last.get("error") or "未知错误"
            print(f"  [!] 重命名失败 ({kind}): {src} -> {dst} ({_redact(err)})")
        return ok

    def rename_video_bundle(self, video_src, video_dst):
        """预检整个已知组合；逐项写 WAL；对确定失败执行补偿。"""
        if self.recorder.halted:
            raise JournalError("recorder halted")
        src, dst = Path(video_src), Path(video_dst)
        held = self._premerge_review_issue(src) or self._premerge_review_issue(dst)
        if held:
            self._record_review(src, held)
            return False
        try:
            evidence_src = self._legacy_context.original(src) if self._legacy_context is not None else src
            parents = evidence_src.parent.absolute().relative_to(self.root_path.absolute()).parts
            if any(part in {".", ".."} for part in parents):
                raise ValueError("dot segments in bundle source")
            real_src = self._legacy_context.physical(src) if self._legacy_context is not None else src
            real_src.resolve().relative_to(self.root_path.resolve())
        except (ValueError, OSError, RuntimeError):
            issue = "unsafe_component: bundle source outside/unverifiable processing root"
        else:
            series = parents[0] if parents else self.root_path.name
            issue = _rename_identity_review_issue(evidence_src, dst, parents[1:], series)
        if issue:
            self._record_review(src, issue)
            return False
        try:
            pairs = [
                (src, dst, "file"),
                *matching_subtitle_plan(src, dst, source_context=self._legacy_context),
                *matching_archive_plan(src, dst, source_context=self._legacy_context),
            ]
            for _, target, _ in pairs:
                validate_destination(self.root_path, target, source_context=self._legacy_context)
            preflight_rename_pairs(pairs, source_context=self._legacy_context)
        except (UnsafeComponentError, OSError) as exc:
            self._record_review(src, str(exc))
            return False
        if self._legacy_context is not None:
            ok = self._legacy_context.rename(pairs, bundle=True)
        elif not _rename_preflighted_pairs(self.recorder, pairs):
            self.errors += 1
            self._record_review(src, "bundle_failed: definite rename refusal; successful bundle moves compensated where applicable")
            return False
        else:
            for _, target, _ in pairs:
                self._reserve_path(target)
            ok = True
        if ok:
            self._remember_accepted_pairs(pairs)
        return ok

    def safe_rmdir(self, path: Path, kind: str = "empty_dir") -> bool:
        if self._premerge_review_issue(path):
            return False
        return self._legacy_context.rmdir(path, kind) if self._legacy_context is not None else self.recorder.rmdir_empty(path, kind)

    def _path_taken(self, dest: Path, src: Path = None) -> bool:
        """目标是否已在磁盘上存在，或已在本次预览中占用。"""
        dest = Path(dest)
        if self._legacy_context is not None:
            return self._legacy_context.taken(dest, src)
        try:
            if self._legacy_fs(dest, 'exists'):
                if src is None:
                    return True
                try:
                    if self._legacy_fs(dest, 'resolve') != self._legacy_fs(Path(src), 'resolve'):
                        return True
                except OSError:
                    return True
        except OSError:
            pass
        return str(dest) in self.planned_dests

    def _reserve_path(self, dest: Path, src=None) -> None:
        if self._legacy_context is not None:
            self._legacy_context.reserve(dest, src)
        self.planned_dests.add(str(Path(dest)))

    def _remember_folder_dest(self, src: Path, dest: Path) -> None:
        """记录源目录到规划目标目录的映射，供残留目录跟随年份目标使用。"""
        src_p, dest_p = Path(src), Path(dest)
        self.folder_dest_map[str(src_p)] = dest_p
        try:
            self.folder_dest_map[str(self._legacy_fs(src_p, 'resolve'))] = dest_p
        except OSError:
            pass
        self._reserve_path(dest_p)

    def resolve_planned_folder_name(self, folder: Path) -> str:
        """若该目录已规划改名为带年份的标准名，返回规划后的名称。"""
        folder = Path(folder)
        planned = self.folder_dest_map.get(str(folder))
        if planned is None:
            try:
                planned = self.folder_dest_map.get(str(self._legacy_fs(folder, 'resolve')))
            except OSError:
                planned = None
        if planned is not None:
            return Path(planned).name
        return folder.name

    def _year_from_unsuffixed_sibling(self, title: str, folder_year=None):
        """残留目录找到尚无年份的主目录时，只借用同一作品的年份，不改用其他译名。"""
        if folder_year:
            return folder_year
        if not title:
            return None
        result = self.search_chinese_name(title)
        if not result or self._result_season_review_issue(result):
            return None
        year = result.get("year")
        if not year:
            return None
        result_name = result.get("name") or ""
        if result_name and not titles_are_same_work(title, result_name):
            return None
        return year

    def find_existing_same_work_folder(self, parent: Path, *names, year=None, exclude=None) -> Optional[Path]:
        """启发式同级目录查找；物理名称折叠导致的歧义转入审核。"""
        parent = Path(parent)
        exclude_res = None
        if exclude is not None:
            try:
                exclude_res = self._legacy_fs(Path(exclude), 'resolve')
            except OSError:
                exclude_res = Path(exclude)
        best = None
        best_key = (-999, -1)
        conversion_candidates = []
        if not self._legacy_fs(parent, 'is_dir'):
            return None
        compare_names = [strip_conflict_suffix(n) for n in names if n]
        compare_names = [n for n in compare_names if n]
        for item in self._legacy_fs(parent, 'iterdir'):
            if not self._legacy_fs(item, 'is_dir'):
                continue
            try:
                if exclude_res is not None and self._legacy_fs(item, 'resolve') == exclude_res:
                    continue
            except OSError:
                if exclude is not None and item == Path(exclude):
                    continue
            # 冲突后缀目录不能当合并目标，一律并回不带后缀的标准名
            if is_leftover_suffixed_name(item.name):
                continue
            effective_name = self.resolve_planned_folder_name(item)
            parsed = parse_canonical_folder(effective_name)
            existing_title = parsed[0] if parsed else strip_conflict_suffix(effective_name)
            existing_year = parsed[1] if parsed else extract_year_from_folder_name(effective_name)
            if not any(titles_are_same_work(n, existing_title) for n in compare_names):
                continue
            identity_issue = next((issue for n in names if n for issue in [named_part_identity_review_issue(n, existing_title)] if issue), "")
            if identity_issue:
                self._record_review(item, identity_issue)
                continue
            # 续作标记不一致：不能把父系列并进续作目录（或反向）。只跳过该候选，
            # 不 reject 对方目录；把原因记在源目录（exclude）上供调用方原地待确认。
            sequel_issue = ""
            for n in compare_names:
                sequel_issue = (
                    sequel_mark_identity_review_issue(n, existing_title)
                    or sequel_mark_identity_review_issue(n, effective_name)
                )
                if sequel_issue:
                    break
            if sequel_issue:
                # 一律跳过该候选，避免并进/沿用续作标记不一致的同级目录标题。
                # 两边标记不同（含一边有一边无、或季号集合不同）时，源目录整夹原地待确认：
                # 不改名、不移动文件、不改用对方标题；另一目录由它自己的处理流程同样留审。
                if exclude is not None:
                    pending = getattr(self, "_pending_sequel_mark_issues", None)
                    if pending is None:
                        self._pending_sequel_mark_issues = {}
                        pending = self._pending_sequel_mark_issues
                    try:
                        ex_key = str(self._legacy_fs(Path(exclude), "resolve"))
                    except OSError:
                        ex_key = str(Path(exclude))
                    pending.setdefault(ex_key, sequel_issue)
                continue
            if any(is_distinct_side_work(n, existing_title) for n in compare_names):
                continue
            target_issue = self._multi_episode_tree_issue(item)
            if target_issue:
                self._record_review(item, target_issue)
                continue
            year_score = 0
            if year and existing_year:
                if year == existing_year:
                    year_score = 2
                elif abs(int(year) - int(existing_year)) <= 1:
                    year_score = 1
                else:
                    year_score = -2
            if year_score >= 0:
                conversion_candidates.append((item, effective_name))
            key = (year_score, 1 if parsed else 0)
            if key > best_key:
                best_key = key
                best = item
        collision = name_conversion_collision_issue(conversion_candidates)
        if collision:
            raise NameConversionReview(collision)
        if best is None:
            return None
        if best_key[0] < 0:
            return None
        return best

    def _rotate_if_exists(self, path: Path) -> None:
        """避免覆盖已有日志：先把旧文件改成带时间戳的备份名。"""
        path = Path(path)
        if not self._legacy_fs(path, 'exists'):
            return
        stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(path.stat().st_mtime))
        bak = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
        n = 1
        while self._legacy_fs(bak, 'exists'):
            bak = path.with_name(f"{path.stem}_{stamp}_{n}{path.suffix}")
            n += 1
        try:
            rename_noreplace(path, bak)
            print(f"已保留旧日志: {bak}")
        except Exception as e:
            print(f"保留旧日志失败，改为写入新的时间戳文件: {_redact(e)}")
    
    def search_chinese_name(self, original_name: str) -> Optional[dict]:
        """从动漫数据库搜索中文名称"""
        # 先查缓存
        cache_key = original_name.strip().lower()
        if cache_key in self._name_cache:
            return self._name_cache[cache_key]
        
        # 清理名称用于搜索：去掉「(年份)_1」噪声，减少合集误匹配
        search_name = folder_search_query(original_name)
        

        # v2.1.7.2: 如果名称包含剧场版/章节/特别篇系列名称，截取前面的正片名称搜索
        # 例如 "Princess Principal Crown Handler 04" -> "Princess Principal"
        series_keywords = [
            'Crown Handler', 'Chapter', 'Extra Part', 'EXTRA PART',
            'Movie', 'Film', '剧场版', '劇場版', '特别篇', '特別篇',
            'OVA', 'OAD', 'SP', 'Special', '番外', '外傳',
            '第1章', '第2章', '第3章', '第4章', '第5章', '第6章'
        ]
        for kw in series_keywords:
            kw_pattern = re.compile(re.escape(kw), re.IGNORECASE)
            match = kw_pattern.search(search_name)
            if match:
                # 截取关键词前面的部分作为正片名称
                main_name = search_name[:match.start()].strip()
                if len(main_name) >= 3:  # 确保截取后名称足够长
                    search_name = main_name
                    break
        if not search_name or search_name == "未命名动漫":
            return None
        
        result = None
        source = ""
        used_short_keyword = False
        
        # v2.1.7 修复：短搜索词检测，区分中英文
        # 中文每个字都是有意义的，2个中文字就可以搜索；英文需要至少3个字符
        def count_chinese_characters(s):
            return len(re.findall(r'[一-鿿]', s))
        
        name_len = len(search_name.strip())
        chinese_count = count_chinese_characters(search_name)
        is_chinese_name = chinese_count >= 2  # 包含2个以上中文字就算中文名
        is_very_short_keyword = False
        
        if is_chinese_name:
            # 中文名：<2个字符才跳过
            if name_len < 2:
                is_very_short_keyword = True
        else:
            # 英文/罗马音名：<3个字符跳过
            if name_len < 3:
                is_very_short_keyword = True
        
        # v2.1.7: 极短名称（非中文<=4字符，中文<2字符）强制低置信度，避免MAO这种3字母匹配到完全不相关的结果
        is_short_keyword = (not is_chinese_name and name_len <= 4) or (is_chinese_name and name_len < 2)
        
        # 太短的关键词直接不搜索，避免严重匹配错误
        if is_very_short_keyword:
            print(f"    [!] 搜索词过短 ({name_len}字符)，跳过自动匹配")
            self._name_cache[cache_key] = None
            return None
        
        # 根据数据源优先级搜索
        sources_to_try = []
        if self.data_source == "tmdb":
            sources_to_try = ["tmdb"]
        elif self.data_source == "bangumi":
            sources_to_try = ["bangumi"]
        else:  # auto（自动）
            # 优先 TMDB（Plex/Emby/Jellyfin/飞牛 默认刮削源），失败再试 Bangumi
            sources_to_try = ["tmdb", "bangumi"]
        
        result = None
        source = ""
        result_tmdb = None
        result_bangumi = None
        
        for src in sources_to_try:
            if src == "tmdb":
                if self.tmdb_client:
                    print(f"    正在尝试 TMDB 搜索...")
                    result_tmdb = self.tmdb_client.search_tv(search_name)
                    if result_tmdb:
                        source = "TMDB"
                        if self.data_source != "auto":
                            result = result_tmdb
                            break
                else:
                    continue
            elif src == "bangumi":
                print(f"    正在尝试 Bangumi 搜索...")
                result_bangumi = self.bangumi_client.search_anime(search_name)
                if result_bangumi:
                    if not result:
                        source = "Bangumi"
                        result = result_bangumi
                    if self.data_source != "auto":
                        break
            
            # 请求间隔
            time.sleep(REQUEST_DELAY)
        
        # auto 模式：双源比较，选更优的（用原始名称相似度比较）
        if self.data_source == "auto" and result_tmdb and result_bangumi:
            # 计算两个结果与搜索词的名称相似度
            tmdb_orig = result_tmdb.get("original_name", "") or result_tmdb.get("name", "")
            bgm_orig = result_bangumi.get("original_name", "") or result_bangumi.get("name", "")
            tmdb_sim = similarity_for_match(search_name, tmdb_orig) if tmdb_orig else 0
            bgm_sim = similarity_for_match(search_name, bgm_orig) if bgm_orig else 0
            # 优先 TMDB（Plex/Emby/Jellyfin 标准刮削源），Bangumi 显著更优时替换
            if bgm_sim > tmdb_sim + 0.2:
                result = result_bangumi
                source = "Bangumi"
            else:
                result = result_tmdb
                source = "TMDB"
        elif self.data_source == "auto":
            result = result_tmdb or result_bangumi
            if result_bangumi and not result_tmdb:
                source = "Bangumi"
        if self.data_source == "auto" and result and result_tmdb and result_bangumi:
            dual_issue = dual_source_season_metadata_issue(result_tmdb, result_bangumi, original_name)
            if dual_issue:
                result = dict(result)
                result["dual_source_season_issue"] = dual_issue
        
        # 如果没找到，试试更短的关键词（但有长度限制，防止匹配错误）
        if not result and not is_very_short_keyword:
            # 取前两个单词
            short_name = ' '.join(search_name.split()[:2])
            # v2.1.7 提高短关键词长度要求，防止短词匹配错误
            MIN_SHORT_KEYWORD_LENGTH_V2 = 8  # 此分支实际阈值8，比配置区10更宽松；本批不改变阈值
            if short_name != search_name and len(short_name) >= MIN_SHORT_KEYWORD_LENGTH_V2:
                print(f"    尝试短关键词搜索: {short_name}")
                used_short_keyword = True
                for src in sources_to_try:
                    if src == "tmdb" and self.tmdb_client:
                        result = self.tmdb_client.search_tv(short_name)
                        if result:
                            source = "TMDB"
                            break
                    elif src == "bangumi":
                        result = self.bangumi_client.search_anime(short_name)
                        if result:
                            source = "Bangumi"
                            break
        
        # 相似度校验和置信度评估
        if result:
            result_name = result.get("name", "")
            result_original_name = result.get("original_name", "")
            
            # 1. 中文名相似度（比较前先去掉年份，避免 2024 把无关系列抬上去）
            chinese_similarity = similarity_for_match(search_name, result_name)
            
            # 2. 原名相似度（更准确，特别是对于日文/罗马音名称）
            original_similarity = 0.0
            if result_original_name:
                original_similarity = similarity_for_match(search_name, result_original_name)
            
            # 3. 取较高的那个相似度作为最终相似度
            # （中文名称和中文名比，日文/罗马音和原名比）
            similarity = max(chinese_similarity, original_similarity)
            
            # 4. 检测搜索词的类型（用于优化置信度评估）
            # 判断搜索词是否是罗马音/英文（纯英文，没有中文和日文）
            is_romaji_search = bool(re.match(r'^[a-zA-Z0-9\s\-_.,\']+$', search_name))
            # 判断原名是否是日文（包含平假名/片假名/汉字）
            is_japanese_original = bool(re.search(r'[\u3040-\u309f\u30a0-\u30ff]', result_original_name)) if result_original_name else False
            
            # 5. 置信度评估（v1.9 优化）
            confidence = "high"  # 高置信度
            confidence_reasons = []
            
            # 如果使用了短关键词，降低置信度
            if used_short_keyword:
                confidence = "low"
                confidence_reasons.append("使用了短关键词搜索")
            
            # v2.1.7 新增：短搜索词（<5字符）自动标记为低置信度
            if is_short_keyword and not used_short_keyword:
                confidence = "low"
                confidence_reasons.append(f"搜索词过短 ({len(search_name.strip())}字符)，匹配结果可能不准确")
            
            # 罗马音 vs 日文原名的特殊处理
            # 罗马音和日文原名字符集完全不同，相似度天然为0%，这是正常的
            # 不应该仅仅因为相似度低就降低置信度
            if is_romaji_search and is_japanese_original:
                # 罗马音搜索 + 日文原名：相似度低是正常的
                # 只要是完整关键词搜索的第一个结果，就给予 medium 置信度
                if not used_short_keyword:
                    if confidence == "high":
                        confidence = "medium"  # 不是 high，但也不是 low
                    confidence_reasons.append("罗马音名称，相似度仅供参考")
            # v2.3.1：短罗马音搜索词（有效长度≤4）容易匹配错，标记为低置信度
            if is_romaji_search:
                # 去掉短虚词（the/a/an/of/in/on等），计算有效关键词长度
                keywords = [w for w in search_name.split() if len(w) > 2]
                effective_length = sum(len(w) for w in keywords)
                if effective_length <= 4:
                    confidence = "low"
                    confidence_reasons.append(f"短罗马音搜索词（有效长度{effective_length}字符），匹配结果可能不准确")
            else:
                # 普通情况：如果相似度太低，降低置信度
                if similarity < ORIGINAL_NAME_SIMILARITY_THRESHOLD:
                    if confidence != "low":
                        confidence = "medium"
                    confidence_reasons.append(f"名称相似度较低 ({similarity:.0%})")
                
                # 如果中文名和原名都不匹配，降低置信度
                if chinese_similarity < 0.2 and original_similarity < 0.2:
                    if confidence != "low":
                        confidence = "low"
                    confidence_reasons.append("原名和中文名都不匹配")
            
            # 合集/系列总名（如 POKÉTOON 动画系列）不得在搜索词本身不是合集时中招
            if is_anthology_title(result_name) or is_anthology_title(result_original_name):
                if not (is_anthology_title(search_name) or is_anthology_title(original_name)):
                    print(f"    ⚠️  候选是合集/系列总名，与当前文件夹不对应，跳过")
                    print(f"        搜索词: {search_name}")
                    print(f"        候选结果: {result_name}")
                    self._name_cache[cache_key] = None
                    return None

            # v3.2.0：绝对相似度阈值，完全不相关的结果直接跳过
            if similarity < 0.2:
                if not (is_romaji_search and is_japanese_original):
                    print(f"    ⚠️  匹配相似度过低 ({similarity:.0%})，跳过自动重命名，保留原名")
                    print(f"        搜索词: {search_name}")
                    print(f"        候选结果: {result_name}")
                    self._name_cache[cache_key] = None
                    return None
                # romaji+JP：similarity天然为0%，不设底线，信任其他过滤机制

            # API返回的中文名与搜索词相似度过低时也跳过（仅中文搜索词）
            if is_chinese_name and chinese_similarity < 0.1:
                print(f"    ⚠️  中文名相似度过低 ({chinese_similarity:.0%})，可能误匹配，跳过")
                print(f"        搜索词: {search_name}")
                print(f"        API中文名: {result_name}")
                self._name_cache[cache_key] = None
                return None
            
            # 英文搜索词时检查original_name相似度
            if not is_chinese_name and result_original_name and original_similarity < 0.10 and not (is_romaji_search and is_japanese_original):
                print(f"    ⚠️  原名相似度过低 ({original_similarity:.0%})，可能误匹配，跳过")
                print(f"        搜索词: {search_name}")
                print(f"        API原名: {result_original_name}")
                self._name_cache[cache_key] = None
                return None

            # v3.4.0：跨语言零字符过滤（防 GAP→超能迷你队 类误匹配）
            # 搜索词纯英文，API返回纯中文，且无任何共同字符 → 几乎一定是误匹配
            if result_name and search_name and not is_chinese_name:
                has_cjk_result = bool(re.search(r'[\u4e00-\u9fff]', result_name))
                if has_cjk_result and original_similarity < 0.3 and not (is_romaji_search and is_japanese_original):
                    common = set(search_name.lower()) & set(result_name.lower())
                    if not common:
                        print(f"    ⚠️  跨语言零字符匹配，可能误匹配，跳过")
                        print(f"        搜索词: {search_name}")
                        print(f"        API结果: {result_name}")
                        self._name_cache[cache_key] = None
                        return None

            # v2.1.7 修改：低置信度匹配直接跳过，不自动重命名，保留原名
            if confidence == "low":
                print(f"    ⚠️  低置信度匹配，跳过自动重命名，保留原名")
                print(f"        搜索词: {search_name}")
                print(f"        候选结果: {result_name}")
                print(f"        原名: {result_original_name}")
                if confidence_reasons:
                    print(f"        原因: {', '.join(confidence_reasons)}")
                self._name_cache[cache_key] = None
                return None
            
            result["source"] = source
            result["similarity"] = similarity
            result["confidence"] = confidence
            result["used_short_keyword"] = used_short_keyword
        
        # 缓存结果
        self._name_cache[cache_key] = result
        self._remember_identity_result(original_name, result)
        return result
    
    def get_folder_display_name(self, chinese_name: str, year: Optional[int]) -> str:
        """获取文件夹显示名称（带年份或不带）"""
        if self.include_year and year:
            return f"{chinese_name} ({year})"
        return chinese_name
    
    def has_video_files(self, folder_path: Path, deep: bool = True) -> bool:
        """检查文件夹中是否包含视频文件"""
        if not self._legacy_fs(folder_path, 'is_dir'):
            return False
        
        if deep and self._legacy_context is not None:
            return any(stat.S_ISREG(n["mode"]) and is_video_file(n["logical"].name)
                       for n in self._legacy_context.descendants(Path(folder_path).absolute()))
        if deep:
            for root, dirs, files in os.walk(folder_path):
                for f in files:
                    if is_video_file(f):
                        return True
        else:
            for f in self._legacy_fs(folder_path, 'iterdir'):
                if self._legacy_fs(f, 'is_file') and is_video_file(f.name):
                    return True
        
        return False
    
    def is_single_episode_folder(self, folder_path: Path) -> bool:
        """判断是否为单集文件夹"""
        if not self._legacy_fs(folder_path, 'is_dir'):
            return False

        folder_name = folder_path.name
        # 已是标准库目录或带冲突后缀的标准目录，绝不能当单集文件夹清空
        if is_canonical_named_folder(folder_name):
            return False

        try:
            for sub in self._legacy_fs(folder_path, 'iterdir'):
                if not self._legacy_fs(sub, 'is_dir'):
                    continue
                low = sub.name.lower().strip()
                if re.match(r"season\s*\d{1,2}$", low) or re.match(r"s\d{1,2}$", low):
                    return False
                if low in {"specials", "special", "season 00", "season00", "s00"}:
                    return False
        except OSError:
            pass
        
        video_files = [f for f in self._legacy_fs(folder_path, 'iterdir') if self._legacy_fs(f, 'is_file') and is_video_file(f.name)]
        
        # 只有1个视频文件，很可能是单集文件夹
        if len(video_files) == 1:
            return True
        
        # 文件夹名包含集数模式（如 "动漫名 - 01"）
        if re.search(r'[-–—]\s*\d{1,3}\b', folder_name):
            return True
        
        # 包含数字且视频文件很少（<=3）。年份和冲突后缀里的数字不算集数。
        name_for_digits = re.sub(r"\((?:19|20)\d{2}\)(?:_\d+|\s+\d{1,2})?", " ", folder_name)
        name_for_digits = strip_conflict_suffix(name_for_digits)
        if len(video_files) <= 3 and re.search(r'\d{1,3}', name_for_digits):
            return True
        
        return False
    
    def extract_base_anime_name(self, folder_name: str, *, convert_traditional: bool = True) -> str:
        """旧版单集目录基础名；可选的不折叠模式保留碰撞证据。"""
        name = folder_name
        
        # 去掉集数部分
        # 模式1：动漫名 - 集数
        match = re.search(r'^(.*?)\s*[-–—]\s*\d{1,3}', name)
        if match:
            base = match.group(1).strip()
            if base:
                return clean_name(base, convert_traditional=convert_traditional)
        
        # 模式2：动漫名 集数（v2.1.7: 去掉长度限制，让MAO这类短名称也能正确提取）
        match = re.search(r'^(.*?)\s+\d{1,3}\b', name)
        if match:
            base = match.group(1).strip()
            if base and len(base) >= 1:
                return clean_name(base, convert_traditional=convert_traditional)
        
        # 模式3：动漫名 SxxExx
        match = re.search(r'^(.*?)\s*S\d{1,2}E\d{1,3}', name, re.IGNORECASE)
        if match:
            base = match.group(1).strip()
            if base:
                return clean_name(base, convert_traditional=convert_traditional)
        
        return clean_name(name, convert_traditional=convert_traditional)
    
    def _compensate_committed_records(self, records):
        """复用既有的确定失败补偿协议。

        不放宽所有权/ctime/不覆盖检查，不补偿状态未知的日志，
        也不把内容哈希相同的文件当作同一个实体。
        """
        if self.recorder.dry_run:
            return
        if self.recorder.halted:
            raise JournalError("recorder halted")
        successful = [r for r in records
                      if r.get("ok") and not r.get("skipped") and not r.get("compensated")
                      and not r.get("recovery_action") and not r.get("dry_run")
                      and not r.get("recovery_review")]
        if not successful:
            return
        try:
            with recovery_session(self.recorder.journal_path) as session:
                results = rollback_from_ops(successful, False, recovery_session=session)
                for record, status, detail in results:
                    if status != "ok":
                        session.failed = True
                        raise JournalError("group compensation incomplete; manual review")
                    self.recorder.amend(record, ok=False, compensated=True,
                                        compensation=status, compensation_detail=detail)
        except JournalError:
            self.recorder.halted = True
            raise

    @_review_unsafe_components
    def merge_single_episode_folders(self):
        """先核对原始季证据/字幕归属；歧义组留审，无碰撞组共用WAL合并。"""
        print("\n" + "=" * 60)
        print("正在扫描并合并单集文件夹...")
        print("=" * 60)
        
        if not self._legacy_fs(self.root_path, 'is_dir'):
            print(f"错误：路径不存在 - {self.root_path}")
            return
        
        # 收集所有一级子文件夹
        try:
            subfolders = [f for f in self._legacy_fs(self.root_path, 'iterdir') if self._legacy_fs(f, 'is_dir')]
        except OSError as exc:
            self._refuse_premerge_group([self.root_path], self.root_path, f"premerge_scan_failed: {_redact(exc)}")
            return
        
        # 筛选单集文件夹
        single_ep_folders = []
        preliminary_issues = {}
        for folder in subfolders:
            issue = self._multi_episode_tree_issue(folder)
            if issue:
                preliminary_issues[folder] = issue
            if multi_episode_review_issue(folder.name):
                self._record_review(folder, "目录范围与单集身份待确认（episode_container_ambiguous）：可能为整季打包范围，不用于单集预合并")
                continue
            if _NAMED_PART_EVIDENCE_RE.search(traditional_to_simplified(folder.name)):
                self._record_review(folder, "篇章作品身份待确认（named_part_identity）：单集文件夹归集不能丢弃部分/篇章证据")
                continue
            try:
                eligible = bool(issue) or self.is_single_episode_folder(folder)
            except OSError as exc:
                preliminary_issues[folder] = f"premerge_scan_failed: {_redact(exc)}"
                eligible = True  # 保留原始分组证据，绝不静默丢弃
            if eligible:
                base_name = self.extract_base_anime_name(folder.name)
                if base_name and base_name != "未命名动漫":
                    single_ep_folders.append((folder, base_name))
        
        if not single_ep_folders:
            print("  未发现需要合并的单集文件夹")
            return
        
        # 按基础名称分组
        groups: Dict[str, List[Path]] = {}
        for folder, base_name in single_ep_folders:
            # 模糊匹配相似的名称
            matched = False
            for key in groups.keys():
                if calculate_similarity(base_name, key) > 0.8:
                    groups[key].append(folder)
                    matched = True
                    break
            if not matched:
                groups[base_name] = [folder]
        
        # 合并每组
        for base_name, folders in groups.items():
            if self._legacy_context is not None:
                self._legacy_context.scope = set().union(*(self._legacy_context.node(f)["roots"] for f in folders))
            held = next((preliminary_issues[f] for f in folders if f in preliminary_issues), "")
            if held:
                self._refuse_premerge_group(folders, self.root_path / base_name, held)
                continue
            if len(folders) < 2:
                continue  # 只有一个的话不需要合并
            
            collision = name_conversion_collision_issue([
                (f, self.extract_base_anime_name(f.name, convert_traditional=False)) for f in folders
            ])
            target_folder = self.root_path / base_name
            if not collision:
                collision = name_conversion_collision_issue(
                    [(f, f.name) for f in subfolders if f not in folders]
                    + [(target_folder, target_folder.name)], focus=target_folder.name)
            if collision:
                self._record_review(" / ".join(str(f) for f in folders), collision)
                continue
            claims = [season_marker_evidence(f.name, filename=True) for f in folders]
            buckets = {tuple(values) for values, issues in claims}
            if any(issues or len(values)>1 for values, issues in claims) or len(buckets)>1:
                self._refuse_premerge_group(folders, target_folder, "季数证据冲突：单集文件夹原始季号不同或不完整，不先行模糊合并")
                continue
            issue, owned_subtitles = self._premerge_group_preflight(folders, target_folder)
            if issue:
                self._refuse_premerge_group(folders, target_folder, issue)
                continue

            def move_item(src, dst, human):
                if src in owned_subtitles:
                    return  # 视频字幕组合只移动一次，不受枚举顺序影响
                if is_video_file(src.name) and self._legacy_fs(src, 'is_file'):
                    ok = self.rename_video_bundle(src, dst)
                else:
                    ok = self.safe_rename(src, dst, "file", human)
                if not ok:
                    raise OSError(f"premerge_move_refused: {src} -> {dst}")

            print(f"\n  合并: {len(folders)} 个单集文件夹 -> {base_name}/")
            group_start = len(self.recorder.ops)
            self._premerge_group_id = uuid.uuid4().hex
            
            # 目标文件夹
            target_folder = self.root_path / base_name
            if self._legacy_fs(target_folder, 'is_dir'):
                target_issue = self._multi_episode_tree_issue(target_folder)
                if target_issue:
                    self._refuse_premerge_group(folders, target_folder, target_issue)
                    continue
            
            if not (self.dry_run and self._legacy_context is None):
                self._legacy_fs(target_folder, 'mkdir' , exist_ok=True)
            
            # 移动每个文件夹的内容
            for folder in folders:
                try:
                    # 绝不能把已经是目标库目录的文件夹当作来源清空
                    try:
                        if self._legacy_fs(target_folder, 'exists') and self._legacy_fs(folder, 'resolve') == self._legacy_fs(target_folder, 'resolve'):
                            continue
                    except OSError:
                        if folder == target_folder:
                            continue

                    # 移动所有文件
                    for item in list(self._legacy_fs(folder, 'iterdir')):
                        if item in owned_subtitles:
                            continue
                        src = item
                        dst = target_folder / item.name

                        # 已有同名季度/子目录时，把内容并进去，不要改成 Season 01_1
                        if self._legacy_fs(item, 'is_dir') and self._legacy_fs(dst, 'exists') and self._legacy_fs(dst, 'is_dir'):
                            for child in list(self._legacy_fs(item, 'iterdir')):
                                if child in owned_subtitles:
                                    continue
                                child_dst = dst / child.name
                                if self._legacy_fs(child_dst, 'exists'):
                                    if is_video_file(child.name) or is_subtitle_file(child.name):
                                        raise OSError(f"premerge_collision: {child_dst}")
                                    if self._legacy_fs(child, 'is_dir'):
                                        continue
                                    stem = child_dst.stem
                                    suffix = child_dst.suffix
                                    counter = 2
                                    while self._legacy_fs(child_dst, 'exists'):
                                        child_dst = dst / f"{stem}_{counter}{suffix}"
                                        counter += 1
                                move_item(
                                    child, child_dst,
                                    f"移动文件: {folder.name}/{item.name}/{child.name} -> {base_name}/{dst.name}/{child_dst.name}",
                                )
                            self.safe_rmdir(item, "empty_dir")
                            continue

                        # 媒体/字幕碰撞停止；仅普通非媒体文件保留既有后缀策略
                        if self._legacy_fs(dst, 'exists'):
                            if is_video_file(item.name) or is_subtitle_file(item.name):
                                raise OSError(f"premerge_collision: {dst}")
                            if self._legacy_fs(item, 'is_dir'):
                                continue
                            stem = dst.stem
                            suffix = dst.suffix
                            counter = 2
                            while self._legacy_fs(dst, 'exists'):
                                dst = target_folder / f"{stem}_{counter}{suffix}"
                                counter += 1
                        
                        move_item(src, dst, f"移动文件: {folder.name}/{item.name} -> {base_name}/{dst.name}")
                    
                    # 删除空文件夹（仅来源单集目录）
                    self.safe_rmdir(folder, "empty_dir")
                    
                    self.merged_folders += 1
                    
                except JournalError:
                    self._premerge_group_id = None
                    raise
                except Exception as e:
                    print(f"    [!] 合并 {folder.name} 时出错: {_redact(e)}")
                    self.errors += 1
                    try:
                        self._compensate_committed_records(self.recorder.ops[group_start:])
                    except JournalError:
                        self._refuse_premerge_group(folders, target_folder, f"premerge_move_refused: {_redact(e)}")
                        self._premerge_group_id = None
                        raise
                    self._refuse_premerge_group(folders, target_folder, f"premerge_move_refused: {_redact(e)}")
                    break  # 组合失败后不再剩余文件/容器
            self._premerge_group_id = None
        
        print(f"\n  共合并了 {self.merged_folders} 个单集文件夹")
    
    def _release_title_from_filename(self, filename: str) -> str:
        """从文件名提取发行标题，去掉季号词元和末尾年份。"""
        title = (self.extract_anime_name_from_filename(filename) or "").strip()
        title = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", title).strip()
        title = strip_season_token(strip_conflict_suffix(title))
        title = re.sub(r"\s*S\d{1,2}E\d{0,3}$", "", title, flags=re.I).strip()
        return title.strip(" ._-")

    def _title_from_show_folder(self, folder: Path) -> str:
        name = Path(folder).name
        parsed = parse_canonical_folder(name)
        if parsed:
            return parsed[0]
        return strip_season_token(strip_conflict_suffix(
            re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", name).strip()
        ))

    def _planned_show_dest(self, title: str, year, library_parent: Path, exclude) -> Optional[Path]:
        try:
            found = self.find_existing_same_work_folder(
                library_parent, title, year=year, exclude=exclude,
            )
        except NameConversionReview:
            return None
        if found is None:
            return None
        planned_name = self.resolve_planned_folder_name(found)
        if planned_name and planned_name != found.name:
            return Path(library_parent) / planned_name
        return found

    def _iter_managed_videos(self, root: Path, depth: int = 4):
        pending = [(Path(root), depth)]
        while pending:
            scan, remain = pending.pop()
            if not self._legacy_fs(scan, "is_dir"):
                continue
            for child in self._legacy_fs(scan, "iterdir"):
                if self._legacy_fs(child, "is_file") and is_video_file(child.name):
                    yield child
                elif self._legacy_fs(child, "is_dir") and remain > 0 and not is_asset_folder_name(child.name):
                    pending.append((child, remain - 1))

    def _remember_identity_result(self, query: str, result, *, trusted_query_alias: bool = False):
        """保存搜索命中，供后续文件名与库内别名检查使用（也兼容 mock）。"""
        memory = getattr(self, "_identity_search_memory", None)
        if memory is None:
            self._identity_search_memory = {}
            memory = self._identity_search_memory
        query_text = str(query).strip() if query else ""
        prior_queries = []
        if query_text:
            existing = memory.get(query_text.lower())
            if existing:
                prior_queries.extend(existing.get("search_queries") or [])
        if result and result.get("name"):
            existing = memory.get(str(result.get("name")).strip().lower())
            if existing:
                prior_queries.extend(existing.get("search_queries") or [])
        if query_text:
            memory[query_text.lower()] = result
        if result and result.get("name"):
            memory[str(result.get("name")).strip().lower()] = result
            queries = result.setdefault("search_queries", [])
            for item in prior_queries:
                if item and item not in queries:
                    queries.append(item)
            if trusted_query_alias and query_text and query_text not in queries:
                queries.append(query_text)

    def _search_and_remember(self, query: str):
        if not query or not str(query).strip():
            return None
        result = self.search_chinese_name(query)
        self._remember_identity_result(query, result)
        return result

    def _alias_keys(self, text: str) -> set:
        text = (text or "").strip()
        if not text:
            return set()
        compact = re.sub(r"[^a-z0-9]+", "", text.casefold())
        keys = {text.casefold()}
        if compact:
            keys.add(compact)
        return keys

    def _result_alias_keys(self, result) -> set:
        keys = set()
        if not result:
            return keys
        values = [result.get("name"), result.get("original_name"), result.get("english_name")]
        values.extend(result.get("search_queries") or [])
        alts = result.get("alternative_titles") or []
        for item in alts:
            if isinstance(item, dict):
                values.append(item.get("title") or item.get("name"))
            else:
                values.append(item)
        for value in values:
            keys |= self._alias_keys(value or "")
        return keys

    def _result_has_latin_aliases(self, result) -> bool:
        for key in self._result_alias_keys(result):
            if re.search(r"[a-z]", key):
                return True
        return False

    def _title_matches_result_aliases(self, title: str, result) -> bool:
        title_keys = self._alias_keys(title)
        result_keys = self._result_alias_keys(result)
        if title_keys & result_keys:
            return True
        title = (title or "").strip()
        if not title:
            return False
        for raw in result_keys:
            if not raw or not re.search(r"[a-z]", raw):
                continue
            if similarity_for_match(title, raw) >= 0.85:
                return True
        return False

    def _find_remembered_work(self, file_title: str, exclude_title: str = ""):
        memory = getattr(self, "_identity_search_memory", {}) or {}
        seen = set()
        for result in memory.values():
            if not result or not result.get("name"):
                continue
            ident = id(result)
            if ident in seen:
                continue
            seen.add(ident)
            found = result.get("name") or ""
            if exclude_title and titles_are_same_work(found, exclude_title):
                continue
            if self._title_matches_result_aliases(file_title, result):
                return result
        return None

    def _identity_from_found_work(self, file_title: str, found: dict, container_title: str,
                                  library_parent: Path, dest_root: Path):
        dual_issue = self._result_season_review_issue(found)
        if dual_issue:
            return (None, None, None, dual_issue)
        found_name = found.get("name") or ""
        found_year = found.get("year")
        if not found_name:
            return None
        if titles_are_same_work(found_name, container_title):
            return None
        if (is_distinct_side_work(file_title, found_name)
                or is_distinct_side_work(container_title, found_name)
                or named_part_identity_review_issue(file_title, found_name)
                or named_part_identity_review_issue(container_title, found_name)):
            return (None, None, None,
                    f"作品匹配待确认（title_mismatch）：文件名「{file_title}」检索为「{found_name}」，"
                    f"与所在目录「{container_title}」存在外传/篇章等差异，不自动并入")
        planned = self._planned_show_dest(found_name, found_year, library_parent, exclude=dest_root)
        if planned is not None and not titles_are_same_work(
            self._title_from_show_folder(planned), container_title
        ):
            dest_title = self._title_from_show_folder(planned)
            if (is_distinct_side_work(file_title, dest_title)
                    or named_part_identity_review_issue(file_title, dest_title)):
                return (None, None, None,
                        f"作品匹配待确认（title_mismatch）：文件名「{file_title}」与目标「{dest_title}」"
                        f"存在外传/篇章等差异，不自动并入")
            return (dest_title, found_year, planned, None)
        return (None, None, None,
                f"作品匹配待确认（title_mismatch）：文件名「{file_title}」检索为「{found_name}」，"
                f"与所在目录「{container_title}」不是同一部，不并入该目录")

    def _filename_is_alias_of_container(self, file_title: str, container_title: str, container_result) -> bool:
        if container_result and self._title_matches_result_aliases(file_title, container_result):
            return True
        memory = getattr(self, "_identity_search_memory", {}) or {}
        seen = set()
        for result in memory.values():
            if not result or not result.get("name"):
                continue
            ident = id(result)
            if ident in seen:
                continue
            seen.add(ident)
            if titles_are_same_work(result.get("name") or "", container_title) and self._title_matches_result_aliases(file_title, result):
                return True
        return False

    def _source_show_title_from_path(self, path: Path) -> str:
        """取来源目录的作品标题，向上越过 Season/资源目录。"""
        cur = Path(path)
        for _ in range(6):
            name = cur.name
            seasonish = bool(re.match(r"(?i)^season\s*\d+$", name) or name.lower() in {"specials", "s00"})
            if name and not is_asset_folder_name(name) and not seasonish:
                title = self._title_from_show_folder(cur)
                if title:
                    return title
            if cur.parent == cur:
                break
            cur = cur.parent
        return ""

    def _identity_generic_latin_tokens(self) -> set:
        """媒体类/停用词；它们本身不能证明文件名与目录是同一作品。"""
        return {
            "special", "specials", "movie", "movies", "film", "films",
            "chapter", "chapters", "episode", "episodes", "preview", "previews",
            "trailer", "trailers", "teaser", "opening", "ending", "credit",
            "credits", "extra", "extras", "bonus", "bonuses", "ova", "oad",
            "ona", "sp", "pv", "ncop", "nced", "menu", "video", "show", "test",
            "sample", "complete", "season", "vol", "volume", "part", "disc",
            "disk", "bd", "dvd", "webrip", "webdl", "batch", "font", "fonts",
            "the", "and", "that", "this", "with", "from", "for", "series",
            "anime", "japan", "chinese", "english", "japanese",
            "man", "boy", "girl", "new", "old", "big", "war", "one", "two",
            "red", "blue", "black", "white", "star", "love", "life", "world",
            "story", "edition", "collection", "version",
        }

    def _meaningful_latin_tokens(self, title: str) -> list:
        tokens = [tok.lower() for tok in re.findall(r"[A-Za-z]+", title or "")]
        generic = self._identity_generic_latin_tokens()
        return [tok for tok in tokens if tok not in generic and len(tok) >= 3]

    def _filename_token_matches_container(self, file_title: str, container_title: str,
                                          container_result) -> bool:
        """Keep when a distinctive Latin filename token is already in the container title/aliases.

        Uses the container folder title plus trusted aliases (english_name /
        alternative_titles / trusted search_queries). Does not use original_name
        alone — a foreign original (e.g. Tintin…) must not keep a CN folder by
        token coincidence without id/alias confidence.

        文件夹显示名仍走宽松规则（例如 Mechanical ⊂ The Mechanical Universe）。

        对 API 别名：
        - 单词级不确定拉丁名（如 Kingdom）保持严格，避免 Kingdom ⊂ Animal Kingdom
          误留在「野兽家族」。
        - 多 token 罗马音/拉丁发行名（如 Tamon kun Ima Docchi、Mamonogurai no
          Boukensha）恢复对别名的宽松词匹配 / 文件名 token ⊆ 别名，避免同作 leftover
          被误判 title_mismatch。
        """
        tokens = self._meaningful_latin_tokens(file_title)
        if not tokens:
            return False

        def _latin_words_and_compacts(texts):
            latin_words = set()
            compact_hays = []
            for text in texts:
                words = [w.lower() for w in re.findall(r"[A-Za-z]+", text or "")]
                latin_words.update(w for w in words if w)
                compact = re.sub(r"[^a-z0-9]+", "", (text or "").casefold())
                if compact:
                    compact_hays.append(compact)
            return latin_words, compact_hays

        def _permissive_title_match(texts) -> bool:
            latin_words, compact_hays = _latin_words_and_compacts(texts)
            for tok in tokens:
                if tok in latin_words:
                    return True
                # 较长拉丁标题的独特子串（Mechanical ⊂ MechanicalUniverse）。
                if len(tok) >= 5:
                    for hay in compact_hays:
                        if tok in hay and hay != tok:
                            return True
            return False

        # 目录名本身：保持原宽松 token / 子串规则。
        if _permissive_title_match([container_title or ""]):
            return True
        if not container_result:
            return False

        alias_texts = []
        alias_texts.append(container_result.get("english_name") or "")
        alias_texts.append(container_result.get("name") or "")
        for item in container_result.get("alternative_titles") or []:
            if isinstance(item, dict):
                alias_texts.append(item.get("title") or item.get("name") or "")
            else:
                alias_texts.append(str(item) if item is not None else "")
        for query in container_result.get("search_queries") or []:
            alias_texts.append(query or "")

        # 多 token 罗马音发行名：允许对 API 别名走宽松匹配（同作 leftover 归并）。
        if len(tokens) >= 2:
            if _permissive_title_match(alias_texts):
                return True
            generic = self._identity_generic_latin_tokens()
            for text in alias_texts:
                if not (text or "").strip():
                    continue
                alias_meaningful = [
                    w.lower() for w in re.findall(r"[A-Za-z]+", text)
                    if w.lower() not in generic and len(w) >= 3
                ]
                # 文件名 token 全部落在某条别名里（别名可以更长）。
                if alias_meaningful and all(tok in alias_meaningful for tok in tokens):
                    return True

        # 单词级（及兜底）：严格规则 — compact 全等 / 别名被文件名覆盖 / 单词别名对齐。
        file_compact = re.sub(r"[^a-z0-9]+", "", (file_title or "").casefold())
        generic = self._identity_generic_latin_tokens()
        for text in alias_texts:
            if not (text or "").strip():
                continue
            compact = re.sub(r"[^a-z0-9]+", "", text.casefold())
            if file_compact and compact and file_compact == compact:
                return True
            alias_meaningful = [
                w.lower() for w in re.findall(r"[A-Za-z]+", text)
                if w.lower() not in generic and len(w) >= 3
            ]
            if not alias_meaningful:
                continue
            if all(tok in tokens for tok in alias_meaningful):
                return True
            if len(alias_meaningful) == 1 and alias_meaningful[0] in tokens:
                return True
        return False

    def _results_share_work_identity(self, left, right) -> bool:
        """两个命中都提供可比较的同目录作品 id 时为真。"""
        if not left or not right:
            return False
        id_left, id_right = left.get("id"), right.get("id")
        if id_left is None or id_right is None or id_left == "" or id_right == "":
            return False
        try:
            if int(id_left) != int(id_right):
                return False
        except (TypeError, ValueError):
            if id_left != id_right:
                return False
        src_left = (left.get("source") or "").strip().casefold()
        src_right = (right.get("source") or "").strip().casefold()
        if src_left and src_right and src_left != src_right:
            return False
        return True

    def _same_work_id_allows_keep(self, file_title: str, result, container_title: str,
                                  container_result) -> bool:
        """Same catalog id may keep — with guards against Kingdom-style silent keep.

        OVERHOLD live regression: search('Kingdom') returning the *container* work
        (野兽家族) with the same id triggered bare same-id keep and silently planned
        Kingdom into 野兽家族 Season 06. Easy-first already refused unproven
        'search returned the container'; same-id must not reopen that hole.

        Allow same-id keep when:
        - filename matches result aliases, or
        - distinctive Latin token matches container title/trusted aliases, or
        - result display name differs from the container (alternate CN), or
        - filename is not an uncertain Latin release title.

        Uncertain Latin + same display name as the folder must NOT keep on
        search confidence/similarity alone. KINGDOMFIX live: search('Kingdom')
        returned 野兽家族 with the folder's catalog id and high confidence while
        remembered 王者天下 only carried JP original_name (no Latin alias), so
        the score gate silently kept the wrong container. LIVEFAITHFUL still
        silent-kept when TMDB mapped Kingdom→Animal Kingdom (english alias
        shares the word kingdom); token-keep must not treat that as proof.
        Fall through to retarget/review instead.
        """
        if not self._results_share_work_identity(result, container_result):
            return False
        if self._title_matches_result_aliases(file_title, result):
            return True
        if self._filename_token_matches_container(file_title, container_title, container_result):
            return True
        result_name = (result.get("name") or "").strip()
        if result_name and not titles_are_same_work(result_name, container_title):
            return True
        if not self._is_uncertain_latin_release_title(file_title):
            return True
        # 不确定的拉丁标题 + 同一 id + 相同显示名：失败即停（不做分数保留）。
        return False

    def _is_uncertain_latin_release_title(self, title: str) -> bool:
        """当文件名标题看起来像拉丁作品名而非通用词元时为真。

        用于失败即停：未匹配的拉丁标题转入审核，而不是静默留在
        当前中文容器中。短残留词与通用媒体词（special、movie、chapter、
        episode、show 等）不当作不同系列名，因此普通特别篇/合集仍可
        跟随已识别的目录。
        """
        title = (title or "").strip()
        if not title:
            return False
        letters = re.findall(r"[A-Za-z]", title)
        if len(letters) < 3:
            return False
        return bool(self._meaningful_latin_tokens(title))

    def _plan_file_show_identity(self, video_file: Path, container_title: str,
                                 dest_root: Path, src_folder: Path):
        """逐文件判断作品身份。返回 None 表示保留容器标题/目标。

        返回非空审核原因表示留审该文件。绝不把正片季文件规划进
        OAD/OVA/剧场版标题容器，也绝不把搜索识别出的其他作品并入当前容器。
        """
        container_title = container_title or ""
        dest_root = Path(dest_root)
        src_folder = Path(src_folder)
        video_file = Path(video_file)
        library_parent = dest_root.parent
        file_title = self._release_title_from_filename(video_file.name)
        in_spinoff = any(container_has_spinoff_marker(part) for part in (
            container_title, dest_root.name, src_folder.name, src_folder.parent.name,
        ))
        file_has_spinoff = (
            container_has_spinoff_marker(file_title)
            or container_has_spinoff_marker(video_file.name)
        )

        # 只有当文件自身带正片季号，且文件本身不带
        # OAD/OVA/外传/篇章等外传措辞时，才把它移出外传目录。
        if in_spinoff and filename_has_main_series_season(video_file.name) and not file_has_spinoff:
            main_title = strip_spinoff_markers(file_title) or strip_spinoff_markers(container_title)
            if not main_title:
                return (None, None, None,
                        "作品容器待确认（side_work_container）：无法确定正片作品名，不能进入带 OAD/OVA/剧场版等标记的目录")
            year = None
            result = self.search_chinese_name(main_title)
            dual_issue = self._result_season_review_issue(result)
            if dual_issue:
                return (None, None, None, dual_issue)
            if result and result.get("name") and titles_are_same_work(result["name"], main_title):
                year = result.get("year")
                # 保留本地主系列标题；不要采用外传标题。
                if not container_has_spinoff_marker(result["name"]):
                    main_title = result["name"]
            planned = self._planned_show_dest(main_title, year, library_parent, exclude=dest_root)
            if planned is not None and not container_has_spinoff_marker(planned.name):
                return (self._title_from_show_folder(planned), year, planned, None)
            if year and (is_clean_chinese_title(main_title) or len(cjk_chars(main_title)) >= 2):
                planned = library_parent / self.get_folder_display_name(sanitize_filename(main_title), year)
                if not container_has_spinoff_marker(planned.name):
                    return (main_title, year, planned, None)
            return (None, None, None,
                    "作品容器待确认（side_work_container）：文件有明确正片季号，不能进入带 OAD/OVA/剧场版等标记的目录")

        if not file_title or titles_are_same_work(file_title, container_title):
            return None
        source_show = self._source_show_title_from_path(video_file.parent)
        if source_show and (
            titles_are_same_work(file_title, source_show)
            or (self._alias_keys(file_title) & self._alias_keys(source_show))
        ):
            # 文件名重复了本目录自己的标题（例如 Raw Series / One Punch Man
            # 位于已被识别为该作品的目录内）。不是外来作品。
            return None
        result = self._search_and_remember(file_title)
        container_result = self._search_and_remember(container_title)
        dual_issue = self._result_season_review_issue(result) or self._result_season_review_issue(container_result)
        if dual_issue:
            return (None, None, None, dual_issue)
        if result and result.get("name"):
            # 同目录 id 可以保留异译中文名/已验证别名——绝不能因为搜索返回了
            # 该容器，就保留未经证实的不确定拉丁标题。
            if self._same_work_id_allows_keep(file_title, result, container_title, container_result):
                return None
            if not titles_are_same_work(result.get("name") or "", container_title):
                return self._identity_from_found_work(
                    file_title, result, container_title, library_parent, dest_root,
                )
            if self._title_matches_result_aliases(file_title, result):
                # 搜索与容器一致，且文件名是已知别名。
                return None
            # 不要仅因搜索返回容器名就保留；
            # 拉丁文件名仍未证明属于此目录。
        if self._filename_is_alias_of_container(file_title, container_title, container_result):
            # 当前容器的英文/罗马音发行名（例如 One Punch Man /
            # Raw Series，目录已被识别为该作品）。
            return None
        # 容器标题/可信别名中已包含的独特拉丁词元。
        if self._filename_token_matches_container(file_title, container_title, container_result):
            return None
        remembered = self._find_remembered_work(file_title, exclude_title=container_title)
        if remembered and remembered.get("name"):
            if self._same_work_id_allows_keep(
                file_title, remembered, container_title, container_result
            ):
                return None
            if not self._results_share_work_identity(remembered, container_result):
                return self._identity_from_found_work(
                    file_title, remembered, container_title, library_parent, dest_root,
                )
            # 与容器同 id 但拉丁标题仍未证实：继续向下检查。
        if self._is_uncertain_latin_release_title(file_title):
            return (None, None, None,
                    f"作品匹配待确认（title_mismatch）：文件名「{file_title}」与所在目录「{container_title}」"
                    f"不是同一部（文件名未能确认属于该目录），不并入该目录")
        if len(cjk_chars(file_title)) >= 2 and len(cjk_chars(container_title)) >= 2:
            return (None, None, None,
                    f"作品匹配待确认（title_mismatch）：文件名「{file_title}」与所在目录「{container_title}」"
                    f"不一致，检索无结果，不并入该目录")
        return None

    def _folder_should_keep_container(self, anime_path: Path, container_title: str) -> bool:
        """至少有一个视频会因身份被改规划或留审时为真。"""
        for video in self._iter_managed_videos(anime_path):
            planned = self._plan_file_show_identity(
                video, container_title, dest_root=anime_path, src_folder=video.parent,
            )
            if planned is not None:
                return True
        return False

    @_review_unsafe_components
    def process_anime_folder(self, anime_path: Path):
        """处理单个动漫文件夹"""
        folder_name = anime_path.name
        multi_issue = self._multi_episode_tree_issue(anime_path)
        if multi_issue:
            self._record_review(anime_path, multi_issue)
            self.folders_skipped += 1
            return
        
        # 检查是否有视频文件
        if not self.has_video_files(anime_path):
            print(f"  跳过: {folder_name}（无视频文件）")
            self.folders_skipped += 1
            return
        
        # 在重命名/合并父目录前失败即停；否则被拒绝的文件
        # 仍可能经回退路径被移动或按顺序改名。
        pending = [(Path(anime_path), 4)]
        while pending:
            scan, depth = pending.pop()
            for child in self._legacy_fs(scan, 'iterdir'):
                if self._legacy_fs(child, 'is_file') and is_video_file(child.name):
                    directories = []
                    parent = child.parent
                    while parent != anime_path and parent != parent.parent:
                        directories.append(parent.name)
                        parent = parent.parent
                    issue = season_review_issue(child.name, directories, series_name=folder_name)
                    if issue:
                        note = f"待确认: {child.name}（{issue}），不改名/合并此系列"
                        print("  " + note)
                        self.changes.append(note)
                        self.folders_skipped += 1
                        return
                elif self._legacy_fs(child, 'is_dir') and depth > 0 and not is_asset_folder_name(child.name):
                    pending.append((child, depth - 1))

        print(f"\n--- {folder_name} ---")
        self.folders_processed += 1
        
        parsed = parse_canonical_folder(folder_name)
        already_canonical = is_canonical_named_folder(folder_name)
        core_name, leftover_suffix = split_conflict_suffix(folder_name)
        folder_year = extract_year_from_folder_name(folder_name)
        dest_root = anime_path
        merge_into_existing = False
        source_is_unsuffixed_canonical = already_canonical and parsed and not parsed[2]

        # 已经是「中文名 (年份)」时，以此为权威名称，不再改成其他译名；
        # 仍处理内部文件。残留的 _1 / 「 1」目录尝试并回不带后缀的同名标准目录。
        if already_canonical:
            existing_title, existing_year, leftover = parsed
            chinese_name = existing_title
            year = existing_year
            target_folder_name = self.get_folder_display_name(
                sanitize_filename(existing_title), existing_year
            )
            if leftover:
                print(f"  ✓ 识别为已有标准目录的冲突后缀，保留原名: {existing_title} ({existing_year})")
            else:
                print(f"  ✓ 已是标准中文目录名，保留: {folder_name}")
        else:
            chinese_name = ""
            year = folder_year
            search_result = None
            early_sibling = None
            if leftover_suffix:
                early_sibling = self.find_existing_same_work_folder(
                    anime_path.parent, core_name, year=folder_year, exclude=anime_path,
                )
                pending = getattr(self, "_pending_sequel_mark_issues", None) or {}
                try:
                    anime_key = str(self._legacy_fs(anime_path, "resolve"))
                except OSError:
                    anime_key = str(anime_path)
                sequel_pending = pending.pop(anime_key, None)
                if sequel_pending:
                    self._record_review(anime_path, sequel_pending)
                    self.folders_skipped += 1
                    return
            if early_sibling is not None and leftover_suffix:
                sib_name = self.resolve_planned_folder_name(early_sibling)
                sib_parsed = parse_canonical_folder(sib_name)
                keep_title = sib_parsed[0] if sib_parsed else strip_season_token(core_name)
                keep_year = sib_parsed[1] if sib_parsed else extract_year_from_folder_name(sib_name) or folder_year
                if keep_year is None:
                    keep_year = self._year_from_unsuffixed_sibling(keep_title, folder_year)
                print(f"  ✓ 识别为已有标准目录的冲突后缀，保留原名: {keep_title}" + (f" ({keep_year})" if keep_year else ""))
                chinese_name = keep_title
                year = keep_year
            else:
                # 搜索中文名称（搜索词会去掉冲突后缀和年份）
                print(f"  正在搜索: {folder_name}")
                search_result = self.search_chinese_name(folder_name)
                season_issue = self._result_season_review_issue(search_result)
                if season_issue:
                    self._record_review(anime_path, season_issue)
                    self.folders_skipped += 1
                    return

            if search_result is not None:
                self._remember_identity_result(folder_name, search_result, trusted_query_alias=True)
            if not chinese_name and search_result:
                chinese_name = search_result.get("name", "")
                identity_issue = named_part_identity_review_issue(folder_name, chinese_name)
                if identity_issue:
                    self._record_review(anime_path, identity_issue)
                    self.folders_skipped += 1
                    return
                year = search_result.get("year")
                source = search_result.get("source", "未知")
                original = search_result.get("original_name", "")
                similarity = search_result.get("similarity", 0)

                sim_str = f" (相似度: {similarity:.0%})" if similarity < 0.5 else ""
                print(f"  ✓ 找到中文名: {chinese_name} (来源: {source}, 原名: {original}){sim_str}")

                # 源目录已是干净中文名：保留现有译名，只补年份（即使 API 给了低重合的另一译名）
                source_title = strip_season_token(strip_conflict_suffix(folder_name))
                source_title = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", source_title).strip()
                if is_clean_chinese_title(source_title):
                    print(f"  ✓ 源目录已是中文名，保留译名「{source_title}」，不改用「{chinese_name}」")
                    chinese_name = source_title
                if folder_year and year and abs(int(folder_year) - int(year)) > 1:
                    year = folder_year
                elif folder_year and not year:
                    year = folder_year
            elif not chinese_name:
                # API 搜索无结果：用 clean_name 重命名文件夹（归集），内部文件保留原名
                fallback_name = sanitize_filename(clean_name(folder_name))
                # 保留季数信息
                season_from_folder = extract_season_from_folder(folder_name)
                if season_from_folder and season_from_folder > 1:
                    fallback_name = f"{fallback_name} S{season_from_folder:02d}"
                if fallback_name and fallback_name != "未命名动漫" and fallback_name != folder_name:
                    new_folder_path = anime_path.parent / fallback_name
                    print(f"  🔍 未找到匹配，归集文件夹: {fallback_name}/（保留内部文件原名）")
                    if (self.dry_run and self._legacy_context is None):
                        print(f"  [重命名文件夹] {folder_name} -> {fallback_name}")
                    self.safe_rename(anime_path, new_folder_path, "folder", f"归集文件夹: {folder_name} -> {fallback_name}")
                else:
                    print(f"  ⏭️  未找到匹配结果，跳过（保留原名）")
                    self.folders_skipped += 1
                    self.changes.append(f"跳过文件夹: {folder_name}（未匹配）")
                return

        identity_issue = named_part_identity_review_issue(folder_name, chinese_name)
        if identity_issue:
            self._record_review(anime_path, identity_issue)
            self.folders_skipped += 1
            return

        # 安全的中文名
        chinese_name_safe = sanitize_filename(chinese_name)
        sanitization_changed = chinese_name_safe != chinese_name

        # 目标文件夹名（带年份）
        target_folder_name = self.get_folder_display_name(chinese_name_safe, year)

        # 若同级已有同一作品的标准目录，则合并进去，而不是另起译名或虚构 _1。
        # 已经是不带后缀的标准目录时，不要反向并进残留的 _1 / 「 1」。
        sibling = None
        if not source_is_unsuffixed_canonical:
            sibling = self.find_existing_same_work_folder(
                anime_path.parent,
                folder_name,
                core_name,
                chinese_name,
                target_folder_name,
                year=year or folder_year,
                exclude=anime_path,
            )
            # 同级标题相似但续作标记不一致：不采用对方标题、不并进对方目录，原地待确认
            pending = getattr(self, "_pending_sequel_mark_issues", None) or {}
            try:
                anime_key = str(self._legacy_fs(anime_path, "resolve"))
            except OSError:
                anime_key = str(anime_path)
            sequel_pending = pending.pop(anime_key, None)
            if sequel_pending:
                self._record_review(anime_path, sequel_pending)
                self.folders_skipped += 1
                return
        if sibling is not None:
            sib_name = self.resolve_planned_folder_name(sibling)
            sib_parsed = parse_canonical_folder(sib_name)
            if sib_parsed and len(cjk_chars(sib_parsed[0])) >= 2:
                chinese_name = sib_parsed[0]
                chinese_name_safe = sanitize_filename(chinese_name)
                sanitization_changed = sanitization_changed or chinese_name_safe != chinese_name
                if year is None:
                    year = sib_parsed[1]
                target_folder_name = self.get_folder_display_name(chinese_name_safe, year or sib_parsed[1])
            elif year is None:
                inferred = extract_year_from_folder_name(sib_name)
                if inferred is None:
                    inferred = self._year_from_unsuffixed_sibling(
                        strip_season_token(strip_conflict_suffix(sib_name)), folder_year
                    )
                if inferred is not None:
                    year = inferred
                    target_folder_name = self.get_folder_display_name(chinese_name_safe, year)

        # 重命名或合并动漫文件夹。预览不会创建目录，因此扫描路径必须是真实源目录。
        actual_path = anime_path
        dest_root = anime_path
        skip_container_rename = False
        if self._folder_should_keep_container(anime_path, chinese_name):
            # 外文标题或正片文件位于外传/残留目录时：
            # 不要在它们周围补年份或合并容器。文件
            # 会被逐项改规划或留审。
            if (container_has_spinoff_marker(folder_name)
                    or container_has_spinoff_marker(chinese_name)
                    or leftover_suffix
                    or sibling is not None):
                skip_container_rename = True
        if (not skip_container_rename) and chinese_name_safe and target_folder_name != folder_name:
            canonical_path = anime_path.parent / target_folder_name
            validate_destination(self.root_path, canonical_path, source_context=self._legacy_context)
            target_exists = False
            same_path = False
            try:
                target_exists = self._legacy_fs(canonical_path, 'exists')
                if target_exists:
                    same_path = self._legacy_fs(canonical_path, 'resolve') == self._legacy_fs(anime_path, 'resolve')
            except OSError:
                target_exists = False
                same_path = False

            dest_taken = target_exists or self._path_taken(canonical_path, anime_path)
            if dest_taken and not same_path:
                if sanitization_changed:
                    self._record_review(anime_path, "unsafe_component_collision: sanitized name collides with existing/planned destination")
                    return
                target_issue = self._multi_episode_tree_issue(canonical_path) if self._legacy_fs(canonical_path, 'is_dir') else ""
                if target_issue:
                    self._record_review(canonical_path, target_issue)
                    return
                # 续作标记不一致时不得并进已有目录（即使目标路径已占用）
                merge_sequel_issue = (
                    sequel_mark_identity_review_issue(folder_name, target_folder_name)
                    or sequel_mark_identity_review_issue(core_name, target_folder_name)
                )
                if merge_sequel_issue:
                    self._record_review(anime_path, merge_sequel_issue)
                    self.folders_skipped += 1
                    return
                # 同一作品：预览/执行都按合并到已有目录规划，不再跳过或虚构 _1
                print(f"  [!] 目标文件夹已存在，将合并到已有目录: {folder_name} -> {target_folder_name}")
                print(f"      对照已有目录规划内部文件（不覆盖已有文件）")
                self.changes.append(f"合并到已有目录: {folder_name} -> {target_folder_name}")
                dest_root = canonical_path
                merge_into_existing = True
                self._remember_folder_dest(anime_path, canonical_path)
            else:
                if (self.dry_run and self._legacy_context is None):
                    print(f"  [重命名文件夹]")
                    print(f"    {folder_name}")
                    print(f"    -> {target_folder_name}")
                if self.safe_rename(anime_path, canonical_path, "folder",
                                    f"文件夹: {folder_name} -> {target_folder_name}"):
                    dest_root = canonical_path
                    if not (self.dry_run and self._legacy_context is None):
                        actual_path = canonical_path
                    self.folders_renamed += 1
                    # dry_run: 继续扫描真实源目录，目标仅用于规划路径
        
        # 从动漫文件夹名识别季数
        default_season = extract_season_from_folder(folder_name)
        if default_season is None:
            default_season = 1
        
        # 处理季度文件夹
        self.process_season_folders(actual_path, chinese_name, default_season, dest_root=dest_root)
    
    def _legacy_merge_season(self, source, target, *, managed=True):
        """合并逻辑子项而不丢失来源；提交仍延后执行。

        资源子树原样保留。现有所有权引擎只用于直接管理的视频，
        不递归扩展到资源文件。
        """
        context = self._legacy_context
        if context.held(source) or context.held(target):
            return False
        if not context.is_dir(target):
            return self.safe_rename(source, target, "folder", f"季度目录: {source} -> {target}")
        entries = context.entries(source)
        owned = set()
        try:
            for item in entries:
                if not (stat.S_ISREG(context.mode(item)) or stat.S_ISDIR(context.mode(item))):
                    self._record_review(item, "unsafe_component: unsupported season/resource entry or link")
                    return False
            for item in entries:
                if managed and context.is_file(item) and is_video_file(item.name):
                    owned.update(p for p, _, _ in matching_subtitle_plan(item, target / item.name, source_context=context))
                    owned.update(p for p, _, _ in matching_archive_plan(item, target / item.name, source_context=context))
            for item in entries:
                if item in owned or context.node(item) is None:
                    continue
                dst = target / item.name
                if context.is_dir(item) and context.is_dir(dst):
                    if not self._legacy_merge_season(item, dst, managed=managed and not is_asset_folder_name(item.name)):
                        return False
                elif context.taken(dst, item):
                    self._record_review(item, f"bundle_collision: existing/planned season entry {dst}")
                    return False
                elif managed and context.is_file(item) and is_video_file(item.name):
                    if not self.rename_video_bundle(item, dst):
                        return False
                elif not self.safe_rename(item, dst, "folder" if context.is_dir(item) else "file"):
                    return False
            self.safe_rmdir(source, "empty_dir")
            return True
        except (OSError, UnsafeComponentError) as exc:
            self._record_review(source, str(exc))
            return False

    @_review_unsafe_components
    def process_season_folders(self, anime_path: Path, chinese_name: str, default_season: int = 1,
                                dest_root: Path = None):
        """处理季度文件夹。dest_root 是规划中的目标根目录（合并到已有目录时与源目录不同）。"""
        multi_issue = self._multi_episode_tree_issue(anime_path)
        if multi_issue:
            self._record_review(anime_path, multi_issue)
            return
        chinese_name_safe = sanitize_filename(chinese_name)
        dest_root = Path(dest_root) if dest_root is not None else anime_path

        if not self._legacy_fs(anime_path, 'is_dir'):
            print(f"  [!] 跳过季度处理：路径不存在 - {anime_path}")
            return
        
        # 检查是否直接有视频文件（没有季度文件夹）
        direct_videos = [f for f in self._legacy_fs(anime_path, 'iterdir') if self._legacy_fs(f, 'is_file') and is_video_file(f.name)]
        
        if direct_videos:
            # 创建文件夹仅作预览提示；真正落盘路径按每个文件自己的季数决定
            season_folder_name = f"Season {default_season:02d}"
            season_folder = dest_root / season_folder_name
            
            if (self.dry_run and self._legacy_context is None):
                print(f"  [创建文件夹]")
                prefix = f"{dest_root.name}/" if dest_root != anime_path else ""
                print(f"    {prefix}{season_folder_name}/")
            else:
                self._legacy_fs(season_folder, 'mkdir' , exist_ok=True, parents=True)
            
            # 重命名并移动视频文件
            self.rename_video_files_in_folder(
                anime_path, season_folder, chinese_name, default_season,
                move_files=True, dest_root=dest_root,
            )
        
        # 处理子文件夹（季度文件夹）
        subfolders = [f for f in self._legacy_fs(anime_path, 'iterdir') if self._legacy_fs(f, 'is_dir')]
        
        for subfolder in subfolders:
            # 跳过字体/扫图等非季度资源目录
            if is_asset_folder_name(subfolder.name):
                print(f"  ⏭️  跳过资源目录: {subfolder.name}")
                continue
            # 无视频且不是标准季度/特别篇目录，不按 Season 01 处理
            subfolder_name = subfolder.name.lower()
            is_special_folder = (subfolder_name in ['specials', 'special', 'season 00', 'season00', 's00'])
            is_standard_season = bool(re.match(r"season\s*\d{1,2}$", subfolder_name)) or bool(re.match(r"s\d{1,2}$", subfolder_name))
            if not is_special_folder and not is_standard_season and not self.has_video_files(subfolder, deep=True):
                print(f"  ⏭️  跳过无视频子目录: {subfolder.name}")
                continue
            
            if is_special_folder:
                # 特别篇文件夹
                season_00_name = SEASON_00_FOLDER_NAME
                target_season_folder = dest_root / season_00_name
                
                if self._legacy_context is not None and subfolder != target_season_folder:
                    if not self._legacy_merge_season(subfolder, target_season_folder):
                        continue
                    subfolder = target_season_folder
                if subfolder.name != season_00_name:
                    if (self.dry_run and self._legacy_context is None):
                        print(f"  [重命名特别篇文件夹]")
                        print(f"    {subfolder.name}")
                        print(f"    -> {season_00_name}")
                    if not self._legacy_fs(target_season_folder, 'exists'):
                        self.safe_rename(subfolder, target_season_folder, "folder",
                                         f"文件夹: {subfolder.name} -> {season_00_name}")
                    else:
                        for item in self._legacy_fs(subfolder, 'iterdir'):
                            dst = target_season_folder / item.name
                            if not self._legacy_fs(dst, 'exists'):
                                self.safe_rename(item, dst, "file",
                                                 f"移动文件: {subfolder.name}/{item.name} -> {season_00_name}/{item.name}")
                        self.safe_rmdir(subfolder, "empty_dir")
                
                # 重命名特别篇文件
                self.rename_special_episodes(subfolder if (self.dry_run and self._legacy_context is None) else target_season_folder, 
                                            chinese_name, move_files=False, dest_root=dest_root)
            else:
                # 普通季度文件夹
                season_num = extract_season_from_folder(subfolder.name)
                if season_num is None:
                    season_num = default_season
                
                season_folder_name = f"Season {season_num:02d}"
                target_season_folder = dest_root / season_folder_name
                
                if self._legacy_context is not None and subfolder != target_season_folder:
                    if not self._legacy_merge_season(subfolder, target_season_folder):
                        continue
                    subfolder = target_season_folder
                actual_season_path = subfolder
                if subfolder.name != season_folder_name:
                    if (self.dry_run and self._legacy_context is None):
                        print(f"  [重命名季度文件夹]")
                        print(f"    {subfolder.name}")
                        print(f"    -> {season_folder_name}")
                    if self._legacy_fs(target_season_folder, 'exists') and self._legacy_fs(target_season_folder, 'resolve') != self._legacy_fs(subfolder, 'resolve'):
                        for item in self._legacy_fs(subfolder, 'iterdir'):
                            dst = target_season_folder / item.name
                            if not self._legacy_fs(dst, 'exists'):
                                self.safe_rename(item, dst, "file",
                                                 f"移动文件: {subfolder.name}/{item.name} -> {season_folder_name}/{item.name}")
                        self.safe_rmdir(subfolder, "empty_dir")
                        # 预览不会把源季目录移走，继续遍历真实源目录
                        if not (self.dry_run and self._legacy_context is None):
                            actual_season_path = target_season_folder
                    elif self.safe_rename(subfolder, target_season_folder, "folder",
                                          f"文件夹: {subfolder.name} -> {season_folder_name}"):
                        # 预览并未创建目标季文件夹，继续遍历真实源目录
                        if not (self.dry_run and self._legacy_context is None):
                            actual_season_path = target_season_folder
                
                # 重命名视频文件
                self.rename_video_files_in_folder(actual_season_path, target_season_folder, 
                                                 chinese_name, season_num, move_files=False,
                                                 dest_root=dest_root)
    
    def _canonical_special_target_taken(self, dest: Path, src: Path, used) -> bool:
        """规范槽位也会与本轮预留中的可移植别名冲突。"""
        if self._legacy_context is not None:
            return dest.name.casefold() in {name.casefold() for name in used} or self._path_taken(dest, src)
        key = str(dest).casefold()
        return (dest.name.casefold() in {name.casefold() for name in used}
                or any(path.casefold() == key for path in self.planned_dests)
                or self._path_taken(dest, src))

    def _allocate_special_filename(self, dest_dir: Path, chinese_name_safe: str, ext: str,
                                   preferred: int, src: Path = None, used=None) -> Optional[str]:
        """保留规范 S00 身份；沿用旧版本地编号分配策略。"""
        canonical = _CANONICAL_SPECIAL_RE.search(Path(src).stem) if src is not None else None
        variant = (canonical.group(2) or "") if canonical else ""
        if variant and self.special_naming != "s00e01":
            self._record_review(src, "special_variant_style_review: 保留原S00集号与区分后缀，不转换为无法持续识别该来源身份的SP格式")
            return None
        n = int(canonical.group(1)) if canonical else max(int(preferred or 1), 1)
        used = used if used is not None else set()
        while True:
            if self.special_naming == "s00e01":
                new_name = f"{chinese_name_safe} S00E{n:02d}{variant}{ext}"
            else:
                new_name = f"{chinese_name_safe} SP{n:02d}{variant}{ext}"
            dest = dest_dir / new_name
            taken = (self._canonical_special_target_taken(dest, src, used) if canonical is not None
                     else new_name in used or self._path_taken(dest, src))
            if not taken:
                if canonical is not None:
                    try:
                        validate_destination(self.root_path, dest, source_context=self._legacy_context)
                    except UnsafeComponentError as exc:
                        self._record_review(src, str(exc))
                        return None
                used.add(new_name)
                self._reserve_path(dest, src)
                return new_name
            if canonical is not None:
                self._record_review(src, f"special_episode_collision: 保留明确特别篇集号/原区分后缀，目标已占用: {dest}")
                return None
            n += 1

    @_review_unsafe_components
    def rename_special_episodes(self, folder: Path, chinese_name: str, move_files: bool = False,
                                dest_root: Path = None):
        """重命名特别篇文件"""
        chinese_name_safe = sanitize_filename(chinese_name)
        dest_root = Path(dest_root) if dest_root is not None else folder.parent

        if not self._legacy_fs(folder, 'is_dir'):
            return
        
        video_files = sorted([f for f in self._legacy_fs(folder, 'iterdir') if self._legacy_fs(f, 'is_file') and is_video_file(f.name)])
        
        if not video_files:
            return
        
        special_counter = 1
        used_special_filenames = set()
        dest_dir = dest_root / SEASON_00_FOLDER_NAME if move_files else Path(folder)
        if (self.dry_run and self._legacy_context is None) and not move_files:
            dest_dir = self.folder_dest_map.get(str(folder), dest_dir)
        
        for video_file in video_files:
            issue = multi_episode_review_issue(video_file.name)
            if issue:
                self._record_review(video_file, issue)
                continue
            # 提取特别篇编号
            special_num = extract_special_number(video_file.name)
            if special_num is None:
                special_num = special_counter
                special_counter += 1
            
            ext = video_file.suffix
            new_name = self._allocate_special_filename(
                dest_dir, chinese_name_safe, ext, special_num,
                src=video_file, used=used_special_filenames,
            )
            if new_name is None:
                continue

            # 显示或执行重命名
            prefix = f"{dest_root.name}/" if dest_root != folder and dest_root != folder.parent else ""
            new_path = dest_dir / new_name
            same_path = video_file.absolute() == new_path.absolute()
            if (self.dry_run and self._legacy_context is None) and not same_path:
                print(f"    {video_file.name} -> {new_path}")
            if self.rename_video_bundle(video_file, new_path):
                if same_path:
                    self.changes.append(f"无变更: {video_file.name}（同路径，不计更名）")
                    continue
                self.files_renamed += 1
            else:
                continue

            self.changes.append(f"文件: {video_file.name} -> {new_name}")
    
    @_review_unsafe_components
    def rename_video_files_in_folder(self, src_folder: Path, dst_folder: Path, 
                                      chinese_name: str, season_num: int, 
                                      move_files: bool = False, dest_root: Path = None):
        """重命名文件夹中的视频文件"""
        chinese_name_safe = sanitize_filename(chinese_name)
        dest_root = Path(dest_root) if dest_root is not None else (dst_folder.parent if dst_folder else src_folder)

        if not self._legacy_fs(src_folder, 'is_dir'):
            return
        
        video_files = sorted([f for f in self._legacy_fs(src_folder, 'iterdir') if self._legacy_fs(f, 'is_file') and is_video_file(f.name)])
        
        if not video_files:
            return
        
        if self._legacy_fs(Path(dst_folder), 'is_dir') and Path(dst_folder) != Path(src_folder):
            target_issue = self._multi_episode_tree_issue(dst_folder)
            if target_issue:
                self._record_review(dst_folder, target_issue)
                return

        # 分离特别篇和正片
        normal_episodes = []
        special_episodes = []
        
        for video_file in video_files:
            issue = multi_episode_review_issue(video_file.name)
            if issue:
                self._record_review(video_file, issue)
                continue
            if is_special_episode(video_file.name):
                special_episodes.append(video_file)
            else:
                normal_episodes.append(video_file)
        
        # 处理正片
        episode_counter = 1
        used_filenames = set()  # v2.1.7 新增：记录已使用的文件名，避免重名覆盖
        
        for video_file in normal_episodes:
            issue = season_review_issue(video_file.name)
            if issue:
                note = f"待确认: {video_file.name}（{issue}），不自动编号"
                print("  " + note)
                self.changes.append(note)
                if self._legacy_context is not None:
                    self._legacy_context.reject(video_file, issue)
                continue
            season, episode = extract_season_and_episode(video_file.name)
            
            # 如果文件明确识别出季数，使用文件的季数
            if season is not None and season != season_num:
                target_season = season
            else:
                target_season = season_num
            
            if episode is None:
                episode = episode_counter
                episode_counter += 1
            else:
                # 成功提取到集数时，更新counter为max(counter, episode+1)
                # 确保后续提取失败的文件能正确编号
                if episode + 1 > episode_counter:
                    episode_counter = episode + 1
            
            # 生成新文件名（按文件自身的作品身份，而不是一律沿用容器译名）
            ext = video_file.suffix
            file_title_safe = chinese_name_safe
            file_dest_root = dest_root
            planned_ident = self._plan_file_show_identity(
                video_file, chinese_name, dest_root, src_folder,
            )
            if planned_ident is not None:
                ident_title, _ident_year, ident_dest, ident_issue = planned_ident
                if ident_issue or ident_dest is None or not ident_title:
                    self._record_review(video_file, ident_issue or "作品匹配待确认，不并入当前目录")
                    continue
                file_title_safe = sanitize_filename(ident_title)
                file_dest_root = Path(ident_dest)
            new_name = f"{file_title_safe} S{target_season:02d}E{episode:02d}{ext}"
            canonical_special = _CANONICAL_SPECIAL_RE.search(video_file.stem) if target_season == 0 else None
            if canonical_special:
                new_name = f"{file_title_safe} S00E{episode:02d}{canonical_special.group(2) or ''}{ext}"

            # v2.1.7 新增：重名处理，自动加后缀
            # v3.10.0 修复：排除源文件自身（文件已就位时不误判为冲突）
            if planned_ident is not None:
                season_dest = file_dest_root / f"Season {target_season:02d}"
            else:
                season_dest = dest_root / f"Season {target_season:02d}" if move_files else dst_folder
            base_new_name = new_name
            suffix_counter = 2
            if canonical_special and self._canonical_special_target_taken(season_dest / new_name, video_file, used_filenames):
                self._record_review(video_file, f"special_episode_collision: 保留明确特别篇集号/原区分后缀，目标已占用: {season_dest / new_name}")
                continue
            while new_name in used_filenames or self._path_taken(season_dest / new_name, video_file):
                name_without_ext = base_new_name[:-len(ext)]
                new_name = f"{name_without_ext}_{suffix_counter}{ext}"
                suffix_counter += 1
            used_filenames.add(new_name)
            self._reserve_path(season_dest / new_name, video_file)
            
            new_path = season_dest / new_name
            try:
                needs_move = self._legacy_fs(video_file, 'resolve') != self._legacy_fs(new_path, 'resolve')
            except OSError:
                needs_move = video_file != new_path
            if not needs_move:
                if self.rename_video_bundle(video_file, new_path):
                    self.changes.append(f"无变更: {video_file.name}（同路径，不计更名）")
                continue
            prefix_root = file_dest_root if planned_ident is not None else dest_root
            prefix = f"{prefix_root.name}/" if (planned_ident is not None or move_files) and prefix_root != src_folder and prefix_root != src_folder.parent else ""
            if (self.dry_run and self._legacy_context is None) or move_files or planned_ident is not None:
                if move_files or planned_ident is not None:
                    print(f"    {video_file.name}")
                    print(f"      -> {prefix}Season {target_season:02d}/{new_name}")
                else:
                    print(f"    {video_file.name} -> {new_name}")
            if move_files and not (self.dry_run and self._legacy_context is None):
                self._legacy_fs(season_dest, 'mkdir' , parents=True, exist_ok=True)
            if self.rename_video_bundle(video_file, new_path):
                if not (self.dry_run and self._legacy_context is None):
                    self.files_renamed += 1
                self.changes.append(f"文件: {video_file.name} -> {new_name}")
        
        # 处理特别篇
        if special_episodes:
            print(f"    [特别篇] {len(special_episodes)} 个文件")
            
            # 创建 Season 00 文件夹（合并时用目标根目录，避免两套特别篇抢同一编号）
            season_00_folder = dest_root / SEASON_00_FOLDER_NAME
            
            if (self.dry_run and self._legacy_context is None):
                prefix = f"{dest_root.name}/" if dest_root != src_folder and dest_root != src_folder.parent else ""
                print(f"    [创建特别篇文件夹] {prefix}{SEASON_00_FOLDER_NAME}/")
            else:
                self._legacy_fs(season_00_folder, 'mkdir' , parents=True, exist_ok=True)
            
            special_counter = 1
            used_special_filenames = set()
            
            for video_file in special_episodes:
                special_num = extract_special_number(video_file.name)
                if special_num is None:
                    special_num = special_counter
                    special_counter += 1
                
                ext = video_file.suffix
                new_name = self._allocate_special_filename(
                    season_00_folder, chinese_name_safe, ext, special_num,
                    src=video_file, used=used_special_filenames,
                )
                if new_name is None:
                    continue
                new_path = season_00_folder / new_name
                if video_file.absolute() == new_path.absolute():
                    if self.rename_video_bundle(video_file, new_path):
                        self.changes.append(f"无变更: {video_file.name}（同路径，不计更名）")
                    continue

                prefix = f"{dest_root.name}/" if dest_root != src_folder and dest_root != src_folder.parent else ""
                if (self.dry_run and self._legacy_context is None):
                    print(f"      {video_file.name}")
                    print(f"        -> {prefix}{SEASON_00_FOLDER_NAME}/{new_name}")
                if self.rename_video_bundle(video_file, new_path):
                    if not (self.dry_run and self._legacy_context is None):
                        self.files_renamed += 1
                    self.changes.append(f"特别篇: {video_file.name} -> {new_name}")
    
    def extract_anime_name_from_filename(self, filename: str) -> str:
        """从视频文件名中提取动漫名称（v2.1.7: 先在原始文件名提取，从后往前匹配集数）"""
        name = Path(filename).stem

        # v2.1.7: 先在原始文件名上提取（不清理，避免破坏横杠/季数标记）
        # 从后往前匹配集数（集数总是在文件名最后）
        # 格式1：横杠/空格 + 数字结尾（最常见，支持多个横杠）
        match = re.search(r'[-–—_\s]+(\d{1,3})\s*(?:\s*\[[^\]]*\]|\s*\([^)]*\))*\s*$', name)
        if match:
            ep = int(match.group(1))
            if 0 <= ep <= 200 and ep not in {1080, 720, 2160, 480, 576}:
                result = name[:match.start()].strip()
                result = clean_name(result)  # 提取后再清理
                if result and len(result) >= 1:
                    return result

        # 格式2：SxxExx
        match = re.search(r'\s*S(\d{1,2})E(\d{1,3})\s*(?:\s*\[[^\]]*\]|\s*\([^)]*\))*\s*$', name, re.IGNORECASE)
        if match:
            result = name[:match.start()].strip()
            result = clean_name(result)
            if result and len(result) >= 1:
                return result

        # 格式3：第xx集
        match = re.search(r'\s*第\s*\d{1,3}\s*集\s*(?:\s*\[[^\]]*\]|\s*\([^)]*\))*\s*$', name)
        if match:
            result = name[:match.start()].strip()
            result = clean_name(result)
            if result and len(result) >= 1:
                return result

        # 原始文件名提取不到，再清理后提取
        cleaned = clean_name(name)

        # 清理后匹配结尾数字
        match = re.search(r'[-–—_\s]+(\d{1,3})\s*$', cleaned)
        if match:
            ep = int(match.group(1))
            if 0 <= ep <= 200 and ep not in {1080, 720, 2160, 480, 576}:
                result = cleaned[:match.start()].strip()
                if result and len(result) >= 1:
                    return result

        return cleaned

    def _is_valid_anime_name(self, name: str) -> bool:
        """验证动漫名称是否有效（不能是纯数字、过短等）"""
        if not name or name == "未命名动漫":
            return False
        if name.strip().isdigit():
            return False
        if len(name.strip()) <= 2 and name.strip().isascii() and not any('\u4e00' <= c <= '\u9fff' for c in name):
            return False
        return True

    @_review_unsafe_components
    def process_root_video_files(self):
        """处理根目录下直接存放的视频文件"""
        print("\n" + "=" * 60)
        print("处理根目录下的视频文件...")
        print("=" * 60)
        
        if not self._legacy_fs(self.root_path, 'is_dir'):
            return
        
        # 收集根目录下的所有视频文件
        root_videos = [f for f in self._legacy_fs(self.root_path, 'iterdir') if self._legacy_fs(f, 'is_file') and is_video_file(f.name)]
        
        if not root_videos:
            print("  根目录下没有视频文件")
            return
        
        print(f"  找到 {len(root_videos)} 个视频文件")
        
        # 按动漫名称分组
        anime_groups: Dict[str, List[Path]] = {}
        special_groups: Dict[str, List[Path]] = {}
        
        for video_file in root_videos:
            issue = multi_episode_review_issue(video_file.name)
            if issue:
                self._record_review(video_file, issue)
                continue
            anime_name = self.extract_anime_name_from_filename(video_file.name)
            issue = named_part_identity_review_issue(video_file.stem, anime_name)
            if issue:
                self._record_review(video_file, issue)
                continue
            
            # 判断是否为特别篇
            if is_special_episode(video_file.name):
                # 特别篇：去掉特别篇标记后的名称作为动漫名
                base_name = clean_name(re.sub(r'(特别篇|特別篇|SP|Special|OVA|OAD|剧场版|電影版)', 
                                            '', anime_name, flags=re.IGNORECASE).strip())
                if base_name not in special_groups:
                    special_groups[base_name] = []
                special_groups[base_name].append(video_file)
            else:
                if anime_name not in anime_groups:
                    anime_groups[anime_name] = []
                anime_groups[anime_name].append(video_file)
        
        # 合并特别篇到对应的动漫组
        for base_name, special_files in special_groups.items():
            # 查找对应的动漫组
            matched_anime = None
            for anime_name in anime_groups.keys():
                if calculate_similarity(base_name, anime_name) > 0.7:
                    matched_anime = anime_name
                    break
            
            if matched_anime:
                # 归到对应的动漫组
                anime_groups[matched_anime].extend(special_files)
                print(f"  特别篇归组: {base_name} -> {matched_anime}")
            else:
                # 没有找到对应的动漫组，单独处理
                anime_groups[base_name] = special_files
                print(f"  特别篇单独成组: {base_name}")
        
        # 处理每个动漫组
        for anime_name, video_files in anime_groups.items():
            if self._legacy_context is not None:
                self._legacy_context.scope = set().union(*(self._legacy_context.node(f)["roots"] for f in video_files))
            print(f"\n--- {anime_name} ({len(video_files)} 个文件) ---")
            self.folders_processed += 1
            
            # 搜索中文名称
            print(f"  正在搜索: {anime_name}")
            search_result = self.search_chinese_name(anime_name)
            season_issue = self._result_season_review_issue(search_result)
            if season_issue:
                self._record_review(video_files[0] if video_files else anime_name, season_issue)
                self.folders_skipped += 1
                continue
            
            chinese_name = ""
            year = None
            
            if search_result:
                chinese_name = search_result.get("name", "")
                year = search_result.get("year")
                source = search_result.get("source", "未知")
                original = search_result.get("original_name", "")
                similarity = search_result.get("similarity", 0)
                
                sim_str = f" (相似度: {similarity:.0%})" if similarity < 0.5 else ""
                print(f"  ✓ 找到中文名: {chinese_name} (来源: {source}, 原名: {original}){sim_str}")
            else:
                # API 搜索无结果
                if len(video_files) >= 2:
                    fallback_name = sanitize_filename(clean_name(anime_name))
                    # 保留季数信息（从第一个文件名提取）
                    if video_files:
                        s, _ = extract_season_and_episode(video_files[0].name)
                        if s and s > 1:
                            fallback_name = f"{fallback_name} S{s:02d}"
                    if fallback_name and fallback_name != "未命名动漫":
                        print(f"  🔍 未找到匹配，归集到文件夹: {fallback_name}/（{len(video_files)} 个文件，保留原名）")
                        target_folder = self.root_path / fallback_name
                        if (self.dry_run and self._legacy_context is None):
                            print(f"  [创建文件夹] {fallback_name}/")
                        else:
                            self._legacy_fs(target_folder, 'mkdir' , exist_ok=True)
                        for vf in video_files:
                            dst = target_folder / vf.name
                            if (self.dry_run and self._legacy_context is None):
                                print(f"    {vf.name} -> {fallback_name}/{vf.name}")
                            if self.rename_video_bundle(vf, dst):
                                self.changes.append(f"归集: {vf.name} -> {fallback_name}/{vf.name}")
                    else:
                        print(f"  ⏭️  无法识别，跳过（保留原名），共 {len(video_files)} 个文件")
                        self.folders_skipped += 1
                else:
                    print(f"  ⏭️  未找到匹配且仅1个文件，跳过（保留原名）")
                    self.folders_skipped += 1
                continue
            
            identity_issue = next((issue for vf in video_files for issue in [named_part_identity_review_issue(vf.stem, chinese_name)] if issue), "")
            if identity_issue:
                self._record_review(anime_name, identity_issue)
                self.folders_skipped += 1
                continue

            # 安全的中文名
            chinese_name_safe = sanitize_filename(chinese_name)
            sanitization_changed = chinese_name_safe != chinese_name
            
            # 目标文件夹名（带年份）
            target_folder_name = self.get_folder_display_name(chinese_name_safe, year)
            target_folder = self.root_path / target_folder_name
            
            # 从第一个文件识别默认季数
            default_season = 1
            if video_files:
                first_file = video_files[0]
                season, _ = extract_season_and_episode(first_file.name)
                if season is not None:
                    default_season = season
                else:
                    folder_season = extract_season_from_folder(first_file.stem)
                    if folder_season is not None:
                        default_season = folder_season
            
            # v3.2.0：文件夹名季数修正（根文件路径）
            if search_result and chinese_name:
                folder_season = extract_season_from_folder(chinese_name)
                if folder_season and folder_season != default_season:
                    chinese_name = re.sub(r'\s*第[一二三四五六七八九十\d]+\s*季\s*', '', chinese_name)
                    chinese_name = re.sub(r'\s*\d+\s*$', '', chinese_name).strip()
                    chinese_name_safe = sanitize_filename(chinese_name)
                    sanitization_changed = sanitization_changed or chinese_name_safe != chinese_name
                    target_folder_name = self.get_folder_display_name(chinese_name_safe, year)
                    target_folder = self.root_path / target_folder_name
            
            try:
                conversion_peers = [(f, f.name) for f in self._legacy_fs(self.root_path, 'iterdir') if self._legacy_fs(f, 'is_dir')]
            except OSError as exc:
                self._record_review(anime_name, f"conversion_identity_scan_failed: {_redact(exc)}")
                continue
            collision = name_conversion_collision_issue(
                conversion_peers + [(target_folder, target_folder.name)], focus=target_folder.name)
            if collision:
                self._record_review(anime_name, collision)
                continue
            if sanitization_changed and self._legacy_fs(target_folder, 'exists'):
                self._record_review(anime_name, "unsafe_component_collision: sanitized name collides with existing destination")
                continue
            try:
                validate_destination(self.root_path, target_folder / f"Season {default_season:02d}", source_context=self._legacy_context)
            except UnsafeComponentError as exc:
                self._record_review(anime_name, str(exc))
                continue
            if (self.dry_run and self._legacy_context is None):
                print(f"  [创建文件夹]")
                print(f"    {target_folder_name}/Season {default_season:02d}/")
            else:
                season_folder = target_folder / f"Season {default_season:02d}"
                self._legacy_fs(season_folder, 'mkdir' , parents=True, exist_ok=True)
            
            # 分离特别篇和正片
            normal_episodes = []
            special_episodes = []
            
            for video_file in video_files:
                canonical_special = _CANONICAL_SPECIAL_RE.search(video_file.stem)
                if canonical_special:
                    issue = season_review_issue(video_file.name)
                    if issue:
                        self._record_review(video_file, issue)
                        continue
                if canonical_special or is_special_episode(video_file.name):
                    special_episodes.append(video_file)
                else:
                    normal_episodes.append(video_file)
            
            # 处理正片
            episode_counter = 1
            for video_file in normal_episodes:
                issue = season_review_issue(video_file.name)
                if issue:
                    note = f"待确认: {video_file.name}（{issue}），不自动编号"
                    print("  " + note)
                    self.changes.append(note)
                    if self._legacy_context is not None:
                        self._legacy_context.reject(video_file, issue)
                    continue
                season, episode = extract_season_and_episode(video_file.name)
                
                if season is not None:
                    target_season = season
                else:
                    target_season = default_season
                
                if episode is None:
                    episode = episode_counter
                    episode_counter += 1
                
                ext = video_file.suffix
                new_name = f"{chinese_name_safe} S{target_season:02d}E{episode:02d}{ext}"
                
                if (self.dry_run and self._legacy_context is None):
                    print(f"    {video_file.name}")
                    print(f"      -> {target_folder_name}/Season {target_season:02d}/{new_name}")
                season_folder = target_folder / f"Season {target_season:02d}"
                if not (self.dry_run and self._legacy_context is None):
                    self._legacy_fs(season_folder, 'mkdir' , exist_ok=True)
                    # 冲突检测：V2文件等重名处理（排除源文件自身）
                    base_new_name = new_name
                    suffix_counter = 2
                    while self._legacy_fs(season_folder / new_name, 'exists') and (season_folder / new_name) != video_file:
                        name_without_ext = base_new_name[:-len(ext)]
                        new_name = f"{name_without_ext}_{suffix_counter}{ext}"
                        suffix_counter += 1
                new_path = season_folder / new_name
                if self.rename_video_bundle(video_file, new_path):
                    if not (self.dry_run and self._legacy_context is None):
                        self.files_renamed += 1
                    self.changes.append(f"移动文件: {video_file.name} -> {target_folder_name}/Season {target_season:02d}/{new_name}")
            
            # 处理特别篇
            if special_episodes:
                print(f"    [特别篇] {len(special_episodes)} 个文件")
                
                if (self.dry_run and self._legacy_context is None):
                    print(f"    [创建特别篇文件夹] {SEASON_00_FOLDER_NAME}/")
                else:
                    season_00_folder = target_folder / SEASON_00_FOLDER_NAME
                    self._legacy_fs(season_00_folder, 'mkdir' , exist_ok=True)
                
                special_counter = 1
                for video_file in special_episodes:
                    special_num = extract_special_number(video_file.name)
                    if special_num is None:
                        special_num = special_counter
                        special_counter += 1
                    
                    ext = video_file.suffix
                    
                    canonical_special = _CANONICAL_SPECIAL_RE.search(video_file.stem)
                    if canonical_special:
                        new_name = self._allocate_special_filename(
                            target_folder / SEASON_00_FOLDER_NAME, chinese_name_safe, ext,
                            special_num, src=video_file,
                        )
                        if new_name is None:
                            continue
                    elif self.special_naming == "s00e01":
                        new_name = f"{chinese_name_safe} S00E{special_num:02d}{ext}"
                    else:
                        new_name = f"{chinese_name_safe} SP{special_num:02d}{ext}"
                    
                    if (self.dry_run and self._legacy_context is None):
                        print(f"      {video_file.name}")
                        print(f"        -> {target_folder_name}/{SEASON_00_FOLDER_NAME}/{new_name}")
                    season_00_folder = target_folder / SEASON_00_FOLDER_NAME
                    if not (self.dry_run and self._legacy_context is None):
                        self._legacy_fs(season_00_folder, 'mkdir' , exist_ok=True)
                        # 冲突检测（排除源文件自身）
                        base_new_name = new_name
                        suffix_counter = 2
                        while not canonical_special and self._legacy_fs(season_00_folder / new_name, 'exists') and (season_00_folder / new_name) != video_file:
                            name_without_ext = base_new_name[:-len(ext)]
                            new_name = f"{name_without_ext}_{suffix_counter}{ext}"
                            suffix_counter += 1
                    new_path = season_00_folder / new_name
                    if self.rename_video_bundle(video_file, new_path):
                        if not (self.dry_run and self._legacy_context is None):
                            self.files_renamed += 1
                        self.changes.append(f"特别篇: {video_file.name} -> {target_folder_name}/{SEASON_00_FOLDER_NAME}/{new_name}")
    
    def run(self) -> int:
        """运行传统重命名：非法根返回 2，已记录操作失败返回 1，其余返回 0。"""
        print("=" * 60)
        print(f"动漫批量重命名工具 {VERSION}")
        print("适配飞牛NAS / Plex / Emby / Jellyfin 刮削标准")
        print("=" * 60)
        print(f"目标路径: {self.root_path}")
        print(f"模式: {'预览' if self.dry_run else '执行'}")
        print(f"数据源: {self.data_source}")
        print(f"包含年份: {'是' if self.include_year else '否'}")
        print(f"特别篇命名: {self.special_naming}")
        print("=" * 60)
        
        if not self._legacy_fs(self.root_path, 'is_dir'):
            print(f"错误：路径不存在或不是文件夹 - {self.root_path}")
            return 2
        
        self._legacy_context = _LegacyState(self)
        self.legacy_plan = self._legacy_context.actions
        if not self.dry_run:
            self.recorder.ensure_journal()  # 在任何传统目录/文件变更之前

        # 1. 合并单集文件夹
        if ENABLE_SINGLE_EPISODE_FOLDER_MERGE:
            self.merge_single_episode_folders()
        
        # 2. 处理一级子文件夹
        print("\n" + "=" * 60)
        print("处理动漫文件夹...")
        print("=" * 60)
        
        subfolders = sorted([f for f in self._legacy_fs(self.root_path, 'iterdir') if self._legacy_fs(f, 'is_dir')])
        # 先规划不带冲突后缀的主目录（补上年份），残留的 `_N` / 「 1」再跟随规划后的标准名
        primary = [f for f in subfolders if not is_leftover_suffixed_name(f.name)]
        leftovers = [f for f in subfolders if is_leftover_suffixed_name(f.name)]
        for folder in primary + leftovers:
            self.process_anime_folder(folder)
        
        # 3. 处理根目录下的散视频文件
        self.process_root_video_files()
        
        # 清理同一文件夹内多余的 _2/_3 后缀（必须在写日志前完成，以便回滚）
        self.cleanup_duplicate_suffixes()

        # 同一集多版本：较差的不归档（改为 blocked_review，不删除、不搬移）
        self._demote_inferior_duplicate_versions()

        # 源系列目录带样片而目标不带：标待确认（逐项，不依赖重复组）
        self._demote_sample_source_dest_mismatches()

        # qB 未下载完检查（可选，未配置 qB 地址时跳过）：必须在续作零散归档之前，
        # 这样未下完的零散续作文件不会被改成归档文件夹目标
        self._apply_qb_incomplete_review()

        # 续作：根目录零散文件文件夹归档；系列目录内带续作标记进 Season 01 的标待确认
        self._apply_sequel_loose_archive_and_series_review()

        self._legacy_context.finish()
        # 零散归档汇总须在 finish() 之后：组依赖留审可能把已改目标的动作标成 blocked_review
        self._emit_sequel_loose_archive_final_summary()

        # 打印摘要
        self.print_summary()

        # 保存变更日志与操作日志
        self.save_log()

        # 保存目录结构
        self.save_tree()
        # 待确认/跳过不是操作失败；不要把辅助函数布尔值转成错误。
        return 1 if self.errors else 0
    

    def _remember_accepted_pairs(self, pairs):
        """记录后续阶段已接受的唯一来源；不是第二次身份检查。"""
        for src, dst, kind in pairs:
            src, dst = Path(src), Path(dst)
            try:
                if src.absolute() == dst.absolute():
                    continue
            except OSError:
                if src == dst:
                    continue
            self._accepted_source_final[str(src.absolute())] = dst.absolute()

    def _already_planned_source(self, src, dest=None) -> bool:
        """当该原始来源已有已接受的最终目标时为真。"""
        key = str(Path(src).absolute())
        prev = self._accepted_source_final.get(key)
        if prev is None:
            return False
        if dest is None:
            return True
        try:
            return Path(prev).absolute() == Path(dest).absolute()
        except OSError:
            return str(prev) == str(dest)

    def _plan_unit(self, kind, path) -> str:
        name = Path(path).name if path else ""
        if kind == "folder":
            return "folder"
        if kind == "subtitle" or (name and is_subtitle_file(name)):
            return "subtitle"
        if kind in {"file", "video"} or (name and is_video_file(name)):
            return "video"
        return "asset"

    def _plan_status_bucket(self, status: str) -> str:
        if status in {"planned", "pending"}:
            return "pending"
        if status in {"succeeded", "executed"}:
            return "executed"
        if status in {"failed", "failed_definite"}:
            return "failed"
        if status in {"unknown", "unknown_halted"}:
            return "unknown"
        if status in {"not_attempted", "not_attempted_dependency", "not_attempted_halted"}:
            return "not_attempted"
        if status in {"review", "blocked_review"}:
            return "review"
        if status == "noop":
            return "noop"
        return status or "unknown"

    def complete_preflight_plan(self, export: bool = False):
        """按原始实体生成唯一终态计划；阶段历史单独保留。

        这不是 WAL，预览中不会赋予已执行成功。
        """
        entities = {}
        stage_history = []
        accepted = {"planned", "succeeded", "pending"}

        plan_root = Path(self.root_path).absolute()

        def plan_abs(value):
            """相对路径必须相对处理根解析，不能随启动工作目录变化。"""
            p = Path(value)
            return (p if p.is_absolute() else plan_root / p).absolute()

        def upsert(original, final, kind, status, stage=None):
            if original is None:
                return
            try:
                key = str(plan_abs(original))
                original_s = key
                final_s = str(plan_abs(final)) if final not in (None, "") else None
            except (TypeError, ValueError, OSError):
                key = str(original)
                original_s = key
                final_s = None if final in (None, "") else str(final)
            unit = self._plan_unit(kind, original_s if original_s else final_s)
            hist = dict(stage=stage, kind=kind, status=status, source=original_s, destination=final_s)
            rec = entities.get(key)
            if rec is None:
                entities[key] = dict(
                    original=original_s,
                    final=final_s,
                    kind=kind,
                    unit=unit,
                    status=status,
                    history=[hist],
                )
                return
            rec["history"].append(hist)
            if status in accepted:
                rec["final"] = final_s or rec.get("final")
                rec["status"] = status
                rec["kind"] = kind or rec.get("kind")
                rec["unit"] = unit or rec.get("unit")
            elif rec.get("status") not in accepted:
                rec["status"] = status
                if final_s:
                    rec["final"] = final_s

        ctx = self._legacy_context
        if ctx is not None:
            for action in ctx.actions:
                stage_history.append(dict(
                    id=action.get("id"),
                    kind=action.get("kind"),
                    status=action.get("status"),
                    dependencies=list(action.get("dependencies") or []),
                    source=None if action.get("source") is None else str(action.get("source")),
                    destination=None if action.get("destination") is None else str(action.get("destination")),
                ))
                if action.get("kind") in {"mkdir", "rmdir"}:
                    continue
                status = action.get("status") or "planned"
                moves = action.get("moves") or []
                if not moves and action.get("source") is not None:
                    moves = [dict(source=action.get("source"), destination=action.get("destination"),
                                  kind=action.get("kind"), node=action.get("node"))]
                for move in moves:
                    node = ctx.nodes.get(move.get("node")) if move.get("node") is not None else None
                    original = node["original"] if node is not None and node.get("original") is not None else move.get("source")
                    # not_attempted_dependency 在预览中只是状态改写，动作本身此前为 planned；
                    # 实体 final 仍按节点 logical 计算，与改写前一致，不取该阶段的 move 目标。
                    if (status in accepted or status == "not_attempted_dependency") and node is not None and node.get("logical") is not None:
                        dest = node["logical"]
                    else:
                        dest = move.get("destination")
                    upsert(original, dest, move.get("kind") or action.get("kind") or "file", status,
                           stage=f"action-{action.get('id')}")
            for reason in ctx.reasons:
                upsert(reason.get("path"), None, "review", "review", stage="review")
        else:
            for rec in self.recorder.ops:
                if rec.get("op") != "rename":
                    continue
                if rec.get("skipped") == "same path":
                    status = "noop"
                elif rec.get("ok") and rec.get("dry_run"):
                    status = "planned"
                elif rec.get("ok"):
                    status = "succeeded"
                else:
                    status = "failed"
                upsert(rec.get("src"), rec.get("dst"), rec.get("kind") or "file", status, stage="recorder")

        for line in self.changes:
            if "同路径，不计更名" in line or line.startswith("无变更:"):
                name = line.split(":", 1)[1].split("（", 1)[0].strip() if ":" in line else ""
                upsert(name, name, "file", "noop", stage="noop")
            if line.startswith("待确认:"):
                body = line[len("待确认:"):].strip()
                path = body.split("（", 1)[0].strip() if "（" in body else body
                upsert(path, None, "review", "review", stage="review")

        by_name = {}
        for key, rec in list(entities.items()):
            by_name.setdefault(Path(rec["original"]).name, []).append(key)
        for rec in list(entities.values()):
            if rec["status"] != "noop":
                continue
            orig = rec["original"]
            peers = by_name.get(Path(orig).name, [])
            if len(peers) > 1 and Path(orig).name == orig:
                entities.pop(orig, None)
                for key in peers:
                    if key != orig and entities.get(key):
                        entities[key]["history"].extend(rec["history"])
                        if entities[key]["status"] in accepted and str(entities[key].get("final") or "") == str(entities[key].get("original") or ""):
                            entities[key]["status"] = "noop"

        folders = files = subtitles = assets = noops = reviews = 0
        buckets = dict(pending=0, executed=0, failed=0, unknown=0, not_attempted=0, review=0, noop=0)
        for rec in entities.values():
            bucket = self._plan_status_bucket(rec["status"])
            buckets[bucket] = buckets.get(bucket, 0) + 1
            if rec["status"] == "noop" or bucket == "noop":
                noops += 1
                continue
            if bucket == "review":
                reviews += 1
                continue
            if rec["status"] not in accepted:
                continue
            if rec["unit"] == "folder":
                folders += 1
            elif rec["unit"] == "subtitle":
                subtitles += 1
            elif rec["unit"] == "video":
                files += 1
            else:
                assets += 1

        stats = dict(
            folders_renamed=folders,
            files_renamed=files,
            subtitles_renamed=subtitles,
            other_assets_renamed=assets,
            noops=noops,
            reviews=reviews,
            errors=self.errors,
            pending=buckets.get("pending", 0),
            executed=buckets.get("executed", 0),
            failed=buckets.get("failed", 0),
            unknown=buckets.get("unknown", 0),
            not_attempted=buckets.get("not_attempted", 0),
        )
        plan = dict(
            version="legacy-c-preflight-plan-v1",
            mode="preview" if self.dry_run else "execute",
            stats=stats,
            entities=sorted(entities.values(), key=lambda e: (e.get("unit") or "", e.get("original") or "")),
            stage_history=stage_history,
        )
        if self.preflight_plan and self.preflight_plan.get("export_path"):
            plan["export_path"] = self.preflight_plan["export_path"]
        self.preflight_plan = plan
        self.final_stats = stats
        if export:
            path = Path(plan["export_path"]) if plan.get("export_path") else (self.root_path / f"rename_plan_{self.log_stamp}.json")
            try:
                if not path.exists():
                    with open(path, "x", encoding="utf-8") as fh:
                        json.dump({k: v for k, v in plan.items() if k != "export_path"}, fh, ensure_ascii=False, indent=2)
                plan["export_path"] = str(path)
                self.preflight_plan = plan
                print(f"完整预检计划已保存到: {path}")
            except Exception as exc:
                print(f"保存完整预检计划失败: {_redact(exc)}")
        return self.preflight_plan

    def print_summary(self):
        """打印统计摘要（展示去重后的唯一终态，阶段次数仅作对照）"""
        plan = self.complete_preflight_plan(export=False)
        stats = plan["stats"]
        print("\n" + "=" * 60)
        print("处理完成 - 统计摘要")
        print("=" * 60)
        print(f"  处理的动漫文件夹: {self.folders_processed}")
        print(f"  跳过的文件夹: {self.folders_skipped}（非视频内容）")
        print(f"  合并的单集文件夹: {self.merged_folders}")
        print(f"  重命名的文件夹: {stats['folders_renamed']}")
        print(f"  重命名的文件: {stats['files_renamed']}")
        print(f"  重命名的字幕: {stats['subtitles_renamed']}")
        if stats.get("other_assets_renamed"):
            print(f"  重命名的其他资源: {stats['other_assets_renamed']}")
        print(f"  同路径无变更: {stats['noops']}")
        print(f"  待确认: {stats['reviews']}")
        print(f"  出错数量: {self.errors}")
        if self.folders_renamed != stats["folders_renamed"] or self.files_renamed != stats["files_renamed"]:
            print(f"  （阶段历史对照，不是终态：文件夹提案 {self.folders_renamed}，文件提案 {self.files_renamed}）")
        print("=" * 60)
        
        if self.dry_run:
            print("\n这是预览模式，没有实际修改任何文件。")
            print("确认无误后，加上 --execute 再运行即可实际重命名（建议同时加 --yes 前先看完预览日志）。")
    

    def write_difficult_review_list(self, log_file=None):
        """写出少量疑难待确认清单（只记录，不改落点，无交互）。

        来源：变更日志中的「待确认:」行，以及 legacy reasons 中符合口径的项。
        整夹待确认会展开夹内视频与同名跟随文件。输出写在处理根旁：
        difficult_review_<log_stamp>.txt；并追加到 rename_log 文本日志。
        """
        items = []
        seen = set()

        def add_item(path, issue):
            if not path or not issue:
                return
            key = (str(path), str(issue))
            if key in seen:
                return
            if difficult_review_category(issue) is None:
                return
            seen.add(key)
            items.append((str(path), str(issue)))

        for line in self.changes:
            if not line.startswith("待确认:"):
                continue
            body = line[len("待确认:"):].strip()
            # 路径（issue），不改名/合并
            if "（" in body:
                path_part, rest = body.split("（", 1)
                issue = rest.rsplit("）", 1)[0] if "）" in rest else rest
            else:
                path_part, issue = body, body
            add_item(path_part.strip(), issue.strip())

        ctx = getattr(self, "_legacy_context", None)
        if ctx is not None:
            for rec in getattr(ctx, "reasons", []) or []:
                if rec.get("duplicate_keep"):
                    continue
                add_item(rec.get("path"), rec.get("reason"))

        basename_index = build_difficult_review_basename_index(self.root_path)
        path_hints = getattr(self, "_difficult_review_path_hints", None)
        entries = build_difficult_review_entries(
            items,
            root_path=self.root_path,
            basename_index=basename_index,
            path_hints=path_hints,
        )
        meta = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "预览" if self.dry_run else "执行",
            "version": VERSION,
            "root": str(self.root_path),
        }
        report = format_difficult_review_report(entries, meta=meta)
        out_path = self.root_path / f"difficult_review_{self.log_stamp}.txt"
        try:
            if not out_path.exists():
                with open(out_path, "x", encoding="utf-8") as fh:
                    fh.write(report)
            print(f"少量疑难待确认清单已保存到: {out_path}")
            print(
                f"  （原因类 {len(entries)}；"
                f"视频合计 {sum(e['video_count'] for e in entries)}；"
                f"无交互询问）"
            )
        except Exception as exc:
            print(f"保存少量疑难待确认清单失败: {_redact(exc)}")
            out_path = None
        if log_file is not None:
            try:
                log_file.write("\n" + "=" * 60 + "\n")
                log_file.write("少量疑难待确认清单（摘录）\n")
                if out_path is not None:
                    log_file.write(f"完整清单: {out_path}\n")
                log_file.write(report)
            except Exception:
                pass
        self.difficult_review_path = str(out_path) if out_path else None
        self.difficult_review_entries = entries
        return out_path


    def save_log(self):
        """保存变更日志；旧文件先轮转，同时写出可回滚的 JSONL 操作日志。"""
        log_path = self.root_path / "rename_log.txt"
        ops_path = self.recorder.journal_path or self.root_path / f"rename_ops_{self.log_stamp}.jsonl"

        try:
            self._rotate_if_exists(log_path)
            with open(log_path, 'x', encoding='utf-8') as f:
                f.write("动漫重命名变更日志\n")
                f.write(f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"模式: {'预览' if self.dry_run else '执行'}\n")
                f.write(f"版本: {VERSION}\n")
                f.write(f"操作日志: {ops_path}\n")
                f.write("=" * 60 + "\n\n")

                for change in self.changes:
                    f.write(change + "\n")

                if self.recorder.ops:
                    f.write("\n完整路径记录:\n")
                    for rec in self.recorder.ops:
                        src = rec.get("src") or ""
                        dst = rec.get("dst") or ""
                        status = "ok" if rec.get("ok") else "fail"
                        arrow = f"{src} -> {dst}" if dst else src
                        f.write(f"  [{status}] {rec.get('op')} {rec.get('kind')}: {arrow}\n")

                plan = self.complete_preflight_plan(export=False)
                stats = plan["stats"]
                f.write("\n" + "=" * 60 + "\n")
                f.write("统计摘要（唯一终态）:\n")
                f.write(f"  处理的动漫文件夹: {self.folders_processed}\n")
                f.write(f"  跳过的文件夹: {self.folders_skipped}\n")
                f.write(f"  合并的单集文件夹: {self.merged_folders}\n")
                f.write(f"  重命名的文件夹: {stats['folders_renamed']}\n")
                f.write(f"  重命名的文件: {stats['files_renamed']}\n")
                f.write(f"  重命名的字幕: {stats['subtitles_renamed']}\n")
                f.write(f"  同路径无变更: {stats['noops']}\n")
                f.write(f"  待确认: {stats['reviews']}\n")
                f.write(f"  出错数量: {self.errors}\n")
                if self.folders_renamed != stats["folders_renamed"] or self.files_renamed != stats["files_renamed"]:
                    f.write(f"  （阶段历史对照，不是终态：文件夹提案 {self.folders_renamed}，文件提案 {self.files_renamed}）\n")
                if plan.get("export_path"):
                    f.write(f"  完整预检计划: {plan['export_path']}\n")
                # 少量疑难待确认清单：只记录、不改落点、无交互
                self.write_difficult_review_list(log_file=f)

            print(f"\n变更日志已保存到: {log_path}")
        except Exception as e:
            print(f"\n保存文本日志失败: {_redact(e)}")

        self.complete_preflight_plan(export=True)
        self._save_ops_log(ops_path)

    def _save_ops_log(self, ops_path: Path) -> None:
        """保留运行中的 WAL；回退位置是持久用户状态目录，绝不是冻结临时目录。"""
        if self.recorder.journal_path is not None:
            ops_path = self.recorder.journal_path
        try:
            self.recorder.save_jsonl(ops_path)
            print(f"操作日志（用于回滚）已保存到: {ops_path}")
            print(f"回滚预览: python anime_renamer.py --rollback \"{ops_path}\"")
            if not self.dry_run:
                print(f"确认后执行回滚: python anime_renamer.py --rollback \"{ops_path}\" --execute")
        except Exception as e:
            fallback = persistent_journal_dir() / journal_name("rename_ops")
            try:
                self.recorder.save_jsonl(fallback)
                print(f"根目录无法写入操作日志（{_redact(e)}），已改存到: {fallback}")
            except Exception as e2:
                print(f"保存操作日志失败: {_redact(e2)}")

    def save_tree(self):
        """保存目录结构到 tree_log.txt（自动识别 Windows/Linux）"""
        tree_path = self.root_path / "tree_log.txt"
        try:
            self._rotate_if_exists(tree_path)
            system = platform.system()
            enc = locale.getpreferredencoding(False) or "utf-8"
            if system == 'Windows':
                # tree 是 cmd 内置命令，不能当可执行文件直接调用
                result = subprocess.run(
                    ["cmd", "/c", "tree", "/F", "/A", str(self.root_path)],
                    capture_output=True, text=True, encoding=enc, errors="replace",
                    timeout=60,
                ).stdout
            else:
                result = subprocess.run(
                    ["find", str(self.root_path), "-type", "f"],
                    capture_output=True, text=True, encoding=enc, errors="replace",
                    timeout=60,
                )
                files = sorted((result.stdout or "").splitlines())
                result = "\n".join(files) + ("\n" if files else "")
            
            with open(tree_path, 'x', encoding='utf-8') as f:
                f.write(f"目录结构快照\n")
                f.write(f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"路径: {self.root_path}\n")
                f.write(f"系统: {system}\n")
                f.write("=" * 60 + "\n\n")
                f.write(result)
            
            print(f"目录结构已保存到: {tree_path}")
        except Exception as e:
            print(f"\n保存目录结构失败: {_redact(e)}")
    
    @_review_unsafe_components
    def _demote_inferior_duplicate_versions(self, probe_overrides=None):
        """对传统计划中同一集的多个视频版本做优选。

        只把明确较差版本的已规划动作标为 blocked_review，使其执行时不会搬移或删除；
        并列最优的全部保留为 planned。身份存疑（样片/正片、不同季标题等）的组整组跳过。
        目录名 _2/_3 与 mkv/mp4 扩展名不参与打分。

        仅对「同一集至少 2 个视频」且非身份冲突的组，补充只读探测信息：
        - 优先使用调用方注入的 probe_overrides（离线回放用已保存探测）；
        - 否则若本机找得到 ffprobe，对组内原始路径做只读探测；
        - 探测不到字幕轨时保持字幕未知，不写成无字幕。
        """
        ctx = self._legacy_context
        if ctx is None:
            return
        injected = {}
        if probe_overrides:
            for k, v in dict(probe_overrides).items():
                injected[normalize_duplicate_probe_path_key(k)] = dict(v)
        elif getattr(self, "_duplicate_probe_overrides", None):
            for k, v in dict(self._duplicate_probe_overrides).items():
                injected[normalize_duplicate_probe_path_key(k)] = dict(v)

        ffprobe_exe = None
        try:
            from quality_upgrade import resolve_ffprobe as _resolve_ffprobe
            ffprobe_exe = _resolve_ffprobe()
        except Exception:
            ffprobe_exe = None

        # action_id -> 视频移动字典列表 {src,dst,node,...}
        video_moves = []
        for action in ctx.actions:
            if action.get("status") != "planned":
                continue
            if action.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = action.get("moves") or []
            if not moves and action.get("source") is not None:
                moves = [dict(
                    source=action.get("source"),
                    destination=action.get("destination"),
                    kind=action.get("kind") or "file",
                    node=action.get("node"),
                )]
            for move in moves:
                src = move.get("source")
                dst = move.get("destination")
                kind = (move.get("kind") or action.get("kind") or "file")
                if src is None or dst is None:
                    continue
                if kind == "subtitle" or is_subtitle_file(str(src)):
                    continue
                if not is_video_file(str(src)) and not is_video_file(str(dst)):
                    continue
                # 身份与发行标记必须以原始来源为准；逻辑源可能已被文件夹改名改写
                node = ctx.nodes.get(move.get("node")) if move.get("node") is not None else None
                original = None
                if node is not None and node.get("original") is not None:
                    original = _duplicate_as_path(node["original"])
                video_moves.append(dict(
                    action=action,
                    move=move,
                    src=_duplicate_as_path(src),
                    dst=_duplicate_as_path(dst),
                    original=original or _duplicate_as_path(src),
                ))

        groups = {}
        for item in video_moves:
            key = duplicate_episode_group_key(item["dst"])
            if not key:
                continue
            groups.setdefault(key, []).append(item)

        demoted = 0
        skipped_collateral = 0
        for key, items in groups.items():
            if len(items) < 2:
                continue
            # 身份冲突：整组不动
            identity_hit = None
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    issue = duplicate_version_identity_issue(items[i]["original"], items[j]["original"])
                    if issue:
                        identity_hit = issue
                        break
                if identity_hit:
                    break
            if identity_hit:
                note = f"同集多版本身份存疑，跳过优选: {key}（{identity_hit}）"
                self.changes.append(note)
                continue

            qualities = []
            for item in items:
                # 目标名通常已去掉发行标记，质量标记以原始文件名为准；
                # 同集多版本组才补充只读探测（注入优先，其次本机 ffprobe）
                ov = injected.get(normalize_duplicate_probe_path_key(item["original"]))
                if ov is None and ffprobe_exe is not None:
                    try:
                        ov = probe_duplicate_media_overrides(item["original"], ffprobe=ffprobe_exe)
                    except Exception:
                        ov = None
                q = merge_duplicate_version_quality(item["original"].name, ov)
                qualities.append(q)

            # 一份「明确更差」当且仅当组内存在另一份在两两比较中胜过它；
            # 没有任何一份胜过它的，都算最优份，保持 planned。
            inferior = {}  # 索引 idx -> (胜出索引 winner_idx, 原因 reason)
            for i, qi in enumerate(qualities):
                for j, qj in enumerate(qualities):
                    if i == j:
                        continue
                    winner, reason = prefer_duplicate_video_version(qj, qi)
                    if winner == "a":
                        inferior[i] = (j, reason)
                        break
            if not inferior:
                continue

            best_idxs = [i for i in range(len(items)) if i not in inferior]
            best_action_ids = {id(items[i]["action"]) for i in best_idxs}

            for idx, (win_idx, reason) in inferior.items():
                item = items[idx]
                keep = items[win_idx]
                action = item["action"]
                if action.get("status") != "planned":
                    continue
                # 若该动作还包含仍应保留的最优份，整动作降级会株连 → 跳过并记说明
                if id(action) in best_action_ids:
                    skipped_collateral += 1
                    note = (
                        f"同集较差版本未降级（动作含最优份，避免株连）: {item['original'].name} "
                        f"（本应保留 {keep['original'].name}；{reason}）"
                    )
                    self.changes.append(note)
                    print("  " + note)
                    continue
                action["status"] = "blocked_review"
                action["duplicate_keep_demoted"] = True
                action["duplicate_keep_reason"] = reason
                action["duplicate_keep_winner"] = str(keep["original"])
                demoted += 1
                note = (
                    f"同集较差版本不归档: {item['original'].name} "
                    f"（保留 {keep['original'].name}；{reason}）"
                )
                self.changes.append(note)
                print("  " + note)
                # 记入 reasons，便于预检计划实体显示为 review，且不走 reject 的整组株连
                try:
                    ctx.reasons.append(dict(
                        path=str(item["original"]),
                        reason=f"duplicate_version_inferior: {reason}",
                        entity_ids=[item["move"].get("node")] if item["move"].get("node") is not None else [],
                        duplicate_keep=True,
                    ))
                except Exception:
                    pass

        if demoted:
            print(f"  同集多版本优选：已将 {demoted} 个较差版本标为不归档（blocked_review）")
        if skipped_collateral:
            print(f"  同集多版本优选：有 {skipped_collateral} 个较差版本因动作含最优份未降级（避免株连）")

    def _demote_sample_source_dest_mismatches(self):
        """源系列目录带样片、目标系列目录不带时，把该 planned 标为待确认。

        放在重复优选之后、finish 之前，按动作逐项检查，不依赖「同一集至少 2 个视频」。
        系列目录取处理根下第一层；文件直接在处理根下则跳过。
        身份必须以 node.original 为准（逻辑源可能已被文件夹改名改写）。
        若同一动作还含不应降级的其他视频，整动作跳过，避免株连。
        不比较季标题，也不改 duplicate_version_identity_issue 的源对源逻辑。
        """
        ctx = self._legacy_context
        if ctx is None:
            return
        root = self.root_path

        # 先收集仍为 planned 的视频项；再用「动作是否含非样片待保留视频」判断株连
        video_items = []
        for action in ctx.actions:
            if action.get("status") != "planned":
                continue
            if action.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = action.get("moves") or []
            if not moves and action.get("source") is not None:
                moves = [dict(
                    source=action.get("source"),
                    destination=action.get("destination"),
                    kind=action.get("kind") or "file",
                    node=action.get("node"),
                )]
            for move in moves:
                src = move.get("source")
                dst = move.get("destination")
                kind = (move.get("kind") or action.get("kind") or "file")
                if src is None or dst is None:
                    continue
                if kind == "subtitle" or is_subtitle_file(str(src)):
                    continue
                if not is_video_file(str(src)) and not is_video_file(str(dst)):
                    continue
                node = ctx.nodes.get(move.get("node")) if move.get("node") is not None else None
                original = None
                if node is not None and node.get("original") is not None:
                    original = _duplicate_as_path(node["original"])
                original = original or _duplicate_as_path(src)
                dst_path = _duplicate_as_path(dst)
                src_series = series_directory_under_root(original, root)
                dst_series = series_directory_under_root(dst_path, root)
                hit = sample_source_dest_mismatch(src_series, dst_series)
                video_items.append(dict(
                    action=action,
                    move=move,
                    original=original,
                    dst=dst_path,
                    src_series=src_series,
                    dst_series=dst_series,
                    hit=hit,
                ))

        # 动作含「非命中样片规则」的视频 → 降级该动作会株连，整动作跳过
        action_has_keeper = {}
        for item in video_items:
            aid = id(item["action"])
            if not item["hit"]:
                action_has_keeper[aid] = True

        demoted = 0
        skipped_collateral = 0
        seen_actions = set()
        for item in video_items:
            if not item["hit"]:
                continue
            action = item["action"]
            aid = id(action)
            if aid in seen_actions:
                continue
            seen_actions.add(aid)
            if action.get("status") != "planned":
                continue
            if action_has_keeper.get(aid):
                skipped_collateral += 1
                note = (
                    f"源样片目标正片未标待确认（动作含非样片视频，避免株连）: "
                    f"{item['original'].name}（{item['src_series']} → {item['dst_series']}）"
                )
                self.changes.append(note)
                print("  " + note)
                continue
            reason = (
                f"源系列目录带样片、目标系列目录不带"
                f"（{item['src_series']} → {item['dst_series']}）"
            )
            action["status"] = "blocked_review"
            action["sample_src_dest_demoted"] = True
            action["duplicate_keep_reason"] = reason
            demoted += 1
            note = f"源样片目标正片不归档: {item['original'].name}（{reason}）"
            self.changes.append(note)
            print("  " + note)
            try:
                ctx.reasons.append(dict(
                    path=str(item["original"]),
                    reason=f"sample_source_dest_mismatch: {reason}",
                    entity_ids=[item["move"].get("node")] if item["move"].get("node") is not None else [],
                    sample_src_dest=True,
                ))
            except Exception:
                pass

        if demoted:
            print(f"  源样片目标正片：已将 {demoted} 个动作标为待确认（blocked_review）")
        if skipped_collateral:
            print(f"  源样片目标正片：有 {skipped_collateral} 个动作因含非样片视频未降级（避免株连）")

    def _qb_note(self, text: str) -> None:
        """输出并记录一条 qB 检查说明（经脱敏，不含密码）。"""
        text = _redact(text)
        self.changes.append(text)
        print("  " + text)

    def _qb_fetch_incomplete_files(self, settings: dict):
        """只读查询 qB（委托共享函数，供传统流程与 upgrade 共用）。"""
        return fetch_qb_incomplete_files(settings)

    def _qb_collect_disk_incomplete_suffix(self, ctx, local_root):
        """附加信号：扫描结果中名字以 .!qB 结尾的文件 → 对应的 <文件名> 视为未下载完。"""
        found = []
        for node in ctx.nodes.values():
            original = node.get("original")
            if original is None or node.get("created"):
                continue
            name = Path(str(original)).name
            if not name.casefold().endswith(QB_INCOMPLETE_SUFFIX):
                continue
            stripped = Path(str(original)).with_name(strip_qb_incomplete_suffix(name))
            rel = qb_local_path_to_relative(stripped, local_root)
            if rel is None:
                continue
            found.append(dict(relative=rel, progress=None, state="", suffix_signal=True))
        return found

    def _apply_qb_incomplete_review(self):
        """qB 未下载完检查：命中的视频及其同名字幕/压缩包标 blocked_review，不改目标路径。

        - 未配置 qB 地址：完全不做 qB 判断，只提示一次「未配置 qB，跳过未下载完检查」。
        - 已配置但连接/登录/超时失败：不中断预览，提示「qB 未完成检查失败」；
          此时只保留磁盘 .!qB 附加信号，其余文件按原有逻辑处理（状态未知，不当作已确认完成）。
        - 判定：qB 文件 progress < 1；或磁盘存在 <文件名>.!qB（附加信号）。
        - 放在续作零散归档之前；blocked_review 的动作不会被后续续作规则改目标。
        - 若动作是包含该文件的文件夹搬移，或同动作还有其他文件，整动作一并标 blocked_review，
          以保证未下完的文件不会被连带搬走。
        """
        ctx = self._legacy_context
        if ctx is None:
            return
        settings = resolve_qb_settings(getattr(self, "qb_cli_overrides", None))
        if not settings["url"]:
            self._qb_note("未配置 qB，跳过未下载完检查")
            return
        local_root = settings["local_root"] or str(self.root_path)
        if not settings["url"].lower().startswith(("http://", "https://")):
            api_files, error = [], "qB 地址需以 http:// 或 https:// 开头"
        else:
            api_files, error = self._qb_fetch_incomplete_files(settings)
        if error:
            self._qb_note(
                f"qB 未完成检查失败，未能确认下载状态（{error}）；"
                f"除磁盘 .!qB 附加信号外，其余文件按原有逻辑处理，下载状态未知"
            )
        else:
            n_video = sum(1 for it in api_files if is_video_file(strip_qb_incomplete_suffix(it["relative"]).rsplit("/", 1)[-1]))
            self._qb_note(
                f"qB 未完成检查：qB 报告 {len(api_files)} 个未下载完的文件，其中视频 {n_video} 个"
            )

        # 相对路径（casefold）→ 记录
        incomplete = {}
        for item in api_files:
            key = strip_qb_incomplete_suffix(item["relative"]).casefold()
            prev = incomplete.get(key)
            if prev is None or (item["progress"] is not None and prev.get("progress") is not None
                                and item["progress"] < prev["progress"]):
                incomplete[key] = dict(item)
        for item in self._qb_collect_disk_incomplete_suffix(ctx, local_root):
            key = item["relative"].casefold()
            if key in incomplete:
                incomplete[key]["suffix_signal"] = True
            else:
                incomplete[key] = dict(item)
        if not incomplete:
            return

        def node_original(node_id, fallback):
            node = ctx.nodes.get(node_id) if node_id is not None else None
            if node is not None and node.get("original") is not None:
                return _duplicate_as_path(node["original"])
            return _duplicate_as_path(fallback) if fallback is not None else None

        def action_moves(action):
            moves = action.get("moves") or []
            if not moves and action.get("source") is not None:
                moves = [dict(
                    source=action.get("source"),
                    destination=action.get("destination"),
                    kind=action.get("kind") or "file",
                    node=action.get("node"),
                )]
                action["moves"] = moves
            return moves

        def rel_key_of(path):
            if path is None:
                return None
            rel = qb_local_path_to_relative(path, local_root)
            if rel is None:
                return None
            return strip_qb_incomplete_suffix(rel).casefold()

        # 扫描到的原始文件：相对路径 → 原始路径（用于找同名字幕/压缩包、判断是否在磁盘上）
        disk_files = {}
        for node in ctx.nodes.values():
            original = node.get("original")
            if original is None or node.get("created"):
                continue
            # 测试构造的节点可能没有 mode；有 mode 时只取普通文件
            if "mode" in node and not stat.S_ISREG(node["mode"]):
                continue
            key = rel_key_of(original)
            if key is not None:
                disk_files.setdefault(key, _duplicate_as_path(original))

        # 每个未完成条目：只处理视频 → 视频本身 + 它的同名字幕/压缩包
        targets = {}  # rel_key -> 字典(label, owner_relative)
        for key, item in incomplete.items():
            rel = strip_qb_incomplete_suffix(item["relative"])
            if item.get("progress") is not None:
                label = f"下载未完成（qB 进度 {format_qb_progress_percent(item['progress'])}）"
                if item.get("suffix_signal"):
                    label = label[:-1] + "，磁盘有 .!qB）"
            else:
                label = "下载未完成（磁盘有 .!qB）"
            name = rel.rsplit("/", 1)[-1]
            parent_rel = rel.rsplit("/", 1)[0] if "/" in rel else ""
            if is_video_file(name):
                targets.setdefault(key, dict(label=label, relative=rel))
                video_stem = Path(name).stem
                for other_key, other_path in disk_files.items():
                    if other_key == key:
                        continue
                    other_rel = qb_local_path_to_relative(other_path, local_root) or ""
                    other_parent = other_rel.rsplit("/", 1)[0] if "/" in other_rel else ""
                    if other_parent.casefold() != parent_rel.casefold():
                        continue
                    if is_sequel_bundle_sidecar(video_stem, other_path):
                        targets.setdefault(other_key, dict(
                            label=f"{label}：同名视频未下载完，跟随标记", relative=other_rel))
            # 非视频的未完成文件（如音乐种子里的 mp3）不单独标记，避免预览被大量无关条目刷屏；
            # 它们只有作为未完成视频的同名字幕/压缩包时才跟随标记。

        # 找出搬动这些文件的动作：直接搬该文件，或搬包含它的文件夹
        touched_actions = {}
        for action in ctx.actions:
            if action.get("kind") in {"mkdir", "rmdir"}:
                continue
            for move in action_moves(action):
                original = node_original(move.get("node"), move.get("source"))
                candidates = [original]
                for did in move.get("descendants") or []:
                    child = ctx.nodes.get(did)
                    if child is not None and child.get("original") is not None:
                        candidates.append(_duplicate_as_path(child["original"]))
                for cand in candidates:
                    ck = rel_key_of(cand)
                    if ck is not None and ck in targets:
                        touched_actions.setdefault(id(action), (action, set()))[1].add(ck)

        marked_keys = set()
        blocked = 0
        already = 0
        for action, keys in touched_actions.values():
            labels = sorted({targets[k]["relative"] + "：" + targets[k]["label"] for k in keys})
            reason = "；".join(labels)
            marked_keys.update(keys)
            if action.get("status") == "planned":
                action["status"] = "blocked_review"
                blocked += 1
                prefix = "qB 未下载完不搬移"
            else:
                already += 1
                prefix = f"qB 未下载完（动作原状态 {action.get('status')}，保持不动）"
            action["qb_incomplete"] = True
            action["qb_incomplete_reason"] = reason
            self._qb_note(f"{prefix}: {reason}")
            try:
                ctx.reasons.append(dict(
                    path=str(qb_relative_to_local_path(targets[sorted(keys)[0]]["relative"], local_root)),
                    reason=f"qb_incomplete: {reason}",
                    entity_ids=[],
                    qb_incomplete=True,
                ))
            except Exception:
                pass

        no_action = 0
        for key, info in targets.items():
            if key in marked_keys:
                continue
            no_action += 1
            on_disk = "磁盘存在" if key in disk_files else "磁盘未见"
            self._qb_note(
                f"qB 未下载完（无搬移计划，仅标记）: {info['relative']}：{info['label']}（{on_disk}）"
            )

        if blocked:
            print(f"  qB 未下载完：已将 {blocked} 个动作标为待确认（blocked_review），执行时不搬移")
        if already:
            print(f"  qB 未下载完：另有 {already} 个相关动作原本已不是 planned，保持不动")
        if no_action:
            print(f"  qB 未下载完：{no_action} 个文件没有搬移计划，仅在预览中标记")

    def _apply_sequel_loose_archive_and_series_review(self):
        """续作窄规则：根目录零散归档；系列目录内标待确认。

        放在样片规则之后、finish 之前。不按作品名写死。
        - 处理根下散文件、文件名带续作标记、目标 Season 01 → 目标改为
          <处理根>/<原文件名去扩展名>/<原文件名>，文件名不变；同名字幕与
          同名 zip/rar/7z 跟随进同一文件夹（压缩包不作为有字幕证据）。
        - 成功改写到原名文件夹后，重算该动作与源实体 roots：去掉仅因曾计划进
          旧目标系列而带上的关联；源文件本就在留审目录内、或新目标首段仍在
          留审范围时仍可被 finish 拦截。不无条件把 blocked_review 改回 planned。
        - 源系列目录名带续作标记、目标 Season 01 → blocked_review，不改路径；
          同目录同名外挂字幕与同名 zip/rar/7z（含字体包）若为独立 planned 动作，
          一并标 blocked_review，仍不改目标路径（避免视频留审、跟随文件被单独搬走）。
          汇总按唯一源视频计，避免同一视频多条动作重复计数。
        - 若已有系列目录续作被标为原地待确认，且某次系列目录改名（例如补年份）
          会改变这些文件的完整路径，则该目录改名也标 blocked_review；不调用
          reject()，避免 finish 经 rejected 过宽株连无关动作。与此类续作无关的
          普通系列目录改名不受影响。finish 随后会把依赖该留审改名的 planned
          动作（含间接依赖）标为 not_attempted_dependency，预览不再显示为
          planned；不改这些动作的目标路径。
        - 零散归档的「仍 planned / 已改写但不执行」汇总在 finish() 之后打印。
        - 目标已是 Season 02+、源侧无续作标记、文件名 S00 特典等不命中。
        - 同一动作含不应处理的其他视频时整动作跳过，避免株连。
        - 归档目标与其他已规划目标冲突时改标待确认，不覆盖。
        """
        ctx = self._legacy_context
        if ctx is None:
            return
        root = self.root_path

        video_items = []
        for action in ctx.actions:
            if action.get("status") != "planned":
                continue
            if action.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = action.get("moves") or []
            if not moves and action.get("source") is not None:
                moves = [dict(
                    source=action.get("source"),
                    destination=action.get("destination"),
                    kind=action.get("kind") or "file",
                    node=action.get("node"),
                )]
                action["moves"] = moves
            for move in moves:
                src = move.get("source")
                dst = move.get("destination")
                kind = (move.get("kind") or action.get("kind") or "file")
                if src is None or dst is None:
                    continue
                if kind == "subtitle" or is_subtitle_file(str(src)):
                    continue
                src_path = _duplicate_as_path(src)
                if src_path.suffix.lower() in SEQUEL_BUNDLE_ARCHIVE_EXTENSIONS:
                    continue
                if not is_video_file(str(src)) and not is_video_file(str(dst)):
                    continue
                node = ctx.nodes.get(move.get("node")) if move.get("node") is not None else None
                original = None
                if node is not None and node.get("original") is not None:
                    original = _duplicate_as_path(node["original"])
                original = original or src_path
                dst_path = _duplicate_as_path(dst)
                loose_hit = sequel_loose_archive_hit(original, dst_path, root)
                series_hit = sequel_series_folder_review_hit(original, dst_path, root)
                video_items.append(dict(
                    action=action,
                    move=move,
                    original=original,
                    dst=dst_path,
                    loose_hit=loose_hit,
                    series_hit=series_hit,
                ))

        # 动作含「两种命中都不是」的视频 → 处理会株连，整动作跳过
        action_has_keeper = {}
        for item in video_items:
            if not item["loose_hit"] and not item["series_hit"]:
                action_has_keeper[id(item["action"])] = True

        # 预收集已规划目标，供冲突检测（归档前快照）
        planned_dest_keys = {}
        for action in ctx.actions:
            if action.get("status") != "planned":
                continue
            moves = action.get("moves") or []
            if not moves and action.get("destination") is not None:
                moves = [dict(source=action.get("source"), destination=action.get("destination"))]
            for move in moves:
                dst = move.get("destination")
                src = move.get("source")
                if dst is None:
                    continue
                key = _duplicate_path_str(dst).casefold()
                planned_dest_keys.setdefault(key, []).append(_duplicate_path_str(src))

        archived = 0  # 本阶段改写目标次数；最终是否仍 planned 见 finish 后汇总
        reviewed_video_keys = set()  # 系列目录待确认：按唯一视频计，不按动作数
        # 已原地待确认续作所在系列目录（绝对路径 casefold），供目录改名留审
        held_series_dir_keys = set()
        skipped_collateral = 0
        conflicted = 0
        seen_actions = set()
        # finish() 后按最终状态重报；此处只记录被改写目标的动作引用
        self._sequel_loose_archived_actions = []

        # 本次成功改写到原名文件夹的动作（含跟随 sidecar 的其它动作），finish 前重算 roots
        _sequel_rebind_actions = []

        def _redirect_move_destination(action, move, new_dst):
            move["destination"] = new_dst
            # 同步动作顶层 destination（单文件动作或首项）
            if action.get("source") is not None and move.get("source") is not None:
                if _duplicate_path_str(action.get("source")).casefold() == _duplicate_path_str(move.get("source")).casefold():
                    action["destination"] = new_dst
            elif action.get("destination") is not None and len(action.get("moves") or []) == 1:
                action["destination"] = new_dst
            if action not in _sequel_rebind_actions:
                _sequel_rebind_actions.append(action)

        def _follow_sidecars(action, video_original, archive_folder):
            """同一动作内：同名字幕与同名压缩包跟进归档文件夹，文件名不变。"""
            video_stem = video_original.stem
            followed = 0
            for move in action.get("moves") or []:
                src = move.get("source")
                if src is None:
                    continue
                src_p = _duplicate_as_path(src)
                if _duplicate_path_str(src_p).casefold() == _duplicate_path_str(video_original).casefold():
                    continue
                if not is_sequel_bundle_sidecar(video_stem, src_p):
                    continue
                new_side = archive_folder / src_p.name
                _redirect_move_destination(action, move, new_side)
                followed += 1
            # 其他 planned 动作里、同目录同名的字幕/压缩包也跟随
            parent_key = _duplicate_path_str(video_original.parent).casefold()
            for other in ctx.actions:
                if other is action or other.get("status") != "planned":
                    continue
                if other.get("kind") in {"mkdir", "rmdir"}:
                    continue
                omoves = other.get("moves") or []
                if not omoves and other.get("source") is not None:
                    omoves = [dict(
                        source=other.get("source"),
                        destination=other.get("destination"),
                        kind=other.get("kind") or "file",
                        node=other.get("node"),
                    )]
                    other["moves"] = omoves
                # 仅当该动作全部是该视频的 sidecar 时才改，避免株连
                side_moves = []
                non_side = False
                for move in omoves:
                    src = move.get("source")
                    if src is None:
                        continue
                    src_p = _duplicate_as_path(src)
                    if _duplicate_path_str(src_p.parent).casefold() != parent_key:
                        non_side = True
                        break
                    if is_sequel_bundle_sidecar(video_stem, src_p):
                        side_moves.append(move)
                    elif is_video_file(str(src_p)):
                        non_side = True
                        break
                    else:
                        non_side = True
                        break
                if non_side or not side_moves:
                    continue
                for move in side_moves:
                    src_p = _duplicate_as_path(move.get("source"))
                    _redirect_move_destination(other, move, archive_folder / src_p.name)
                    followed += 1
            return followed

        def _block_series_review_sidecars(video_original, reason):
            """系列目录续作留审：把同目录同名字幕/压缩包的独立 planned 动作一并标 blocked_review。

            不改目标路径；仅当该动作全部是该视频的 sidecar 时才改，避免株连。
            与视频同动作的字幕已随整动作留审，此处只补独立动作（真实合并路径里常见为 zip/rar/7z）。
            """
            video_stem = video_original.stem
            parent_key = _duplicate_path_str(video_original.parent).casefold()
            for other in ctx.actions:
                if other.get("status") != "planned":
                    continue
                if other.get("kind") in {"mkdir", "rmdir"}:
                    continue
                omoves = other.get("moves") or []
                if not omoves and other.get("source") is not None:
                    omoves = [dict(
                        source=other.get("source"),
                        destination=other.get("destination"),
                        kind=other.get("kind") or "file",
                        node=other.get("node"),
                    )]
                    other["moves"] = omoves
                side_moves = []
                non_side = False
                for move in omoves:
                    src = move.get("source")
                    if src is None:
                        continue
                    src_p = _duplicate_as_path(src)
                    if _duplicate_path_str(src_p.parent).casefold() != parent_key:
                        non_side = True
                        break
                    if is_sequel_bundle_sidecar(video_stem, src_p):
                        side_moves.append(move)
                    elif is_video_file(str(src_p)):
                        non_side = True
                        break
                    else:
                        non_side = True
                        break
                if non_side or not side_moves:
                    continue
                other["status"] = "blocked_review"
                other["sequel_series_review"] = True
                other["duplicate_keep_reason"] = reason
                try:
                    ctx.reasons.append(dict(
                        path=str(_duplicate_as_path(side_moves[0].get("source"))),
                        reason=f"sequel_series_folder_review_sidecar: {reason}",
                        entity_ids=[m.get("node") for m in side_moves if m.get("node") is not None],
                        sequel_series_review=True,
                    ))
                except Exception:
                    pass

        for item in video_items:
            if not item["loose_hit"] and not item["series_hit"]:
                continue
            action = item["action"]
            aid = id(action)
            if aid in seen_actions:
                continue
            seen_actions.add(aid)
            if action.get("status") != "planned":
                continue
            if action_has_keeper.get(aid):
                skipped_collateral += 1
                note = (
                    f"续作规则未处理（动作含无关视频，避免株连）: "
                    f"{item['original'].name}"
                )
                self.changes.append(note)
                print("  " + note)
                continue

            # 同一动作可能混有 loose 与 series 命中：分别处理各视频项
            action_video_items = [v for v in video_items if v["action"] is action and (v["loose_hit"] or v["series_hit"])]
            for vit in action_video_items:
                if vit["series_hit"] and not vit["loose_hit"]:
                    reason = (
                        f"源系列目录带续作标记且目标为 Season 01"
                        f"（{series_directory_under_root(vit['original'], root)}）"
                    )
                    action["status"] = "blocked_review"
                    action["sequel_series_review"] = True
                    action["duplicate_keep_reason"] = reason
                    # 同一视频可能对应多条动作（例如两个不同目标名）；状态都要标，计数按唯一视频
                    video_key = _duplicate_path_str(vit["original"]).casefold()
                    first_for_video = video_key not in reviewed_video_keys
                    if first_for_video:
                        reviewed_video_keys.add(video_key)
                        note = f"续作系列目录待确认: {vit['original'].name}（{reason}）"
                        self.changes.append(note)
                        print("  " + note)
                    series_name = series_directory_under_root(vit["original"], root)
                    if series_name:
                        held_series_dir_keys.add(
                            _duplicate_path_str(_duplicate_as_path(root) / series_name).casefold()
                        )
                    try:
                        ctx.reasons.append(dict(
                            path=str(vit["original"]),
                            reason=f"sequel_series_folder_review: {reason}",
                            entity_ids=[vit["move"].get("node")] if vit["move"].get("node") is not None else [],
                            sequel_series_review=True,
                        ))
                    except Exception:
                        pass
                    # 系列内待确认针对整动作；已标 blocked 后不再改路径。
                    # 另：同目录同名跟随文件若是独立动作，也标 blocked_review（不改目标），
                    # 与 qB 未完成跟随标记同思路，避免视频原地留审、压缩包/字幕被单独搬走。
                    _block_series_review_sidecars(vit["original"], reason)
                    break

                if vit["loose_hit"]:
                    new_dst = sequel_loose_archive_destination(vit["original"], root)
                    new_key = _duplicate_path_str(new_dst).casefold()
                    old_src_key = _duplicate_path_str(vit["original"]).casefold()
                    conflict_sources = [
                        s for s in planned_dest_keys.get(new_key, [])
                        if s.casefold() != old_src_key
                    ]
                    # 亦禁止覆盖：其他视频已占用同一归档文件名
                    if conflict_sources:
                        reason = f"续作零散归档目标冲突（{new_dst.name}）"
                        action["status"] = "blocked_review"
                        action["sequel_loose_archive_conflict"] = True
                        action["duplicate_keep_reason"] = reason
                        conflicted += 1
                        note = f"续作零散归档冲突待确认: {vit['original'].name}（{reason}）"
                        self.changes.append(note)
                        print("  " + note)
                        try:
                            ctx.reasons.append(dict(
                                path=str(vit["original"]),
                                reason=f"sequel_loose_archive_conflict: {reason}",
                                entity_ids=[vit["move"].get("node")] if vit["move"].get("node") is not None else [],
                                sequel_loose_archive_conflict=True,
                            ))
                        except Exception:
                            pass
                        break

                    archive_folder = new_dst.parent
                    _redirect_move_destination(action, vit["move"], new_dst)
                    # 更新冲突表：旧目标让出，新目标占用
                    old_dst_key = _duplicate_path_str(vit["dst"]).casefold()
                    if old_dst_key in planned_dest_keys:
                        planned_dest_keys[old_dst_key] = [
                            s for s in planned_dest_keys[old_dst_key]
                            if s.casefold() != old_src_key
                        ]
                    planned_dest_keys.setdefault(new_key, []).append(str(vit["original"]))
                    followed = _follow_sidecars(action, vit["original"], archive_folder)
                    action["sequel_loose_archived"] = True
                    action["duplicate_keep_reason"] = (
                        f"续作零散文件按原名归档到文件夹（目标曾为 Season 01）"
                    )
                    archived += 1
                    self._sequel_loose_archived_actions.append(action)
                    # 改写目标后同时重算动作与源实体关联，避免旧目标系列单独导致 finish 拦截
                    for _act in list(_sequel_rebind_actions):
                        try:
                            ctx.rebind_roots_after_sequel_loose_archive(_act)
                        except Exception:
                            pass
                    _sequel_rebind_actions.clear()
                    note = (
                        f"续作零散归档: {vit['original'].name} → {archive_folder.name}/"
                        + (f"（跟随 sidecar {followed}）" if followed else "")
                    )
                    self.changes.append(note)
                    print("  " + note)
                    try:
                        ctx.reasons.append(dict(
                            path=str(vit["original"]),
                            reason="sequel_loose_archive: folder archive by original stem",
                            entity_ids=[vit["move"].get("node")] if vit["move"].get("node") is not None else [],
                            sequel_loose_archived=True,
                            destination=str(new_dst),
                        ))
                    except Exception:
                        pass

        # 系列目录改名若会改变已原地待确认续作的完整路径 → 目录改名也留审。
        # 只改 status，不调用 reject()，避免 finish 经 rejected 过宽株连。
        dir_rename_held = 0
        if held_series_dir_keys:
            for action in ctx.actions:
                if action.get("status") != "planned":
                    continue
                if action.get("kind") in {"mkdir", "rmdir"}:
                    continue
                moves = action.get("moves") or []
                if not moves and action.get("source") is not None:
                    moves = [dict(
                        source=action.get("source"),
                        destination=action.get("destination"),
                        kind=action.get("kind") or "file",
                        node=action.get("node"),
                    )]
                    action["moves"] = moves
                touches_held = False
                folder_src = None
                folder_dst = None
                for move in moves:
                    kind = (move.get("kind") or action.get("kind") or "file")
                    if kind != "folder":
                        continue
                    src = move.get("source")
                    dst = move.get("destination")
                    if src is None or dst is None:
                        continue
                    src_p = _duplicate_as_path(src)
                    dst_p = _duplicate_as_path(dst)
                    if _duplicate_path_str(src_p).casefold() == _duplicate_path_str(dst_p).casefold():
                        continue
                    src_key = _duplicate_path_str(src_p).casefold()
                    for held in held_series_dir_keys:
                        # 改的就是该系列目录，或其祖先目录（会连带改完整路径）
                        if held == src_key or held.startswith(src_key + "/"):
                            touches_held = True
                            folder_src = src_p
                            folder_dst = dst_p
                            break
                    if touches_held:
                        break
                if not touches_held:
                    continue
                reason = (
                    f"系列目录改名会改变已原地待确认续作的完整路径"
                    f"（{folder_src.name if folder_src is not None else '?'} -> "
                    f"{folder_dst.name if folder_dst is not None else '?'}）"
                )
                action["status"] = "blocked_review"
                action["sequel_series_dir_rename_hold"] = True
                action["duplicate_keep_reason"] = reason
                dir_rename_held += 1
                note = f"续作系列目录改名待确认: {reason}"
                self.changes.append(note)
                print("  " + note)
                try:
                    ctx.reasons.append(dict(
                        path=str(folder_src) if folder_src is not None else "",
                        reason=f"sequel_series_dir_rename_hold: {reason}",
                        entity_ids=[action.get("node")] if action.get("node") is not None else [],
                        sequel_series_dir_rename_hold=True,
                    ))
                except Exception:
                    pass

        # 零散归档「仍 planned」汇总推迟到 finish() 之后（见 _emit_sequel_loose_archive_final_summary）
        if archived:
            print(f"  续作零散归档：本阶段已改写 {archived} 个视频的目标到原名文件夹（最终是否执行见 finish 后汇总）")
        if reviewed_video_keys:
            print(
                f"  续作系列目录：已将 {len(reviewed_video_keys)} 个视频标为待确认"
                f"（blocked_review；按唯一源视频计，不含同一视频的重复动作）"
            )
        if dir_rename_held:
            print(
                f"  续作系列目录改名：已将 {dir_rename_held} 个会改掉原地待确认路径的目录改名"
                f"标为待确认（blocked_review）"
            )
        if conflicted:
            print(f"  续作零散归档：有 {conflicted} 个因目标冲突改待确认")
        if skipped_collateral:
            print(f"  续作规则：有 {skipped_collateral} 个动作因含无关视频未处理（避免株连）")

    def _emit_sequel_loose_archive_final_summary(self):
        """在 finish() 之后按最终状态汇报续作零散归档汇总。

        续作规则改写目标时动作仍可能是 planned；随后 finish() 可能因
        受管理后代/组依赖留审改为 blocked_review。汇总必须反映最终状态，
        不能把已拦截的算进「仍会执行」的 planned 数。不改任何动作状态或目标。
        """
        actions = getattr(self, "_sequel_loose_archived_actions", None) or []
        if not actions:
            return
        still_planned = [a for a in actions if a.get("status") == "planned"]
        blocked_after = [a for a in actions if a.get("status") == "blocked_review"]
        other = [
            a for a in actions
            if a.get("status") not in {"planned", "blocked_review"}
        ]
        if still_planned:
            print(
                f"  续作零散归档：最终仍有 {len(still_planned)} 个视频改到原名文件夹"
                f"（planned，执行时会搬移）"
            )
        if blocked_after:
            print(
                f"  续作零散归档：另有 {len(blocked_after)} 个视频目标已改写但最终为"
                f" blocked_review，不会执行"
            )
        if other:
            statuses = sorted({str(a.get("status")) for a in other})
            print(
                f"  续作零散归档：另有 {len(other)} 个视频目标已改写但最终状态为"
                f" {statuses}"
            )

    def cleanup_duplicate_suffixes(self):
        """清理同一文件夹内多余的 _2/_3 后缀
        当不同字幕组的视频已在不同文件夹中时，去除内部文件的 _2 标识"""
        print("\n" + "=" * 60)
        print("清理重复后缀 (_2/_3)...")
        print("=" * 60)
        
        cleaned = 0
        # 遍历所有 Season 文件夹
        for season_dir in self._legacy_fs(self.root_path, 'rglob' , "Season *"):
            if self._premerge_review_issue(season_dir):
                continue
            if not self._legacy_fs(season_dir, 'is_dir'):
                continue
            
            # 收集带 _2/_3 后缀的文件
            for video_file in self._legacy_fs(season_dir, 'iterdir'):
                if not self._legacy_fs(video_file, 'is_file') or not is_video_file(video_file.name):
                    continue
                issue = multi_episode_review_issue(video_file.name)
                if issue:
                    self._record_review(video_file, issue)
                    continue
                if self._legacy_context is not None:
                    original = self._legacy_context.original(video_file)
                    explicit = _CANONICAL_SPECIAL_RE.search(original.stem)
                    if explicit is not None and explicit.group(2):
                        self.changes.append(f"保留原始特别篇区分后缀: {video_file}（cleanup不改变明确来源身份）")
                        continue
                stem = video_file.stem
                # 只清理规范的集号冲突后缀，绝不处理任意标题。
                match = re.search(r'_(?:[2-9]|[1-9]\d)$', stem)
                if not re.fullmatch(r'.+ S\d{1,2}E\d{1,3}_(?:[2-9]|[1-9]\d)', stem, re.I):
                    continue
                if not match:
                    continue
                
                # 去掉后缀的基础名
                base_stem = stem[:match.start()]
                
                # 构造去掉 _2 的新文件名
                new_name = f"{base_stem}{video_file.suffix}"
                new_path = video_file.parent / new_name
                
                if self._legacy_fs(new_path, 'exists'):
                    # 目标文件已存在，保留 _2
                    continue
                
                if self._already_planned_source(video_file):
                    continue
                if (self.dry_run and self._legacy_context is None):
                    print(f"  [预览] {video_file.name} -> {new_name}")
                if self.rename_video_bundle(video_file, new_path):
                    self.changes.append(f"清理后缀: {video_file.name} -> {new_name}")
                    cleaned += 1
        
        if cleaned > 0:
            action = "将清理" if (self.dry_run and self._legacy_context is None) else "已清理"
            print(f"  {action} {cleaned} 个 _2/_3 后缀文件")
        else:
            print(f"  无需要清理的 _2/_3 后缀文件")


def _confirm_or_yes(yes: bool, action: str, *, input_fn=None, output_fn=None) -> bool:
    """共享的显式执行确认门禁；界面 I/O 可注入，CLI 默认行为不变。"""
    if yes:
        return True
    read = input if input_fn is None else input_fn
    write = print if output_fn is None else output_fn
    write(f"\n即将实际{action}文件。误操作可对照操作日志用 --rollback 撤消，但请先确认路径无误。")
    try:
        ans = read("确认执行？请输入 y 后回车（直接回车取消）: ").strip().lower()
    except EOFError:
        write("未检测到交互输入，已取消（可加 --yes 跳过确认）。")
        return False
    return ans in ("y", "yes")


class _InteractiveCancelled(Exception):
    pass


class InteractiveInputError(ValueError):
    """无效界面输入属于安全停止，绝不默认选择某项操作。"""


def _interactive_choice(read, prompt, choices, default=None):
    value = read(prompt).strip().lower()
    if not value:
        value = default
    if value not in choices:
        raise InteractiveInputError("输入选项无效，已停止。")
    return value


def _interactive_path(read, prompt, required=True):
    value = read(prompt).strip()
    if len(value) >= 2 and value[0] in {"\"", "'"} and value[-1] == value[0]:
        value = value[1:-1]
    elif value.startswith(("\"", "'")) or value.endswith(("\"", "'")):
        raise InteractiveInputError("路径外层引号不匹配，已停止。")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise InteractiveInputError("路径含控制字符，已停止。")
    if not value and required:
        raise _InteractiveCancelled()
    return value


def _run_upgrade_interactive(read, write, upgrade_runner=None):
    """只收集现有 CLI 参数；不复制 shell、规划或 I/O 业务逻辑。"""
    if upgrade_runner is None:
        from quality_upgrade import run_upgrade_cli
        upgrade_runner = run_upgrade_cli
    source = _interactive_path(read, "来源目录（必填，留空取消）: ")
    target = _interactive_path(read, "目标库目录（必填，留空取消）: ")
    # '=value' 让即使看起来像选项的路径也成为单个字面 argparse 值。
    argv = ["--from=" + source, "--to=" + target]
    advanced = _interactive_choice(read, "设置: 1=沿用CLI默认值 2=归档/ffprobe/布局（默认1）: ", ["1", "2"], "1")
    if advanced == "2":
        archive = _interactive_path(read, "归档目录（空=CLI默认；预览显式设置会写审核报告）: ", False)
        ffprobe = _interactive_path(read, "ffprobe路径（空=自动查找）: ", False)
        layout = _interactive_choice(read, "新系列布局: 1=follow 2=season 3=flat（默认1）: ", ["1", "2", "3"], "1")
        if archive:
            argv.append("--archive=" + archive)
        if ffprobe:
            argv.append("--ffprobe=" + ffprobe)
        argv.append("--dest-layout=" + {"1": "follow", "2": "season", "3": "flat"}[layout])
    mode = _interactive_choice(read, "模式: 1=预览 2=执行后再次确认（默认1）: ", ["1", "2"], "1")
    if mode == "2":
        argv.append("--execute")
    # 绝不添加 --yes 或绕过 CLI 的实际执行确认。
    return upgrade_runner(argv, input_fn=read)


def run_interactive(*, stdin=None, stdout=None, input_fn=None, rename_runner=None, upgrade_runner=None):
    """无参数终端分发器；注入夹具不改变 argv/全局 CLI 输入。"""
    source = sys.stdin if stdin is None else stdin
    target = sys.stdout if stdout is None else stdout
    def tty(stream):
        try:
            return stream is not None and bool(stream.isatty())
        except (AttributeError, OSError, ValueError):
            return False
    if not tty(source) or not tty(target):
        if target is not None:
            print("无参数交互需要终端输入和输出；已停止。命令行用法见 --help。", file=target)
        return 0
    def write(*args, **kwargs):
        print(*args, file=target, **kwargs)
    def read(prompt):
        if input_fn is not None:
            return input_fn(prompt)
        write(prompt, end="", flush=True)
        value = source.readline()
        if value == "":
            raise EOFError()
        return value.rstrip("\r\n")
    try:
        write(f"动漫批量重命名工具 {VERSION}")
        write("1. 传统重命名  2. 片源质量比对升级  0. 取消（默认）")
        choice = _interactive_choice(read, "请选择（默认0）: ", ["0", "1", "2"], "0")
        if choice == "0":
            return 0
        if choice == "2":
            return _run_upgrade_interactive(read, write, upgrade_runner)
        runner = _run_legacy_interactive if rename_runner is None else rename_runner
        return runner(input_fn=read, output_fn=write) or 0
    except (EOFError, _InteractiveCancelled):
        write("已取消，未开始新的操作。")
        return 0
    except KeyboardInterrupt:
        write("用户中断；不自动恢复，已有持久日志请保留。")
        return 130
    except InteractiveInputError as exc:
        write(str(exc))
        return 2


def _run_legacy_interactive(*, input_fn=None, output_fn=None, renamer_factory=None):
    """既有重命名流程，使用显式路径、校验与共享执行确认门禁。"""
    global RECOGNIZE_TRAILING_NUMBER_AS_SEASON, ENABLE_SINGLE_EPISODE_FOLDER_MERGE
    read = input if input_fn is None else input_fn
    write = print if output_fn is None else output_fn
    factory = AnimeRenamer if renamer_factory is None else renamer_factory
    tmdb_key = TMDB_API_KEY
    # ========== 交互模式 ==========
    write("=" * 60)
    write(f"动漫批量重命名工具 {VERSION}")
    write("适配飞牛NAS / Plex / Emby / Jellyfin 刮削标准")
    write("=" * 60)
    write("  版权: (c) 2026 yumo509 <yumo509@foxmail.com>")
    write("  本脚本由 AI 辅助生成")
    write("  免责声明:")
    write("    本脚本仅供个人学习、研究和合法使用。")
    write("    使用者应遵守当地法律法规，仅对合法获取的视频资源进行整理。")
    write("    作者不对因使用本脚本而产生的任何直接或间接损失承担责任，")
    write("    包括但不限于文件丢失、数据损坏、误重命名等。")
    write("    使用本脚本即表示您已阅读并同意以上条款。")
    write("=" * 60)
    write()

    # 检查 API Key 配置
    has_tmdb = tmdb_key and tmdb_key != "你的TMDB_API_KEY"

    if not has_tmdb:
        write("提示：未配置 TMDB API Key，将默认使用 Bangumi 数据源")
        write("     Bangumi 是国内动漫数据库，无需 API Key，访问速度快")
        write("     如需使用 TMDB（推荐，Plex/Emby/Jellyfin 默认刮削源）：")
        write("     1. 访问 https://www.themoviedb.org/settings/api 申请 Key")
        write("     2. 在下方输入已有的 TMDB API Key")
        write("     3. 直接回车跳过，自动使用 Bangumi 数据源")
        user_key = read("     输入 TMDB API Key（回车跳过→使用 Bangumi）: ").strip()
        if user_key:
            tmdb_key = user_key
            _register_secret(user_key)
            has_tmdb = True
            write("     ✅ TMDB API Key 已设置")
        write()

    # 不隐含真实媒体根目录。路径文本只是数据，绝不当作 shell 语法。
    root_path = _interactive_path(read, "请输入动漫文件夹路径（必填，留空取消）: ")
    if not Path(root_path).is_dir():
        write("路径不存在或不是文件夹，已停止。")
        return 2

    # 选择数据源
    write("\n请选择数据源：")
    write("  1. 自动模式（优先 TMDB，失败再试 Bangumi，推荐）")
    write("  2. 仅使用 TMDB（需要 API Key）")
    write("  3. 仅使用 Bangumi（国内动漫数据库，速度快，无需 API Key）")

    data_source_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2', '3'], default="1")

    if data_source_choice == "2":
        data_source = "tmdb"
        if not has_tmdb:
            write("\n⚠️  未配置 TMDB API Key！")
            write("   请访问 https://www.themoviedb.org/settings/api 申请")
            user_key = read("   输入 TMDB API Key（回车跳过→自动用 Bangumi）: ").strip()
            if user_key:
                tmdb_key = user_key
                _register_secret(user_key)
                has_tmdb = True
            else:
                write("   未输入 Key，自动切换为 Bangumi 数据源")
                data_source = "bangumi"
    elif data_source_choice == "3":
        data_source = "bangumi"
    else:
        data_source = "auto"

    # 代理设置
    write("\n是否使用代理访问动漫数据库？")
    write("  1. 不使用（默认）")
    write("  2. 使用代理")

    proxy_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")

    proxy = PROXY
    if proxy_choice == "2":
        if not proxy:
            proxy = read("请输入代理地址（如 http://127.0.0.1:7890）: ").strip()
        write(f"  使用代理: {proxy}")
    else:
        proxy = ""

    # 选择运行模式
    write("\n请选择运行模式：")
    write("  1. 预览模式（推荐，先看效果不修改）")
    write("  2. 执行模式（实际重命名）")

    mode_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")
    dry_run = mode_choice != "2"

    # 简单数字结尾季数识别
    write("\n是否开启「简单数字结尾识别为季数」功能？")
    write("  例如：「邻家的天使同学 2」会识别为第2季")
    write("  注意：开启后可能会有误判（如「86 -不存在的战区-」会被误判）")
    write("  1. 关闭（默认，推荐，减少误判）")
    write("  2. 开启（适合你确认数字结尾都是季数的情况）")

    season_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")
    recognize_trailing = (season_choice == "2")

    # 单集文件夹合并
    write("\n是否开启「单集文件夹智能合并」功能？")
    write("  自动识别同一系列的单集文件夹并合并")
    write("  1. 开启（默认，推荐）")
    write("  2. 关闭")

    merge_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")
    enable_merge = (merge_choice != "2")

    # 年份包含选项
    write("\n文件夹名是否包含首播年份？")
    write("  例如：「龙族 (2022)」，可以减少同名作品匹配错误")
    write("  1. 包含（默认，推荐，提高刮削准确率）")
    write("  2. 不包含")

    year_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")
    include_year = (year_choice != "2")

    # 特别篇命名格式
    write("\n请选择特别篇命名格式：")
    write("  1. S00E01 格式（默认，推荐，兼容所有主流媒体服务器）")
    write("  2. SP01 格式")

    special_choice = _interactive_choice(read, "请选择（默认 1）: ", ['1', '2'], default="1")
    special_naming = "sp" if special_choice == "2" else "s00e01"

    # 确认信息
    write("\n" + "=" * 60)
    write("配置确认：")
    write(f"  路径: {root_path}")
    write(f"  模式: {'预览' if dry_run else '执行'}")
    write(f"  数据源: {data_source}")
    write(f"  包含年份: {'是' if include_year else '否'}")
    write(f"  特别篇命名: {special_naming}")
    write(f"  单集文件夹合并: {'开启' if enable_merge else '关闭'}")
    write("=" * 60)

    if dry_run:
        approved = _interactive_choice(read, "\n确认开始预览？(Y/n): ", ["y", "yes", "n", "no"], default="y") in {"y", "yes"}
    else:
        approved = _confirm_or_yes(False, "重命名", input_fn=read, output_fn=write)
    if not approved:
        write("已取消")
        return 0

    saved_flags = (RECOGNIZE_TRAILING_NUMBER_AS_SEASON, ENABLE_SINGLE_EPISODE_FOLDER_MERGE)
    try:
        RECOGNIZE_TRAILING_NUMBER_AS_SEASON = recognize_trailing
        ENABLE_SINGLE_EPISODE_FOLDER_MERGE = enable_merge
        # 创建重命名器并运行
        renamer = factory(
            root_path=root_path,
            tmdb_api_key=tmdb_key,
            dry_run=dry_run,
            proxy=proxy,
            data_source=data_source,
            include_year=include_year,
            special_naming=special_naming
        )

        result = renamer.run()
        # 保留历史上注入/辅助 runner 返回 None 视为成功的约定。
        return 0 if result is None else result
    finally:
        RECOGNIZE_TRAILING_NUMBER_AS_SEASON, ENABLE_SINGLE_EPISODE_FOLDER_MERGE = saved_flags


def main():
    """主函数"""
    global TMDB_API_KEY
    import webbrowser

    # ========== 命令行参数解析（非交互模式） ==========
    if len(sys.argv) > 1 and sys.argv[1] == "upgrade":
        from quality_upgrade import run_upgrade_cli
        sys.exit(run_upgrade_cli())

    if len(sys.argv) > 1:
        import argparse
        parser = argparse.ArgumentParser(
            description=f'动漫批量重命名工具 {VERSION}',
            epilog='片源比对升级: python anime_renamer.py upgrade --from <来源> --to <目标库>  （默认只预览）',
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        parser.add_argument('--path', '-p', type=str, nargs='?', help='动漫文件夹路径')
        parser.add_argument('path_pos', nargs='?', help='动漫文件夹路径（可直接传位置参数）')
        parser.add_argument('--key', '-k', type=str, help='TMDB API Key（也可设环境变量 TMDB_API_KEY；不会被打印或写入日志）')
        parser.add_argument('--test', '-t', action='store_true', help='预览模式（默认就是预览，保留此参数以兼容旧用法）')
        parser.add_argument('--execute', action='store_true', help='实际执行重命名或回滚（默认只预览，不改文件）')
        parser.add_argument('--yes', '-y', action='store_true', help='与 --execute 一起使用时跳过确认提示')
        parser.add_argument('--rollback', metavar='OPS_LOG', help='按 JSONL 操作日志回滚（默认预览，加 --execute 才真正回滚）')
        parser.add_argument('--source', '-s', choices=['auto','tmdb','bangumi'], default='auto', help='数据源')
        parser.add_argument('--proxy', type=str, default='', help='代理地址')
        # qBittorrent 未下载完检查（可选；不提供地址则不检查）。优先级：命令行 > 环境变量 > 脚本常量
        parser.add_argument('--qb-url', type=str, default=None, help='qBittorrent Web 地址，如 http://主机:端口（环境变量 QB_URL）；不提供则跳过未下载完检查')
        parser.add_argument('--qb-username', type=str, default=None, help='qB 用户名（环境变量 QB_USERNAME）；免认证访问可不填')
        parser.add_argument('--qb-password', type=str, default=None, help='qB 密码（建议改用环境变量 QB_PASSWORD，避免出现在命令历史里）；不会写入日志或计划')
        parser.add_argument('--qb-save-path', type=str, default=None, help='qB（容器内）的保存根，如 /downloads（环境变量 QB_SAVE_PATH）')
        parser.add_argument('--qb-local-root', type=str, default=None, help='本机看到的、与 qB 保存根对应的同一目录（环境变量 QB_LOCAL_ROOT）；留空＝本次处理根')
        args = parser.parse_args()

        if args.test and args.execute:
            parser.error('不能同时使用 --test 和 --execute')

        dry_run = not args.execute

        if args.rollback:
            if not dry_run and not _confirm_or_yes(args.yes, "回滚"):
                print("已取消")
                return
            sys.exit(run_rollback(args.rollback, dry_run=dry_run))

        root_path = args.path or args.path_pos
        if not root_path:
            print("请提供 --path 参数指定动漫文件夹路径，或使用 --rollback 指定操作日志，或使用 upgrade --from/--to 比对升级")
            return 2

        tmdb_key = resolve_tmdb_key(args.key or "")
        data_source = args.source
        proxy = args.proxy

        print("=" * 60)
        print(f"动漫批量重命名工具 {VERSION}")
        print("=" * 60)
        print(f"路径: {root_path}  模式: {'预览' if dry_run else '执行'}  数据源: {data_source}")
        print("=" * 60)

        if not dry_run and not _confirm_or_yes(args.yes, "重命名"):
            print("已取消")
            return

        renamer = AnimeRenamer(
            root_path=root_path, tmdb_api_key=tmdb_key,
            dry_run=dry_run, proxy=proxy, data_source=data_source,
            include_year=True, special_naming="s00e01"
        )
        renamer.qb_cli_overrides = dict(
            url=args.qb_url, username=args.qb_username, password=args.qb_password,
            save_path=args.qb_save_path, local_root=args.qb_local_root,
        )
        return renamer.run()
    
    return run_interactive()


if __name__ == "__main__":
    try:
        _configure_stdio()
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n用户中断；持久日志保留，不自动恢复。")
        sys.exit(130)
    except Exception as e:
        print(f"\n\n出错: {_redact(e)}")
        import traceback
        print(_redact(traceback.format_exc()), end="")
        _pause_before_exit()
        sys.exit(1)