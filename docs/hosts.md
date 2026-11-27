# 宿主接入

[English](hosts.en.md) | 中文

本文说明如何把 cowork-flow 接到 AI 编码宿主，以及安装后如何检查、升级和卸载。只想完成首次安装时，先看 [README](../README.md) 的“完成宿主设置”。

## 先分清两类文件

| 类型 | 写入位置 | 安装方式 |
|---|---|---|
| 项目级文件 | 当前项目的 `AGENTS.md`、`.cowork-flow/` 和宿主目录 | `cwf project init` / `cwf project sync` |
| 机器级组件 | 宿主的用户配置目录，如插件、预设或 hook | `cwf host add` / `cwf host remove` |

每个项目至少需要执行一次 `cwf project init`。省略 `--host` 时，init 先按项目里已有的宿主标记（如 `.codex/`、`.claude/`）自动判定，与 `cwf project sync` 使用同一套探测；没有标记的交互终端会给出选择器，非交互环境则必须显式传 `--host`。`--platform` / `--platforms` 仍是兼容别名。任务与计划产物默认中文；非交互安装需要英文产物时传 `--language en-US`，安装后也可编辑 `.cowork-flow/config.yaml` 的 `language` 并运行 `cwf project sync` 切换。

是否需要 `cwf host add`，取决于宿主：

| 宿主 | 初始化后是否需要机器级组件 | 建议命令 |
|---|---|---|
| Codex | 当前项目可运行；全局引导入口可选 | `cwf host add codex` |
| Claude Code | 当前项目可运行；全局引导入口可选 | `cwf host add claude-code` |
| OpenCode | 当前项目可运行；全局引导入口可选 | `cwf host add opencode` |
| ZCode | 需要 | `cwf host add zcode` |
| Qoder | 需要 | `cwf host add qoder` |
| DeepSeek Harness | 需要 | `cwf host add dsh` |
| Kimi Code | 需要 | `cwf host add kimi-code`（一条命令装齐 hook 与插件） |
| Pi / Cindy | 需要 | `cwf host add pi`（安装工作流状态注入扩展） |

## 通用命令

先预览，再安装：

```bash
cwf host add <host> --dry-run
cwf host add <host>
```

检查项目和 CLI 认识的宿主：

```bash
cwf host list .
cwf host list . --json
```

升级或重装：

```bash
cwf host add <host> --force
```

卸载机器级组件：

```bash
cwf host remove <host>
```

`--force` 只在确认需要覆盖已有安装时使用。安装器遇到不属于自己的文件时默认拒绝覆盖或删除；`--dry-run` 会执行同样的归属检查。

机器级 hook 与项目运行时各自升级，而它会在任何工作区触发——包括运行时比它旧的项目。四个机器级注入 shim（Qoder、ZCode、Kimi Code、OpenCode）因此是 **fail-open** 的：项目运行时失败时只在宿主运行日志留原因并返回 0，不注入，也不把「hook 失败」变成「拒绝你的输入」；项目级 Edit 期 hook（Claude Code / Codex）自 2.0.0 起同样不再返回非零退出，一律 advisory。旧项目上注入会静默不生效，跑一次 `cwf project sync .` 即可恢复。

## 安装态检查

`cwf host list` 只回答“声明了哪些宿主、项目选了哪些”；机器上实际装了什么，用只读的 `cwf host inspect`：

```bash
cwf host inspect
cwf host inspect qoder
cwf host inspect --json
```

每个可安装组件实例一行，状态为 `installed`、`missing`、`stale`、`broken` 或 `unsupported`。Qoder 的 intl 与 CN edition 各占一行（`variant` 区分），不存在的 edition 不出现。`stale` 表示已装载荷版本与当前 CLI 版本不同；`broken` 表示宿主有注册但载荷缺件。doctor 会再拿同一版本与本项目 `.cowork-flow/.version` 比较：CLI 比项目新、但插件仍匹配项目运行时不报；项目已 sync 到新版本、插件落后时仍报 `PLUGIN-STALE`。`kimi-code` 的 `all` 只是命令组合，不会单独出现。命令只读，不修复、不安装、不卸载；安装态异常是数据，不是命令失败，只有未知宿主等用法错误才返回 2。

