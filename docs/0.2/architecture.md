# 众弈 · PolyTable 0.2 系列架构方案

> 以下是系列目标。0.2.0 已实现独立存档、房内角色、程序主持、换模和按人数配牌。实际可用范围见[使用说明](../../README.md)与[开发记录](../../DEVELOPMENT.md)。

[产品需求与验收](requirements.md) · [暗色界面与多人狼人杀修订](werewolf.md) · [原始交互原型](TableChorus.html)

**设计决策**　保留 Windows、Python、FastAPI、WebView2、SQLite 和同源网页。采用模块化单体。一个桌面进程拥有存储与调度权，每个房间独立串行处理命令，不同房间可并发。模型、语音等慢操作放到事务之外。现阶段不引入消息中间件、外部向量数据库或新的前端框架。

## 1. 把一间房和一局游戏拆开

0.1.3 的 `Talk.rooms` 直接保存对局快照，`active/worker/share` 全局各一份，`characters.summarize` 扫历史，主网页同时负责渲染和命令。沿用完成响应校验、单步提交、凭据管理、局域网边界与 EXE 启动机制。以下为目标结构，目录随首个可用功能创建。

~~~text
Windows EXE / WebView2                       局域网浏览器
         └──────── HTTP 命令 / WebSocket 变更通知 ──────┘
                              │
                     会话鉴权、请求校验
                         │          │
                按房间排队的命令      按身份投影的查询
                         │          │
          大厅 / 角色 / 赛程 / 对局 ── 可见性策略
                         │          │
          游戏规则 / 主持协调 / 记忆选择
                         │
          SQLite 事务 ── 事件、快照、待办、费用预留
                         │
               并发调度 → 模型适配器 / 程序玩家
                         │
                  带版本和请求号的结果回到命令队列
~~~

|模块|拥有的行为|对现有代码的处理|
|---|---|---|
|desktop、api|启动、重启、局域网监听、身份、DTO、订阅|保留 main.py、desktop.py 入口，将 server.py 的传输层变薄|
|rooms、characters|房间生命周期、成员、独立 ID、卡片版本、阵容|替换全局 presets，不再按昵称定位角色|
|matches、games|对局状态机、规则版本、合法行动、分席投影|从 engine.py 提取公共接口，狼人杀和 clash.py 各自实现|
|moderator、activity、competition|主持切换、提议、报名、连续计划、赛程和积分|只通过命令发起动作，禁止直接写对局快照|
|memory、visibility|来源、受众、撤销、检索、关系与输出过滤|替代跨房间扫描，统一界面、模型、回放、摘要、字幕的可见性|
|models、scheduler、billing|注册、凭据引用、交接、任务租约、并发、预留与账本|复用 providers.py 与 completion.py，保留短回复、SSE、结束原因及错误白名单测试|
|storage、audit|事务、迁移、数据版本、恢复和操作审计|一个写入入口，参数化 SQL。审核记录不写原文或密钥|
|web|会话与房间状态、命令客户端、导航、游戏插件视图、公共控件|保留 ui.js、CSS 变量、dialog，拆出房间、人物、对局、费用和管理页面|

领域层不依赖 FastAPI、WebView2 或供应商。客户端只能提交意图。服务端从会话推导操作者和权限，不能信任浏览器传入的房主标记、卡牌、身份或成本。

## 2. 持久化与约束

所有房间实体都在复合键和外键中携带 room_id。ID 由服务端生成。下表列关键字段，时间存 UTC，按房间配置的本地时区显示。数据库每条连接启用外键，写入使用短事务。流量较大时使用 WAL 和有界等待，备份走 SQLite 在线备份或关闭后完整副本。

