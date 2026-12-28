---
name: cowork-flow GitHub Pages
description: "An engineering submittal drawing set that turns project records into the page's visual structure."
colors:
  vellum: "#eef0eb"
  sheet: "#f2f4ee"
  recessed: "#dfe4dc"
  ink: "#111c22"
  ink-soft: "#2c3d45"
  muted: "#52666b"
  drafting-blue: "#1d5b77"
  stamp-red: "#cf3b2f"
  stamp-deep: "#9f2a22"
  marker-yellow: "#e4b53c"
  route-ground: "#123c4d"
  route-key: "#e8c66a"
  route-value: "#a8d6e5"
  route-dim: "#8faeb4"
  route-accent: "#ff8d7d"
  footer-muted: "#a9bbb9"
  night-ground: "#0b151a"
  night-ink: "#edf1ec"
typography:
  display:
    fontFamily: "Bahnschrift, DIN Alternate, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "clamp(3rem, 5.6vw, 5.25rem)"
    fontWeight: 700
    lineHeight: 0.98
    letterSpacing: "-0.035em"
  section:
    fontFamily: "Bahnschrift, DIN Alternate, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "clamp(2.45rem, 4.7vw, 4.4rem)"
    fontWeight: 700
    lineHeight: 0.99
    letterSpacing: "-0.035em"
  body:
    fontFamily: "Segoe UI, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.65
    letterSpacing: "0em"
  label:
    fontFamily: "Cascadia Mono, Cascadia Code, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0.08em"
  navigation-link:
    fontFamily: "Segoe UI, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "0.82rem"
    fontWeight: 600
    lineHeight: 1.65
    letterSpacing: "0.01em"
  button:
    fontFamily: "Segoe UI, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "0.88rem"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "0em"
  command:
    fontFamily: "Cascadia Mono, Cascadia Code, Consolas, monospace"
    fontSize: "0.8rem"
    fontWeight: 500
    lineHeight: 1.65
    letterSpacing: "0em"
  route-tab:
    fontFamily: "Bahnschrift, DIN Alternate, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "clamp(1.05rem, 1.55vw, 1.28rem)"
    fontWeight: 650
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  receipt-value:
    fontFamily: "Cascadia Mono, Cascadia Code, Consolas, monospace"
    fontSize: "0.82rem"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0em"
  stamp:
    fontFamily: "Bahnschrift, DIN Alternate, DengXian, Microsoft YaHei, sans-serif"
    fontSize: "1.65rem"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "0.05em"
rounded:
  square: "0px"
spacing:
  xs: "0.45rem"
  sm: "0.75rem"
  md: "1rem"
  lg: "1.5rem"
  section: "clamp(4.5rem, 9vw, 7.5rem)"
  shell: "80rem"
components:
  navigation:
    backgroundColor: "{colors.vellum}"
    textColor: "{colors.ink-soft}"
    typography: "{typography.navigation-link}"
    rounded: "{rounded.square}"
  button-primary:
    backgroundColor: "{colors.drafting-blue}"
    textColor: "#f3f6f1"
    typography: "{typography.button}"
    rounded: "{rounded.square}"
    padding: "0.72rem 1.05rem"
  command-band:
    backgroundColor: "{colors.ink}"
    textColor: "#f2f4ef"
    typography: "{typography.command}"
    rounded: "{rounded.square}"
    padding: "0.9rem 1rem"
  route-tab-selected:
    backgroundColor: "#0d3241"
    textColor: "#f0f3ec"
    typography: "{typography.route-tab}"
    rounded: "{rounded.square}"
    padding: "1.15rem 0.8rem 1rem 0"
  receipt:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.receipt-value}"
    rounded: "{rounded.square}"
    padding: "0.8rem 1rem"
  stamp:
    textColor: "{colors.stamp-deep}"
    typography: "{typography.stamp}"
    rounded: "{rounded.square}"
    padding: "0.52rem 0.45rem 0.45rem"
---

# Design System: cowork-flow GitHub Pages

## Overview

**Creative North Star: "Engineering Submittal Drawing Set"**

站点不是产品宣传页，而是一套正在送审的工程图纸。访客先看到一张完整图纸：图框、双线标题栏、图号、注册刻度、纸面网格和红色 PASS 章；随后沿五张阶段图纸（目标、计划、范围、实施、复核）读完一次任务的记录链。

