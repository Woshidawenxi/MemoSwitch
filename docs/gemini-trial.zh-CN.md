# 在 Gemini 云电脑试用 MemoSwitch

[English](gemini-trial.en.md) · [中文 Skill](../skills/memoswitch/SKILL.md)

## 导入普通 Gemini 聊天

用登录 Gemini 的同一个 Google 账号打开 [Takeout](https://takeout.google.com/)，取消全选 → 我的活动 → 包含的所有活动数据 → 只选 Gemini Apps → 下一步 → 创建 ZIP 导出。如果格式可选，优先选择 JSON。想同时备份自定义 Gems，可另外勾选顶层 Gemini。收到下载后，把同一账号同一批次的 ZIP 全部分卷放在电脑上。[Google 官方说明](https://support.google.com/gemini/answer/16920332?hl=zh-Hans)

~~~sh
python -m memoswitch import-takeout --source takeout-001.zip takeout-002.zip --output ../gemini-private-batch
~~~

只有一卷就只填一个文件名。每批使用新的输出目录。打开 `activity.md` 阅读问答，查看 `receipt.json` 中识别出的活动数、能定位的对话数、未归组数与解析缺口。`files.json` 按原文件名索引字节，`originals/` 保留 Gemini 活动子目录中的原件。文件在包里出现和它属于哪条消息分别记录。保留下载包以供复核。

JSON 活动中形如 `Prompted …` 的提问和同项 `safeHtmlItem` 正文可以成对恢复。来源未给答复时间时保持空值。HTML 按可识别的活动区块保留全文。来源给出唯一对话链接时，已识别角色的消息还会写入 `threads.json`，可以交给现有 `ingest` 命令；未归组活动仍可在 `activity.md` 和 `activities.json` 看到。只含 Gems 的包会提示重选。多个产品同包时仅读取 Gemini 活动子目录。本入口已测试中英文常见路径，遇到其他目录或版式时先看回执。

## 可选试验：读取客户端可访问的一场会话

1. 把整个 ZIP 拷到云电脑，解压到新目录。打开 `skills/memoswitch/SKILL.md`，将这一份文件提供给 Gemini。英文版在 `locales/en/skills/memoswitch/SKILL.md`。二选一即可。如果客户端能读文件可直接附上，否则粘贴全文。
2. 发送下面的试用指令。选择你有权导出的一场短对话。原始消息时间或图片原件取不到，就让 Gemini 明确列出缺口。
3. 核对原文是否与原会话一致，Wiki 的关键判断能否定位到原话，附件引用与实际下载文件是否分别计数。如果能写文件，再用同一输入重复导入一次，确认新增会话数为 0。初次试用保持部分采集，保留原游标。

> 运行 MemoSwitch。先报告你实际能列出、读取和保存什么。只试一场我有权使用的对话，交付完整可见原文、带出处的 Wiki 草稿、附件清单和回执。无法读取历史时，告诉我需要提供什么材料；无法落盘时请给我下载件或可复制的文本。

### 先验证云电脑上的 Python（可选）

从解压后的项目根目录运行以下命令。需要 Python 3.11+；担心暴露真实对话时可先使用随包的虚构双消息样本。选用新的工作区路径，init 要求目录尚不存在。

~~~sh
python -m memoswitch init --workspace ../memoswitch-cloud-test
python -m memoswitch sync --config ../memoswitch-cloud-test/config.json --platform gemini --source examples/gemini-trial.json --end 2026-01-15T18:00:00Z
python -m memoswitch sync --config ../memoswitch-cloud-test/config.json --platform gemini --source examples/gemini-trial.json --end 2026-01-15T18:00:00Z
python -m memoswitch report --archive ../memoswitch-cloud-test/archive
~~~

预期两次 sync 的 archived 分别为 1 和 0。此样本的作用是检查本地写入和去重。检验 Gemini 能否读取账号历史需要执行上面的真实会话试用。
