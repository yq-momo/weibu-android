# 字体、插画与材质

用户提供的《宣纸》和《素绡》HTML 规范中的画布纹理已预先导出为 WebP。日间与夜间分别使用 `-day`、`-night`。每种图片的来源、参数和透明度见同名 JSON。设计规范中的脚本不会随应用分发或运行。

| 纹理 | 使用方式 |
|---|---|
| `xuan` | 320px 宣纸，合成细纹、纸浆云与帘纹 |
| `xuan-ink` | 288px 透明度纹理平铺至 112 CSS px。用不规则短纤维和细颗粒模拟纸面吃墨，标题、正文与小字分档控制透纸量 |
| `silk` | 480px 平铺至 240 CSS px，交织经纬、竹节与褶皱 |
| `fray` | 2 倍图，32 像素九切片，向外伸出 8 CSS px |
| `ink` | 240px 平铺至 120 CSS px，与织纹同频的标题墨色 |
| `bleed-tide`、`bleed-mist` | 对话两侧的透明水墨遮罩，由七层带噪声的水痕和散点叠成，日夜共用，颜色由 CSS 指定 |

这组资源随应用离线提供。浏览器与 Android 使用同一份素材，运行时无需访问字体或图片服务。[页面组装器](../../modules/page_assets.py) 只按清单中的引用内嵌 WebP 和字体。

| 文件 | 用途 |
|---|---|
| `coast.webp` | 同一渡口的日间、傍晚和夜间三帧。由业务时区选择 |
| `river-wash.webp` | 今日江面下沿共用的透明度遮罩，以七层水痕让江水逐渐透出下方宣纸 |
| `night.webp` | 生长页七天共用的暮江。水面的船和日期独立排版 |
| `folds.webp` | 四种透光纸船。行动单元 ID 决定纸色，画面中的位置仅作构图 |
| `map.webp` | 规划页的折叠地图 |
| `swallow.webp` | 全局交流入口、回看与反思、对话开场和标题的信使 |
| `medals.webp` | 四组成就的 17 个等级与中性幼芽，图案位置见 [medals.js](../views/medals.js) |
| `chillhuofangsong-conbold.woff2` | 寒蝉活仿宋 ConBold，页面标题、任务标题、日程起止时间 |
| `dingliesong-20241217.woff2` | 鼎猎宋刻体，正文、按钮、输入框和聊天消息 |
| `noto-serif-sc-600.ttf` | Noto Serif SC 600 中文子集，标题缺字时回退 |

保留的[江岸试稿](../../design/studies/margin.webp)已经移入设计资料。它与来源记录一起存档，不随应用分发。

插画为本项目生成。每个 WebP 旁的同名 `.json` 记录生成提示与时间，便于追溯。更换插画时同步记录来源，并检查透明边缘在背景色和窄屏裁切下的效果。

一日笺由 [print.js](../views/print.js) 在本地 Canvas 绘制。日期决定地貌，勾选时间决定天光。缺失时间时采用固定配色。绘图无需位置、天气、姓名和行动文本。船与文字由 [letter.js](../views/letter.js) 单独排版。

桌面图案用折叶和太阳构成。旧版、适配图标的前景和单色版分别放在 [Android 矢量目录](../../android/app/src/main/res/drawable/) 的三个 `ic_leaf` 资源中，沿用原资源名。单色版与网页 [crossing 图标](../ui/icons.js) 也用于本地数据加载。检查桌面蒙版时保留叶脉的透明切口。

两款主字体由用户提供。用 fontTools 将 `ChillHuoFangSong-ConBold.otf` 和 `dingliesongtypeface20241217.ttf` 压缩为 WOFF2，完整保留字符映射与名称表。应用离线内嵌字体，缺少的字形由系统字体补齐。

寒蝉活仿宋 © 2024 ChillType，保留字体名称 ChillHuoFangSong，采用 [SIL Open Font License 1.1](OFL.txt)。鼎猎宋刻体的版权信息为 `CopyrightreservedbyMiaoKeming`，原文件未列出再分发许可。回退字体 [Noto Serif SC](https://fonts.google.com/specimen/Noto+Serif+SC) 采用同一份 OFL 1.1 许可。

修改素材后运行 `python prepare_android.py` 并用 `python prepare_android.py --check` 核对生成页面。请勿直接编辑 Android 镜像。
