---
name: "微步"
description: "微步的江岸、宣纸与素绡"
colors:
  pine: "#3b6850"
  deep: "#52483b"
  water: "#2e5563"
  clay: "#ad3524"
  sun: "#c74b2c"
  danger: "#992f24"
  paper: "#f3ede0"
  surface: "#faf5ea"
  ink: "#1f1b16"
  muted: "#6b5f50"
  mist: "#e1e8d7"
  air: "#f1e6d2"
  wash: "#e4e9e5"
  line: "#dacbb3"
  rim: "#b7a17e"
typography:
  display:
    fontFamily: "ChillHuoFangSong ConBold, Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "min(9vw, 2.2rem)"
    fontWeight: 600
    lineHeight: 1.23
    letterSpacing: "0.025em"
  headline:
    fontFamily: "ChillHuoFangSong ConBold, Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "2rem"
    fontWeight: 600
    lineHeight: 1.35
  title:
    fontFamily: "ChillHuoFangSong ConBold, Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "1.36rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "0.035em"
  body:
    fontFamily: '"Dinglie Song", -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: '"Dinglie Song", -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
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
    backgroundColor: "{colors.clay}"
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

- 第一眼看江面，第二眼就能动手。日程留在规划，天光传递时段，纸船的折线和颜色表达基本目标进度。
- 一组行动完成，纸船亮起。基本目标达成，印记与小笺出现。再完成一组可选行动，江上多一条带星光的船。
- 翻看七天时，能从水面、收藏或一句话里，认出做过的事。回看由人发起，哪里理解得不准，可以直接指出来。

## 颜色与文字

日常页面用暖杏宣纸与松烟墨，朱砂标出主操作、当前一步和选中项，竹青标出完成，湖青用于时刻和事实。AI 聊天层日间以 `#F9F4DC` 为素绡底色，叠加经纬织纹和柔光，玄青墨用于正文，靛青标出主操作，绛梅用于提醒。每个状态同时有形状、文字或明确的位置。遮住画里的光，进度仍然读得出。

页面与分区标题、行动名称、日程名称和笺上的日期使用寒蝉活仿宋 ConBold。日程的起止时间也使用寒蝉活仿宋，使数字和连接号保持在同一基线上。正文、聊天消息、控件标签与输入文字使用鼎猎宋刻体。两款[字体](frontend/assets/README.md)均离线内嵌，缺少的字形自动回退。

## 构图与操作

以 680 px 为主栏上限。左右页边距随屏宽变化。相邻行复用名称、预计时间和展开箭头的对齐线。给触控区留出 44 px 左右的宽高，看得见的图形可以更小。正文优先换行，窄屏可把时长移到下一行。大字和窄屏需要分别在浏览器、系统 WebView 检查。

底部信封有独立的触摸范围，不遮挡操作。轻点或上滑进入交流，长按或按 Shift+Enter 跨页选取对象，在聊天中也能选择。策略相同的入口只留一处。可选对象有空心圈，已选对象有勾和浅色底。底栏列出引用，切换页面不会丢失。抽屉保留标题和关闭键，纸笺另有固定的前后翻页和回看操作。导航、键盘、系统安全区都计入可视高度。

### 今日

江面随业务时区换光。取消固定问候、日期、日程和遮住画面的渐变。水纹在纸边留白。事少时多看一点风景，排得满时给行动多留地方。窄横屏让两者并排。轻触小船可以找到相应的一组行动。

推荐的下一项用双圈和稍重的字。左侧圆点管完成，正文与箭头管展开。确认写入后才划去行动。基本目标按整组计算，水面可见时不重复排数字。行动滚上去后，页眉收拢成一行小船。达标后可以翻开一日笺，波纹之下是可选行动。

独立行动可以只有标题。时长可直接点，展开后可单改标题、标准和备注。没有填的字段用简短的添加入口，整条编辑仍保留。确有同一事项的其他进展时，事项名和「进展」组成一个触点。进入时间轴时标出来源行动。

### 规划

左右滑动周历，按日期跳转。少量日程只保留时间和内容，繁忙或重叠时才出现时间尺。朱色标记重叠，首尾相接不算冲突。列表左侧留给顺序，任务正文沿用今日的层级。可直接拖序号，也可按住正文片刻再拖。鼠标或笔可直接提起。相邻行动为落点让位，释放后对齐落点。只能在同一区域调序。改目标另行预览与确认，已开始的组保留原有归属。

全局矩阵对齐日期和事项。独立行动共用末列，列内没有表示隶属关系的线，也不提供虚构的事项引用。事项多时保留固定日期列、随滚动移动的列头与可见范围。折角标识可展开的具体行动，淡墨沿真实日期铺开。同一事项的相同方向只跨相邻日期，断开处留白。横向看多列时，同格过多的普通行动可叠放，保留完成、优先和有行动截止的记录。点击列头进入事项历史，点日期进入日历。未定待办分两封收好，能直接安排的行动可排期，等反馈的事项保留问题，暂放的事项可读原因并主动恢复。

