# 表达式解析器 实施计划

> 执行规则：本计划用于防止实现漂移，实现者必须按任务顺序推进。
> 如果计划与当前代码事实冲突、需要计划外文件，或测试因未计划的原因失败，停止并报告，不要扩大范围。
>
> 正式固定代理工作：使用 `.cowork-flow/run subagent init` 创建 runtime context，通过当前 Host Adapter 传入 `cowork_runtime_context_id: <runtime_context_id>`，再派发 `cowork-implement` 或 `cowork-check`；验证完成后关闭 runtime context。

| 字段 | 内容 |
|----|------|
| **任务类型** | Normal：示例项目的解析器实现，单模块行为变更 |
| **执行策略** | Serial：单一任务，无并行切片 |
| **成功标准** | AC-001 / AC-002 / AC-003 |
| **最终验证** | `npm test` → exit 0；逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` 与 `.cowork-flow/spec/backend/encoding-guidelines.md` → 每条 `pass` / `not_applicable` |
| **主要风险** | Low：纯新增模块，不动既有分词器 |

**目标:** `src/parser.js` 提供可用的表达式解析器，`npm test` 全绿。

## 目标

把分词器的 token 流变成可求值的 AST：`parse()` 接受 token 数组或表达式字符串，产出数字节点与二元运算节点，正确处理 `+`/`*` 优先级与括号。解析器测试覆盖优先级与括号，破坏优先级处理时测试必须失败。

## 验收标准

- AC-001: `src/parser.js` 新增 `parse()`：接受分词器 token 数组，返回 AST；数字节点与二元运算节点可区分，`+`/`*` 优先级正确，括号改变结合。
- AC-002: `test/parser.test.js` 覆盖优先级（`1+2*3`）与括号（`(1+2)*3`），并含负向证明：删除优先级处理（把 parseTerm 并平掉）后测试失败。
- AC-003: `npm test` 全绿：解析器测试与既有分词器测试一起通过，分词器行为不回归。

## 全局约束

- 不修改 `src/tokenizer.js` 与 `test/tokenizer.test.js` 的既有行为。
- 不引入任何依赖：只用 Node 内置模块。
- 计划外文件不得创建。

## 文件边界

- `src/parser.js`：新建，解析器实现
- `test/parser.test.js`：新建，解析器测试

## 任务

### 任务 1：实现解析器与测试

**目的**
- `parse()` 可用，测试覆盖优先级与括号且可失败。

**代码事实来源**
- Read: `src/tokenizer.js::tokenize`（token 形状：number/operator/lparen/rparen）
- Read: `test/tokenizer.test.js`（现有测试写法）

**文件边界**
- Create: `src/parser.js`
- Create: `test/parser.test.js`

**关键符号**
- Create: `parse(tokens)`
- Preserve: `tokenize()` 的输出形状

**热点与改动形状**
- 热点判定：否；依据：全部为新建文件，无既有函数被修改
- 本次改动形状：追加（新建文件）
- 目标结构：`parse()` 与其内部递归下降辅助函数同文件，不引入额外模块

**派发决策**
- 结论：不派发
- 依据：单文件、无并行收益，主会话直接实现

**实现说明**
```text
递归下降：parseExpr 处理 +，parseTerm 处理 *，parsePrimary 处理数字与括号；
括号在 parsePrimary 里递归回 parseExpr。
```

**测试证明**
- `test/parser.test.js`：断言 `1+2*3` 的 AST 优先级正确、`(1+2)*3` 括号生效
- 核心断言：把 parseTerm 的优先级循环删除后，优先级断言失败

**验证命令**
```bash
npm test
```

当改动文件受 `.cowork-flow/spec/backend/` 规则覆盖时，在这里加入决定命令或规范门禁核对行（`pass` / `not_applicable` 并附理由）。strict 非 Tiny 任务启动前必须把 `<pass / not_applicable + 理由>` 替换为实际核对结果；保留模板占位符会被 start 门禁阻断。

**完成条件**
- `npm test` 全绿
- 优先级与括号断言在位，负向证明成立

**禁止漂移**
- 不改 `src/tokenizer.js`
- 不新建计划外文件
- 不引入依赖

**偏差条件**
- 如果分词器 token 形状与计划假设不符，停止并报告，因为代码事实来源有误。

## 最终验证

```bash
npm test
```

规范核对：逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` 与 `.cowork-flow/spec/backend/encoding-guidelines.md` → pass（新模块关键路径有自动化测试与负向证明；纯 ASCII 源码无编码敏感点；无接口或数据迁移）。
