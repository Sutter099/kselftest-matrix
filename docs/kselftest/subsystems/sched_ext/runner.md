# sched_ext:runner 原子测试明细

[返回 sched_ext 子系统页](../sched_ext.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-006)

## Summary
- **驱动程序**：`./runner`
- **外层状态**：FAIL
- **原子统计**：2 PASS / 0 SKIP / 3 FAIL
- **细分表现**：
  - `ok 1 cgroup_nr_cpus`: PASS
  - `ok 2 create_dsq`: PASS
  - `not ok 3 dequeue`: FAIL (Private stack not supported by jit)
