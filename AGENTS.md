# 众弈 · PolyTable 开发约定

先读本文件、README.md 和《多AI讨论组方案.md》。本仓库沿用 StashRat 的开发约定，集成分支按用户指定命名为 dev。只在当前工作区继续，不复制旧项目。Talk.html 是离线设计原型，不是运行入口。

## 版本、分支与远端

1. 开始前检查 git status -sb、git log -1 --oneline、远端地址和 dev 基线。远端有更新先核对。保留其他工作，禁止直接合回已清理的历史。开工记录使用场景、成功条件、数据风险、恢复方式和测试计划。修缺陷先复现，尽量补回归。
2. 普通小改在 dev 完成。鉴权、删除、数据恢复、迁移、发布等高风险工作从干净 dev 建本地短分支，审查后优先快进合回。单人维护记录实际自查，多人协作获准后用 PR 记录风险、测试与回退。
3. main 仅承载已授权的稳定版本。建仓基础提交后，禁止在 main 日常开发、直接推送、强推、删除或改写历史。常规仅推 dev 到同名远端分支，不推本地短分支。不得移动已发布标签。合并 main、打标签、打包、Release 各需明确授权和目标 SHA 的 Windows CI 通过，合并前重新核对远端并优先快进。新提交需重新验证。正式交付还需检查升级回退、附件版本、许可证、来源、摘要、解压自检和下载链接。
4. 每个克隆执行 git config --local core.hooksPath .githooks，启用本地提交及推送保护。服务端目标为 main 需 PR、Windows 检查、禁止强推与删除。线上设置另需授权且须读回验证，不把本地钩子当服务端保护。不得因套餐限制更改可见性。
5. VERSION 是唯一版本源，起点 0.1.0。每个常规用户可见修订用 python version.py --bump 增加 0.0.1，以当前 VERSION 计算下一版。纯文档、测试、内部维护不单独升版，中版本由用户指定。同步 CHANGELOG.md 未发布区、使用说明与待办。依赖变更同步锁文件、来源与开源声明，说明用途、兼容、体积、风险与许可证。

## 实现索引与验收

- 首选现有实现、原生能力和已有依赖，避免重复封装。先检查 web/、组件、工具、设计变量、包清单与锁文件。新增依赖先查官方文档与 LICENSE，不全局安装或顺带升级。新增公共能力及时维护此索引。
- web/ui.js 的 ic、bt、av、scenery 与 web/style.css 变量供三视图复用，web/app.js 的 popup、panel、field 表单样式、modelPayload 和原生 dialog 负责互动。桌面 WebView2 与局域网浏览器复用原生 HTML、CSS 和 JS。运行时无 npm 依赖。
- engine.py 管理规则和可见性。下发模型输入、网页、回放和导出先按席位过滤。providers.py 管理模型协议、列表和 Windows 凭据。server.py 管理 SQLite、调度、FastAPI 和局域网权限。main.py 负责桌面启动，desktop.py 负责按安装路径和用户数据目录限定的 Windows 重启信号。scripts/build-local-launcher.ps1 与 local-launcher.cs 生成只加载现有源码的本地 EXE（可选桌面快捷方式）；本地开发启动器不同于正式打包，勿提交生成的 EXE 或运行时。保持原 Talk 数据目录和凭据引用兼容。
- 分项修改、定向验证，推送前对最终快照做全量 Windows 回归。使用临时数据、合成内容和回环接口，不调用付费模型。运行 python -m pip check、python -m unittest discover -s tests -v、node --check web/app.js、node tests/browser.cjs 和 python main.py --smoke（本地 EXE 改动还须用快捷方式指向的 PolyTable.exe --smoke 验证），Python 用本地 .venv。浏览器测试需要 Chrome 与 Playwright。交互改动验证触控、键盘、焦点、减少动效与窄屏。纯文档核对链接、版本与差异。build.ps1 仅在获准打包时执行。
- 验证取消、撤权、掉线、恢复、重复提交、并发与失败处理。文件操作先预览，提交时重核身份与权限。数据库迁移仅在副本验证兼容、中断和回退。性能改动保留同机基线与样本量、P50/P95，不用放松权限、删测试来换速度。

## 提交与 CI

