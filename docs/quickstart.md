# Codex logs · 本地日志

These commands read one **local Codex log**. To collect **ChatGPT conversations through Codex**, follow [the history guide](chat-recovery.md) instead. Use a new private workspace outside this checkout for each account. Run from the project root with Python 3.11 or newer.

下面的命令只导入一个本机 Codex 日志文件。若要通过 Codex 读取 ChatGPT 历史，参见[原文归档步骤](chat-recovery.md)。请将示例路径换成你选择的日志。首次初始化时指定一个尚未创建的私有目录。

~~~sh
python -m memoswitch init --workspace ../private-chats
python -m memoswitch normalize --adapter codex-rollout --source "/path/to/rollout.jsonl" --output ../private-chats/normalized/session.json
python -m memoswitch ingest --config ../private-chats/config.json --source ../private-chats/normalized/session.json
python -m memoswitch report --archive ../private-chats/archive
python -m memoswitch recover --workspace ../private-chats
~~~

Reuse the workspace with a fresh normalized filename for each session. Keep logs and archives private. Only visible user and assistant messages are eligible. Check coverage, attachment gaps and earlier versions before using the archive.

同一账号沿用工作区，每场使用不同的标准化文件名。只处理可见的用户和助手消息。保留原始日志，核对正文、缺件和历史版本。

[English skill](../locales/en/skills/memoswitch/SKILL.md) · [中文操作说明](../skills/memoswitch/SKILL.md) · [Gemini trial](gemini-trial.en.md) · [Gemini 试用](gemini-trial.zh-CN.md)
