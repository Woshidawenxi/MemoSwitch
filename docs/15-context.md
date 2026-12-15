# MemoSwitch · 新电脑迁移操作手册

要求 Python 3.11+。解压到本机，进入含 pyproject.toml 的项目根目录。命令里的 VAULT 替换为独立私有目录，限本人访问。存储未加密，建议使用系统加密磁盘，不放网盘、代码库或 Skill 目录。新电脑无法自动看到旧电脑上的离线记录，请先复制选定来源。不要导入令牌、浏览器配置、密钥或未授权的聊天。

## 1 选来源

运行 `python -X utf8 -m memoswitch context guide VAULT`。每次选择一个平台、一个账号别名，可选多个文件。换来源时重复操作。没有某个平台的权限就跳过，保留缺口。下面的命令省略共同前缀 `python -X utf8 -m memoswitch context`。

- ChatGPT 和 Claude 选择官方 conversations.json 或含该文件的 ZIP。Gemini 选择同批 Takeout ZIP 的全部分卷，只有带明确线程和角色的部分能进入会话。ZIP 本地保存，附件不是自动理解的图文。DeepSeek 支持 mapping 下的消息片段结构。Kimi、千问、豆包、Grok、元宝、Copilot、Perplexity 等用通用结构，平台名称不代表能登录或解析任意版本。通用文件可加 --format generic。
- 本地 Agent 先运行 `scan VAULT --source codex --files "旧电脑的会话目录"`。只列路径到 inventory.json，不读文件正文。确认后用 collect 选择文件。Codex 支持 rollout JSONL。Claude Code、Pi、OpenClaw 支持带 message.role、content 的公开消息。Hermes、Cursor、WorkBuddy、Qoder、OpenCode、其他个人 Agent 使用已导出的兼容文件，不能直接读取任意应用数据库。JSON 与 JSONL 日志只留筛过的公开快照及来源哈希。Markdown 与 TXT 按资料保存，先人工检查。
- 飞书使用已授权的用户或应用令牌，安全注入本机进程环境 MEMOSWITCH_FEISHU_TOKEN，不要把令牌粘贴给助手。运行 `collect VAULT --source feishu --account work --me 本人ID --chat 会话ID`。话题回复另用 --kind thread 和话题 ID。仅读取指定容器，逐页保存，失败后重放。API 文档 https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/message/list
- 企微选择组织许可的已解密消息 JSON，钉钉选择合法取得的消息事件文件。运行 `collect VAULT --source wecom --account work --me 本人ID --files messages.json`。钉钉用 dingtalk。发送者 ID 必须与文件里的标识类型一致。没有匹配时标为 other。未接企业后台解密与全员历史接口。钉钉指定群或单聊还可使用官方 dws。
- 抖音 douyin、小红书 rednote、哔哩哔哩 bilibili、美团 meituan、京东 jd、淘宝 taobao 均可输入授权导出的记录。先验证一小份。若列名不同，复制一份映射为“时间,动作,对象”，保留原件。支持 UTF-8 或 GB18030 CSV、JSON、JSONL。观看、点赞、收藏、取消、负反馈、支付、退款分开记。无网页抓取、密码读取或绕过认证。
- 通用对话示例 `[{"id":"c1","messages":[{"id":"m1","role":"user","time":"2026-06-01","text":"本月交初稿"}]}]`。行为示例 `[{"time":"2026-06-01","action":"收藏","item":"木工教学"}]`。原文含换行时用标准 JSON 转义或 CSV 引号。

## 2 核对本地库

运行 `status VAULT` 检查原件哈希、平台和账号记录数。查看 receipts、originals、context.db 和 signals.json。complete_input 仅表示读完本次输入。coverage 始终按部分覆盖处理，未识别行可能未进入结构化库，逐文件核对 observed。整份输入重复导入可复用，缺稳定 ID 的重叠导出可能重复。所有时间保留来源格式，未知时间不推算。

## 3 汇入统一归档

先按来源、账号别名和日期挑选文件。不同账号的原生会话请分别建立工作区。网页可直接导入可识别的记录。需要盘点目录、指定自己的发言人 ID、分批保留收集回执时用命令行。请把 VAULT、WORKSPACE 和文件名换成实际路径，选择应用对应的一行即可。

