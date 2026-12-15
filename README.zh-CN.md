# MemoSwitch

**[打开项目主页 →](https://woshidawenxi.github.io/MemoSwitch/?lang=zh)**　·　**[看一次完整迁移 →](https://woshidawenxi.github.io/MemoSwitch/tour.html?lang=zh)**

**换个 AI，把记忆带上。** 如果每三个月就换一个更强的模型，难道每次都得从头教？MemoSwitch 帮你在本机保留聊天原文，把习惯、项目做法和进度交给新助手，接着上次的进度干。

![聊天助手、工作型 Agent、个人 Agent 和外部应用的原文汇入本机，再按需交接、核对核心记忆或整理成 LLM Wiki。](site/assets/flow.png)

**上下文散在不同地方，也可以一起带走。** 除了聊天助手的历史，还能选取 Codex 等工作型 Agent、OpenClaw 等个人 Agent 的兼容日志，通过授权连接器或导出文件补充其他应用的消息、收藏和订单。以覆盖回执核对实际范围和缺口。

**聊天原文，留给自己。** 可以备份能取到的全部对话，也可以只选重要的几段。随时回看当时的原话，接着做没做完的事，或重新整理成能追溯到原文的 Wiki。

**核心记忆，选给新助手。** 让原助手起草一份交接稿。哪些是你一贯的习惯，哪些是这个项目摸索出来的方法、定下来的规则，分开写。你逐条改过，想带哪条就带哪条。

**LLM Wiki** 把主题和项目连回原消息。本机先建索引，按需交给授权助手起草，再由你核验引文。可以用副本自行分析兴趣和做法。自动提炼长期记忆和兴趣画像仍在规划中，本版未提供。

![在本机工作台分别选择聊天原文、个人上下文、本地 Agent 和外部应用。](site/assets/start.png)

*本机工作台实拍，使用虚构资料。*　[English](README.md)

## 新助手到底需要知道什么？

同一条消息里，你说「我看报告习惯先看结论。这份月报里，每个数字都要附来源。」前一句是习惯，后一句只管这份月报。演示里的交接稿可以这样写。

> **我的习惯**　写报告时，先说结论。  
> **项目做法**　这份月报里的每个数字都要附来源。  
> **接着做**　先做手机预览。数据还没确认，数字先留空。

把选好的内容给新助手，请它先复述项目约定和下一步。保存在本机的资料不会自动写进另一个 AI 的长期记忆。

## 选择语言

首次使用 Skill 时可选 **English 或简体中文**。已经指定语言就直接继续。工作台按工作区记住选择，随时可以在顶部切换。对话原文、用户文件名和代码保留原样。

## 用两段示例对话试一遍

准备 Git 和 Python 3.11 或更高版本。演示无需账号或 API 密钥。在终端运行以下命令。

~~~sh
git clone https://github.com/Woshidawenxi/MemoSwitch.git
cd MemoSwitch
python -m memoswitch recover --demo --lang zh
~~~

也可以在空的工作目录里，把下面这段话交给 Codex。

~~~text
请克隆 https://github.com/Woshidawenxi/MemoSwitch.git，检查 Python 版本至少为 3.11。
在项目目录运行 python -m memoswitch recover --demo --lang zh。
告诉我本机访问地址，确认能看到两段示例对话。
只用演示数据，不要读取我的历史记录或登录任何账号。
~~~

点「查看已收内容」，在「月报模板」里核对原话。导出时只选这段，ZIP 里会有聊天原文、现有附件、索引和缺件清单。想整理核心记忆时，回首页选「个人上下文与画像」，把提示词复制给原助手，再对照原文核对它的回答。

![在工作台中检查并复制个人上下文提示词。](site/assets/context.png)

只要原文也可以单独备份。

![导出时只选中月报模板对话。](site/assets/export.png)

按 Ctrl+C 停止演示，临时工作区随之清空。需要长期保存时，运行 `python -m memoswitch recover --workspace ../my-archive --lang zh`。Windows 也可以双击 [打开回收台.cmd](打开回收台.cmd)，使用默认工作区 `Documents/MemoSwitch Library`。不同账号请使用不同的私有目录，放在项目之外。

## 哪些内容值得带走

| 来源 | 能做什么 |
| --- | --- |
| 对话与产物 | 导入 ChatGPT、Claude 或 Gemini Takeout 的导出文件。具备相应权限的 Codex 也可以[取回 ChatGPT 原文与产物](docs/chat-recovery.md)，包括旧对话的新回复。 |
| 个人上下文 | 让原助手写一份[个人上下文](docs/个人上下文导出.md)或[深度画像](docs/三日画像与记忆研究.md)。逐条核实后再交给新助手。 |
| 本地 Agent | 选择 Codex、Claude Code 的日志和项目说明。参见[来源与文件说明](docs/15-context.md)。 |
| 外部应用 | 根据授权选取消息、收藏和订单文件。参见[平台接入](docs/17-connect.md)、[抖音采集](docs/16-activity.md)和[不同上下文的分析方法](docs/18-context-questions.md)。 |

网页工作台接收你选择的文件，单个文件上限为 128 MB。Gemini 多分卷请查看 `python -m memoswitch import-takeout --help`。可以只留原文，也可以附上来源页、编译任务和已核验的 [Wiki 内容](docs/14-memory-migration.md)。生成编译任务不会调用模型。

## 下次从哪里接着收

用 Codex 取回 ChatGPT 历史时，沿用同一工作区，按[增量归档步骤](docs/chat-recovery.md)执行。核对清单和正文所有分页后才确认本轮截止时间。下次从这里接着收，中途失败或只取了几场时保留原进度。已有标准化记录可参考[时间窗口与重试](docs/13-time-windows.md)。

有些来源只提供快照或文件。导入成功只代表处理了这份输入，无法证明覆盖整个账号。默认没有定时任务。另见 [Codex 操作说明](skills/memoswitch/SKILL.md)和[命令行示例](docs/quickstart.md)。

## 隐私与卸载

原始归档和导出包没有加密，可能包含个人资料。请放在私有目录，避免提交到仓库或共享盘。授权连接器会访问对应平台，请先核对读取范围。停止本机进程后可移除项目目录。单独保存的个人归档会继续保留，由你决定是否删除。

## 许可

MemoSwitch 原创部分采用 [PolyForm Noncommercial 1.0.0](LICENSE)，商业使用需另行获得许可。原有 MIT 授权部分保留原条款，详见 [NOTICE](NOTICE)。本项目独立开发，与所支持的平台没有隶属关系。

## DeepSeek Harness

在插件页启用「自定义插件索引」，到「发现」添加[作者维护的 MemoSwitch 索引](https://woshidawenxi.github.io/MemoSwitch/dsh/index.json)。核对 Git 来源后安装。也可以运行 `dsh plugin --profile web add github:Woshidawenxi/MemoSwitch`，再重启该配置。

试着说「用 MemoSwitch 打开中文虚构示例」。需要 Python 3.11 或更高版本。处理真实对话时，指定本机导出包和插件外的私有目录。安装插件不会授予 ChatGPT 历史访问权。
