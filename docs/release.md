# 发布与维护

[English](release.en.md) | 中文

本文面向 cowork-flow 仓库维护者。普通用户只需要 [README](../README.md)；提交代码前先看 [参与开发](../CONTRIBUTING.md)。

## 发布前检查

按改动范围选择测试，不必每次都从最重的命令开始。

| 命令 | 什么时候运行 |
|---|---|
| `npm run test:fast` | 日常修改后的最低检查 |
| `npm run test:smoke` | 验证 CLI 可加载，并从真实 npm tarball 安装后运行最小初始化 |
| `npm run test:integration` | 改动 `project init` / `project sync` |
| `npm run test:node:full` | 改动 Node CLI、安装器或共享模块 |
| `npm run test:template` | 改动项目模板的核心路径 |
| `npm run test:template:full` | 改动 Python 运行时、规范、hook 或宿主适配 |
| `npm run test:windows:core` | 涉及 Windows、路径、换行或发布行为 |
| `python -m pytest -q` | 改动 `template/.cowork-flow/`、`tests/` 或 Python 契约 |
| `npm run test:all` | 准备发布时的完整 Node、模板和打包检查 |
| `npm run release:check` | 发布信心门禁：`test:all` 加上测试表达不了的检查——自实例与活副本资产（`.claude/**`、`.codex/**`、skills）相对 `template/` 的漂移，以及 `doctor --all` 的 error 级问题 |

平台前提不满足时，测试可能明确跳过。跳过项必须原样记录，不能当作通过。

稳定性相关改动建议重复运行模板测试：

```bash
COWORK_TEMPLATE_TEST_REPEAT=3 \
COWORK_TEMPLATE_TEST_SEED=<固定值> \
npm run test:template:full
```

## 发布命令

| 命令 | 行为 |
|---|---|
| `npm run release` | 发布 patch 版本 |
| `npm run release -- minor` | 发布 minor 版本 |
| `npm run release -- --version 0.1.0` | 使用指定版本号，跳过自动 bump |
| `npm run release -- minor --no-publish` | 完成版本、提交和 tag，推送 commit 与 tag，但不执行 `npm publish`；由 CI 发布 |
| `npm run release -- --dry-run` | 运行发布前检查，停在版本 bump 之前 |

`npm run release` 的本地预检只验证只有本地知道的事实：自实例漂移（`release-gates`、`sync --force` 与 `AGENTS.md` 守卫）、镜像卫生（`source:refresh`）、打包组成（`pack:check`）和快面冒烟套件（`test:fast`、`test:template`）。需要本地全量证明时手工运行 `npm run release:check`：它按顺序运行 `test:node:full`、`test:template:full` 和 `python -m pytest -q`，随后运行 `pack:check` 与 `release-gates`。每次 push 和 pull request 的 CI 则把 Node 全量、模板全量和 pytest 放进三个独立的 Ubuntu 任务并行执行；三路各自在测试通过后于同一工作区运行 `pack:check`，Node 路再运行 `release-gates`，稳定的 `test` 汇总任务只有三路结果全部为 `success` 才通过，失败、取消、跳过或缺项都会阻断。

`--dry-run` 不是只读命令。它会先要求 Git 工作树和暂存区干净，再执行 `source:refresh` 和 `sync --force`，因此可能刷新仓库中被忽略的运行副本，并临时覆盖后恢复 `AGENTS.md`。它不会改版本文件、提交、打 tag 或发布；如果检查开始时已有本地修改，脚本会在任何刷新前停止。

目标版本只有 bump 后才能确定，所以 `--dry-run` 不会运行 CHANGELOG 版本段落门禁。

## 标准发布流程

1. 确认工作树和更新日志符合预期。
2. 运行 `git diff --check`；需要本地全量证明（例如发布改动未被 CI 覆盖）时，再运行 `npm run release:check`。
3. 稳定性改动按上一节重复模板测试。
4. 运行 `npm run release -- <release-type>`；CI 通道使用 `--no-publish`，它会把 tag 推给 CI。
5. 脚本同步 `package.json`、lockfile、`template/.cowork-flow/.version` 和所有随包插件清单。
6. 检查提交与 tag，再按下面的 CI 通道发布。

`scripts/release.sh` 会在 bump 后检查 `CHANGELOG.md` 是否存在当前版本段落。这个检查发生在版本已经修改之后；如果失败，按脚本输出的撤销命令恢复 `package.json`、`package-lock.json`、`.version`，再运行 `npm run source:refresh`。

