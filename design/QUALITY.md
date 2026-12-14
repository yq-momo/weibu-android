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
- [选测规则](../tools/quality_plan.py)合并风险场景、直接导入、测试自身与镜像来源。未知或空差异扩大检查。`--extra` 可重复，不能删掉程序选中的检查。被选场景与全量验收使用相同的证据检查。回归编号只帮助定位。选测结果不用于发包。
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

复核 PR 双包时，先从运行摘要核对模拟合并 SHA 与两个父提交。用 `git fetch origin refs/pull/编号/merge` 取回提交，以 `git worktree add --detach ../check-review FETCH_HEAD` 检出到新的独立目录。确认 SHA 未变化。解压同轮次的 `weibu-preview-运行号-轮次` 验证证据和 `weibu-review-运行号-轮次` 签名记录到两个新目录。把两个单独下载的 APK 分别放进签名记录下的 `preview/` 和 `candidate/`。文件名含版本类别、提交和报告摘要前缀，重跑可区分。在检出目录执行上面两条 `verify` 命令。若 PR 已前移，改取最新成功轮次并重新核对。旧 Windows 工作区沿用之前的换行设置时，新建独立检出再验证，不要覆盖未提交的本地修改。

摘要可以发现缺失、混包和意外改动。它无法证明不受信任的生产者诚实。必须核对可信运行链接、最终结论和测试代码变更。PR 验证模拟合并提交和两个父提交，主线重新验证实际落地提交。离线复验需检出相同提交；CI 的文件下载须完整保留字节。`assets/weibu-build.txt` 依次包含提交、源码树和报告摘要，以冒号分隔。

## 意图与反证

- [场景索引](../tests/REGRESSIONS.md)从具体用户操作进入。用户说“不想保存”时，验取消、返回、重启后未写入。权限收紧要对照手动写与旧模型回包。模型结果以数据库、回执、可见反馈和有无副作用判定。
- [自然语言夹具](../tests/browser_adaptive_intake_rc8.py)验证预置模型输出经真实接口落库。[权限](../tests/test_permissions_rc6.py)和[模型切换](../tests/test_model_switch.py)覆盖禁止写入、过期和迟到结果。它们不评价供应商的理解能力。真实模型另需用户授权及独立的测试配置。
- `python tests/quality_challenges.py` 在当前提交的临时导出上比较正常与故障对照。需要含 `0b6a99b` 的历史。缺基线、注入位置漂移或错误原因不符都停止。修改门禁或准备整合时运行，避免每次局部编辑反复执行。
- 设备验收用[独立模拟器脚本](../tests/android_smoke.py)。先启动名为 `WeibuQuality…` 的全新专用 x86_64 AVD，建议 320 dpi 下用 640×1280 和 780×1688 两个配置。用 `-read-only -no-snapshot` 启动以便关机丢弃改动。示例命令为 `python tests/android_smoke.py --serial emulator-5582 --proof preview-evidence/run1 --bundles preview-evidence/apps1 --out preview-evidence/device1`。脚本拒绝实体设备、签名不一致和已有安装，只操作本次安装的两个测试包。它回读已装 APK 摘要，在 WebView 实际修改估时、按系统返回、取消和保存，再查冷启动后的版本、回执与未改字段。还要核对完成再撤销的反向事件、跨页导航、软键盘输入、离线发送后的引用对象及独立空库。
- `android.json` 记录系统、WebView、动作、编辑前后状态和包摘要。读取控件树时若 Android 自动化进程退出 137，只有能核对该读取进程的已知 `UiAutomation` 崩溃和应用进程号未变，才允许这一步重新观察一次，记录在 `observations`。禁止自动重放输入。`incomplete.json` 仅供故障定位。输入法、系统栏、横屏与长文本仍需设备探索，模拟器不能代替真机。

## 工程判断

禁止运行时代码反向导入开发、样例和测试模块，拒绝静态导入环和断开的关键导航。新依赖、高引用模块、一起变化的接口及重复实现是复核线索。评估它们是否属于同一变化原因、抽象能否删除、依赖是否值得安装和升级成本。静态分析不解析动态导入，也不能判断语义是否过时。更改边界时一并改契约、测试和导航。避免用文件长度或用例数量评价代码。

## 数据保障

`modules/seed_guard.py` 固定审定的空库字节。种子变化时从可追溯的干净来源重新生成，审查 schema、默认规则、元数据和残留页，再独立更新摘要和镜像。不能直接采信一份未知库的新哈希。v0.9 和未知未来版本拒绝写入。改版本号不会完成迁移。

