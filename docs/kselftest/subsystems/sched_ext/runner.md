# sched_ext:runner 原子测试明细

[返回 sched_ext 子系统页](../sched_ext.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-006)

## Summary
- **驱动程序**：`./runner`
- **外层状态**：FAIL
- **原子统计**：2 PASS / 0 SKIP / 3 FAIL (总计 5 项断言)

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `cgroup_nr_cpus` | **PASS** | 验证 scx_bpf_cgroup_nr_cpus() 报告有效 cpuset CPU 计数通过 |
| 2 | `create_dsq` | **PASS** | 创建、拒绝重复、销毁与重建 DSQ 全通 |
| 3 | `dequeue` | <span style="color:red">**FAIL**</span> | RISC-V BPF JIT 尚未实现私有栈 (Private stack not supported by jit)，报 EACCES |
| 4 | `dequeue_iter` | <span style="color:red">**FAIL**</span> | 同上，BPF JIT 私有栈受限 |
| 5 | `dequeue_remote` | <span style="color:red">**FAIL**</span> | 同上，BPF JIT 私有栈受限 |
