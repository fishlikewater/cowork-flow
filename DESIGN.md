---
name: cowork-flow GitHub Pages
description: "A clothbound field ledger that keeps project facts, five stage plates, and a bound review seal on warm paper."
colors:
  bg: "#e7eae2"
  bg-deep: "#dce1d7"
  surface: "#fcf8ee"
  ink: "#1b2428"
  ink-soft: "#354447"
  muted: "#53605d"
  cover: "#122a44"
  cover-deep: "#0b1c2f"
  cover-raised: "#1b3a5c"
  cover-ink: "#f7f1e4"
  cover-muted: "#ded7c9"
  cover-gold: "#f0bf7b"
  accent: "#c23a18"
  accent-hover: "#9f2f13"
  accent-bright: "#ff9a78"
  accent-soft: "#f7dfd5"
  saffron: "#c2872d"
  cobalt: "#255fa8"
  eucalyptus: "#2f7d6d"
  plum: "#6b4c8a"
  plate-saffron: "#9a5c10"
  plate-cobalt: "#24589a"
  plate-eucalyptus: "#256c5d"
  plate-plum: "#5f4380"
  plate-vermilion: "#b63617"
  paper: "#fbf6ea"
  paper-strong: "#fffdf7"
  paper-ink: "#1b2428"
  paper-soft: "#3e4b4d"
  paper-muted: "#625a4f"
  paper-wash: "#f1e8d7"
  code-bg: "#fffdf7"
  code-ink: "#253035"
  tok-dim: "#56615b"
  tok-key: "#1f528f"
  tok-value: "#246357"
  tok-accent: "#9f2f13"
  tree-folder: "#8a5510"
  chip-green-bg: "#dceae3"
  chip-green-ink: "#1b5749"
  chip-gold-bg: "#f3e5cb"
  chip-gold-ink: "#6f470e"
typography:
  display:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "clamp(2.85rem, 5.1vw, 4.9rem)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.025em"
  headline:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "clamp(2.3rem, 4vw, 3.75rem)"
    fontWeight: 700
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  title:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "clamp(1.55rem, 2.4vw, 2.1rem)"
    fontWeight: 700
    lineHeight: 1.16
    letterSpacing: "-0.02em"
  body:
    fontFamily: '"Segoe UI", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif'
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.85
    letterSpacing: "0em"
  lede:
    fontFamily: '"Segoe UI", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif'
    fontSize: "1.05rem"
    fontWeight: 400
    lineHeight: 1.85
    letterSpacing: "0em"
  label:
    fontFamily: '"Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", "Maple Mono NF CN", monospace'
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0.04em"
  navigation:
    fontFamily: '"Segoe UI", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif'
    fontSize: "0.88rem"
    fontWeight: 400
    lineHeight: 1.65
    letterSpacing: "0em"
  button:
    fontFamily: '"Segoe UI", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif'
    fontSize: "0.9rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "0em"
  command:
    fontFamily: '"Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", "Maple Mono NF CN", monospace'
    fontSize: "0.86rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  route-tab:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "1.04rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  ledger-entry:
    fontFamily: '"Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", "Maple Mono NF CN", monospace'
    fontSize: "0.8rem"
    fontWeight: 600
    lineHeight: 1.65
    letterSpacing: "0em"
  receipt-value:
    fontFamily: '"Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", "Maple Mono NF CN", monospace'
    fontSize: "0.81rem"
    fontWeight: 400
    lineHeight: 1.65
    letterSpacing: "0em"
  stamp:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "0.06em"
  host-name:
    fontFamily: 'Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif'
    fontSize: "1.03rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.01em"
rounded:
  sm: "6px"
  md: "10px"
  lg: "16px"
  xl: "20px"
  pill: "999px"
spacing:
  xs: "0.55rem"
  sm: "0.8rem"
  md: "1.25rem"
  lg: "2rem"
  section: "clamp(4.5rem, 8vw, 7.5rem)"
  shell: "76rem"
