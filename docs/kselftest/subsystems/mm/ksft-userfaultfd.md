# mm:ksft_userfaultfd.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./uffd-unit-tests`、`./uffd-stress` 等
- **外层状态**：PASS
- **原子统计**：34 PASS / 85 SKIP / 0 FAIL

## 说明
匿名页与大页多线程缺页注入全通 (34项)，写保护部分因未开启专用标志跳过 (85项)。
