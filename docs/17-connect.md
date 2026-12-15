# Connect · 从自己的记录中查找偏好线索

先选择一个平台、一个账号及有权读取的范围。一次只处理一项。工作台的「外部应用记录」可以选择文件或复制对应说明。需要登录的步骤在平台或官方工具里完成。不要把令牌、登录码、企业密钥交给助手。直连适配经过模拟响应测试，未使用真实账号验证。

## 平台与数据范围

| 来源 | 本版可用路径 | 能说明什么与不能说明什么 |
| --- | --- | --- |
| [飞书](https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/message/list) | 指定群聊、单聊或话题，授权分页 | 普通会话按时间接续，话题重新遍历。仅本人可归属的明确表达进入核对页。 |
| [钉钉](https://gitee.com/DingTalk-Real-AI/dingtalk-workspace-cli/blob/main/skills/mono/references/products/chat.md) | 用官方 dws 分页读取指定群或单聊，也接受消息文件 | 按消息创建时间向前回查。同秒边界停滞时保留原进度。不能据群体讨论推断个人选择。 |
| [企业微信](https://developer.work.weixin.qq.com/document/path/91774) | 仅导入组织许可并已解密的会话存档 | 使用发送人标识匹配本人。缺少许可或只有密文就停止。 |
| [抖音](16-activity.md) | 官方 CLI 收藏和已取得的点赞文件 | 区分收藏和点赞。列表可能过滤，不能代表账号总量。 |
| [小红书](https://open.xiaohongshu.com/) | 授权文件中的笔记、收藏和点赞行为 | 识别正文标签，保留一个主标签。未核实个人收藏直读接口。 |
| [美团](https://developer.waimai.meituan.com/) | 本人取得的脱敏订单明细 | 分开看菜品、品类、退款。商家订单接口不作为个人历史入口。 |
| [京东](https://help.jd.com/user/issue/164-4504.html) | 可先在「我的 → 账户设置 → 隐私设置 → 个人信息下载」申请副本，选择实际取得的字段 | 按 SKU 和订单状态整理。副本是否包含商品级记录取决于实际返回。 |
| [哔哩哔哩](https://openhome.bilibili.com/doc) | 文件中的观看和收藏记录 | 播放仅是接触过某个内容。 |
| 淘宝 | 已有脱敏订单文件 | 商品与售后分开，不推定是自用。 |
| [GitHub](https://docs.github.com/en/rest/activity/starring#list-repositories-starred-by-the-authenticated-user) | 只保留本人标星的公开仓库名称、编号、语言和时间 | 技术关注不代表使用或擅长。 |
| [YouTube](https://developers.google.com/youtube/data/reference/rest/v3/videos/list) | 授权读取本人点赞视频的编号、标题及频道 | 只查可见快照，接口至多返回 1,000 条。视频发布时间不等于点赞时间。 |

未核实个人历史直读权限的平台，仅使用用户主动取得且允许处理的文件。平台入口和字段可能调整，先用小范围样本确认。

## 执行

需要 Python 3.11+。下列 VAULT 用仓库与插件外的本机私有目录，ALIAS 用稳定别名。每个账号分开，令牌由本机安全注入。存储未加密。除已说明的公开仓库过滤外，输入原件可能包含私人信息。只选需要的数据，先删除收货信息、电话、备注和无关对话。不要上传整个目录。

先看时间与范围。把对应 collect 命令中的 collect 换成 window，保留来源、别名、会话和 --live 等选择，去掉文件参数。首次会从接口可见范围开始，确认后再 collect。指定会话的 --chat 本身就会发起读取。只执行选定的一行。

```sh
python -m memoswitch context window VAULT --source feishu --account ALIAS --chat CHAT
python -m memoswitch context collect VAULT --source feishu --account ALIAS --chat CHAT --me SELF
python -m memoswitch context collect VAULT --source dingtalk --account ALIAS --kind group --chat GROUP --me SELF
python -m memoswitch context collect VAULT --source dingtalk --account ALIAS --kind user --chat PEER --me SELF
python -m memoswitch context collect VAULT --source github --account ALIAS --live
python -m memoswitch context collect VAULT --source youtube --account ALIAS --live
python -m memoswitch context collect VAULT --source wecom --account ALIAS --me SELF --files FILE
python -m memoswitch context collect VAULT --source rednote --account ALIAS --files FILE
```

- 飞书用已获准的 MEMOSWITCH_FEISHU_TOKEN 和会话 ID。话题加 --kind thread，提供话题 ID。钉钉使用已授权的 dws，先核对本机时区和 dws chat message list --help。群用 openConversationId，单聊用对方 userId。SELF 必须与实际发送人标识类型一致。换账号、范围或更正身份时使用新目录重新核对。
- GitHub 使用 MEMOSWITCH_GITHUB_TOKEN。YouTube 使用本人授权的 MEMOSWITCH_YOUTUBE_TOKEN，申请只读权限。两者回查可见快照，按已有记录去重。历史观察可能保留已取消的项目，不能当作当前完整清单。未设置自动刷新、云端分析或永久同步。
- 普通会话的增量依据上次成功枚举时固定的上界，重叠两秒。失败时已落盘的页可留作复查，下一次仍从上次成功位置开始。旧消息编辑、撤回、迟到消息及未授权分支可能漏掉。话题与快照来源每次重新遍历。文件模式只记录上次成功处理时间。
- 文件适配支持 UTF-8 JSON、JSONL 和带表头的 UTF-8 或 GB18030 CSV。把 rednote 换成 meituan、jd、taobao、bilibili、douyin 等。按需映射列名，行为至少包含「动作、对象」，可附「时间、标签、ID」。小红书支持 noteCard、noteId、笔记标题与收藏记录。订单可用「订单号、订单状态、商品名称、品类、下单时间」或 products、skuList、foods 明细。企微支持 chatdata、msgid、from、roomid、msgtime、text.content。字段缺失要报告，不能假定任意平台的原始压缩包都能导入。
- 工作台的普通文件导入用于查看和归档。需要生成以下偏好核对页时，使用同一 VAULT 执行命令行采集，再执行 preferences。不要混用不相干的目录。

## 本地核对

```sh
python -m memoswitch context preferences VAULT --source rednote --account ALIAS
```

将 rednote 替换成已采集的来源。打开命令返回的 review.html 搜索分组、查看证据和同类占比。review.json 包含本地记录映射。本人陈述仅匹配少量明确中文句式，问句、引述和无法确认发言者的内容默认不推断。消费、取消、退款、曝光各自计数，单条记录不认定为长期偏好。占比分母为同一种行为中可分析的去重记录数。数字不能跨平台相加。未覆盖的语言、无法识别的导出结构、重复代买和过期偏好需人工判断。

### 可交给本机助手的核对要求

只读我指定的来源和范围，先确认该平台的权限。把每项发现写成「场景、候选偏好、依据、反例、其他解释、待确认的问题」。区分亲口说明、重复行为与一次性选择。重要结论注明独立事件数、分母、时间跨度和可回查的本机证据号。同一次订单或同一条消息重复出现只算一次。检查取消、退款、替人选购、用途变化、曝光偏差和近期纠正。没有证据就写未知。不要推断敏感身份、健康、财务和私人关系，不分析同事，不自动写入长期记忆。未经本人另行许可，不向外部服务传输任何材料。

可以只保留自然语言原文。需要进一步分析时，按[不同上下文的提问与证据核对方法](18-context-questions.md)选择问题，单独交本人审阅。
