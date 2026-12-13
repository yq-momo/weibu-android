# 字体与插画

这组资源随应用离线提供。浏览器与 Android 使用同一份素材，运行时无需访问字体或图片服务。[页面组装器](../../modules/page_assets.py) 只按清单中的引用内嵌 WebP 和字体。

| 文件 | 用途 |
|---|---|
| `coast.webp` 和 `night.webp` | 今日页的白天与夜间问候 |
| `map.webp` | 规划页的折叠地图 |
| `swallow.webp` | 对话为空时的信使 |
| `medals.webp` | 四组成就的 17 个等级与中性幼芽，图案位置见 [medals.js](../views/medals.js) |
| `noto-serif-sc-600.ttf` | 固定标题用的 Noto Serif SC 600 中文子集 |

插画为本项目生成。每个 WebP 旁的同名 `.json` 记录生成提示与时间，便于追溯。更换插画时同步记录来源，并检查透明边缘在背景色和窄屏裁切下的效果。叶片与七日图使用 SVG，以便根据行动数据改变。

字体取自 [Google Fonts 的 Noto Serif SC](https://fonts.google.com/specimen/Noto+Serif+SC)，采用 [SIL Open Font License 1.1](OFL.txt)。子集由字体服务的 `text` 参数提供。新增固定标题时检查字形覆盖。用户输入、操作控件及可变正文保留系统字体回退。

修改素材后运行 `python prepare_android.py` 并用 `python prepare_android.py --check` 核对生成页面。请勿直接编辑 Android 镜像。