## CI 发布通道

推荐让 GitHub Actions 执行 `npm publish`：

1. 在本地运行 `npm run release -- <release-type> --no-publish`。脚本完成检查、版本、提交和 tag，然后推送分支与 tag：

   ```bash
   git push
   git push origin v<v>
   ```

2. 推送 `v<version>` tag 会触发 CI。该次 CI 在 tag 的 push 上成功完成后，`.github/workflows/publish.yml` 才会通过 `workflow_run` 进入发布流程；`verify-ubuntu` 和 `verify-windows` 会分别检出该 tag，各自运行一次 `npm run release:check` 复验。只有两个复验任务都通过，`publish` 才会核对 tag、`package.json` 与 `template/.cowork-flow/.version` 一致并执行发布。

3. `.github/workflows/publish.yml` 还支持 `release` 的 `published` 事件（tag 非空）和带 `ref` 输入的 `workflow_dispatch` 作为独立入口：它们不等待先前的 CI `workflow_run` 成功，但同样会先跑 Ubuntu 与 Windows 两路 `npm run release:check` 复验；`publish` 仍会验证引用的 `v<version>` tag。需要给这个 tag 创建 GitHub Release 时，可手动执行（不是发布的必要步骤）：

   ```bash
   gh release create v<v>
   ```

   创建 Release 会触发上述 `release` 入口，再执行一次双平台复验；npm 上已存在该版本时会跳过发布。

不要在 tag 尚未存在于远端时运行 `gh release create`，否则 GitHub 可能从默认分支最新提交创建 tag，把发布指向错误提交。

同一 tag 的重复触发会被 concurrency 锁串行化，不会并发抢发；如果该版本已经发到 npm，`publish` 中的检查会跳过 `npm publish` 并成功结束，不会再次发布。上一次 CI 失败后需要重发时，用 `workflow_dispatch` 指定同一个 tag 重跑即可；它同样先完成双平台复验，再按版本是否已存在决定发布或跳过。

PR 与发布复验都要求 Node 全量、模板全量、pytest、`pack:check` 与 `release-gates` 通过。CI 在 Ubuntu 上把三套测试拆成三个独立任务并行执行，并在各自工作区完成打包检查；发布工作流则在 Ubuntu 和 Windows 上各自运行一次 `npm run release:check`。

发布凭据走 **Trusted Publishing**：publish job 声明 `id-token: write`，把 GitHub OIDC token 交给 npm 换取短期凭据，仓库里不保存长期 token。登记在 npm 包页面（Settings → Trusted Publishers），声明仓库 `fishlikewater/cowork-flow` 与 workflow 文件 `publish.yml`。

该交换由 npm CLI 实现（11.5.1 起），而 Node 20 自带 npm 10，因此**只有 publish job 跑在 Node 24**；两个验证 job 仍用 Node 20，与 `package.json` 声明的 `engines` 保持一致。

publish job 的 `setup-node` **保留 `registry-url`**，但不提供 `NODE_AUTH_TOKEN`。npm 需要在 `.npmrc` 里读到 registry 才会发起 OIDC 交换——去掉它，发布会在未接触令牌端点的情况下直接以 `ENEEDAUTH` 失败。`setup-node` 写入的 `${NODE_AUTH_TOKEN}` 占位符则**故意不解析**：npm 会带着这个空凭据先尝试交换，只有交换被拒时才回退到它。

早期版本用 `NPM_TOKEN` secret。若账号开启双因素认证，classic token 无法完成交互式 OTP，CI 发布会以 `EOTP` 失败——这也是改用 Trusted Publishing 的原因。验证 job（Ubuntu / Windows）不接触任何发布凭据，只跑 `release:check`。

## 维护者命令

```bash
npm run source:refresh:dry-run  # 预览源码仓库运行副本的刷新
npm run source:refresh          # 刷新根 .cowork-flow、.agents/skills、.claude/skills
npm run icons:export            # 从 assets/icon.svg 重新导出 PNG
```

`source:refresh` 以 `template/.cowork-flow/` 和 `template/skills/` 为唯一分发源，不覆盖任务、计划、开发者身份、项目配置或自定义 Skill。刷新后运行：

```bash
./.cowork-flow/run doctor --all --json
```

`icons:export` 需要本机存在 Edge 或 Chrome，可用 `COWORK_FLOW_BROWSER` 指定可执行文件。浏览器缺失时命令会失败，不会把旧图当作已更新。
