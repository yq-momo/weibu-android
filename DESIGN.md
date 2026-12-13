---
name: "微步"
description: "微步的江岸、套色纸笺与行动路径"
colors:
  pine: "#086360"
  deep: "#10484f"
  water: "#315e72"
  clay: "#a34221"
  sun: "#e4652e"
  danger: "#9f342c"
  paper: "#fbf8f0"
  surface: "#fffdf7"
  ink: "#143342"
  muted: "#51666c"
  mist: "#d9ede3"
  air: "#edf2e9"
  wash: "#e5eef1"
  line: "#daded2"
  rim: "#aec3b9"
typography:
  display:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "min(9vw, 2.2rem)"
    fontWeight: 600
    lineHeight: 1.23
    letterSpacing: "0.025em"
  headline:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "2rem"
    fontWeight: 600
    lineHeight: 1.35
  title:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "1.36rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "0.035em"
  body:
    fontFamily: '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "0.04em"
rounded:
  sm: "6px"
  md: "12px"
  lg: "16px"
  control: "14px"
  pill: "18px"
  letter: "2px"
  entry: "28px"
  composer: "27px"
  sheet: "24px"
  circle: "50%"
spacing:
  page-gutter: "clamp(17px, 5.6vw, 30px)"
  touch-target: "44px"
components:
  button-primary:
    backgroundColor: "{colors.pine}"
    textColor: "white"
    rounded: "{rounded.control}"
    padding: "0 15px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.deep}"
  button-quiet:
    textColor: "{colors.pine}"
    padding: "0 12px"
    height: "44px"
  navigation-active:
    textColor: "{colors.pine}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    height: "56px"
  chip-reference:
    backgroundColor: "#e8f0ec"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 0 0 10px"
    height: "44px"
  chip-action:
    textColor: "{colors.water}"
    rounded: "{rounded.md}"
    padding: "6px 5px"
    height: "44px"
  input-composer:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.composer}"
    padding: "5px 5px 5px 15px"
  task-row:
    textColor: "{colors.ink}"
    padding: "13.5px 0 14.5px"
  growth-water:
    backgroundColor: "#042f4e"
    textColor: "#fffae8"
  chat-entry:
    backgroundColor: "#e1f0e7"
    textColor: "{colors.deep}"
    rounded: "{rounded.entry}"
    height: "46px"
  goal-seal:
    textColor: "#a3391c"
    rounded: "{rounded.letter}"
  letter:
    backgroundColor: "#fcf7e9"
    textColor: "{colors.ink}"
    rounded: "{rounded.letter}"
  review:
    backgroundColor: "{colors.air}"
    textColor: "{colors.ink}"
---

# 微步的江岸与纸笺

## 方向

把一段真实的时间交还给人。

微步受托安排日常，人可以顺着今天的路走，也能随时改主意。下面记录这版候选的设计判断。[产品规则](design/product/README.md) 单独维护。

- 第一次看见开阔的江面。等有了安排，问候、日期和短日程写在岸边，水色逐渐退入纸面。
- 一组行动完成，水上多一条船。基本目标达成，印记和小笺就出现。继续走，留下另外的收获。
- 翻看七天时，能从水面、收藏或一句话里，认出做过的事。回看由人发起，哪里理解得不准，可以直接指出来。

## 颜色与文字

暖纸承载正文，墨蓝用于行动名称。青绿标出当前一步和可执行的操作，湖青用于时刻和事实，柿色留给印记、时间点和少量日程标记。红色提示错误与风险。每个状态同时有形状、文字或明确的位置。遮住画里的光，进度仍然读得出。

问候、分区、笺上的日期用宋体。随包的 [Noto Serif SC 600 子集](frontend/assets/README.md) 只负责固定标题。行动名称、聊天、认知与操作使用系统无衬线。相邻时刻和分钟数用等宽数字，缺时长就留空。位置比空格更能对齐数字。

## 构图与操作

以 680 px 为主栏上限。左右页边距随屏宽变化。相邻行复用名称、预计时间和展开箭头的对齐线。给触控区留出 44 px 左右的宽高，看得见的图形可以更小。正文优先换行，窄屏可把时长移到下一行。大字和窄屏需要分别在浏览器、系统 WebView 检查。

底部三项导航与有名称的交流入口并排。选中态由图标、字重和色彩共同表示。长按交流入口能选择对象，普通点按进入聊天，聊天中也有明确的引用入口。抽屉保留标题和关闭键，纸笺另有固定的前后翻页和回看操作。导航、键盘、系统安全区都计入可视高度。

### 今日

只有一两条短日程且没有地点和备注时，日程随日期排入江岸左侧。长标题或更多内容独占下方通栏。问候和水面随业务时区更新。无行动也无日程时，风景可以占据更大面积。

推荐的下一项用双圈和稍重的字。左侧圆点管完成，正文与箭头管展开。确认写入后才划去行动。基本目标计整组，额外行动保留独立反馈。达标后的小笺可直接翻看。展开后能看标准、备注和所属事项。进入进展时保留来源行动的落点。

### 规划

日历上的时间尺表示现实约束。列表左侧留给顺序，任务正文沿用今日的层级。提起一组时相邻行动为它让位，释放后对齐落点。只能在同一区域调序。改目标另行预览与确认，已开始的组保留原有归属。

全局矩阵对齐日期和事项。事项多时保留固定日期列、随滚动移动的列头与可见范围。近期行动和远期方向分段。未定待办放在有索引的纸页上，待安排和待推进分别给出下一步。

### 生长与一日笺

七列水面一列一天，日期、船和被选中的水光在一起。小笺的风景随日期和真实勾选分钟重绘。拨回早晨，水上看到当时的船，下面仍可读整日的记录。缺少时间时保留事实，空白日保留风景。

先呈现一枚已获得的纪念物。翻到背面看日期，再沿着那一天回到小笺。全部收藏只展示已获得的部分。接下来用真实的一步或选中的日期发起只读复盘。再往下读微步记住的一句话，查看它的出处、用途和纠正入口。留给展开区的是更多记录和其他选择。

### 交流

燕子衔接回看与交流。引用附带对象类型，点名称展开，点旁边的按钮移除。输入区随文字和键盘调整。消息保存、排队、处理中、待确认、已写入和未修改各有自己的文字。只有业务回执可以证明结果。

提案对齐旧值和拟议值。跨日时把日期和是否计入基本目标分开写。批量提案逐条保留原始详情，确认操作针对整批。短屏先给提案留空间。失败时保留可核对的内容和重试路径。

## 纸面、层次和动态

常驻内容用留白、对齐和少量细线分组。投影标出暂时离开平面的物件，如提起的行动、翻看的纸笺和悬于背景上的输入面板。小笺边缘近直角，输入框和交流入口更圆润。

勾选先落笔，整组完成后纸船才向水面移动。轻触水面会有涟漪。读者可以随时继续操作。系统要求减少动态时直接呈现最终状态，保留时间、正文、印记、按键和焦点。

## 检查方法

- 临时隐藏场景，检查视线能否沿行动、时间与展开入口移动。
- 同时试先做自选、完成基本目标、再做一步、后来新增自选、主动撤销。不能通过拆小行动增加船数。
- 在空白日、一日多组、长标题、同一分钟、没有可靠时间和记录过期时检查页面。未知时间不能补成看似精确的时刻。
- 让小屏、放大字号、横屏和键盘参与检查。交互录屏、界面截图和数据库结果分别说明不同事实。
