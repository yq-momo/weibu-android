---
name: "微步"
description: "日常行动的青瓷生活刊物"
colors:
  pine: "#146657"
  deep: "#114e45"
  water: "#356177"
  clay: "#a04529"
  sun: "#df7749"
  danger: "#a03532"
  paper: "#faf9f4"
  surface: "#fffefa"
  ink: "#1d332f"
  muted: "#586b67"
  mist: "#e3efe9"
  air: "#edf4ef"
  wash: "#e9f1f4"
  line: "#dce2db"
  rim: "#bdccc4"
typography:
  display:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "clamp(2rem, 9.8vw, 2.65rem)"
    fontWeight: 600
    lineHeight: 1.42
    letterSpacing: "0.025em"
  headline:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "1.875rem"
    fontWeight: 600
    lineHeight: 1.35
  title:
    fontFamily: "Weibu Song, Songti SC, Noto Serif CJK SC, STSong, serif"
    fontSize: "1.18rem"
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
  garden: "22px"
  composer: "22px"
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
    backgroundColor: "{colors.mist}"
    textColor: "{colors.pine}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    height: "56px"
  chip-reference:
    backgroundColor: "{colors.wash}"
    textColor: "{colors.water}"
    rounded: "{rounded.md}"
    padding: "0 0 0 12px"
    height: "42px"
  chip-action:
    backgroundColor: "{colors.mist}"
    textColor: "{colors.deep}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "6px 10px"
  input-composer:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.composer}"
    padding: "6px 6px 6px 13px"
  task-row:
    textColor: "{colors.ink}"
    padding: "15px 0"
  growth-garden:
    backgroundColor: "#e8f1e9"
    textColor: "{colors.deep}"
    rounded: "{rounded.garden}"
    padding: "18px 14px 15px"
  chat-fab:
    backgroundColor: "{colors.pine}"
    textColor: "white"
    rounded: "{rounded.circle}"
    size: "clamp(50px, 14vw, 56px)"
---

# Design System: 微步

## Overview

**Creative North Star: "日常行动的青瓷生活刊物"**

产品既定方向是轻松、清晰、文艺，并兼顾人文刊物的阅读感、自然生活气息与日常操作效率。微步保留今日、规划、生长三个主区域及其核心业务，设计系统描述界面的视觉表达。

本版设计选择以暖纸色底、瓷釉松绿、湖青时刻信息和少量暖橙事件标记呈现这一方向。宋体用于问候与分区标题，系统无衬线用于行动文字、日程和控件。海岸插画与叶片图联系生活气息和真实页面状态，列表留有呼吸感，并通过细线、浅色面和渐进展开承载结构。

**Key Characteristics:**
- 暖纸色留白，松绿突出当前行动，湖青承接时间和辅助事实。
- 宋体标题带来阅读感，系统无衬线让操作信息清楚易读。
- 待办保持开放列表，叶片呈现行动记录，导航、行动和交流入口始终清楚。

## Colors

暖纸、青绿、湖青与暖橙构成低饱和的生活色谱。颜色各司其职，少量暖色留给事件与提醒。

### Primary
- **瓷釉松绿**用于当前导航、可执行操作、完成态和行动进度。深松绿负责标题与高强调文本。

### Secondary
- **湖青与浅湖雾**用于日程时刻、事实元信息和引用标记，让时间及辅助内容与行动主色分层。

### Tertiary
- **陶土赭与暖橙**分别承接临近截止等上下文提示，以及现实日程、提醒和成长细节。状态红只用于错误或破坏性状态。

### Neutral
- **暖纸白与瓷白**用于主阅读底色、导航和面板表面。
- **松墨与灰绿**用于正文标题和次级说明。
- **浅瓷青、浅雾绿与浅湖雾**作为当前项、详情区域和引用对象的轻量底色。
- **纸边灰与青灰描边**用于行间分隔、输入描边和辅助引导。
- **白色**用于主要操作上的反差文字和确认符号。

### Named Rules
**The Role Color Rule.** 松绿用于当前行动与完成状态。湖青标记时间和补充事实，暖橙用于日程标记、提醒和成长细节。

## Typography

**Display Font:** Weibu Song（内嵌 Noto Serif SC 600，回退到系统宋体）
**Body Font:** 系统无衬线中文栈（按系统已有字体回退）
**Label/Mono Font:** 标签沿用正文无衬线，不另设等宽字体。

**Character:** 衬线为问候与章节带来刊物感。无衬线让任务标题、日程和控件保持清楚、直接。字重集中在常规与半粗，层级主要由字号、间距和颜色建立。

### Hierarchy
- **Display:** 页面问候使用衬线，问候标题随视口增长。
- **Headline:** 规划页主标题采用衬线并控制在单行阅读节奏。
- **Title:** 主要分区标题使用衬线，卡片、待办和操作标题保持无衬线。
- **Body:** 日程说明、行动名称和详情正文使用系统无衬线，根字号与行距以 frontmatter 为准。
- **Label:** 导航、时间和小型辅助信息使用无衬线及等宽数字，不强制全大写。

