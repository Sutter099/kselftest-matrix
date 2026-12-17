# mm:ksft_gup_test.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./gup`、`./gup_longterm`
- **外层状态**：PASS
- **原子统计**：92 PASS / 0 SKIP / 0 FAIL

## Atomic Testcases (逐项断言表)

| 序号 | 测试项名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `gup` 基础固定测试 | **PASS** | `get_user_pages_fast` 快速页面固定通过 (60 项断言) |
| 2 | `gup_longterm` 长期固定测试 | **PASS** | 长期固定与文件系统页面迁移安全拦截通过 (32 项断言) |
