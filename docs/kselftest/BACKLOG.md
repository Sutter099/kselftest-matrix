# Kselftest 待排查与待治理 FAIL 看板

[返回总览大盘](../../KSELFTEST_DASHBOARD.md) | [Collection 索引](INDEX.md) | [改进总表](IMPROVEMENTS.md)

本看板列出当前评测中尚未闭环的所有失败 (FAIL)、超时 (TIMEOUT) 与环境隐藏跳过 (HIDDEN_SKIP) 项，按攻坚优先级分级管理。

---

## <a id="p0-级高优先级关键缺陷"></a>1. P0 级：高优先级关键缺陷 (可直接修复闭环)

| 问题编号 | 影响用例 (`test_id`) | 所属 Collection | 失败现象 / 关键报错 | 当前归因诊断 | 下一步建议动作 (Action Item) | 跟踪链接 |
|:---:|---|---|---|---|---|:---:|
| <a id="iss-p0-001"></a>**`ISS-P0-001`** | `cgroup:test_memcontrol` | `cgroup` | `OOM-killer invoked; alloc_pagecache fail` | ramfs 不支持 `O_TMPFILE`，且 3% 内存容差在 RISC-V libc 下过严 | 引入 `mkstemp()` 安全回退并调整容差为 10% | [Layer 2](subsystems/cgroup.md#backlog) $\to$ [Layer 3](subsystems/cgroup/test-memcontrol.md) |
| <a id="iss-p0-002"></a>**`ISS-P0-002`** | `net:broadcast_ether_dst.sh` | `net` | `expected dst ff:ff:ff:ff:ff:ff, got empty` | BusyBox ping 缺少 raw socket `SO_BROADCAST` 权限 | 脚本增加广播 ping 前置能力探测，不支持时合规 SKIP | [Layer 2](subsystems/net.md#backlog) $\to$ [Layer 3](subsystems/net/broadcast-ether-dst.md) |

---

## <a id="p1-仿真超时与配置限制"></a>2. P1 级：仿真超时与配置限制 (需调整超时或虚拟机参数)

| 问题编号 | 影响用例 (`test_id`) | 所属 Collection | 失败现象 / 关键报错 | 当前归因诊断 | 下一步建议动作 (Action Item) | 跟踪链接 |
|:---:|---|---|---|---|---|:---:|
| **`ISS-P1-001`** | `kvm:dirty_log_test`<br>`kvm:memslot_perf_test` 等 (8项) | `kvm` | `# TIMEOUT 120 seconds` | QEMU TCG 纯软件仿真模拟 RISC-V 嵌套虚拟化极度耗时 | 在 `kvm/settings` 中放宽超时至 300s/600s | [Layer 2](INDEX.md) |
| **`ISS-P1-002`** | `landlock:fs_test`<br>`landlock:net_test` | `landlock` | `# TIMEOUT 45 seconds` | 包含数百项微型沙箱断言，触碰默认 45 秒超时短阈值 | 创建 `landlock/settings` 设置 `timeout=180` | [Layer 2](INDEX.md) |
| **`ISS-P1-003`** | `mm:ksft_cow.sh` (216项)<br>`mm:ksft_thp.sh` (52项) | `mm` | 状态显示为 PASS，但内部全部被静默跳过 | QEMU 未挂载独立 Swap 分区，所有换页断言被绕过 | 为 QEMU 挂载虚拟交换盘并执行 `swapon` 解锁真实覆盖 | [Layer 2](subsystems/mm.md#backlog) $\to$ [Layer 3](subsystems/mm/ksft-cow.md) |

---

## <a id="p2-硬件体系架构特性与误判"></a>3. P2 级：硬件体系架构特性与误判 (需单测适配)

| 问题编号 | 影响用例 (`test_id`) | 所属 Collection | 失败现象 / 关键报错 | 当前归因诊断 | 下一步建议动作 (Action Item) | 跟踪链接 |
|:---:|---|---|---|---|---|:---:|
| **`ISS-P2-001`** | `mm:ksft_madv_populate.sh` | `mm` | `not ok 3 MADV_POPULATE_READ with PROT_WRITE` | RISC-V 硬件禁止只写页（隐含可读），只写读填充合法成功 | 为用例添加针对非只写页表架构的兼容补丁 | [Layer 2](subsystems/mm.md#backlog) $\to$ [Layer 3](subsystems/mm/ksft-madv-populate.md) |
| **`ISS-P2-002`** | `mm:ksft_migration.sh`<br>`mm:ksft_rmap.sh` | `mm` | 内部 100% 纯跳过，显示 Not enough NUMA nodes | 单 NUMA 拓扑无法进行物理跨节点热迁移 | QEMU 参数增加双节点 `-numa node...` 拓扑解锁真实覆盖 | [Layer 2](subsystems/mm.md#backlog) $\to$ [Layer 3](subsystems/mm/ksft-migration.md) |

---

## <a id="p3-长期治理"></a>4. P3 级：长期跨工具链治理

| 问题编号 | 影响用例 (`test_id`) | 所属 Collection | 失败现象 / 关键报错 | 当前归因诊断 | 下一步建议动作 (Action Item) | 跟踪链接 |
|:---:|---|---|---|---|---|:---:|
| **`ISS-P3-001`** | `bpf:*` (全集合) | `bpf` | `BUILD_ERROR: fatal error: asm/types.h` | 依赖宿主环境配置完整的 RISC-V 目标 BPF Clang 与 vmlinux BTF | 建立独立的 RISC-V eBPF 交叉编译工具链专项工程 | [Layer 2](INDEX.md#bpf) |