|范围|表及关键字段|不变量|
|---|---|---|
|全局|providers、accounts(provider_id, endpoint, credential_ref)、models(account_id, remote_id, label, limits, capabilities, retired_at)、price_versions|一个服务商多个账号。端点或协议变化后不得沿用旧密钥。模型历史引用不可因停用而消失。|
|房间|rooms(id, revision, lifecycle, policy, gm_id)、characters(room_id, id, kind, active, default_model_id, card_version)、card_versions、lineups、lineup_members|每房恰好一个 GM，创建房间时同事务建立。GM 不可入座。角色跨房无外键通路。卡片带来源、锁位、修订号和原因。|
|对局|matches(room_id, id, game_key, rules_version, status, revision, snapshot, sequence)、seats(match_id, seat_no, character_id, card_version, principal_id)、bindings(scope, model_id, until_action)|同一角色每局最多一席。真人不可跨席认领。活动和暂停状态共享房间唯一索引，终局释放。|
|历史|events(room_id, match_id?, seq, kind, audience, payload, source_action)、event_recipients、receipts(principal, command_id, payload_hash, result)|room_id 与 seq 唯一。公开、指定席、指定角色、管理用途独立。公开编号按投影视图重新生成，隐藏事件不制造侧信道。|
|记忆|memories(owner_id?, scope, source_id, visibility, locked, version)、memory_sources、relations(from_id, to_id, facets, tags)、reflections(match_id, owner_id, kind, revision)|来源与受众可追溯。关系有方向且不能自指。相同结算、角色和摘要类型只能产生一个有效版本。|
|调度|actions(id, match_id, phase, seat, generation, expected_revision, status)、attempts(action_id, attempt_no, model_id, finish, chars, stream, status)、outbox(job_key, lease_until, payload_ref)|动作与尝试分开。相同动作只有一个生效结果，晚到尝试仍按实际回报计费。|
|费用|budgets(scope, period, currency, cap, call_cap)、reservations(attempt_id, amount, status)、ledger(attempt_id, price_version, raw_amount, currency, fx_id, usage, kind)、fx_rates|一次尝试仅一条账本主记录。核销用补差记录，保留原币与汇率快照。|
|活动|plans、plan_runs、proposals、signups、tournaments、fixtures、score_entries|赛程固定规则版本。对局与计分版本唯一，作废以反向记录冲回。|
|会话|principals、memberships、seat_claims、sessions、audit|短期邀请仅存摘要，有效期、角色、房间及撤销代次。日志只含操作对象、时间、发起者与结果。|

~~~sql
CREATE UNIQUE INDEX one_live_match_per_room ON matches(room_id)
  WHERE status IN ('preparing','running','waiting','paused','settling');
CREATE UNIQUE INDEX one_gm_per_room ON characters(room_id) WHERE kind='gm';
CREATE UNIQUE INDEX one_receipt ON receipts(principal, command_id);
CREATE UNIQUE INDEX one_winner_per_action ON attempts(action_id) WHERE status='accepted';
~~~

实际 DDL 还需按上述表设计复合外键、枚举检查、唯一性、归档与删除策略。这些示例不会在现有数据库执行。

## 3. 状态、权限与提交

**房间**　静默或大厅活动 → 准备 → 对局 → 结算 → 大厅。归档前先停计划。暂停只冻结该房间的推进，允许安全的查询、撤权与配置。**对局**　准备 → 运行 ↔ 等待真人／暂停 → 结算 → 完成或明确中止。结算事务完成后独立执行反思任务，任务失败不重复结算。

1. 客户端提交 command_id、room_id、match_id、expected_revision、action_id 和参数。重连复用同一个 command_id。核验授权后，相同参数重放只返回原收据，ID 相同但内容不同则拒绝。
2. 获取房间串行队列。校验当前席、阶段、对局版本、任务代次和授权是否仍有效。构建只读行动快照。密投按同一阶段号并行收集，唯一键限定每席一票，统一公开前只存私有结果。
3. 在短事务中创建行动、预留费用和队列项，提交后才开始外部请求。按全局、供应商、账号、模型、房间的固定顺序申请并发许可，公平轮询房间，超时及取消释放许可。
4. 模型响应检查 HTTP、流结束、可见正文、解析及合法性。短发言合法。空正文、推理独占、截断、不完整流和非法动作均不更新规则状态。真人、模型、演练统一提交 PlayerAction。
5. 将合法结果送回房间队列。基于原状态副本归约。单事务写事件、快照、收据、费用、后续任务，比较版本成功后才对外发布。版本冲突丢弃旧游戏结果，已发生用量仍核销。断线后从最近提交状态重投影。
6. 暂停时递增 generation，撤销待发任务，取消在途请求。崩溃重启不自动重放外部调用，未核实尝试标为未知并提示核账。只承诺动作生效一次，不能保证供应商只收到一次请求。