### Named Rules
**The Type Roles Rule.** 用宋体展示问候和分区标题。行动名、正文、时间与控件使用无衬线，让阅读感与辨认效率保持平衡。

## Layout

页面以居中的窄幅应用框承载移动优先内容，最大宽度为 680px，页面内边距随屏宽伸缩。主内容纵向滚动，底部三项导航固定在应用框内，交流入口独立悬浮。小于 360px 时压缩日程、周历和生长区的密度。日历矩阵保留横向滚动，桌面宽度仍维持阅读窄幅。列表使用开放行与细分隔线，展开详情后出现浅色分组面板。空数据区域留白并提供可执行入口。

## Elevation & Depth

系统以纸色、浅雾色和细描边做平面分层。阴影保持柔和，集中在底部抽屉、悬浮交流入口、成就提示和桌面应用框。它们用于把临时或可操作的层从阅读底面轻轻抬起，常驻待办仍保持平面。

### Shadow Vocabulary
- **底部抽屉**采用由上缘扩散的低对比投影，随模态面板出现。
- **交流入口**在圆形按钮下方使用轻柔投影，从固定导航附近分离出来。
- **成就提示**使用较宽的柔影呈现一次性反馈，不扩展到日常列表。
- **桌面应用框**在宽屏环境下使用低对比外缘阴影，界定窄幅应用。

### Named Rules
**The Soft Lift Rule.** 优先用纸面、浅色层次和细分隔建立深度。柔和阴影只提升底部面板、悬浮交流入口和短暂反馈。

## Shapes

常用按钮与小分组采用温和的小圆角。周历日期和花园使用更完整的圆角，底部面板的上角更大。完成勾选、导航图标底座和悬浮交流入口使用圆形或胶囊轮廓。聊天引用是浅色胶囊，消息气泡保留不对称角，避免所有内容都套用同一张卡片形状。

## Components

组件语气克制、清楚，先让触控区易辨认，再让内容通过细线、字重和颜色区分。

### Buttons
- **Shape:** 主要保存动作使用柔和中圆角，静默文字操作保持轻量、清晰。
- **Primary:** 松绿填色、白色文字，与浅底文字按钮形成主次。
- **Hover / Focus:** 悬停转为深松绿。键盘焦点使用湖青描边，触屏按下有轻微缩放。
- **Secondary / Ghost:** 文字按钮不加实体底色，仅在交互状态获得浅雾底色。

### Chips
- **Style:** 快捷表达使用浅瓷青底和深绿文字。已选引用使用浅湖雾底、湖青文字，并保留移除触点。
- **State:** 引用名称单行截断，便于窄屏多选对象时保持行内阅读。

### Cards / Containers
- **Corner Style:** 花园面板和底部抽屉采用不同层级的圆角。
- **Background:** 多数待办和日程保持纸色。花园、详情与对话帮助使用浅雾面。
- **Shadow Strategy:** 常驻内容依靠细线与色面。阴影只表示浮层、悬浮入口和短暂反馈。
- **Internal Padding:** 面板边距遵循页面内边距，小块内容采用紧凑留白。

### Inputs / Fields
- **Style:** 输入框采用瓷白底、青灰描边、胶囊形边角，文本域可纵向增高。
- **Focus:** 输入区域获得焦点时描边转为松绿，焦点状态由整个输入容器的描边变化承载。
- **Error / Disabled:** 校验错误使用状态红，不可用控件降低对比但仍保留标签。

### Navigation
- 底部固定三个等分入口，图标位于胶囊色底上方，活动项用松绿和较高字重表达。常态图标与标签使用灰绿，导航切换遵循短促、轻柔的位移淡入。

### Today Action Row
- 待办以开放式单行内容串接。左侧圆形触点负责完成或撤销，右侧显示行动名、准则和时长。完成后降为次级色并保留划线状态，行动单位之间以藤线和叶片进度建立联系。

### Growth Garden
- 七日图把真实完成的行动单元映成叶片。花园以浅雾绿作单独分组，日期、选择状态和当日记录同时可读。空白日不伪造叶片。

### Floating Chat Entry
- 交流入口固定于右下，独立于三项主导航。圆形松绿底和白色线性图标保持高辨识度，长按选择对象时切换为浅色选择态。

## Do's and Don'ts

### Do:
- Do 用松绿标出当前导航和主要行动，用湖青承载时间及辅助事实，用暖橙点出日程和成长提示。
- Do 让标题使用衬线、操作文字使用系统无衬线，并保留真实成长记录对应的叶片视觉。
- Do 用开放行、细分隔和浅色分组维持阅读节奏，圆角面板留给花园、引用和对话等需要成组的内容。
- Do 为触控动作保留清楚的焦点状态，并尊重减少动态效果偏好。

### Don't:
- Don't 把每条日程和每项待办都包成独立描边卡片。这会压缩页面呼吸感。
- Don't 让装饰叶片或插画替代真实完成记录，也不要让插画抢过行动文字。
- Don't 将暖橙扩展成大面积底色，或用它代替当前项的松绿识别。