纸面采用冷调图纸白与蓝黑墨，主色只保留制图蓝；红色只给复核章、错误与关键分界，黄色只做制图荧光笔式强调。所有结构由 1px/2px 规则线、直角边界和实心命令带完成，不使用投影、圆角卡片、玻璃、发光或装饰性渐变；workflow 的 `linear-gradient` 只用来画 1px 制图网格线。

因此页面的“作者感”来自可核对的工件本身：精确的文件名、阶段编号、原始 JSONL、指纹、收据字段与宿主接入表，而不是口号、指标或装饰图标。

**Key Characteristics:**

- 工程送审图纸集：图框、标题栏、图纸编号、注册刻度。
- 冷调纸面：图纸白、蓝黑墨、制图蓝、复核红、制图黄。
- 只用规则线与色块建立层级；无圆角、无阴影、无装饰性渐变。
- 双字体系统：Bahnschrift/等线承担显示标题，Cascadia Mono 承担记录代码与标号。
- 红章是唯一高强调动作标记，旋转 -3° 至 -5°。
- 明暗两套主题共用同一图纸语法，暗色是夜间绘图室而非霓虹终端。

## Colors

调色板像一套印刷制图标准：冷纸、蓝黑墨、制图蓝、复核红和少量制图黄。`.impeccable/design.json` 中的 8 级 `tonalRamp` 是 Impeccable sidecar schema 要求的派生展示元数据，不是站点实际加载的额外 token；实际站点 token 以本节列出的 canonical 值和 `site/assets/site.css` 的明暗变量为准，品牌 mark 的 `#c23a18` 是固定资产描边。

### Primary