components:
  navigation:
    backgroundColor: "{colors.cover}"
    textColor: "{colors.cover-ink}"
    typography: "{typography.navigation}"
    padding: "0 0"
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.cover-ink}"
    typography: "{typography.button}"
    rounded: "{rounded.pill}"
    padding: "0.76rem 1.3rem"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
    textColor: "{colors.cover-ink}"
    rounded: "{rounded.pill}"
  button-quiet:
    textColor: "{colors.cover-ink}"
    typography: "{typography.button}"
    padding: "0.76rem 0.15rem"
  command-band:
    backgroundColor: "{colors.cover-deep}"
    textColor: "{colors.cover-ink}"
    typography: "{typography.command}"
    rounded: "{rounded.md}"
    padding: "0.48rem 0.55rem 0.48rem 1rem"
  ledger-sheet:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.ledger-entry}"
    rounded: "{rounded.lg}"
    padding: "1.55rem 1.5rem 1.3rem 2.05rem"
  route-tab-selected:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.route-tab}"
    rounded: "{rounded.md}"
    padding: "0.82rem 0.8rem 0.76rem"
  receipt:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.receipt-value}"
    rounded: "{rounded.lg}"
    padding: "1.25rem 1.5rem 1.35rem"
  stamp:
    textColor: "{colors.accent}"
    typography: "{typography.stamp}"
    rounded: "{rounded.sm}"
    padding: "0.7rem 0.9rem"
  host-register:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.paper-ink}"
    typography: "{typography.host-name}"
    rounded: "{rounded.lg}"
    padding: "0.45rem 1.35rem 1.3rem"
---

# Design System: cowork-flow GitHub Pages

## Overview

**Creative North Star: "Clothbound Field Ledger"**

站点是一本被团队认真保管的工作账，而不是一张产品宣传单。第一眼是深靛蓝布面封面，书脊上压着朱红书签；翻开后是暖色无涂布纸页，五个色版把目标、计划、范围、证据与复核按顺序登记下来。页面要让访客感到：这份记录属于项目，换一个会话、宿主或人，仍然能从同一页继续。

它拒绝了被否定的冷硬工程送审图纸集，也拒绝了通用 AI 落地页的居中口号、指标英雄区、图标卡片栅格和玻璃光晕。深靛蓝只负责封面式段落，正文回到冷调亚麻桌面上的暖纸页；页面的“作者感”来自真实文件名、阶段色版、命令、回执字段与一个克制的 PASS 印，而不是虚构的客户、增长数字或装饰图标。

**Key Characteristics:**

- 布面工作账：深靛蓝封面、朱红书签、暖纸内页和五色阶段账页。
- 冷亚麻底与暖纸页形成清楚对照，深色主题是同一本账在台灯下继续工作。
- 五色色版只标识五个阶段；正文、状态与印文同时依靠文字和形状，不只靠颜色。
- 标题用衬线字体写短句，正文用人文无衬线，记录、命令与字段用等宽字体。
- 柔和纸页投影与轻微旋转只表达纸张叠放，不用发光、玻璃或嵌套卡片壳。
- 明暗主题、中英文与 404 共用同一套记账语法，离线可用且保留完整键盘交互。

## Colors

调色板由深靛蓝布面、冷调亚麻底、暖色纸页、蓝黑墨、朱红印与五色阶段色版组成。`.impeccable/design.json` 中的 8 级 `tonalRamp` 是 Impeccable sidecar schema 要求的派生展示元数据，不是站点实际加载的额外 token；实际颜色以本节的 canonical 值、明暗 theme 变量与 `site/assets/site.css` 为准，品牌 mark 的 `#c23a18` 描边是固定资产。

### Primary