### 生长与一日笺

江岸的天空、水色、日月和灯影沿业务时区的钟表与季节推移，不采集位置。生长页上方可以拂柳、逗船、点水。下方一列一天，轻点日期读小笺，沿日期划动翻过七天。翻到旧的一周，远岸移位，天色仍是此刻的天色。

小笺有自己的时间。基本目标达成时刻有可靠记录时，先停在那一分钟。继续做完的事也留在当天。拨到更晚的记录，看后来的小船入水。点印记可以回到达成时刻。未能确定顺序时不给出推算的时间轴，空白日只留山水。

先呈现一枚已获得的纪念物，轻触或横划看背面和依据，点日期回看那一天。有多枚时可沿下方已得收藏挑选。再往下，燕子衔来一个问题，可以用真实的一步或选中的日期发起只读复盘。沿芦苇和水光读到微步记住的一句话，查看它的出处、用途和纠正入口。更新日期放在读完一句话之后。

### 交流

信封合起时能看见朱印，手指上滑才露出一角江岸，天色取自这一刻的江面。拉到一半收回时信封合拢。读者只习惯轻点也能打开聊天。燕子衔接日常记录、回看与交流。引用展示对象类型，日期有意义时带上日期。点名称展开，点旁边的按钮移除。取消选择后回到原稿，确认后才更新引用。输入区随文字和键盘调整。消息保存、排队、处理中、待确认、已写入和未修改各有自己的文字。只有业务回执可以证明结果。

左上标题可以翻看历史，书写图标另起话题。读帮助和查看待发附件时让阅读页接替聊天正文，返回原阅读位置。已发送的附件把位置留给原话，标出类型、名称和大小。

提案对齐旧值和拟议值。跨日时把日期和是否计入基本目标分开写。批量提案逐条保留原始详情，确认操作针对整批。短屏先给提案留空间。失败时保留可核对的内容和重试路径。

## 纸面、层次和动态

[宣纸](frontend/styles/xuan.css)按薄宣按钮、生宣卡片、熟宣输入框、夹宣弹层分四档。文字沿散向纸纤维透出底色，标题边缘轻洇，正文保留笔锋，时间和小字只留细微颗粒。输入文字以轻微透纸保留光标与选区。高对比度和减少透明效果时关闭着墨纹理。任务线在同一张纸上延续。河景与一日笺的绘制仍由业务时间驱动。

[素绡](frontend/styles/silk.css)只在聊天层内使用。标题、消息正文、输入文字与按钮标签使用同频的织纹墨。日间在纱线凸起处透出浅布，夜间让白色颜料落在纱线凸起处，凹处透出深蓝。仅大标题沿纤维微晕，正文保留清晰字形。对话正文直接落在素绡上，用户消息右侧晕开青碧，AI 回复左侧晕开花青。浓墨与散点留在外沿，正文下只铺淡墨。操作确认卡保留九切片裁边。离开聊天选取引用或打开设置时回到宣纸。系统深色模式分别切换为烛夜宣纸和夜月玄纱。

聊天操作按钮和输入栏直接在底布上画圆角线框。左下和右上两段圆弧用 `#1a94bc`，日间不透明度为 68%，夜间为 72%，在切点前渐变到边线颜色。静止时日间用极淡的灰线，夜间用接近布底的深蓝色 `#2b404e`，细看可见。保持布纹连续，去掉按钮底色、投影和局部模糊。按压时轻微变暗，输入栏聚焦时加粗线框并提高对比度。

切换页面时底栏留在原处。只让上一页的影像离场，新页的日期和拖动把手可以立即操作。旧版 WebView 用短距离滑入。新的操作可以打断转场。

勾选先落笔，整组完成后纸船才向水面移动。今日的风景只作陪伴，点有对应关系的小船可定位行动。生长的水面才会随触碰荡开涟漪。读者可以随时继续操作。系统要求减少动态时直接呈现最终状态，保留时间、正文、印记、按键和焦点。

## 检查方法

- 临时隐藏场景，检查视线能否沿行动、时间与展开入口移动。
- 同时试先做自选、完成基本目标、再做一步、后来新增自选、主动撤销。不能通过拆小行动增加船数。
- 在空白日、只有一件小事、八个单元、同名事项、长标题、同一分钟、没有可靠时间和记录过期时检查页面。未知时间不能补成看似精确的时刻。
- 让小屏、放大字号、横屏和键盘参与检查。交互录屏、界面截图和数据库结果分别说明不同事实。
