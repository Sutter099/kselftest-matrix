# mm:ksft_cow.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回待解锁看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./cow`
- **外层状态**：PASS (PARTIAL_SKIP)
- **原子统计**：435 PASS / 216 SKIP / 0 FAIL (总计 651 项断言)

## Atomic Testcases 概要与分类

| 序号范围 | 测试分类 | 结果 | 状态与解锁说明 |
|:---:|---|:---:|---|
| 1 ~ 435 | 匿名页与 THP 常规 COW 逻辑（无换出） | **PASS** | 基础写时复制与隔离逻辑全数通过 |
| 436 ~ 651 | 涉及页面换出的 COW 场景 (`with swapped out...`) | **SKIP** | **PARTIAL_SKIP** (216项)：QEMU 无 Swap 交换介质，挂载交换盘即可解锁真实覆盖 |
