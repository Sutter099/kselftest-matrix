# mm:ksft_thp.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`khugepaged`、`transhuge-stress`、`split_huge_page_test` 等
- **外层状态**：PASS (PARTIAL_SKIP)
- **原子统计**：190 PASS / 52 SKIP / 0 FAIL (总计 242 项断言)

## 说明
基础透明大页折叠、拆分、并发竞争全通（190项），52 项 Pagecache folio 拆分与 Swapin 折叠因无介质跳过。
