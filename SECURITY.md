# 安全政策 / Security policy

## 报告漏洞
请优先通过仓库 Security → Report a vulnerability 私下报告（需维护者启用 private vulnerability reporting）。若入口未启用，请通过维护者认可的私下联系渠道报告，不在公开 Issue/PR/Actions 日志粘贴密钥、真实个人数据或可直接利用的细节。

## 仓库与发布边界
- 源码可以公开；真实数据库、聊天、API key、签名私钥、生产发布凭据与备份永不进入 Git、公开日志或构建产物。只有经过核验的空种子数据库可提交。
- 普通 PR/测试使用只读 token，不接触签名 Secrets。禁止在 pull_request_target 中运行来自不受信任 PR 的代码，禁止把不可信构建产物直接交给正式签名。
- 正式发布必须来自已通过必要检查的受保护 main 上明确的提交，由独立 release 环境持有签名与发布凭据；签名私钥离线加密备份。发布文件与清单需来自同一构建、验证包名/签名证书/版本与 SHA-256；先上传 APK 并验证可取，再发布更新清单。
- 依赖升级需通过 CI。新增 Action 优先固定完整提交 SHA；新增外部镜像固定 digest。不要为方便测试而授予全局写权限。

## 自动化检查
weibu-security：当前已跟踪文件、SQLite 空种子、Gitleaks 扫描。
weibu-history-audit：扫描此次 checkout 可达的全部 Git refs 和历史数据库。日志仅公开类别/数量/退出状态，不上传原始报告。
CodeQL：代码漏洞扫描；Dependabot：Gradle 和 Actions 依赖版本更新建议。OpenSSF Scorecard：仓库供应链安全评估（不向外部 Scorecard API 发布结果，不授予额外 OIDC 权限）；GitHub Security 中查看结果，不把分数等同于安全保证。扫描通过不等于不存在泄露或漏洞。
历史扫描不能覆盖删除或外部缓存、已有克隆、公开附件/日志、所有二进制/未知格式、SQLite 允许的公共规则中的语义隐私，也不替代管理员检查。历史旧模式不兼容或检测命中时，私下确认，不直接认定为真实泄露。

## 发现泄露时
先撤销/轮换真实 API key、访问 token 等；若怀疑 APK 签名私钥泄露，立即暂停正式发布，评估签名迁移与用户保护方案，不能盲目换签破坏升级。确认影响范围；必要时由维护者授权清理 Git 历史、公开构建产物及日志，不能保证第三方副本消失。

## 管理员待核验（仓库代码不能代替实际配置）
- [ ] Security：启用并核验 secret scanning、push protection、private vulnerability reporting、Dependabot alerts。
- [ ] Rulesets：main 要求 PR、必要验收 weibu-quality 与 weibu-security（及历史告警处理）；禁止 force push、删除；避免管理员无意绕过。单人维护时不要设无法满足的自审批规则。
- [ ] Actions：默认最小权限；第三方贡献的 workflow 审批；正式 release 环境限制来源并隔离凭据，与 Work 发布负责人核验。
- [ ] 账号 2FA、授权范围、签名离线备份；历史 Actions 日志/附件与第三方授权人工核查。
- [ ] 公开许可证须经用户确认及第三方代码/字体/素材授权审查；不擅自选定。

## 首轮实测记录
- 2026-12-10，提交 80ae6632eea34dd21b4a8debc515ec26fe78c4f9：历史审计 91 个可达提交、291 个唯一 blob/path 组合、1 个种子数据库 blob；当前 128 个唯一 blob/path 组合；密钥扫描均通过，新增隐私单测 2/2 通过。[运行证据](https://github.com/yq-momo/weibu-android/actions/runs/48575249803)。该结论仅适用于此次扫描范围，不意味着真实个人信息、所有密钥或历史日志均无风险。

- Scorecard 首轮在候选分支启动后，工具明确拒绝非默认分支（Only the default branch main is supported）。工作流已改为只在 main push、默认分支定时运行，待正式主线合入后验证；不降低检查权限、不伪造通过。手动运行也只能选 main。[诊断记录](https://github.com/yq-momo/weibu-android/actions/runs/48575573773)