1. 仅按明确路径暂存。核对 git var GIT_AUTHOR_IDENT、git var GIT_COMMITTER_IDENT，使用 GitHub noreply，提交后再查。检查 git diff --cached --stat、git diff --cached --check、完整暂存差异、git ls-files -ci --exclude-standard 和 git check-ignore -v。运行 python scripts/check-repository.py，CI 用 --ci --base=<完整 SHA>。新分支无基线只查顶端。脚本不能替代人工审查。不得提交凭证、个人路径、数据库、日志、缓存、运行库、备份或临时产物。
2. 每项独立提交，标题 type(scope): 动作和对象。可用 feat、fix、perf、test、docs、refactor、build、ci、chore。不兼容变更说明迁移和恢复。不为格式重写历史。
3. 本地通过后日常推 dev，按仓库、分支、事件和精确 SHA 跟踪 GitHub Actions 与通知至结束。失败定位步骤和断言，真实缺陷新提交修复，仅在有偶发证据时原样重跑并报告初次失败。不得复用旧绿灯、跳过失败或放宽检查。CI 默认只读，外部 Action 固定到核实的完整提交。
4. 每次小版本开发完成，待本次 Windows CI 全绿、远端与本机代码和运行文件一致后，自动重启本项目已运行的桌面实例。先核对启动路径与配置，正常退出再按原方式启动，验证旧进程退出及新窗口响应。不得强杀或重启其他项目。无实例、版本不一致、CI 未通过和纯文档改动不启动。不能安全重启时报告具体原因。
5. 每月复查依赖告警、Actions 版本权限、间歇失败与遗漏测试。泄露先限制影响并吊销能撤销的凭证，私下记录范围。清理历史需要明确引用和授权，先离线备份、逐提交复核，再精确租约更新并重新克隆验证，另查服务端缓存与旧克隆。
6. 最终回复先用简短步骤讲用户能感受到的变化、入口、双端差异和开启条件，再报版本、测试、CI、重启和未验证项。不得虚报独立评审或未经实测的效果。

## 本项目补充

- 仓库公开，默认开发分支 dev。main 启用管理员同样遵守的 PR、严格 Windows 检查、解决评论、禁强推和禁删除，个人维护时不强制他人批准。不得擅自撤下或绕过保护。.githooks/reference-transaction 拦截本机 main 引用改写，pre-commit 检查提交，pre-push 限制同名 dev 快进。稳定版获准后走受保护 PR 流程。
- 原创内容采用 MITNC-1.0（LicenseRef-MITNC-1.0）。保留 LICENSE 的全部限制和声明。第三方许可另列 THIRD_PARTY_NOTICES.md，build.ps1 同时复制项目授权与声明。许可证变更须用户确认。
- 源码入口 PolyTable.cmd，版本工具 version.py，后端模型测试 tests/test_models.py，前端 tests/browser.cjs。providers.PRESETS 提供连接预设，模型列表和选中状态由 web/app.js 维护。密钥只交由桌面端管理，跨地址或协议不能复用。禁止将实密钥、真实聊天或个人环境信息写入测试与截图。

## 桌游维护

- completion.py 解析响应，仅保留安全结束原因、状态、可见字符数和已报告用量。server.Talk.commit_turn 在副本执行 engine.accept，落盘成功才替换原状态。tests/test_recovery.py 覆盖短回复、异常、重试、取消和恢复。
- characters.py 负责旧角色兼容和按角色派生私有战绩。web/characters.js 复用原生 dialog、头像与表单。角色 ID、每局身份和模型引用彼此独立。单局删除只走 previewDelete 和 deleteRoom，测试用 tests/test_rooms.py 隔离库。旧聊天与辩论仅保留兼容路径。
- clash.py 实现三军争衡，动作与真人共用 task / accept。tests/test_clash.py 验证手牌、战斗、恢复和结算。新增 JS 也要做 node --check。当前阶段的风险、验收和待办见 DEVELOPMENT.md。

## 众弈 0.2 实现索引

- 远端 W2doingnothing/PolyTable。版本 0.2.0 起使用 Talk 目录下的 polytable.sqlite。clubs.py 管理房间、房内角色、对局事务、图标设置与一次性模型导入。talk.sqlite 只允许在用户预览和确认时读模型。禁止释放旧库引用的凭据。保留旧重启信号命名以兼容本地启动器。
- 整房删除走 previewClub / deleteClub，校验房间和所有关联对局快照，事务同时写审计。禁止把对局 ID 当房间 ID。tests/test_polytable.py 覆盖身份、交接、迁移、删除、规则、恢复与权限。
- journal.py 提供阶段和事件，werewolf.py 管理狼人杀配牌、合法操作和结算。角色卡由 web/characters.js 管理。web/club.js 与 web/club.css 复用既有按钮、弹窗与图标，提供房间导航和暗色大厅。web/logo-A.svg 到 logo-F.svg 是六枚原图，A 合桌为默认。scripts/render-icons.cjs 复用 Playwright 和 Chrome 生成本地 ICO，scripts/shortcut.ps1 只同步本安装的快捷方式。无需新增运行依赖。