`run doctor` 的宿主检查消费同一份读模型（`cwf host inspect --json`），不再自己解析宿主目录、注册表、设置文件或 TOML。CLI 不在 PATH、退出码非 0、超时或 `schemaVersion` 不匹配时，doctor 报 `HOST-INSPECT-UNAVAILABLE` 并给出升级提示，而不是误报 `PLUGIN-NOT-INSTALLED`——“读不到”和“读到没装”是两件事。完整契约见 `spec/contracts/host-install-inspection.md`。

## Codex

```bash
cwf host add codex --dry-run
cwf host add codex
cwf host remove codex
```

安装器会：

- 在 `$CODEX_HOME/plugins/marketplaces/cowork-flow-local/` 准备稳定插件源；未设置 `CODEX_HOME` 时使用 `~/.codex`。
- 调用 Codex 官方 CLI 注册 marketplace 和插件，不手写 `config.toml`。
- 找不到 `codex` 命令时仍准备源目录，并打印手动命令。

插件只携带 `cowork-flow-bootstrap` 引导技能；项目 hook 和三个 fixed subagent 仍由项目级文件提供。安装或升级后新开会话。

升级到新版本时运行：

```bash
cwf host add codex --force
```

## Claude Code

```bash
cwf host add claude-code --dry-run
cwf host add claude-code
cwf host remove claude-code
```

插件写入 `$CLAUDE_CONFIG_DIR/skills/cowork-flow`，未设置时为 `~/.claude/skills/cowork-flow`。Claude Code 会把带 `.claude-plugin/plugin.json` 的技能目录识别为插件，不需要额外 marketplace 命令。

插件只提供引导技能。项目 hook 和 agents 已在 `.claude/` 中，避免多源 hook 重复执行。安装后新开会话。

`~/.claude/skills/` 由用户维护：目标目录不是 cowork-flow 插件时，安装和卸载都会拒绝；确认要接管该目录后才使用 `--force`。

## OpenCode

```bash
cwf host add opencode --dry-run
cwf host add opencode
cwf host remove opencode
```

安装位置是 `$XDG_CONFIG_HOME/opencode/`，未设置时为 `~/.config/opencode`。安装器只写 `plugins/cowork-flow.js` 和 `cowork-flow/`，不修改用户的 `opencode.json`。

插件在 `config` hook 中注册随载荷提供的 `cowork-flow-bootstrap` 技能目录，因此没有初始化 cowork-flow 的仓库也能看到启动入口。安装后新开会话。

插件本身只是传输 shim：注入文本由项目内 Python 运行时 `inject.py --host opencode` 渲染（zcode 同形态）。载荷同时携带 `cowork-flow/runtime/scripts` 缓存副本，在项目外渲染 not-initialized 上下文；项目内始终以项目自身的运行时副本为准。

OpenCode 可能在插件目录中生成 `package.json`、`bun.lock` 和 `node_modules/`。这些是宿主文件，安装器不会修改或清理。多插件加载顺序以及全局与项目同名技能的优先级尚未实测。

## ZCode

```bash
cwf host add zcode --dry-run
cwf host add zcode
cwf host add zcode --force --prune-old
cwf host remove zcode
```

安装器会维护稳定 marketplace 源和当前活动副本，插件缓存位于 `~/.zcode/cli/plugins/cache/`。插件提供 hook、三个 fixed subagent 和引导技能；项目技能仍由 `.agents/skills/` 提供。

默认保留旧版本缓存，避免正在运行的会话突然失去插件。需要清理旧版本时使用 `--prune-old`。升级后重启 ZCode 或新开会话。

## Qoder

```bash
cwf host add qoder --dry-run
cwf host add qoder
cwf host add qoder --force
cwf host remove qoder
```

Qoder 有两个用户级安装目录：`~/.qoder`（国际版）和 `~/.qoder-cn`（Qoder CN）。裸命令覆盖机器上所有已存在的 edition；安装/卸载时 `QODER_CONFIG_DIR` / `QODERCN_CONFIG_DIR` 是完整路径覆盖，显式设置时只处理对应目标（两个都设置则两者都处理），目录名可用 `QODER_CONFIG_DIR_NAME` / `QODERCN_CONFIG_DIR_NAME` 覆盖。