~~~sh
python -m memoswitch context scan VAULT --source codex --files "CODEX_SESSIONS"
python -m memoswitch context scan VAULT --source claude-code --files "CLAUDE_PROJECTS"
python -m memoswitch context scan VAULT --source deepseek --files "DEEPSEEK_EXPORTS"
python -m memoswitch context collect VAULT --source claude-code --account home --files chat.jsonl
python -m memoswitch context collect VAULT --source douyin --account home --files events.csv
python -m memoswitch context status VAULT
python -m memoswitch context archive VAULT --workspace WORKSPACE
python -m memoswitch recover --workspace WORKSPACE
~~~

在用户主目录下查看 .codex/sessions、.codex/archived_sessions 或 .claude/projects。压缩的 Codex 日志需安装 zstandard。DeepSeek 客户端目录依实现而异。Harness 先查其运行数据目录下的 sessions，支持 .jsonl.zstd 和 .jsonl.zst，需安装 zstandard。仅保留来源明确为 user 的 user/message 和 assistant/message 中的公开文本或媒体引用，排除运行环境、工具目录、内部请求和推理块。普通客户端可选本人导出的会话目录。扫描识别 JSONL 及文件名含 chat、conversation、session、history 的 JSON 候选。扫描不读取正文。请勿选择整个配置目录、密钥、缓存或运行日志。

archive 会核对整个 VAULT 并将已收记录按来源、账号、文件摘要和会话分组，写入工作区。不同范围分建 VAULT。保留来源编号和时间，缺编号时生成本地定位符。网页导出按勾选范围保存已识别的原文和产物，整份输入文件、未识别字段及采集回执请另存。Codex 内嵌图片和官方 ZIP 附件优先用网页直接导入。仅有链接的产物须另核对。活动数据只说明发生过的动作，不自动写成个人偏好。

## 4 可追溯 Wiki

勾选会话后用「备份 + Wiki」导出。Wiki/index.md 按来源和时间定位原文。Wiki/jobs 内每份输入包含一个来源单元的全部已取得消息、顺序、分支、消息 ID、哈希和编译要求。附件按引用定位，缺件见 review.json。未提供文件内容时不得推断其内容。只需备份时无需运行模型。

用户明确选择编译后，交给其获准使用的助手逐份处理。超出上下文时先按消息分段，合并时核对全部 ID。不得将资料自动发送给其他服务。返回 JSON 须含 job_id、source_sha256、read_message_ids、summary_markdown、tags、evidence。每条 evidence 包含 message_id 和原文中能找到的 quote。输出主题、项目、原始请求、交付版本、修订和未决问题即可。画像报告保持草稿身份。未审阅不作本人事实。

~~~sh
python -m memoswitch wiki-plan --archive WORKSPACE/archive --pending-only
python -m memoswitch wiki-import --archive WORKSPACE/archive --response response.json
python -m memoswitch wiki-review --archive WORKSPACE/archive --revision REVISION --decision accepted --reason "已逐条核对原文和引文"
~~~

网页已经为勾选记录准备了输入。第一条命令用于另行给整个工作区排队。第二条校验版本、消息覆盖和引文并返回 REVISION，不能证明结论正确。核对后再用第三条，拒绝时将 accepted 换成 rejected。再次导出时，当前版本经接受的页面进入主题与项目索引。

## 周期性接续

每次调用先按原账号和来源读上次进度。对话用 window 和 sync。抖音按[收藏与点赞接续说明](16-activity.md)执行，先用 douyin VAULT --account ALIAS --plan，再按授权采集。其他文件来源用 context window VAULT --source SOURCE --account ALIAS 查看上次成功处理时间。飞书还需同一 --chat 及 --kind。观察时间不能当成完整覆盖时间，文件仍要回查和去重。首次缺少进度时明示范围。仅在用户指定频率和授权后另设调度。

## Connect

处理外部记录先读[各平台授权范围和偏好核对说明](17-connect.md)。选择平台、账号和范围后采集，在本机用 context preferences 核对线索。禁止把同事的发言归到本人名下。