## 0.2 设计评审

- 需求和架构分别见 docs/0.2/requirements.md、docs/0.2/architecture.md。docs/0.2/TableChorus.html 是单文件离线原型，内联复用 web/ui.js 的图标、按钮和头像，维护时手动核对。四套视图共用样例和弹窗，勿接入用户存档、密钥或外部资源。
- 使用现有浏览器测试环境执行 node tests/prototype.cjs。可将 TALK_SHOTS 指向本地忽略目录 .qa 保存截图。原型不影响 VERSION 或正式启动入口。

## 0.2.2 维护

- clubs.seat_order 按本房最后一局的角色 ID 排座。新建界面默认开启，旧 API 未传 shuffle 时保持顺序。werewolf.options 和 web/app.js 的投票表单使用 0 明确弃票，不能把缺值当作弃票。
- web/portraits.js 复用原生文件选择与 Canvas 预览，portraits.py 只接收固定尺寸 RGBA，生成无原图元数据的 PNG。头像库与整房删除共用数据库事务，局域网仅投影共享对局所用头像。不要往对局快照塞入图像、用户路径或密钥。
- billing.prepare / settle 记录单局模型请求预留和结算。completion.read 只记录安全计时与结束信息。tests/test_table.py 覆盖错位排座、弃票、头像权限和回滚、流尾等待、猎人超时交接和费用。新增浏览器脚本也需 node --check。
- web/boards.js 管理分人数草稿与模板。werewolf.board 统一校验，sheriff.py 处理警选。首夜结果 sealed 在竞选结束前禁止投影。tests/test_boards.py 覆盖板型、保密、警徽和连锁。
- 0.2.4 的 server.Talk.workers 按对局维护任务，running() 用于所有整房互斥判断。ledger.preflight 至 clubs.store 的请求预留禁止 await。账目随存档同事务更新，独立模型操作走 auxiliary。删除仅保留不含身份的费用数值，整房删除同时解除房间关联。tests/test_ledger.py 验证多房争用、取消与失败计费。
- sharing.py 管理分席、临时授权和模型可见范围。局域网只投影共享局，邀请码与会话不落盘。更改投影须同步核对 WebSocket 版本、导出、手牌及动作票据，保留 tests/test_sharing.py 和 tests/browser.cjs 多浏览器回归。
- growth.py 按房间和角色提取记忆、统计事实和追踪成长来源。web/growth.js 复用角色弹窗。删除比赛必须在同一事务中执行 growth.revoke。tests/test_growth.py 仅用临时库。
- activities.py 调度每房独立的显式计划，web/activities.js 复用原有弹窗、成员和提交入口。运行授权仅驻内存。测试 tests/test_activities.py。停止要同时处理计划与工作任务。
- ballots.wave 处理独立 AI 密投。按同一阶段分别准备授权输入，先预留，再发请求，逐票持久化，按顺序消费。tests/test_ballots.py 覆盖缺票续局、取消和多笔中断。
- transport.make_app 处理 HTTP、WS 与来源校验。handoff.apply 是交接共用入口，导演临时权限由 sharing.Invitations 管理。ports.captions 仅从已投影事件取字幕，预留 VoicePort。新增授权须同步测试过期与重发。
- growth.public_history 只读同房已结算公开战果。growth.review_team 以独立角色资料生成复盘，逐席核对版本、保存并去重。公开大厅提示不得包含私聊。
- journal.cue 与 engine.visible 按受众给狼人杀事件追加可选的类型化事实。web/wolf.js 仅消费投影，web/wolf.css 复用暗色变量。tests/test_motion.py 和 tests/browser.cjs 验证保密、计票与播放。新增 JS 运行 node --check web/wolf.js。
- web/wolfHistory.js 负责投影内的历史导航和本地标记，按可见事件编号定位，回看时拒绝用当前警徽或模型补空。
- tests/wolfBrowser.cjs 由 tests/browser.cjs 调用，通过 tests/wolf_fixture.py 使用回环和独立临时库验证票表。tests/test_boards.py 提供离线座次配对试跑。不得用实盘验证或输出令牌。
- debrief.py 管理赛后材料、白泽报告和房主确认。web/debrief.js 复用牌桌弹窗。限额用 ledger.review_total，删除来源同步脱敏。
- lessons.py 校验狼人杀经验和定向印象。growth.record 与 revoke_book 负责角色来源追溯，新增复盘入口与原简版共用 processed。
- review_chat.py 控制房主提问与轮流对谈。仅用本局授权材料及对谈白名单，轮次逐条确认版本，引用验证共用 debrief.validate_refs。