`cwf host inspect qoder` 每个存在的 edition 一行，文本输出用 `Qoder` / `Qoder CN` 区分；显式配置的目录即使不存在也按 `missing` 报告，且不会掩盖另一个已存在的 edition。插件提供 hook 和引导技能；三个 fixed agent 安装为每个 edition 的用户级 `<home>/agents/`（plain name，不经插件命名空间），避免 Windows 上插件 agent 名里的 `:` 被拼进子代理文件名导致派发失败。项目级 `init` / `sync` 只写单一 `qoder` 适配声明和共享技能（Qoder CN 的项目配置目录同样叫 `.qoder`）。

## Pi

```bash
cwf host add pi --dry-run
cwf host add pi
cwf host remove pi
```

扩展装在 `$PI_CODING_AGENT_DIR/extensions/cowork-flow.ts`（未设置时为 `~/.pi/agent/extensions/`）。它在 `before_agent_start` 调用项目里的 `.cowork-flow/scripts/adapters/host/inject.py --host pi`，把渲染出的 `additionalContext` 作为一条不显示的消息注入；渲染文本没变就不重复注入。注入失败只静默跳过，不阻断对话；不带 `--force` 时不覆盖不属于自己的同名文件。

Pi 的 shell 工具自带 `PI_SESSION_ID`，CLI 因此把会话识别为 `pi_<session id>`；宿主环境没有这个变量时由扩展自己补上。扩展目前不含编辑期作用域告警（`editScopeWarning: unsupported`），所以 `cwf host inspect pi` 只报告文件是否就位与是否与当前包内版本一致。

Cindy 内置 Pi 1.5.2，不单独登记为宿主：把 Pi 的配置目录指向 Cindy 的 agent home，再走同一条安装命令即可。

```powershell
$env:PI_CODING_AGENT_DIR = "$env:APPDATA\Cindy\pi-agent-home"
cwf host add pi --dry-run
cwf host add pi
```

Cindy 的 Pi home 在 Windows 上默认是 `%APPDATA%\Cindy\pi-agent-home`（macOS/Linux 对应 Cindy 的数据目录）。安装器不会自动探测 Cindy，需要显式设置 `PI_CODING_AGENT_DIR`；Cindy 的 Claude Code / Codex harness 使用各自的封装，不在这条 Pi 通道内。

## DeepSeek Harness

默认安装 Cowork Flow 预设：

```bash
cwf host add dsh --component preset --dry-run
cwf host add dsh
cwf host remove dsh --component preset
```

预设同时写两条交付线，因为 0.2.x 换了通道：

| 位置 | 适用 | 启用方式 |
| --- | --- | --- |
| `~/.dsh/.agent-presets/cowork-flow/`（或 `$DSH_HOME` 对应目录） | DSH 0.1.x / CLI 线 | 直接出现在会话的预设列表里，重启后选择 **Cowork Flow** |
| `~/.dsh/bundles/cowork-flow/` | DSH 0.2.x（桌面版 / CLI profile） | 桌面版：在侧边栏的 Plugins 页里填入该目录的绝对路径安装（`plugin_manager` 工具行在桌面宿主组合里被禁用，会话中不可用），然后开新会话；CLI profile：运行 `dsh plugin --profile <profile> add <bundle 绝对路径>`，宿主跑完包安装后自动写入 `dsh.profile.bundles` |

0.2.x 起宿主不再读取 `.agent-presets/` 目录（其自带技能原文："Nothing reads that directory any more"），预设改为 bundle patch 里 `@deepseek-ai/dsh-agent-preset` 的一条声明行。bundle 的安装动作由宿主完成——它会跑包安装并写 profile 清单——所以 `cwf` 只产出 bundle 与安装指令，不改写 `~/.dsh/profiles/**`。两条线的内容只差宿主 API 不同的四处：工作流行（0.1.x `dsh-workflow-worker-thread` / 0.2.x `dsh-workflow-ptc`）、`list-agents` 行（0.2.2 把 `list_agents` 合入 `dsh-tool-subagent-control` 主插件并删除 `./list-agents` 子路径导出，bundle 生成时删除该行；0.1.x 的 `.agent-presets` 保留该行，0.2.0/0.2.1 仍导出该子路径，但 bundle 同样按 0.2.2 形态生成）、persona 行的配置键（0.1.x `text` / 0.2.x `prefix`，并删除 0.2.x 未注册的 `{{cwd}}` 变量）和 hook specifier（bundle 内的相对路径改成安装位置的 `file:` URL）；这些差异必须与目标线一致，包或子路径解析不到、配置键不被接受会让宿主把**整个**预设判为不可用。不带 `--force` 的安装只补缺失的那条线，不会覆盖已存在的目录。