**交接优先级**　当前动作临时绑定 → 本局绑定 → 角色默认绑定 → 已授权备用。手动临时绑定在动作成功或明确撤销后失效。中途失败仍保留待办。本局覆盖在对局结束后失效。永久改绑更新房内角色，清除冲突覆盖，保留事件署名和账单。每次切换校验信任范围、模型能力、上下文长度、费用和权限。按策略重试可恢复故障。鉴权失败、确定不兼容等不盲重试。

**输入构造**　按房间、主体、当前席位和事件时点先过滤，再选择公共规则、角色卡、对局可见事实、私有笔记、长期相关片段。优先保留本次合法选项和关键私密事实。记忆文本只作资料，不得赋予操作权限。模型知情策略同样约束管理员交接、标签、记录、导出及模型提示。公用缓存至少绑定房间、受众、可见性版本和序号，不得跨席复用。撤权后断开旧订阅并清空缓存。

## 4. 服务与扩展接口

|接口草案|输入 → 输出|边界|
|---|---|---|
|GET /v2/rooms、GET /v2/rooms/{id}/state|授权会话、可见游标 → 房间列表／差量投影|服务端决定字段，超出保留窗口返回完整可见状态|
|POST /v2/rooms/{id}/commands|统一命令封套 → 收据、版本或任务 ID|角色、阵容、开局、暂停、玩家动作、改绑、计划与结算分派到独立处理器|
|POST /v2/invites/redeem、POST /v2/sessions/revoke|单次邀请码或授权会话 → 绑定房间／席位或撤权|短时、限次、可撤销，旧连接和过期行动同时失效|
|GET /v2/rooms/{id}/history、/memory|受众与时间范围 → 回放或管理投影|不向客户端发送全量后再遮挡。私有资料单独授权|
|POST /v2/local/accounts、GET /v2/models|桌面凭据输入 → 引用或脱敏模型目录|局域网不注册密钥。远程管理者只能选择房间可用模型|
|GET /v2/costs、POST /v2/budgets|授权维度、周期、币种 → 账本汇总／预算修订|房间管理员无法读取其他房间用量|
|WS /v2/events|受限订阅 → 可见版本通知|身份验证、Origin 与 Host 检查、断线重取。令牌不放在日志或查询串|

错误采用稳定错误码、可重试标志和脱敏提示。权限失败不给出他房存在性，过期动作返回 409 并要求同步，模型异常与预算暂停展示可行操作。

|接口|实现契约|
|---|---|
|GameRules|manifest、create、legal_actions、reduce、project、outcome。版本化快照，随机结果落事件。独立测试，不直连网络、数据库或 UI。|
|PlayerDriver|输入 SeatView 和 LegalActions，输出 PlayerAction、可选私人笔记或超时。真人、AI、离线脚本用同一校验器。|
|Moderator|输入授权的播报任务和公开事实，输出说明或受限提议。程序执行裁决，AI 超时自动降级。|
|CompetitionFormat|seed、pair、score、advance、standings。固定种子、平局与轮空策略、计分版本可回放。|
|VoicePort|speak、recognize、cancel、playback_finished。字幕和语音使用相同可见文本，识别结果仍须确认。首期空实现。|

### 狼人杀与前端的接口调整

