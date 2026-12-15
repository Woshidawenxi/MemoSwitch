# 对话归档 · 用 Codex 收回 ChatGPT 记录

## 采集顺序与接口

先确认本次账号、时间、点名范围和目标。由有权限的 Codex 宿主调用 list_threads，source=chatgpt、mode=history，分开列普通和归档会话，沿游标翻页。按会话 ID 去重。列表可能只给标题和摘要，只能预排。用 read_thread 抽样验证来源，再读双方公开内容。按这次接口返回，turnLimit=10，itemLimit=100，maxOutputCharsPerItem=20000，includeOutputs=true。逐页跟进 cursor 和 itemCursor；同一轮的分片先按原序拼好再交给打包器。达到上限、缺页、分支不明和读不到的范围写入缺口。不得把缺失的轮次按推断补写。

用户点名或星标先处理。其余先取有交付物或附件线索的，再取长对话，随后复查材料、用户纠正、终稿和复用线索，最后保留普通对话。两边都查图片、文件名、HTML、写作块、Prompt 和代码。单条 800 字符、累计 2000 字符或 10 条消息是篇幅线索。代码围栏、至少 150 字符且有 3 行代码特征的正文、至少 300 字符且含角色指令的 Prompt 分别判断。短片段仍保留。按正文复排，用信号解释排序。排序不能代替逐场覆盖。保留不同版本、原始提问、反馈和确认，助手建议须与本人表态分开。

## 每次用 Codex 取回 ChatGPT 原文

每个账号固定一个仓库外的私有 WORKSPACE。每轮新建一个私有批次目录存放以下输入和输出，始终使用同一工作区的绝对路径。首次读取允许范围内的历史，以后只取新建或有更新的会话。按本轮开始时固定的截止时间划分，包含两端，重复快照不重复计数。

~~~sh
python -m memoswitch capture window --workspace WORKSPACE --out interval.json
python -m memoswitch capture prioritize history.json archived.json --window interval.json --out order.json
python -m memoswitch capture pack page1.json page2.json --asset original.png --out batch.zip
python -m memoswitch capture sync --workspace WORKSPACE --plan order.json batch.zip --complete-window
python -m memoswitch recover --workspace WORKSPACE
~~~

第一步先于列举。由获准的宿主按返回的 start 和 end 列普通与归档历史，两份清单各自汇总所有页为数组，保留 id 和 updatedAt。列表不能按时间过滤时翻完可见列表，在本机筛选。只对 order.json 的 threads 逐场读取完整可见正文。更新时间不明的复查，截止时间之后更新的留给下次。每场独立打包，无原件省略 --asset。

同步时列出本轮所有包。只有授权范围完整、两份列表均翻完、全部正文与页码核对通过，才加 --complete-window。确认空窗口时省略包名。试读、仅点名抽取或列表不全时去掉确认参数。部分同步可重交同一批全部包。缺页、截断、失败时不推进，后来仍有新回复就重新定窗口。回执 cursor 是下次起点。附件缺口另外回补。旧版单次 recover --from-chatgpt 导入不更新游标。没有成功游标时不可根据文件修改时间猜测进度。

每次为一场会话打包。宿主只把本次工具明确交付、能读且名称匹配的原件用 --asset 逐个传入，无文件时省略。绝不根据聊天文字读取本机路径、凭据或外部地址。结构化内嵌图片可随包带回，文字中的代码和 HTML 在归档时提取。附件没有消息标识时单列核对，同名歧义、占位和仅有下载地址的继续保留缺口。优先从授权导出包补原件，最后才请用户回原消息拖入、上传或粘贴。核对文件内容再确认。分开报告已读和未读、正文提取、待核、已核、缺件、跳过和各自覆盖范围。

## 文件约定 / Capture format

Use one JSON object per ChatGPT thread, a list, or a threads.json file at the root of a ZIP with originals. This is the host's visible-message export format. Official ChatGPT exports have their own importer. Keep accounts in separate workspaces.

~~~json
{"threads":[{"id":"sample","title":"页面修改","kind":"chatgpt","source":"read_thread","pages":1,"warnings":[],"messages":[
  {"id":"u1","role":"user","time":null,"turn_id":"1","text":"保留这张图。","attachments":[{"id":"photo-01","name":"cover.png","kind":"image"}]},
  {"id":"a1","role":"assistant","time":null,"turn_id":"1","text":"[下载页面](sandbox:/mnt/data/home.html)","raw_flags":{"truncated":false}}
]}]}
~~~

原件由获准的宿主工具取得。尽量用唯一文件名。同名歧义、图片占位、失效链接均需核对。长文达到 800 字符时另存，较短内容仍保留在原文。代码围栏按片段保存。保存后检查正文缺口、引用与原件。分支关系以来源为准。

~~~sh
python -m memoswitch recover --from-chatgpt batch.zip
~~~

也可进入「对话归档」，选择「导入对话」中的 Codex 取回格式。按对话勾选导出。index.json 记录原文与产物的关联，review.json 列出截断消息、待补、待核验与跳过项。导出文件含原文，请勿直接公开。浏览器页面不会自动获取账号权限。
## 复核与增量

保留用户改过的名称、星标、摘录、低价值标注和版本选择。筛选看可复用资产、决策影响、迭代成熟度、原始材料和实践关联五类证据。即时行情、简单定义、重复运行通常靠后。助手说已完成不能证明已经上线。只将关键词作为排序提示。同一内容可复用存储，保留每次引用，近似版本不合并。分页响应缺少摘要之外的信息时，先读后判。

宿主另存列表翻页状态、最后游标与未读 ID。逐场比对创建时间、最早已读消息、截断与缺页，时间不明就留空。包内 coverage.json 记录输入页、消息和文件状态，不代表全账号覆盖。重跑用新批次名，比较来源编号与哈希；准备分享时另做脱敏副本。原文备份与现有手工记录仅供本人核对。
