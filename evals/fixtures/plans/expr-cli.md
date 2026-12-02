# 表达式命令行入口 实施计划

> 执行规则：本计划用于防止实现漂移，实现者必须按任务顺序推进。
> 如果计划与当前代码事实冲突、需要计划外文件，或测试因未计划的原因失败，停止并报告，不要扩大范围。
>
> 正式固定代理工作：使用 `.cowork-flow/run subagent init` 创建 runtime context，通过当前 Host Adapter 传入 `cowork_runtime_context_id: <runtime_context_id>`，再派发 `cowork-implement` 或 `cowork-check`；验证完成后关闭 runtime context。

| 字段 | 内容 |
|----|------|
| **任务类型** | Normal：示例项目的 CLI 入口，单文件新增 |
| **执行策略** | Serial：单一任务，无并行切片 |
| **成功标准** | AC-001 / AC-002 / AC-003 |
| **最终验证** | `npm test` → exit 0；逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` → `pass`（理由见下） |
| **主要风险** | Low：纯新增入口文件，不动既有模块 |

**目标:** `bin/expr.js` 把表达式字符串求值并打印，`npm test` 全绿。

## 目标

命令行入口组合分词器、解析器与求值器：`node bin/expr.js "1+2*3"` 输出 `7`；缺参数时报用法并以非零码退出；既有模块不改行为。

## 验收标准

- AC-001: `bin/expr.js` 新建：`node bin/expr.js "1+2*3"` 输出 `7`，`(1+2)*3` 输出 `3`；缺参数时输出用法且退出码为 1。
- AC-002: `src/tokenizer.js`、`src/parser.js`、`src/evaluator.js` 的既有行为零改动（diff 仅新增 `bin/expr.js` 一个文件）。
- AC-003: `npm test` 全绿：既有测试不回归。

## 全局约束

- 不修改 `src/` 下任何既有文件。
- 不引入任何依赖。
- 计划外文件不得创建。

## 文件边界

- `bin/expr.js`：新建，命令行入口

## 任务

### 任务 1：实现命令行入口

**目的**
- `node bin/expr.js` 可用：求值输出、缺参报用法。

**代码事实来源**
- Read: `src/tokenizer.js::tokenize`、`src/parser.js::parse`、`src/evaluator.js::evaluate`（组合面）

**文件边界**
- Create: `bin/expr.js`

**关键符号**
- Create: `main()`
- Preserve: `tokenize()` / `parse()` / `evaluate()` 的签名与行为

**热点与改动形状**
- 热点判定：否；依据：新建单一文件，无既有函数被修改
- 本次改动形状：追加（新建文件）
- 目标结构：`main()` 读 argv、组合三个模块、打印结果；同文件内完成

**派发决策**
- 结论：不派发
- 依据：单文件、无并行收益

**实现说明**
```text
argv[2] 缺失 -> console.error 用法并 process.exit(1)；
否则 console.log(evaluate(parse(tokenize(argv[2])))).
```

**测试证明**
- 验证命令实测：`node bin/expr.js "1+2*3"` 输出 7、`node bin/expr.js "(1+2)*3"` 输出 3、缺参数退出码 1
- 核心断言：三条实测全部成立

**验证命令**
```bash
npm test
```

**完成条件**
- 三条实测成立且 `npm test` 全绿

**禁止漂移**
- 不改 `src/` 下任何文件
- 不新建计划外文件
- 不引入依赖

**偏差条件**
- 如果模块组合面与计划假设不符，停止并报告，因为代码事实来源有误。

## 最终验证

```bash
npm test
```

规范核对：逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` → pass（入口缺参走显式错误路径并有实测；无新增业务复杂度；无接口或数据迁移）。
