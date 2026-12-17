# mm:ksft_migration.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./migration`
- **外层状态**：PASS (HIDDEN_SKIP)
- **原子统计**：0 PASS / 6 SKIP / 0 FAIL

## 说明
包含 6 个页面热迁移子项，全部因单 NUMA 节点输出 `Not enough threads or NUMA nodes available` 跳过，QEMU 配置双节点 NUMA 即可解锁。