- **Vermilion Ribbon & Seal** (#c23a18): 书签、主操作按钮、复核印、PASS 状态和错误强调 `--accent`。
- **Deep Vermilion** (#9f2f13): 主按钮 hover、浅色纸上的 PASS 文本与深色链接 `--accent-hover`。
- **Lifted Coral** (#ff9a78): 深色封面和暗色主题下保持可读的朱红 `--accent-bright`。
- **Soft Vermilion Wash** (#f7dfd5): PASS 胶囊与复核状态的浅色底 `--accent-soft`，暗色主题改为半透明暖红。

### Stage Plates

- **Saffron Plate** (#c2872d) 与 **Deep Saffron Plate** (#9a5c10): 目标、计划要点与编号 01。
- **Cobalt Plate** (#255fa8) 与 **Deep Cobalt Plate** (#24589a): 计划、主要操作和编号 02，也用于 hero 账页的后衬纸。
- **Eucalyptus Plate** (#2f7d6d) 与 **Deep Eucalyptus Plate** (#256c5d): 范围、事实核对与编号 03。
- **Muted Plum Plate** (#6b4c8a) 与 **Deep Plum Plate** (#5f4380): 实施切片与编号 04。
- **Deep Vermilion Plate** (#b63617): 复核阶段编号 05 与三步开始的编号底色。

### Neutral

- **Cold Linen Ground** (#e7eae2): 亮色页面基底 `--bg`，让暖纸页与它形成温度差。
- **Deep Linen** (#dce1d7): `--bg-deep`，用于 hosts 段落底与表格隔行。
- **Soft Surface** (#fcf8ee): `--surface`，亮色表格容器底。
- **Bookcloth Ultramarine** (#122a44): 封面、页眉、workflow、start 与 404 的 `--cover`。
- **Deep Bookcloth** (#0b1c2f): 页脚、命令带与暗色封面底 `--cover-deep`；**Raised Bookcloth** (#1b3a5c) 为 `--cover-raised`。
- **Warm Cover Ink** (#f7f1e4): 布面上的主文字 `--cover-ink`，也是两套主题里朱红按钮、skip link、选中文字、复制按钮 hover 与五色阶段编号的反白字（暗色主题保持浅色 `#f8f2e6`，不跟随 `--paper-strong` 变深）；**Cover Muted** (#ded7c9) 用于布面上的次级说明；**Cover Gold** (#f0bf7b) 用于首屏主句第二行、布面/封面的 focus 轮廓与 quiet 链接 hover。
- **Blue-Black Ink** (#1b2428): 正文与纸面主文字 `--ink` / `--paper-ink`；**Soft Ink** (#354447) 与 **Muted Ink** (#53605d) 分别承担次级正文和说明。
- **Warm Uncoated Paper** (#fbf6ea): `--paper`，账页、回执、宿主名册与步骤卡；**Paper Strong** (#fffdf7) 用于文件面板标题栏与品牌反白；**Paper Soft** (#3e4b4d) 与 **Paper Muted** (#625a4f) 是暖纸上的次级墨和注释墨；**Paper Wash** (#f1e8d7) 是纸上的浅色字段底。
- **Code Paper** (#fffdf7)、**Code Ink** (#253035)、**Token Dim** (#56615b)、**Token Key** (#1f528f)、**Token Value** (#246357)、**Token Accent** (#9f2f13) 与 **Tree Folder** (#8a5510): 文件树与代码示意的语法配色。
- **Ready Chip** (#dceae3) / **Ready Ink** (#1b5749) 与 **Component Chip** (#f3e5cb) / **Component Ink** (#6f470e): 宿主接入方式的两种状态胶囊。
- **Dark Ledger Theme:** `--bg: #0f1d2b`、`--bg-deep: #0b1723`、`--surface: #17293b`、`--cover: #0c1b2c`、`--cover-deep: #07131f`、`--cover-raised: #16324d`、`--paper: #182a3e`、`--paper-strong: #1d3249`、`--paper-wash: #223a54`、`--code-bg: #101f31`、`--code-ink: #eae3d5`；文字为 `--ink / --paper-ink: #f4eee2`、`--ink-soft / --paper-soft: #d7dedb / #d3dbd9`、`--muted: #b9c6c2`、`--paper-muted: #bac5bf`。暗色把阶段色提升为 `#d9a04f / #4c86d6 / #55ac99 / #a37bc4`，朱红印与暗色纸面链接改用 `#ff9a78`。`--cover-ink / --cover-muted / --cover-gold` 在暗色主题保持暖白/金色；`--paper-strong` 在暗色只是深色纸面与标题栏背景，不用作朱红或色版上的反白前景。

### Named Rules

**The Bookcloth-and-Paper Rule.** 大面积深靛蓝只承担封面、workflow、start 与页脚；阅读区必须回到冷亚麻底与暖纸页，不能把整站铺成深色。

**The Seal-Only Vermilion Rule.** 朱红只用于书签、主按钮、复核印、PASS 状态与错误强调，不拿来做普通装饰、大面积背景或标题渐变。

**The Derived-Ramp Rule.** `.impeccable/design.json` 中的 8 级 `tonalRamp` 是派生展示元数据，不是站点加载的额外 token；实际颜色以前面的 canonical 与 `site/assets/site.css` 为准。

## Typography

**Display / Body / Label-Mono Fonts:** Georgia, "Iowan Old Style", "Palatino Linotype", "Book Antiqua", "Songti SC", "Noto Serif SC", "Source Han Serif SC", SimSun, serif; "Segoe UI", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif; "Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", "Maple Mono NF CN", monospace.

标题用 Georgia 与宋体回退建立编辑感，不加载任何远程字体；中文大字回退到宋体或思源宋体，英文保留 Georgia 的衬线节奏。正文用 Segoe UI 与苹方/微软雅黑，保持界面清楚；文件名、标签、命令、字段和印文统一用 Cascadia Mono 或 Consolas，让记录像被抄写进账本。

### Hierarchy

- **Display** (Georgia/宋体, 700, `clamp(2.85rem, 5.1vw, 4.9rem)`, line-height 1.06, letter-spacing -0.025em; 手机 `clamp(2.45rem, 11.5vw, 3.5rem)`): 首屏主陈述，中文两行，英文在桌面可三行；第二行用 `--cover-gold` 强调，不用渐变。
- **Headline / Section** (700, `clamp(2.3rem, 4vw, 3.75rem)`, line-height 1.08, letter-spacing -0.025em; 手机 `clamp(2.05rem, 9.2vw, 2.85rem)`): 每个阅读段落的主标题，与右侧导语形成 `1fr / 0.95fr` 双栏。
- **Title / Panel** (700, `clamp(1.55rem, 2.4vw, 2.1rem)`, line-height 1.16, letter-spacing -0.02em; 手机 `clamp(1.45rem, 7vw, 1.85rem)`): workflow 五页的纸面标题；账页标题 1.42rem（手机 1.2rem），事实条目与步骤标题 1.28rem（手机 1.16–1.18rem），宿主名 1.03rem。404 标题为 `clamp(2rem, 4vw, 3.25rem)`，手机 `clamp(1.9rem, 9vw, 2.5rem)`；404 大数字为 `clamp(5rem, 12vw, 8.5rem)`，手机 5rem。
- **Body** (400, 1rem, line-height 1.85): 阅读正文，宽 32–36rem；hero 导语 1.05rem / 1.85（手机 0.98rem / 1.8），段落导语 0.98rem / 1.85，事实说明 0.92rem / 1.78，步骤说明 0.86rem / 1.75。
- **Label / Register** (Cascadia Mono, 600, 0.75rem, line-height 1.5, letter-spacing 0.04em): 账页栏目、文件名、路径、回执字段、宿主类型与页脚元信息；账页代码行用 0.8rem / 600，手机 0.76rem；回执字段值为 0.81rem 等宽常规。
- **Stamp / Seal** (Georgia, 700, receipt 1.25rem / 1.05 / 0.06em; hero 圆印 strong 1rem; 404 印 strong 0.95rem): 朱红复核印；圆印和 404 印的标签/小字为 0.72–0.75rem，等宽大写，保证不溢出印圈。

### Named Rules

**The Ledger-Voice Rule.** 标题用短句讲清交接事实与后果，正文让文件名、命令、指纹和回执字段承担可信度，不写空泛价值词。

## Layout

- 站点外壳 `.shell` 宽 `min(calc(100% - 3rem), 76rem)` 居中；680px 以下改为 `min(calc(100% - 2rem), 76rem)`。阅读段落的垂直节奏为 `clamp(4.5rem, 8vw, 7.5rem)`，手机 3.9rem。
- Hero 为全宽深靛蓝布面，`padding-top: clamp(3.5rem, 6vw, 5.5rem)`；内部两列 `1.04fr / 0.96fr`，间距 `clamp(2.5rem, 5vw, 5rem)`，底部留白 `clamp(3.75rem, 6vw, 5.75rem)`。左侧文案最大 41rem；右侧账页栈最大 31rem。980px 以下 hero 单列、间距 3rem；680px 以下上内边距 2.6rem、账页内边距收为 `1.25rem 1rem 1.1rem 1.65rem`。
- Why 为 `0.92fr / 1.08fr` 双栏，间距 `clamp(2rem, 6vw, 5.5rem)`；对照表在 0.55rem 纸面内衬里，桌面 `min-width: 34rem` 且外层可横向滚动，680px 以下改 `table-layout: fixed`、三列自适应、取消滚动，保证 390px 不溢出。
- Workflow 与 Start 都是深靛蓝全宽段落，顶部右上角有柔和的 `--cover-glow` 径向光。workflow 的 5 个 route tab 等宽五列，间距 0.3rem；tab 顶部圆角 10px，选中纸页与下方 `route-panels` 连成同一张纸，消除外层卡片壳。面板内部 `0.9fr / 1.1fr`，间距 `clamp(1.6rem, 4vw, 3.5rem)`，内边距 `clamp(1.5rem, 3vw, 2.5rem)`；980px 以下单列。
- Facts 为 `1.04fr / 0.96fr`，间距 `clamp(2rem, 5vw, 4.5rem)`；文件树桌面可横向滚动，680px 以下允许换行。复核回执在事实区下方，`minmax(0, 1fr) auto` 两列，左侧 2 列字段网格，右侧朱红印。
- Hosts 为 `0.82fr / 1.18fr`，间距 `clamp(2rem, 5vw, 4.5rem)`；宿主名册两列，680px 以下单列并恢复每行底线。Start 为 `0.82fr / 1.18fr`，右侧三步垂直排列，间距 0.95rem。
- 断点只有两档：`max-width: 980px` 执行导航收起、双栏到单栏；`max-width: 680px` 执行手机端压缩、route tab 图标化、表格取消滚动、回执与名册重排。另有 `prefers-color-scheme: dark` 与独立 `[data-theme]` 覆盖。

## Elevation & Depth

层级来自布面、纸页、纸面浅色槽和柔和纸张投影。阴影只出现在被托起的对象上：hero 账页与 404 账页使用 `--shadow-paper`，表格容器、文件面板、回执、宿主名册使用 `--shadow-card`；主按钮、命令带、账页背衬和移动导航使用较小局部阴影。纸上不使用发光、毛玻璃或 `backdrop-filter`。

**Shadow Vocabulary:**

- **paper-lift**: `0 34px 70px -38px rgba(5, 17, 30, 0.62), 0 12px 26px -18px rgba(5, 17, 30, 0.4)` — `--shadow-paper`，hero 账页、404 账页；暗色为 `0 36px 74px -34px rgba(0, 0, 0, 0.82), 0 12px 26px -18px rgba(0, 0, 0, 0.6)`。
- **card-rest**: `0 20px 44px -32px rgba(27, 36, 40, 0.34)` — `--shadow-card`，对照表、文件面板、回执、宿主名册；暗色为 `0 20px 48px -30px rgba(0, 0, 0, 0.62)`。
- **object-edge**: 主按钮 `0 14px 28px -16px rgba(0, 0, 0, 0.6)`、命令带 `0 18px 34px -24px rgba(0, 0, 0, 0.7)`、账页背衬 `0 20px 40px -26px rgba(0, 0, 0, 0.5)`、书签 `0 6px 12px rgba(120, 30, 10, 0.28)`、步骤卡 `0 20px 36px -28px rgba(0, 0, 0, 0.62)`、移动导航 `0 22px 44px -20px rgba(0, 0, 0, 0.66)`。

**The Paper-Lift Rule.** 阴影只用来表达纸张或小物件被托起；不发光、不玻璃、不让每个卡片都悬浮，阅读区必须保持哑光纸感。

### Motion

- **page-settle**: 首屏账页 0.8s `cubic-bezier(0.2, 0.75, 0.25, 1)` 从 `translateY(18px) rotate(1.6deg)` 落到 `rotate(-1deg)`，只用于首次入场。
- **panel-in**: 切换 route tab 时，面板 0.3s `ease-out` 从 `translateY(7px)` 与透明度 0 落位，不做横向滑动。
- **Micro-feedback**: 主按钮 hover 上移 2px、箭头右移 3px；导航下划线 0.22s `scaleX`；复制按钮按下下移 1px；主题与语言胶囊 0.2s 变色；skip link 0.2s 从顶部滑入。
- **Reduced motion**: `prefers-reduced-motion: reduce` 下 `scroll-behavior` 改为 `auto`，所有动画与过渡压缩到 `0.01ms` 且只迭代 1 次。

## Shapes

圆角按物件角色区分：纸页与卡片 `6 / 10 / 16 / 20 / 999px`，对应 `--radius-sm / md / lg / xl / pill`。账页与 404 用 16–20px 圆角模拟纸张裁边；阶段色版、宿主状态与标签用胶囊；主按钮为全圆角胶囊；小色版与回执印用 6px 小圆角。品牌 mark 是独立的小圆角纸签，保留 `#c23a18` 的对勾描边。

- **Ribbon Bookmark**: hero 账页左侧以 `.ledger-sheet::before` 画 0.42rem 朱红竖带，底部用 `::after` 画三角缺口；404 账页以 `.error-sheet::before` 画 0.5rem 宽、5.2rem 高的朱红书签条。书签只表达“这一页是当前工作页”。
- **Ledger Stack**: `.ledger-stack` 用 cobalt（旋转 3.2°）与 saffron（旋转 -2.6°）两层衬纸托起暖纸主账页（旋转 -1°），轻微旋转与纸张阴影形成实体书页叠放。
- **Stamps**: `.seal` 为圆形双圈朱红印（旋转 -6°、内圈 inset 3px）；`.receipt-stamp` 为小圆角矩形双线印（旋转 -2.5°）；404 `.error-stamp` 为更扁的长条印（旋转 -2°）。印文都用等宽大写字，状态同时由 `PASS` / `404` / `MISSING` 文字表达。
- **Rules and Dividers**: 纸面用 1px `--paper-line` 分隔行、边框与表头；强调用 `--paper-line-strong` 或朱红 2px 边；布面用低透明度暖白分隔。没有工程图框、十字刻度或表格外的直角图框。

## Components

**Masthead Navigation.** 吸顶深靛蓝横条，高 4.5rem；左侧是 2rem 的纸签 mark、1.28rem 衬线字标 `cowork/flow`（斜杠为 `--accent-bright`）和等宽登记号 `FIELD LEDGER · VOL. 2.10.1`。中间五项导航用 0.88rem 文字、0.86 透明度，hover 时 2px 朱红渐变线从左展开；右侧语言胶囊、主题按钮与菜单按钮均为 2.4rem 高的圆形/胶囊控件。980px 以下隐藏登记号与横排导航，显示菜单按钮；展开抽屉为 `--cover-deep`、16px 圆角并带局部投影。无 JS 时导航保持可见并换行。

**Primary & Quiet Buttons.** 主按钮 `.button-primary` 为朱红胶囊，0.9rem/600，内边距 `0.76rem 1.3rem`，使用 `--cover-ink` 暖白反字（亮/暗主题 normal 4.77:1 / 4.81:1，hover 6.46:1 / 6.01:1），hover 变成 `--accent-hover`、上移 2px、箭头右移 3px，active 回到 0 位移并收小阴影。次级 `.button-quiet` 无填充、只保留底部 1px 暖白内阴影下划线，hover 把文字与下划线改为 `--cover-gold`，active 下移 1px、透明 0.82。全局 focus 为 3px 轮廓（纸面用 `--accent`，暗色非 workflow 用 `--accent-bright`，封面/页眉/页脚用 `--cover-gold`，offset 3px）；workflow 内保持 `--route-focus`。

**Command Band & Copy.** hero 的 `.command-band` 是半透明深布面纸槽，1px 暖白边、10px 圆角、局部投影；等宽命令 0.86rem / 1.6。右侧复制按钮最小高 2.2rem、6px 圆角、0.8rem/600，默认半透明暖白底，hover 变朱红并继续使用 `--cover-ink` 反字（4.77:1 / 4.81:1），active 下移 1px，focus 在封面上用 `--cover-gold`。680px 以下命令带改为纵向、复制按钮靠左。Start 步骤里的 `.command` 改用暖色 `--code-bg` 槽与 1px 纸线，命令 0.8rem、可换行，复制状态由 `aria-live` 文本给出。

**Ledger Sheet & Seal.** hero 右侧暖纸账页 `.ledger-sheet` 使用 16px 圆角、`--shadow-paper`、-1° 旋转与左侧朱红书签；`.ledger-entry` 三列为 1.9rem 色版编号、可换行文件名、状态胶囊，`entry-body code` 0.8rem（手机 0.76rem）且允许断行，不用省略号截断。页脚 `CHECKED · rr-… · bound` 配合 6.4rem 双圈圆印，暗色主题圆印与 PASS 状态改用 `--accent-bright`。

**Route Tabs & Artifact Panel.** 五列等宽 route tab，顶部 10px 圆角，每项由 1.65rem 深色版编号（`--cover-ink` on `--plate-*`，4.77:1–7.24:1）、1.04rem 衬线标签与 0.72rem 等宽文件名组成；文件名和 artifact 路径允许换行，不用省略号截断。选中项底色与下方纸面相同，形成一本打开的账，按下时下移 1px。面板用纸面、0.9/1.1 双栏，左侧标题 `clamp(1.55rem, 2.4vw, 2.1rem)`，右侧 `.artifact` 只有上下 1px 纸线、无左右边框与阴影，头部浅色 `--paper-wash` 与阶段色点，代码区 `--code-bg`、0.8rem 等宽字。focus 在 workflow 内用 `--route-focus: #a9c6ff` 的 3px 外轮廓。680px 以下五个 tab 仍一行五列，文件名隐藏、图标居中，面板单列且代码换行。

**File Tree & Fact Rows.** `.file-panel` 为暖纸 20px 圆角面板，顶部标题栏用 `--paper-strong`、0.75rem 等宽；文件树在 `--code-bg` 上用 0.8rem / 1.82 等宽字，根目录为蓝色加粗，文件夹为深金，文件为绿色，注释为灰绿。右侧三条事实每行 `2rem` 深色版标记（A/Saffron、B/Cobalt、C/Eucalyptus，`--cover-ink` 反字）+ 1.28rem 衬线标题 + 0.92rem 说明，行间 1px 线；680px 以下树自动换行、标记收为 1.7–1.8rem。

**Review Receipt & Stamps.** `.receipt` 为暖纸 16px 圆角、`--shadow-card` 与 1px 纸线；头部用 0.75rem 等宽标签与纸线。字段区两列，`dt` 为 0.75rem 等宽纸灰，`dd` 为 0.81rem 等宽墨色，`pass` 值用 `--eucalyptus`。右侧 `.receipt-stamp` 最小宽 9.2rem、2px 朱红边、6px 圆角、旋转 -2.5°，`CHECKED / PASS / bound to change set` 三行；暗色与 404 印改用 `--accent-bright`。680px 以下回执单列、字段两列间距收紧、印移到左侧。

**Host Register.** `.hosts` 段落在冷调深亚麻底上；`.hosts-register` 是暖纸 16px 圆角名册，顶部 0.75rem 等宽表头。两列八行宿主名用 1.03rem 衬线 700，右侧 `.host-type` 为胶囊状态：初始化即用是 `--chip-green-bg / ink`，机器级组件是 `--chip-gold-bg / ink`；底部 `.host-note` 解释机器级安装命令，内联 code 用 `--paper-wash`。680px 以下名册单列。

**Start Steps & Resource Links.** Start 是带径向光的深靛蓝段落，左侧资源链接为 0.8rem 暖白边胶囊；右侧三步为暖纸 16px 圆角卡、局部投影。每步顶部 2rem 色版编号（01 朱红、02 钴蓝、03 桉绿）、1.28rem 衬线步骤名、0.86rem 说明与暖底命令槽。680px 以下资源胶囊换行、步骤单列、命令与复制按钮纵向。

**Missing Ledger Sheet (404).** 404 沿用深靛蓝布面 + 暖纸页：`.error-page` 全高铺布面径向光，顶部为品牌与中英文切换药丸；主纸页 `.error-sheet` 最大宽 46rem、20px 圆角、`--shadow-paper`，左上角有朱红书签。左列 404 大数字为 `--accent`（暗色 `--accent-bright`）、`clamp(5rem, 12vw, 8.5rem)`；右列标题 `clamp(2rem, 4vw, 3.25rem)`，中文说明 0.98rem、英文 0.88rem 纸灰；下方主/次按钮（主按钮 `--cover-ink` 反字）与 `MISSING 404 no record at this address` 长条印。次要按钮 hover 在亮色用 `--accent`（4.98:1），暗色改用 `--accent-bright`（7.05:1）。680px 以下纸页单列，标题 `clamp(1.9rem, 9vw, 2.5rem)`，数字 5rem。

**Footer.** 页脚为 `--cover-deep` 深布面，三组内容弹性排布：品牌小 mark 与说明、暖白次级文档链接、等宽 `cowork-flow · VOL. 2.10.1 · MIT`；移动端改为纵向并保留换行。

## Do's and Don'ts

### Do:

- **Do** 用冷亚麻桌面与暖纸页形成阅读区底色，深靛蓝只承担封面、workflow、start 与页脚。
- **Do** 让真实工件当主角：`decision-anchor.md`、`plan.md`、`implement.jsonl`、`evidence.jsonl`、`review.jsonl`、指纹与八个宿主名称。
- **Do** 保留五个阶段色版与朱红书签/复核印的固定角色，同时用文字、图标与 ARIA 状态表达，不只靠颜色。
- **Do** 用柔和纸页阴影与少量旋转表现纸张叠放，保持正文与交互的 WCAG AA 对比度。
- **Do** 在朱红底与五色深色版上用 `--cover-ink` 反白字；暗色主题里它仍是暖白，保证按钮、skip link、复制按钮 hover 与阶段编号始终达到 AA。
- **Do** 让明暗主题、中英文和 404 共用同一本账，无 JS 时仍可阅读全部五个面板与三条命令。

### Don't:

- **Don't** 回到工程送审图纸集：不要图框、图号、标题栏、图纸网格、巨型黑体压荧光块或倾斜大红章当主视觉。
- **Don't** 使用渐变文字、玻璃拟态、霓虹发光、图标卡片栅格、虚构指标或通用 AI 落地页口号。
- **Don't** 把 `.impeccable/design.json` 的 `tonalRamp` 当作实际加载 token，也不要改动品牌 mark 的 `#c23a18` 描边。
- **Don't** 引入远程字体、远程图片、远程脚本、`@import` 或 `@font-face`；站点必须离线可用。
- **Don't** 把工作账页拆成层层嵌套的卡片壳；route tabs 与面板应连成同一张纸。
- **Don't** 把 `--paper-strong` 当作朱红或色版上的反白前景字：它在暗色主题是深色纸面背景，只在文件标题栏等纸面区域作背景。
