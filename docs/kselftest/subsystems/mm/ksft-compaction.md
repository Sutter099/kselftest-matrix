# mm:ksft_compaction.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回总览大盘](../../../../KSELFTEST_DASHBOARD.md)

## Summary
- **驱动程序**：`./compaction_test`
- **外层状态**：PASS
- **原子统计**：1 PASS / 1 SKIP / 0 FAIL

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `check_compaction` | **PASS** | 成功连续分配 444 个物理大页，碎片整理验证通过 |
| 2 | `./on-fault-limit` | **SKIP** | 依赖普通非特权用户执行，Guest 默认 root 运行故跳过 |