预设已经包含 workflow-state hook，不需要再安装 hook 组件。只有调试组合层配置时才使用：

```bash
cwf host add dsh --component hook
cwf host remove dsh --component hook
```

hook 行是否进入 agent 提示按版本分线：实测 DSH 0.1.1-rc.1 不收集 host 层 section，实时注入只能靠预设；0.2.2-rc.5（桌面版，按代码取证）的组装会把全局层 section 合并进每次 agent 提示（`dsh-scope` 的 `layers.merge()` 先取全局层、再由作用域链覆盖），因此该版本上 hook 组件本身即可提供注入。以上为代码与文档级取证，真实会话验证仍需在对应版本上跑一次。

## Kimi Code

裸命令一次装齐两部分：先装上下文注入 hook（必需），再装插件：

```bash
cwf host add kimi-code
cwf host remove kimi-code
```

安装或更新后重载配置或新开会话。hook 组件总是重写自己的 hook 区块，不写插件；插件组件在未初始化项目中提供全局引导技能。单独安装某一半时用 `--component`：

```bash
cwf host add kimi-code --component plugin
cwf host add kimi-code --component hook
```

hook 组件不接受 `--force`（它总是接管重写自己的区块）；裸命令里的 `--force` 只作用于插件段：

```bash
cwf host add kimi-code --force
```

插件会物化到 `$KIMI_CODE_HOME/plugins/sources/cowork-flow/`（稳定重装源）与 `$KIMI_CODE_HOME/plugins/managed/cowork-flow/`（宿主加载的副本），并直接写入宿主的插件注册表 `$KIMI_CODE_HOME/plugins/installed.json`，与 Kimi Code 自身的安装落盘格式一致。重启 Kimi Code 即生效，无需在 TUI 中手工安装。卸载会反向清理两份目录与注册记录。

## MCP 客户端接入

需要让 MCP 客户端读取任务事实时，推荐全局注册一次：

```bash
cwf mcp serve
```

客户端从当前工作目录向上查找 `.cowork-flow/`，因此同一注册可服务多个项目。常用配置示例：

```toml
# Codex: ~/.codex/config.toml
[mcp_servers.cowork-flow]
command = "cwf"
args = ["mcp", "serve"]
```

```json
// OpenCode: ~/.config/opencode/opencode.json
{
  "mcp": {
    "cowork-flow": {
      "type": "local",
      "command": ["cwf", "mcp", "serve"],
      "enabled": true
    }
  }
}
```

Claude Code 可运行：

```bash
claude mcp add -s user cowork-flow -- cwf mcp serve
```

不全局安装 CLI 时，也可以直接配置项目内入口：

```bash
<project>/.cowork-flow/run mcp-state
```

## 技能发现

项目技能的唯一源码是 `template/skills/`，`init` / `sync` 按下表分发。宿主插件不再携带项目技能的副本。

| 宿主 | 项目技能读取根 | 宿主发现方式 |
|---|---|---|
| Codex | `.agents/skills/` | 原生扫描 `.agents/skills/` |
| Claude Code | `.claude/skills/` | 原生扫描项目 `.claude/skills/` |
| OpenCode | `.agents/skills/` | 扫描 `.agents/skills/` 和 `.opencode/skills/`；cowork-flow 只交付前者 |
| ZCode | `.agents/skills/` | 扫描项目 `.zcode/skills/` 与 `.agents/skills/`；同名时前者优先 |
| Qoder | `.agents/skills/` | `loadFromAgentsDirectory` 默认开启 |
| Kimi Code | `.agents/skills/` | `PROJECT_GENERIC_DIRS` 包含 `.agents/skills` |
| DeepSeek Harness | `.agents/skills/` | `skill-filesystem` 将其作为项目技能根 |

这些通道在 Host Asset Manifest 中以 `verified:` 记录。宿主升级后，如果发现行为变化，应更新证据和测试，不要只改文档。