- **Drafting Blue** (#1d5b77): 主操作按钮、链接下划线、规则强调与 workflow 之外的制图蓝细节。暗色主题提升为 `--accent: #67adc9`。
- **Deep Drafting Blue** (#12425a): 主按钮悬停与正文链接悬停；对应 `--accent-strong`。

### Tertiary

- **Review Stamp Red** (#cf3b2f): 复核章、关键标记、错误与链接强调；暗色主题为 `--stamp: #ef685a`。深度色 `--stamp-deep: #9f2a22` 用于章内文字和 hover。
- **Drafting Yellow** (#e4b53c): 标题荧光笔、选中 tab 下划线、复制按钮 hover/focus；亮色墨色 `--marker-ink: #191b14`，暗色主题为 `--marker: #e1ba57`、墨色 `--marker-ink: #17180f`。
- **Deep Stamp Red** (#9f2a22): 章内文字、步骤编号和 receipt 强调值 `--stamp-deep`；暗色主题提升为 `--stamp-deep: #ff9a8d`。

### Workflow Syntax

- **Route Key Gold** (#e8c66a)、**Route Value Blue** (#a8d6e5)、**Route Dim Blue-Gray** (#8faeb4)、**Route Accent Coral** (#ff8d7d): 制图蓝面板内 JSON 示例的键、值、注释与警示标记，只在 workflow 区域使用。
- **Footer Register** (#a9bbb9): 深色页脚里的次级元信息 `--footer-muted`；暗色主题与 `--muted` 共用 `#9db0b1`。

### Neutral

- **Vellum White** (#eef0eb): 亮色页面基底 `--bg`。
- **Sheet White** (#f2f4ee): 图纸、面板与 receipt 的纸面层 `--bg-sheet`。
- **Recessed Rule Gray** (#dfe4dc): 右侧任务记录、receipt 标题栏与文件面板标题条的凹层 `--bg-recessed`。
- **Blue-Black Ink** (#111c22): 主文字、结构线、命令带和页脚 `--ink`。
- **Soft Ink** (#2c3d45): 正文与说明的次级墨色 `--ink-soft`。
- **Muted Register** (#52666b): 字段标签、注释和图纸编号 `--muted`；暗色主题对应 `--muted: #9db0b1`。
- **Route Blueprint Ground** (#123c4d): workflow 制图蓝大区 `--route-bg`；面板为 `--route-panel: #0d3241`。
- **Night Drafting Ground** (#0b151a): 暗色主题页面基底 `--bg`；sheet 为 `#0f1b21`，ink 为 `#edf1ec`。

### Named Rules

**The Vellum-and-Ink Rule.** 外层页面保持图纸白与蓝黑墨；大面积深色只出现在 workflow 制图蓝区、命令带和页脚。

**The Stamp-Only Red Rule.** 复核红只用于 PASS 章、关键标记、错误和链接下划线，不能拿来做普通按钮底色或大面积背景。

## Typography

**Display / Body / Label-Mono Fonts:** Bahnschrift, DIN Alternate, DengXian, Microsoft YaHei, sans-serif; Segoe UI, DengXian, Microsoft YaHei, sans-serif; Cascadia Mono, Cascadia Code, Consolas, monospace.

标题用 Bahnschrift 压缩到 86–89% 的窄体工业字形，中文回退到等线/微软雅黑；正文用 Segoe UI 与等线/微软雅黑；标号、文件名、命令和代码统一用 Cascadia Mono。全部为本机系统字体，不加载网络字体。

### Hierarchy

- **Display** (Bahnschrift/等线, 700, `clamp(3rem, 5.6vw, 5.25rem)`, line-height 0.98, letter-spacing -0.035em; English `clamp(2.65rem, 4.1vw, 3.7rem)`): 首屏主陈述，中文允许两行并以一件黄色标记承载重点。
- **Headline / Section** (700, `clamp(2.45rem, 4.7vw, 4.4rem)`, 0.99, tracking -0.035em): 每个图纸段落的主标题，与右侧导语形成 1.1:0.9 双栏。
- **Title / Panel** (650–700, 1.15–3.5rem, 1.02–1.2): 面板小标题 `clamp(1.9rem, 3vw, 2.7rem)`（手机 1.8rem），步骤标题 `clamp(1.24rem, 1.8vw, 1.52rem)`，宿主名 `clamp(1.15rem, 1.8vw, 1.52rem)`，事实条目 `clamp(1.18rem, 1.6vw, 1.42rem)`；404 标题为 `clamp(2rem, 4vw, 3.5rem)`，手机 1.9rem。
- **Body** (400, 1rem, 1.65; intro 1–1.12rem, 1.82): 说明文字，行宽 33–64ch。
- **Label / Register** (600, 0.75rem, 1.4–1.5, tracking 0.06–0.1em, uppercase): 图纸编号、标题栏字段、阶段索引、宿主类型和回执字段。

四个核心角色之外，`navigation-link`、`button`、`command`、`route-tab`、`receipt-value` 与 `stamp` 记录组件实际使用的局部音阶；`stamp` 的 1.65rem 是 receipt 章基准，hero 章为 1.4rem（手机 1.2rem），404 VOID 章为 1.85rem。其余组件标题、面板小字和移动端断点在核心音阶之间使用连续的光学字号（0.78–1.9rem，以及 display/section 与 404 巨型数字的响应式 `clamp()` 端点，404 上限为 `11.5rem`），让同一信息在不同屏宽保持图纸比例，不另立一套独立字体系统。

### Named Rules

**The Title-Block Voice Rule.** 大标题写可验证的事实与后果，不写空泛价值词；正文优先给出工件名、命令、字段和边界。

## Layout

- 站点外壳 `.shell` 宽 `min(100%, calc(80rem + var(--gutter) * 2))`，左右内边距 `var(--gutter)`，其中 `--gutter: clamp(1rem, 4vw, 3rem)`；680px 以下收为 `1rem`。
- 首屏图纸 `.hero-sheet.shell` 宽 `min(calc(100% - var(--gutter) * 2), 80rem)`，桌面两列为 `1.23fr / 0.77fr`（英文 `1.28fr / 0.72fr`），980px 以下折叠为单列；标题栏四列在 680px 以下变两列。
- 段落垂直节奏 `clamp(4.5rem, 9vw, 7.5rem)`，移动端 `4.2rem`；每段以 1px `--ink` 顶线开始（workflow 制图蓝区为 2px），段头为 `1.1fr / 0.9fr`、间距 `clamp(2rem, 6vw, 6rem)`。
- Workflow 是整幅制图蓝底，带 16px/96px 网格线；5 个 route tab 等宽，选中态使用 `--route-panel` 和 3px 黄色底线；680px 以下仍保留 5 列但隐藏文件名并改为纵向标签。
- Facts 为 1:1 双栏；receipt 为 3 列字段网格加右侧章位，680px 以下全部变单列；hosts 为 `0.84fr / 1.16fr` 搭配两列名册；start 为 `0.72fr / 1.28fr`。
- 断点：`min-width: 981px` 显示桌面导航；`max-width: 1120px` 隐藏品牌元信息；`max-width: 980px` 执行双栏到单栏的结构折叠；`max-width: 680px` 执行手机端压缩与回执重排。

## Elevation & Depth

完全平面，没有 `box-shadow`、`text-shadow`、`filter` 或 `backdrop-filter`。层级只来自纸面色阶（`--bg` → `--bg-sheet` → `--bg-recessed`）、1px/2px 规则线、实心命令带和叠印章。

**Shadow Vocabulary:** none — no shadow, glow, or blur tokens exist in `site/assets/site.css`.

**The Rule-Line Depth Rule.** 层级只能由纸面色阶、规则线和实心色块建立；禁止用阴影或模糊冒充深度。

### Motion

页面基线使用 `html { scroll-behavior: smooth }`，动效只承担状态反馈，不做入场编排或装饰性位移：

- **Skip link reveal**: `.skip-link` 的 `transform 0.16s ease-out` 在键盘聚焦或 hover 时把链接从 `translateY(-180%)` 放到可见位置。
- **Primary action nudge**: `.button-primary svg` 使用 `transform 0.18s ease-out`，hover 时向右平移 3px。
- **Route panel in**: 切换 tab 时 `.route-panel` 运行 `panel-in 0.32s ease-out`，从 `translateY(8px)`、opacity 0 落入制图蓝面板位。
- **Reduced motion**: `prefers-reduced-motion: reduce` 下 `scroll-behavior` 改为 `auto`，所有动画与过渡时长压缩到 `0.01ms` 且只迭代 1 次。

## Shapes

全部直角，`border-radius` 为 0。形状语言来自制图规范：

- **Hairline**: 1px `--line` / `--line-strong` 用于内部表格、字段和卡片边界。
- **Structural rule**: 2px `--ink` 用于图纸外框、标题栏上沿、workflow/start 段落顶线与 receipt 上下沿；命令带外沿为 1px `--ink`，复制按钮分隔为 1px `--band-line`。
- **Double-rule title block**: 2px 外沿配 1px 分格线，构成 header、titleblock 与 receipt 的签名骨架。
- **Stamp**: 2px 外框、内缩 3px 的 1px 内框，旋转 `-3deg` 到 `-5deg`；红章始终是方角矩形。
- **Registration marks**: 页首、图表和 404 中的短刻度、十字与索引块由 CSS 伪元素和边框画出，不依赖位图。

## Components

**Masthead & Navigation.** 吸顶纸面横条，下沿 1px 墨线；内容放在 `.shell` 中（`width: min(100%, calc(var(--shell) + var(--gutter) * 2))` 居中），左右留白为 `--gutter: clamp(1rem, 4vw, 3rem)`（680px 以下 1rem；横条高度 4rem、字标 1rem）。内联品牌 mark 为 1.55rem，带 `CWF–001 / REV 2.10.1` 登记号，字标用 `coworkflow` 斜杠红点。五项导航为为什么、任务图纸、项目记录、宿主、开始；桌面 981px 以上横排，980px 以下收起导航并显示菜单按钮，经 `data-nav-open` 展开为纸面抽屉。语言切换、主题切换和菜单按钮统一为 2.35rem 高；语言按钮宽度随文字（`width: auto`、`padding-inline: 0.65rem`），hover 反转墨色，focus 使用 3px `--focus` 外轮廓。

**Hero Drawing Sheet.** 2px 墨线图框内为双栏：左侧大标题、黄色荧光标记、黑色命令带与主次操作；右侧`--bg-recessed` 任务记录栈，以细规则线分五行；底部 proof strip 用 12 根长短刻度表示核对过程；右下角 -5° 红章覆盖在图框内，不遮挡正文。

**Command Band & Copy.** 1px 墨线黑带，`--band-bg` 底、等宽命令文字；右侧复制按钮由 1px 半透明竖线分隔。hover/focus 时按钮整块填 `--marker` 黄；680px 以下命令与按钮纵向堆叠，命令可换行，复制状态在下方单行显示。

**Route Tabs & Artifact Panel.** 五个等宽制图标签，编号方框 1.7rem；标签文字用 display 字体 `clamp(1.05rem, 1.55vw, 1.28rem)`/650，文件名用 0.75rem 等宽常规字重（不额外加粗）。选中态底色 `--route-panel`、文字 `--route-ink`、底部 3px 黄线。键盘方向键在 tab 间移动，`aria-selected` 与 `hidden` 同步；focus 外轮廓使用 `--route-focus`。680px 以下仍保留五列，标签纵向堆叠、字号降为 0.96rem，文件名隐藏。面板左侧为标题与说明，右侧 `.artifact` 为 1px `--route-line-strong` 边框、顶部栏、等宽代码区，保留水平滚动或移动端换行。

**File Panel & Fact Rows.** 左侧文件面板为 1px 墨线框、`--bg-sheet` 纸面和 `--bg-recessed` 标题条，内部用 0.78rem/1.9 等宽树状行；根和文件名用 `--ink`，目录用 `--accent-strong`/600，注释用 `--muted`，680px 以下树行允许换行而不横向裁切。右侧三条事实用 2.1rem 标记列加正文，条目之间用 `--line-strong` 顶线分隔，A/B/C 方块用红边强调。

**Review Receipt & Stamps.** receipt 用上下 2px 墨线定界，标题栏为 `--bg-recessed`；字段区为 3 列网格（`--line` 分隔，第三列去掉右边框、末行去掉下边框），`dt` 为 muted 等宽标签，`dd` 为等宽值；右侧章位 9.8rem，双框、`-4deg`、红字 `CHECKED / PASS`。680px 以下标题纵向、字段单列、字段恢复统一底线并去掉末行底线，章移到字段下方。

**Host Register.** 2px 墨线顶线下是 `HOST / INTEGRATION` 表头与两列八项宿主名册（Codex、Claude Code、OpenCode、ZCode、Qoder、Kimi Code、DeepSeek Harness、Pi）及机器级组件说明段；偶数项（每行右列）带 1px 左分隔，宿主名用 display 字，接入方式用 0.75rem 等宽字；680px 以下变单列并去掉竖分隔。

**Start Steps.** 三步垂直排布在 2px 顶线下，`01–03` 红字编号是步骤顺序信息而非装饰标签，与 1.24–1.52rem 标题并列，每步下方是黑色命令带与复制按钮；资源链接用红色 2px 下划线。

**404 Sheet.** `error-page` 以 `min-height: 100vh` 居中一张 2px 图框；顶部登记条为 `SHEET STATUS / 未签发` 与 `FIELD ISSUE: 404`，主体左列巨型红色 `404`，右列中英文说明（`这张图纸不存在。` / `This sheet was not issued.`）、返回中英文主页的两个按钮与旋转红章 `NOT ISSUED / VOID / no current revision`，底部登记条为 `CWF–001 / 404`、`NO ISSUED SHEET`、`CHECK THE ROUTE`；暗色主题沿用夜间图纸色。980px 以下主体改为单列、数字缩为 `clamp(4.8rem, 18vw, 8.5rem)`；680px 以下登记条纵向堆叠、主体内边距 `1.8rem 1rem 2rem`、数字 `clamp(4.5rem, 23vw, 6.5rem)`、标题 1.9rem、底栏内边距 `0.58rem 1rem`。

## Do's and Don'ts

### Do:

- **Do** 用 `1px`/`2px` 实线、冷纸底色和直角图框组织层级（`--bg`、`--bg-sheet`、`--ink`）。
- **Do** 让内容本身当视觉对象：文件名、命令、JSONL 字段、回执、指纹和宿主表直接排版出来。
- **Do** 保留图纸标号、标题栏、双线框、注册刻度和倾斜红章作为稳定签名元素。
- **Do** 在明暗主题中使用同一套图纸语法，暗色只改成夜间绘图室色值。
- **Do** 把 `--stamp` 红和 `--marker` 黄留给复核与关键动作，保持正文与 focus ring 的 WCAG AA 对比度。

### Don't:

- **Don't** 使用圆角卡片、胶囊标签、投影、玻璃拟态、发光或渐变文字。
- **Don't** 用装饰性渐变填色；workflow 的 `linear-gradient` 只允许作为 1px 制图网格线。
- **Don't** 使用远程字体、远程图片、`@import` 或 `@font-face`；站点必须离线可用。
- **Don't** 编造指标、客户 logo、基准或空泛的 AI 价值口号。
- **Don't** 把导航、命令、宿主或回执字段藏进装饰里；无 JS 时必须能完整阅读全部内容。
