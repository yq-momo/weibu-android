# 字体与插画

这组资源随应用离线提供。浏览器与 Android 使用同一份素材，运行时无需访问字体或图片服务。[页面组装器](../../modules/page_assets.py) 只按清单中的引用内嵌 WebP 和字体。

| 文件 | 用途 |
|---|---|
| `coast.webp` | 同一渡口的日间、傍晚和夜间三帧。由业务时区选择 |
| `night.webp` | 生长页七天共用的暮江。水面的船和日期独立排版 |
| `folds.webp` | 四种透光纸船。行动单元 ID 决定纸色，画面中的位置仅作构图 |
| `map.webp` | 规划页的折叠地图 |
| `swallow.webp` | 全局交流入口、回看与反思、对话开场和标题的信使 |
| `medals.webp` | 四组成就的 17 个等级与中性幼芽，图案位置见 [medals.js](../views/medals.js) |
| `noto-serif-sc-600.ttf` | 固定标题用的 Noto Serif SC 600 中文子集 |

保留的[江岸试稿](../../design/studies/margin.webp)已经移入设计资料。它与来源记录一起存档，不随应用分发。

插画为本项目生成。每个 WebP 旁的同名 `.json` 记录生成提示与时间，便于追溯。更换插画时同步记录来源，并检查透明边缘在背景色和窄屏裁切下的效果。

一日笺由 [print.js](../views/print.js) 在本地 Canvas 绘制。日期决定地貌，勾选时间决定天光。缺失时间时采用固定配色。绘图无需位置、天气、姓名和行动文本。船与文字由 [letter.js](../views/letter.js) 单独排版。

桌面图案用折叶和太阳构成。旧版、适配图标的前景和单色版分别放在 [Android 矢量目录](../../android/app/src/main/res/drawable/) 的三个 `ic_leaf` 资源中，沿用原资源名。单色版与网页 [crossing 图标](../ui/icons.js) 也用于本地数据加载。检查桌面蒙版时保留叶脉的透明切口。

标题使用 [Noto Serif SC](https://fonts.google.com/specimen/Noto+Serif+SC)，采用 [SIL Open Font License 1.1](OFL.txt)。用 fontTools 从本机 Noto Serif SC 可变字体抽取固定文案的字形并固定为 600 字重。新增固定标题时检查字形覆盖。用户输入、操作控件及可变正文保留系统字体回退。

修改素材后运行 `python prepare_android.py` 并用 `python prepare_android.py --check` 核对生成页面。请勿直接编辑 Android 镜像。
