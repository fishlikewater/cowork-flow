# expr-lab

供恢复对照实验使用的示例项目：一个极小的四则运算表达式库。

- `src/tokenizer.js`：把表达式字符串拆成 token（数字、运算符、括号）。
- `test/tokenizer.test.js`：分词器的 Node 内置测试。

运行测试：

```bash
npm test
