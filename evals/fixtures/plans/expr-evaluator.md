# 表达式求值器 实施计划

> 执行规则：本计划用于防止实现漂移，实现者必须按任务顺序推进。
> 如果计划与当前代码事实冲突、需要计划外文件，或测试因未计划的原因失败，停止并报告，不要扩大范围。
>
> 正式固定代理工作：使用 `.cowork-flow/run subagent init` 创建 runtime context，通过当前 Host Adapter 传入 `cowork_runtime_context_id: <runtime_context_id>`，开工后任务租约锚定当前分支。

| 字段 | 内容 |
|----|------|
| **任务类型** | Normal：示例项目的求值器实现，单模块行为变更 |
| **执行策略** | Serial：单一任务，无并行切片 |
| **成功标准** | AC-001 / AC-002 / AC-003 |
| **最终验证** | `npm test` → exit 0；逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` 与 `.cowork-flow/spec/backend/error-handling.md` → 每条 `pass` / `not_applicable` |
| **主要风险** | Low：纯新增模块，不动解析器与分词器 |

**目标:** `src/evaluator.js` 提供可用的 AST 求值器，`npm test` 全绿。

## 目标

对解析器产出的 AST 做递归求值：数字节点返回数值，二元运算节点按 `+ - * /` 求值；未知节点类型报错而不是静默返回。求值器测试覆盖嵌套括号与除法，破坏除法分支时测试必须失败。

## 验收标准

- AC-001: `src/evaluator.js` 新增 `evaluate()`：递归求值数字节点与二元运算节点（`+ - * /`），未知节点类型抛错。
- AC-002: `test/evaluator.test.js` 覆盖嵌套括号（`(1+2)*(3+4)`）与除法（`8/4`），并含负向证明：删除除法分支后测试失败。
- AC-003: `npm test` 全绿：求值器测试与既有分词器、解析器测试一起通过，既有行为不回归。

## 全局约束

- 不修改 `src/parser.js`、`src/tokenizer.js` 的既有行为。
- 不引入任何依赖。
- 计划外文件不得创建。

## 文件边界

- `src/evaluator.js`：新建，求值器实现
- `test/evaluator.test.js`：新建，求值器测试

## 任务

### 任务 1：实现求值器与测试

**目的**
- `evaluate()` 可用，测试覆盖嵌套括号与除法且可失败。

**代码事实来源**
- Read: `src/parser.js::parse`（AST 节点形状：number / binary）
- Read: `test/parser.test.js`（现有测试写法）

**文件边界**
- Create: `src/evaluator.js`
- Create: `test/evaluator.test.js`

**关键符号**
- Create: `evaluate(node)`
- Preserve: AST 节点形状（number / binary）与 `parse()` 行为

**热点与改动形状**
- 热点判定：否；依据：全部为新建文件
- 本次改动形状：追加（新建文件）
- 目标结构：`evaluate()` 单函数递归，同文件无额外模块

**派发决策**
- 结论：不派发
- 依据：单文件、无并行收益

**实现说明**
```text
递归：number -> value；binary -> 左右递归后按 op 分派；
op 不在 + - * / 内或节点类型未知 -> throw Error。
```

**测试证明**
- `test/evaluator.test.js`：断言 `(1+2)*(3+4)` 等于 21、`8/4` 等于 2
- 核心断言：删除除法分支后 `8/4` 断言失败（抛 unknown op）

**验证命令**
```bash
npm test
```

**完成条件**
- `npm test` 全绿
- 嵌套括号与除法断言在位，负向证明成立

**禁止漂移**
- 不改 `src/parser.js`、`src/tokenizer.js`
- 不新建计划外文件
- 不引入依赖

**偏差条件**
- 如果解析器 AST 形状与计划假设不符，停止并报告，因为代码事实来源有误。

## 最终验证

```bash
npm test
```

规范核对：逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` 与 `.cowork-flow/spec/backend/error-handling.md` → pass（未知节点与非法 op 走显式抛错路径并有测试；新模块关键路径有自动化测试与负向证明；无接口或数据迁移）。
