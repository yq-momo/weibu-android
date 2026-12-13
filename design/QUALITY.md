# 持续质量与交付

产品负责人从[体验与验收](PRODUCT_ACCEPTANCE.md)进入。研发 AI 从这里选动作。先读[已确认的产品规则](product/README.md)，把本轮推断、未确认取舍和实际观察分开写。避免把旧截图、模型自述或单个测试的实现细节变成产品规则。

## 开发中

仓库根目录使用 Python 3.13、Git 和系统时区数据（Windows 可安装 `tzdata==2025.2`）。浏览器环境见[开发与验收](DEV_PREVIEW.md#本地-web-开发和自动化验收)。不能用 `-O` 跑验收。

```sh
python tools/quality.py plan --paths frontend/views/permissions.js
python tools/quality.py quick --base origin/main
python tools/quality.py quick --base HEAD --extra browser_week
```

- `plan` 支持假想路径。`quick` 按指定基线的共同祖先、当前提交、暂存、未暂存及非忽略的新文件计算并集。叠加候选时用实际基线提交代替 `origin/main`。`HEAD` 仅适合观察尚未提交的编辑。
- [选测规则](../tools/quality_plan.py)合并风险场景、直接导入、测试自身与镜像来源。未知或空差异扩大检查。`--extra` 可重复，不能删掉程序选中的检查。回归编号只帮助定位。选测结果不用于发包。
- 页面、Python 或渠道变动先核对源码，再运行 `python prepare_android.py`，检查生成文件差异。校验发现多余镜像时人工查明来源，工具不会擅删。
- AI 看本次改动的影响面、`REVIEW` 提示和可能漏掉的操作。跨入口修改要追加一个有相反预期的场景，观察持久状态。无法确定的新产品判断交给用户。

## 干净候选

```sh
python tools/quality.py full --out preview-evidence/run1
python tools/quality.py verify --out preview-evidence/run1
python tools/delivery.py build --proof preview-evidence/run1 --out preview-evidence/apps1
python tools/delivery.py verify --proof preview-evidence/run1 --out preview-evidence/apps1
```

每轮使用新目录。APK 需要 JDK 17、Gradle 8.9、Android SDK 35、build-tools 35.0.0 和相同的 Python 3.13。`--offline` 只控制 Gradle 依赖解析，Chaquopy 的 Python 包仍需本地缓存或可用的包源。默认交付 `preview` 与 `candidate`，调试版可另加 `--variants preview candidate debug`。禁止带入个人数据、正式密钥或发布签名。

| 层次 | 可检查的事实 | 关键入口 |
|---|---|---|
| 准备 | 种子、镜像、静态依赖、回归路径、知识导航 | [health](../tools/health.py)、[prepare_android](../prepare_android.py) |
| 局部与协作 | 逐项结果、跨层契约、版本、并发、事务与恢复 | [单测执行器](../tests/quality_units.py)、[案例库](../tests/REGRESSIONS.md) |
| 页面与服务 | 390×844、320×640 真实 HTTP、SQLite、各 `browser_*.py` 的检查点、A01–A12 故障 | [验收脚本](../tests/preview_acceptance.py)、[证据复核](../tools/evidence.py) |
| 成品 | 提交、树、报告摘要、APK 签名和指纹、包名、架构、资源与 Python 字节码 | [交付命令](../tools/delivery.py)、[APK 检查](../tools/apk.py) |
| 主线 | GitHub 实际结论、同一次 push 轮次、主线是否前移 | [主线门禁](../tools/main_gate.py)、[主线构建](../.github/workflows/android.yml) |

`full` 不接收选测参数。先查 `summary.md`，再按阶段看日志、`units.json`、`health.json`、截图和 Trace。`report.json` 记录 Git 身份、执行平台、阶段耗时和逐文件 SHA-256。只有 Windows 的 POSIX 锁测试允许精确跳过，Linux 不允许。新浏览器脚本按 `browser_*.py` 命名，每个必须完成的检查点用独立的 `print('PASS ...')` 字面量标记。网络和 UI 断言先于标记。失败时保留原日志，修复原因后重跑。不要自动反复重试到出现绿灯。

摘要可以发现缺失、混包和意外改动。它无法证明不受信任的生产者诚实。必须核对可信运行链接、最终结论和测试代码变更。PR 验证模拟合并提交和两个父提交，主线重新验证实际落地提交。离线复验需检出相同提交；CI 的文件下载须完整保留字节。`assets/weibu-build.txt` 依次包含提交、源码树和报告摘要，以冒号分隔。

## 意图与反证

- [场景索引](../tests/REGRESSIONS.md)从具体用户操作进入。用户说“不想保存”时，验取消、返回、重启后未写入。权限收紧要对照手动写与旧模型回包。模型结果以数据库、回执、可见反馈和有无副作用判定。
- [自然语言夹具](../tests/browser_adaptive_intake_rc8.py)验证预置模型输出经真实接口落库。[权限](../tests/test_permissions_rc6.py)和[模型切换](../tests/test_model_switch.py)覆盖禁止写入、过期和迟到结果。它们不评价供应商的理解能力。真实模型另需用户授权及独立的测试配置。
- `python tests/quality_challenges.py` 在当前提交的临时导出上比较正常与故障对照。需要含 `0b6a99b` 的历史。缺基线、注入位置漂移或错误原因不符都停止。修改门禁或准备整合时运行，避免每次局部编辑反复执行。
- 设备验收用[独立模拟器脚本](../tests/android_smoke.py)。先启动名为 `WeibuQuality…` 的全新专用 x86_64 AVD，建议 320 dpi 下用 640×1280 和 780×1688 两个配置。用 `-read-only -no-snapshot` 启动以便关机丢弃改动。示例命令为 `python tests/android_smoke.py --serial emulator-5582 --proof preview-evidence/run1 --bundles preview-evidence/apps1 --out preview-evidence/device1`。脚本拒绝实体设备、签名不一致和已有安装，只操作本次安装的两个测试包。它检查完成后冷启动再撤销的反向事件、跨页导航、软键盘输入、离线发送后的引用对象及独立空库。`android.json` 记录系统、WebView、动作和包摘要。继续人工探索输入法、返回、系统栏、横屏与长文本，不把模拟器当成真机。

## 工程判断

禁止运行时代码反向导入开发、样例和测试模块，拒绝静态导入环和断开的关键导航。新依赖、高引用模块、一起变化的接口及重复实现是复核线索。评估它们是否属于同一变化原因、抽象能否删除、依赖是否值得安装和升级成本。静态分析不解析动态导入，也不能判断语义是否过时。更改边界时一并改契约、测试和导航。避免用文件长度或用例数量评价代码。

## 数据保障

`modules/seed_guard.py` 固定审定的空库字节。种子变化时从可追溯的干净来源重新生成，审查 schema、默认规则、元数据和残留页，再独立更新摘要和镜像。不能直接采信一份未知库的新哈希。v0.9 和未知未来版本拒绝写入。改版本号不会完成迁移。

已得到数据处理授权时，维护者可以在私有目录执行 `python tools/db_snapshot.py SOURCE NEW.sqlite`。源以只读方式打开，在线备份完成后单独重开副本，验证版本、完整性、外键和关键表，再用同卷硬链接原子创建新文件。若目标或日志已存在、文件系统不支持硬链接，换新路径。恢复演练把快照作为源再写到新位置，验证业务读取和回执。该文件未经加密，应留在受保护的本地目录。工具不导出手机数据、不替换原库、不承诺旧版本迁移。真实数据切换前单独提出方案。

## 测试签名与授权

PR 只使用临时 debug 身份。主线如需稳定覆盖测试，由维护者单独授权，在受控的 main 构建中使用专用 Android debug 格式的测试密钥。仅在配置 `WEIBU_DEBUG_CERT_SHA256` 小写指纹变量后，主线作业读取 `WEIBU_ACCEPTANCE_DEBUG_KEYSTORE_BASE64` Secret，并在构建前后核对指纹。保护工作流和主线写权限，勿复用正式签名。历史缓存中的调试身份不宜作为可信身份。更换身份时先保留原安装与数据。

建议仓库维护者将 `weibu-quality` 设为合入前必需检查、要求对当前基线重验，并对工作流和签名逻辑独立审查。仓库文件不代表这些服务端规则已经生效。用户分别授权合并和正式发布。当前工作流只产出测试包，不执行合并、创建 Release、签署正式包或上传应用商店。后续正式发布需要受保护的独立环境、经批准的版本与提交、受控签名及可回退方案。

方法依据与暂缓项见[研究记录](QUALITY_NOTES.md)。