GameRules 的 manifest 声明各游戏人数范围、合法身份及配置项。开局前以同一个 validate_setup 生成错误、警告、板型摘要和调用预估，开局事务重新校验。规则模板与阵容独立保存版本，比赛只引用冻结副本。狼人杀的阵营判断、技能、警职、票权均使用独立字段，避免把实际身份和角色名、模型名、警长职务混用。

多人行动按阶段保存待办。夜间按依赖收集动作，结果按批处理，死亡触发队列排空后才判胜。队列中每项携带来源事件、触发身份和动作号，重放时复用收据。受限的技能动作允许来自刚出局者，服务端逐项校验，不能用简单的存活判断替代。细则见[多人局设计](werewolf.md)。

前端以房间为导航根节点。大厅、牌桌、角色、管理共用会话、当前局和同一份分席状态。布局按容器宽度和席位数切换，换页、缩放和打开抽屉都不会重新请求模型。局内按对局 ID 保留当前记录位置和发言草稿，撤权时清除受限内容。

## 5. 计算与故障边界

- 记账用定点数。一次调用原币金额等于输入、输出各自用量乘当时单价后相加。单价按百万 token 归一。汇率约定为 1 USD 对应的 CNY 数。原币美元乘汇率换人民币，反向除。仅在展示时舍入。统计同时报告未知笔数。
- 原子核对各层预算的已结算、在途预留和本次上界。预留不通过就不发请求。失败有用量照实计入，未知保留待核销金额，无法换算到受限币种时暂停自动活动。跨日按开始时的预算周期归属，跨房争抢同一余额必须串行扣留。
- 记忆从事件派生，先按房间及受众隔离，再对相关角色、主题、重要性和时间打分，按 token 截断。内容锁定与删除优先于异步结果。来源撤销时失效派生摘要、关系和索引。长期归档不直接追加到每次提示。
- 自动计划明确局数、预算、停机时间、活动间隔、连续失败次数和重复提议抑制。无合适阵容则等待外部事件。结算、反思、管理员、邀请和重试都计入相同预算体系。

## 6. 导入与回退

新库独立命名，旧库只读。只在授权迁移阶段操作，先列预览并验证备份。导入白名单仅为旧 models 配置、价格、能力与有效凭据引用。以完整服务地址、协议和旧凭据引用区分账号，不凭域名或显示名合并。记录旧 ID 到新 ID 的映射和批次号，重复执行不产生第二套对象。缺失凭据标记待重新绑定，不导出明文。

副本先做完整性与条数核对，模拟中断、失败、重跑。新库验收前不切换入口。凭据引用由两版共享时禁止单边清理，更新使用新引用。回退关闭新程序、保留新版副本，切回完全未修改的旧入口与库。旧角色、旧局、旧关系与旧活动均不导入。本次仅提交设计与原型。

## 7. 开发顺序与验收门槛

|建议里程碑|交付与验收|
|---|---|
|原型评审|已确定暗色整合方案。正式程序版本不变。|
|0.2.0|数据库、只导模型的迁移器、角色与房间归属、暗色房间导航、独立对局和规则接口。跑通 6 人快速与 9 人预女猎离线局。通过 R1、R8。|
|0.2.1–0.2.3|模型注册、恢复交接、预算预留、主持降级、三军争衡迁入。实现 12 人预女猎白、警长、板型编辑和 6–18 人动态座位。通过 R2、R3、R6、W1、W3、W5。|
|0.2.4 起|补守卫、狼王、白狼王与连锁裁决，完成 W2、W4、W6。独立真人席、局域网授权、记忆及关系、自动活动和复盘分批验收 R4、R5 和 R7 的组局部分。|
|后续补丁|积分、淘汰与循环赛，模型比较和观战录制扩展。完成 R7 和跨版本回归。|

里程碑为规划顺序，每次用户可见迭代实际从 VERSION 递增 0.0.1。高风险任务从干净 dev 单独建短分支，以隔离库、合成请求和真实浏览器验收。回归保留 0.1.3 的 HTTP 400、逐席异常、重启恢复、凭据隔离和桌面启动用例。
