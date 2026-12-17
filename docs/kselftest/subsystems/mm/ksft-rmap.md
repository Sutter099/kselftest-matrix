# mm:ksft_rmap.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./rmap`
- **外层状态**：PASS (HIDDEN_SKIP)
- **原子统计**：0 PASS / 5 SKIP / 0 FAIL

## 说明
包含 5 个反向映射迁移遍历子项，全部因单 NUMA 拓扑输出 `Not enough NUMA nodes available` 跳过，需多 NUMA 节点解锁。