## 诊断

先运行：

```bash
./.cowork-flow/run doctor --all
./.cowork-flow/run doctor --all --json
```

<details>
<summary>常见诊断码</summary>

| 范围 | 诊断码 | 含义 |
|---|---|---|
| 通用技能 | `SKILL-READROOT-MISSING` | 项目缺少声明的技能读取根 |
| 通用技能 | `PLUGIN-SKILLS-LEGACY` | 旧插件仍携带项目技能副本，需要重装插件 |
| 通用技能 | `SKILL-DISCOVERY-GATED` | 宿主需要信任目录或重启后才加载技能 |
| Codex | `PLUGIN-NOT-INSTALLED` / `PLUGIN-PAYLOAD-MISSING` / `PLUGIN-DISABLED` | 插件未注册、载荷缺失或未启用 |
| Claude Code / OpenCode | `PLUGIN-NOT-INSTALLED` / `PLUGIN-PAYLOAD-INCOMPLETE` / `PLUGIN-STALE` | 插件未安装、载荷不完整或版本落后 |
| Qoder | `PLUGIN-NOT-INSTALLED` / `PLUGIN-PAYLOAD-MISSING` / `PLUGIN-PAYLOAD-INCOMPLETE` / `PLUGIN-DISABLED` / `PLUGIN-STALE` | 插件安装、启用、载荷或版本异常 |
| DSH 预设 | `PRESET-UNKNOWN-VERSION` / `PRESET-STALE` | 预设缺少版本标记或版本落后 |
| DSH / Kimi hook | `HOOK-NOT-INSTALLED` / `HOOK-SHIM-MISSING` / `HOOK-UNKNOWN-VERSION` / `HOOK-STALE` | hook 区块、脚本、版本标记或版本不匹配 |
| Kimi 插件 | `PLUGIN-NOT-INSTALLED` / `PLUGIN-DISABLED` / `PLUGIN-PAYLOAD-INCOMPLETE` / `PLUGIN-STALE` / `PLUGIN-SOURCES-MISSING` | 插件未注册、被禁用、载荷不完整、版本落后或源目录丢失 |

`PLUGIN-NOT-INSTALLED` 表示注册表里还没有 cowork-flow 记录；`cwf host add kimi-code` 一次即可完成安装与注册。

</details>

## 插件图标字段

不同宿主支持的清单字段不同，不要给所有清单复制同一组字段。

| 宿主 | 支持字段 | 要求 |
|---|---|---|
| Codex | `interface.logo`、`interface.brandColor` | logo 必须是载荷内相对路径 |
| ZCode | marketplace 条目的 `icon` | 必须是 `https://` URL |
| Claude Code、OpenCode、Qoder、DSH、Kimi Code | 无 | 不要写图标键 |

`assets/icon.svg` 是品牌图标的唯一源，`presets/plugin-meta.json` 保存品牌色。发布时运行 `npm run icons:export` 重新导出栅格。

## 环境变量

| 变量 | 用途 |
|---|---|
| `COWORK_FLOW_HOOKS=0` / `COWORK_FLOW_DISABLE_HOOKS=1` | 关闭所有宿主的 hook 注入 |
| `COWORK_FLOW_CONTEXT_ID` | 显式指定会话身份；宿主不提供会话变量时使用 |
| `COWORK_FLOW_HOST` | 显式指定宿主 id |
| `COWORK_FLOW_CODEX` | 指定 Codex CLI 可执行文件 |
| `COWORK_FLOW_CLI` | 指定 doctor 读取安装态时调用的 cowork-flow CLI；`.js`/`.mjs`/`.cjs` 路径用 node 执行 |
| `DSH_HOME` | 覆盖 DeepSeek Harness 配置根目录 |
| `KIMI_CODE_HOME` | 覆盖 Kimi Code 配置根目录 |
| `CODEX_HOME` | 覆盖 Codex 配置根目录 |
| `QODER_CONFIG_DIR` | 覆盖 Qoder 配置根目录 |
| `CLAUDE_CONFIG_DIR` | 覆盖 Claude Code 配置根目录 |
| `COWORK_FLOW_BROWSER` | `icons:export` 使用的浏览器可执行文件 |
