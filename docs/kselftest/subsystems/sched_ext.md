# sched_ext (Extensible Scheduler) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：1 个综合驱动套件
- **当前统计**：0 PASS / 0 SKIP / 1 FAIL (核心前置项已通过)

## <a id="tests"></a>Tests

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`runner`** | **PARTIAL_PASS** *(已修复构建)* | FAIL | **2 / 0 / 3** | 前 2 项 `cgroup_nr_cpus` 与 `create_dsq` 通过；后 3 项受 JIT 私有栈限制 | [原子明细](sched_ext/runner.md) |

## <a id="improvements"></a>Improvements
- `IMP-SCX-001`: `test_modules/Makefile` 清空 `O=` 变量，解耦内核构建路径，消除 BUILD_ERROR。

## <a id="backlog"></a>Backlog
- `SCX-F-001`: 后续 3 项 `dequeue` 相关测试因 RISC-V BPF JIT 尚未实现私有栈 (private stack) 报 EACCES，待内核 JIT 支持私有栈后闭环。