已得到数据处理授权时，维护者可以在独占的私有目录执行 `python tools/db_snapshot.py SOURCE NEW.sqlite`。源以只读方式打开，在线备份完成后单独重开副本，验证版本、完整性、外键及应用状态。逐一比对审定种子里表、索引、视图和触发器的 SQL 定义，拒绝在原有表及视图上新增触发器。允许增加运行时扩展表。即使定义只是格式不同，也需先人工查明来源。写出前再次检查目标和关联日志，再用同卷硬链接原子创建新文件。若目标或日志已存在、文件系统不支持硬链接，换新路径。恢复演练把快照作为源再写到新位置，验证业务读取和回执。该文件未经加密，应留在受保护的本地目录。工具不导出手机数据、不替换原库、不承诺旧版本迁移。真实数据切换前单独提出方案。

## 测试签名与授权

PR 只使用临时 debug 身份。主线如需稳定覆盖测试，由维护者单独授权，在受控的 main 构建中使用专用 Android debug 格式的测试密钥。仅在配置 `WEIBU_DEBUG_CERT_SHA256` 小写指纹变量后，主线作业读取 `WEIBU_ACCEPTANCE_DEBUG_KEYSTORE_BASE64` Secret，并在构建前后核对指纹。保护工作流和主线写权限，勿复用正式签名。历史缓存中的调试身份不宜作为可信身份。更换身份时先保留原安装与数据。

建议仓库维护者将 `weibu-quality` 设为合入前必需检查、要求对当前基线重验，并对工作流和签名逻辑独立审查。仓库文件不代表这些服务端规则已经生效。用户分别授权合并和正式发布。当前工作流只产出测试包，不执行合并、创建 Release、签署正式包或上传应用商店。后续正式发布需要受保护的独立环境、经批准的版本与提交、受控签名及可回退方案。

## 授权后的交付

正式版使用 [GitHub Releases 更新与数据保护](ANDROID_UPDATES.md)。主线和 PR 的自动构建均只供测试。正式版按以下流程单独准备、签名和批准。

1. 用户认可体验后另行批准合并，批准对象写明候选 SHA 和目标。整合者核对最新基线、产品意图、冲突和实际测试的合并树。若目标变化或落地内容不同，重新验证差异。合并后以主线 push 成功及同源测试包为准。
2. 准备通过内置更新渠道分发前，先核实实际在用的最高版本码、可信的签名证书、公用渠道和下载地址。这些参数来自受控发布记录，不能从待发包反推。修改版本或渠道走正常的代码与验收流程。渠道未配置时保留手动测试包。
3. 在批准的干净提交上，以新的完整证据执行 `python tools/release.py unsigned --proof PROOF`。此命令也可在实验分支演练。核对输出的来源、未签名 APK 路径、文件摘要和 `payload_sha256`。证据与构建输入须留在可信环境，构建目录可能在下一次编译时被覆盖。
4. 仅在用户批准具体发布且确认受保护签名环境后，由签名负责人验证未签名文件摘要，对上述同一文件签名。当前流程针对直接分发的单 APK、Android 7.0 起的 v2 签名，不新增 v1 条目。私钥不交给代码助手。不支持在此流程中换证或商店重签。
5. 研发者用只读 `gh` 权限运行 `python tools/release.py review --proof PROOF --signed SIGNED.apk --settings PRIVATE.json`。`PROOF` 来自当前主线最新成功的 push 运行。`PRIVATE.json` 放在仓库外，包含已批准的 `source_sha`、上一步审定的 `payload_sha256`、预先确认的 `certificate_sha256`（小写十六进制）、`previousCode`、`downloadUrl`、`notes`。禁止填写口令、令牌或私钥。这些是复核输入，不能授予发布权限。
6. 程序两次在线复核主线，验证 APK 身份、签名、全部 ZIP 条目的名称与内容，调用客户端解析拟发清单，仅输出检查记录和 `manifest_draft`。签名负责人仍需用隔离测试设备验证从上一正式版覆盖安装和数据保留。经授权先分发 APK，回读校验哈希与证书，再更新清单。任一步异常都停止推进，保留原清单、旧包和恢复记录。已安装的新版出现故障时优先暂停分发并向前修复，不能依赖降级或卸载。

方法依据与暂缓项见[研究记录](QUALITY_NOTES.md)。
