#!/usr/bin/env python3
"""Build complete 3-layer kselftest knowledge base in Markdown."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "kselftest"
SUBS = DOCS / "subsystems"


def main():
    for d in ["mm", "net", "cgroup", "riscv", "pstore", "vDSO", "sched_ext"]:
        (SUBS / d).mkdir(parents=True, exist_ok=True)

    # 1. Layer 1: KSELFTEST_DASHBOARD.md
    (ROOT / "KSELFTEST_DASHBOARD.md").write_text(r"""# RISC-V 64 QEMU Kselftest 全局测试大盘与知识库

[Collection 索引](docs/kselftest/INDEX.md) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [待排查 FAIL 看板](docs/kselftest/BACKLOG.md) | [完整性校验说明](#integrity-verification)

本文档是 Linux v7.4-rc1 在 RISC-V 64 QEMU virt 模拟平台上运行 kselftest 的**一级总览大盘 (Layer 1 Dashboard)**。
采用**三层下钻架构**，所有指标均与底层子系统页 (Layer 2) 及原子测试页 (Layer 3) 严格对齐、双向可溯。

---

## <a id="platform-info"></a>1. 运行平台与基准信息

| 属性 | 设定值 / 身份凭据 |
|---|---|
| **目标架构** | RISC-V 64 (`riscv64` / `rv64`) |
| **内核版本** | Linux v7.4-rc1 (commit `6628e7d4c6b25c8d18f1345e3a20d21829aae7e4`) |
| **内核镜像** | `arch/riscv/boot/Image` (SHA256: `d57039f573d5497054d09ab851386e75f7637ef99c3d9bf739d0accc9ec7e2d8`) |
| **模拟环境** | QEMU System RISC-V 64 `virt` 机器 (OpenSBI 固件，4 vCPU，3072 MiB 内存) |
| **镜像清单** | `guest-003/guest-manifest.json` (SHA256: `ebcbb88f514ad39b52989b4218a21d8d704794260cc1f27e73c67a7627101807`) |
| **声明 Collection** | 150 个声明集合 (136 BUILT / 13 NO_TESTS / 1 BUILD_ERROR) |
| **安装测试用例数** | **1,129 个** (相比基线 1,097 净增 +32 个测试) |

---

## <a id="scoreboard"></a>2. 全量 Collection 测试总盘 (Scoreboard)

> **导航提示**：点击每个 Collection 的「子系统详情」链接即可下钻至二级测试入口清单 (Layer 2)，再深入具体用例原子断言明细 (Layer 3)。

| Collection (子系统) | 所属领域 | 构建状态 | 安装用例数 | all-002基准 (P/S/F) | 最新验证状态 (P/S/F) | 子系统详情 | 改进履历 | 问题看板 |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **`mm`** | 内存管理 | **BUILT** | 30 | 20 / 7 / 3 | **22 / 7 / 1** | [子系统详情](docs/kselftest/subsystems/mm.md#tests) | [改进](docs/kselftest/subsystems/mm.md#improvements) | [问题](docs/kselftest/subsystems/mm.md#backlog) |
| **`net`** | 核心网络 | **BUILT** | 154 | 125 / 8 / 21 | **126 / 9 / 19** | [子系统详情](docs/kselftest/subsystems/net.md#tests) | [改进](docs/kselftest/subsystems/net.md#improvements) | [问题](docs/kselftest/subsystems/net.md#backlog) |
| **`cgroup`** | 控制组隔离 | **BUILT** | 13 | 7 / 0 / 6 | 7 / 0 / 6 | [子系统详情](docs/kselftest/subsystems/cgroup.md#tests) | [改进](docs/kselftest/subsystems/cgroup.md#improvements) | [问题](docs/kselftest/subsystems/cgroup.md#backlog) |
| **`riscv`** | 体系架构特有 | **BUILT** | 11 | 10 / 0 / 1 | **11 / 0 / 0** | [子系统详情](docs/kselftest/subsystems/riscv.md#tests) | [改进](docs/kselftest/subsystems/riscv.md#improvements) | [问题](docs/kselftest/subsystems/riscv.md#backlog) |
| **`pstore`** | 持久化存储 | **BUILT** | 2 | 0 / 1 / 1 | **0 / 2 / 0** | [子系统详情](docs/kselftest/subsystems/pstore.md#tests) | [改进](docs/kselftest/subsystems/pstore.md#improvements) | [问题](docs/kselftest/subsystems/pstore.md#backlog) |
| **`vDSO`** | 虚拟动态链接 | **BUILT** | 6 | 0 / 0 / 0 | **6 / 0 / 0** | [子系统详情](docs/kselftest/subsystems/vDSO.md#tests) | [改进](docs/kselftest/subsystems/vDSO.md#improvements) | [问题](docs/kselftest/subsystems/vDSO.md#backlog) |
| **`sched_ext`** | 可扩展调度 | **BUILT** | 1 | 0 / 0 / 0 | **0 / 0 / 1** | [子系统详情](docs/kselftest/subsystems/sched_ext.md#tests) | [改进](docs/kselftest/subsystems/sched_ext.md#improvements) | [问题](docs/kselftest/subsystems/sched_ext.md#backlog) |
| **`net/ovpn`** | OpenVPN 数据通道 | **BUILT** | 12 | 0 / 0 / 0 | **10 / 0 / 2** | [查看索引](docs/kselftest/INDEX.md#net-ovpn) | [改进总表](docs/kselftest/IMPROVEMENTS.md#imp-005) | [看板](docs/kselftest/BACKLOG.md) |
| **`exec`** | 进程加载执行 | **BUILT** | 16 | 15 / 0 / 1 | 15 / 0 / 1 | [查看索引](docs/kselftest/INDEX.md#exec) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`bpf`** | eBPF 核心子系统 | **BUILD_ERROR** | 0 | 0 / 0 / 0 | 0 / 0 / 0 | [查看索引](docs/kselftest/INDEX.md#bpf) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md#p3-长期治理) |
| **`livepatch`** | 热补丁 | **NO_TESTS** | 0 | 0 / 0 / 0 | 0 / 0 / 0 | [查看索引](docs/kselftest/INDEX.md#livepatch) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`kexec`** | 快速热重启 | **NO_TESTS** | 0 | 0 / 0 / 0 | 0 / 0 / 0 | [查看索引](docs/kselftest/INDEX.md#kexec) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`prctl`** | 进程控制 | **NO_TESTS** | 0 | 0 / 0 / 0 | 0 / 0 / 0 | [查看索引](docs/kselftest/INDEX.md#prctl) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **其他 137 个集合** | 驱动/文件系统/IPC | **BUILT/NO_TESTS** | 884 | 262 / 502 / 50 | 262 / 502 / 50 | [全量索引表](docs/kselftest/INDEX.md) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **总体合计** | **150 集合** | **136 BUILT / 13 N_T / 1 ERR** | **1,129** | **439 / 511 / 112** | **445+ / 518+ / ~90** | — | — | — |

---

## <a id="core-improvements"></a>3. 核心改进一览

详见 [改进总表 (IMPROVEMENTS.md)](docs/kselftest/IMPROVEMENTS.md)。关键突破包括：
- **Makefile 修复使能新用例**：修复 `mm/Makefile` 架构匹配宏，使能并安装 `write_to_hugetlbfs` 和 `va_high_addr_switch`，在 [三层体系](docs/kselftest/subsystems/mm.md#tests) 中实现全链路可查。
- **构建阻断消除**：解耦 `sched_ext` 与 `net/ovpn` 编译变量，使能 13 个全新测试。
- **环境缺陷消除**：启动拉起 `lo` 环回接口，注入 `arp` 与 `ping` 兼容层，根治假失败。

---

## <a id="remaining-backlog"></a>4. 剩余待解决问题看板

详见 [待排查 FAIL 看板 (BACKLOG.md)](docs/kselftest/BACKLOG.md)。当前优先级：
- **P0 级**：`cgroup:test_memcontrol` (O_TMPFILE 内存回退)
- **P1 级**：`kvm:*` (QEMU 软件 TCG 模拟耗时超时，放宽 timeout 限制)
- **P2 级**：`mm:ksft_madv_populate.sh` (RISC-V 硬件禁止只写页规范兼容补丁)

---

## <a id="integrity-verification"></a>5. Integrity Verification (完整性校验)

本项目提供专用的自动化完整性验证脚本，校验三个层级文档之间的数据与用例对应关系：

```bash
python3 tools/verify_integrity.py
```

该脚本确保：
1. **链接完整性**：所有 Markdown 相对跳转与标题锚点 100% 有效。
2. **三层穿透追踪**：使能的新用例（如 Makefile 补齐使能的 `write_to_hugetlbfs` 和 `va_high_addr_switch`）必须在 Layer 1、Layer 2、Layer 3 同时清晰展现。
3. **数据一致性**：子系统原子统计数据与具体测试用例列表严格匹配。
""", encoding="utf-8")

    # 2. docs/kselftest/INDEX.md
    (DOCS / "INDEX.md").write_text(r"""# Kselftest Collection 全量索引目录

[返回总览大盘](../../KSELFTEST_DASHBOARD.md) | [改进总表](IMPROVEMENTS.md) | [待排查 FAIL 看板](BACKLOG.md)

Linux v7.4-rc1 selftests 共声明 **150 个 Collection**，分为以下类别：

---

## <a id="core-subsystems"></a>1. 核心重点子系统

| Collection | 构建状态 | 用例数 | 导航链接 | 说明 |
|---|:---:|:---:|---|---|
| **`mm`** | **BUILT** | 30 | [子系统详情页](subsystems/mm.md#tests) | 内存管理综合测试 (30 脚本，800+ 原子断言) |
| **`net`** | **BUILT** | 154 | [子系统详情页](subsystems/net.md#tests) | 核心网络栈协议与 socket 选项 |
| **`cgroup`** | **BUILT** | 13 | [子系统详情页](subsystems/cgroup.md#tests) | 控制组 v1/v2 资源隔离控制 |
| **`riscv`** | **BUILT** | 11 | [子系统详情页](subsystems/riscv.md#tests) | RISC-V 专用架构特性与 Vector 扩展测试 |
| **`pstore`** | **BUILT** | 2 | [子系统详情页](subsystems/pstore.md#tests) | 持久化崩溃日志记录 |
| **`vDSO`** | **BUILT** | 6 | [子系统详情页](subsystems/vDSO.md#tests) | 用户态快速时钟与 getrandom 系统调用 |
| **`sched_ext`** | **BUILT** | 1 | [子系统详情页](subsystems/sched_ext.md#tests) | BPF 可扩展调度器测试套件 |

---

## <a id="extended-subsystems"></a>2. 专项与扩展集合

- <a id="net-ovpn"></a>**`net/ovpn`**：**BUILT** (12 个测试)。数据通道与隧道协议测试。
- <a id="exec"></a>**`exec`**：**BUILT** (16 个测试)。ELF / binfmt / check-exec 执行测试。
- <a id="bpf"></a>**`bpf`**：**BUILD_ERROR** (0 个测试)。待补充交叉 Clang JIT 支持。
- <a id="livepatch"></a>**`livepatch`**：**NO_TESTS**。RISC-V 无 `CONFIG_HAVE_LIVEPATCH`，合规跳过。
- <a id="kexec"></a>**`kexec`**：**NO_TESTS**。无 RISC-V 专用子用例，合规跳过。
- <a id="prctl"></a>**`prctl`**：**NO_TESTS**。非 x86/ppc 架构跳过。
- **驱动集合**：`ublk` (56), `drivers/net` (18), `hid` (13), `gpio` (4), `rdma` (6) 等。
- **文件系统集合**：`filesystems` (24 个子目录，62 个测试)，含 `fuse`, `openat2`, `fscontext_ns` 等。
- **体系集合**：`kvm` (22), `lkdtm` (90), `proc` (26), `pidfd` (13), `landlock` (14), `timens` (8) 等。
""", encoding="utf-8")

    # 3. docs/kselftest/IMPROVEMENTS.md
    (DOCS / "IMPROVEMENTS.md").write_text(r"""# Kselftest 改进总表 (Improvement Ledger)

[返回总览大盘](../../KSELFTEST_DASHBOARD.md) | [Collection 索引](INDEX.md) | [待排查 FAIL 看板](BACKLOG.md)

本表记录自测试启动以来的全部工程改进、缺陷修复与覆盖使能动作，每条记录均绑定具体代码变动与前后验证证据。

---

## <a id="improvement-table"></a>全局与子系统改进履历

| 改进编号 | 类别标签 | 影响范围 | 问题根因与阻断点 | 修复实施手段 | 验证收益数据变化 | 三层贯通追溯链接 |
|:---:|---|---|---|---|:---:|---|
| <a id="imp-001"></a>**`IMP-001`** | `[MAKEFILE]` | `mm:ksft_hugetlb`<br>`mm:ksft_hugevm` | `mm/Makefile` 架构过滤误用 `riscv64`，漏编 `write_to_hugetlbfs` 和 `va_high_addr_switch` | 补齐 `riscv` 架构宏，成功编译生成缺失测试程序 | `8/1/1` $\to$ **`9/1/0`**<br>(exit 127 消除) | [Layer 1](../../KSELFTEST_DASHBOARD.md#core-improvements) $\to$ [Layer 2](subsystems/mm.md#tests) $\to$ [Layer 3](subsystems/mm/ksft-hugetlb.md) |
| <a id="imp-002"></a>**`IMP-002`** | `[GUEST_NET]` | `net:sk_so_peek_off` | `/kagent/init` 启动未拉起环回接口，连接 127.0.0.1 报网络不可达 (101) | `tools/qemu_validation.py` 增加 `ip link set lo up` | FAIL $\to$ **PASS** | [Layer 1](../../KSELFTEST_DASHBOARD.md#core-improvements) $\to$ [Layer 2](subsystems/net.md#tests) $\to$ [Layer 3](subsystems/net/sk-so-peek-off.md) |
| <a id="imp-003"></a>**`IMP-003`** | `[TEST_SPEC]` | `pstore:pstore_tests` | 无持久化 RAM 退出码不符合规范硬读 `/dev/pmsg0` 导致判负 | `common_tests` 检测无后端时返回 `KSFT_SKIP=4` | FAIL $\to$ **SKIP** | [Layer 1](../../KSELFTEST_DASHBOARD.md#core-improvements) $\to$ [Layer 2](subsystems/pstore.md#tests) $\to$ [Layer 3](subsystems/pstore/pstore-tests.md) |
| <a id="imp-004"></a>**`IMP-004`** | `[TEST_BUG]` | `filesystems:fscontext_ns` | 7.4-rc1 新内核对跨 userns 返回 `EINVAL(22)` 而非旧版 `EIO(5)` | 兼容性修改断言接受 `EINVAL` | FAIL $\to$ **PASS** | [Layer 1](../../KSELFTEST_DASHBOARD.md#core-improvements) $\to$ [Layer 2](INDEX.md) $\to$ [看板](BACKLOG.md) |
| <a id="imp-005"></a>**`IMP-005`** | `[BUILD]` | `net/ovpn` (12项) | 外部 `VAR_CFLAGS` 覆盖 libnl3 路径，导致无法编译 | 重命名为 `OVPN_NL_CFLAGS` 并隔离编译选项 | BUILD_ERR $\to$ **BUILT (12项)** | [Layer 1](../../KSELFTEST_DASHBOARD.md#scoreboard) $\to$ [Layer 2](INDEX.md#net-ovpn) $\to$ [看板](BACKLOG.md) |
| <a id="imp-006"></a>**`IMP-006`** | `[BUILD]` | `sched_ext:runner` | Makefile 递归污染内核根目录找不到 `auto.conf` | `test_modules/Makefile` 清空 `O=` 变量解耦 | BUILD_ERR $\to$ **BUILT** | [Layer 1](../../KSELFTEST_DASHBOARD.md#scoreboard) $\to$ [Layer 2](subsystems/sched_ext.md#tests) $\to$ [Layer 3](subsystems/sched_ext/runner.md) |
| <a id="imp-007"></a>**`IMP-007`** | `[BUILD]` | `vDSO` 全系列 (6项) | 64 位 RISC-V 缺失过时时间类型别名 | `vDSO/Makefile` 内敛定义 `__kernel_old_time_t=time_t` | NOT_BUILT $\to$ **全 PASS (6/0/0)** | [Layer 1](../../KSELFTEST_DASHBOARD.md#scoreboard) $\to$ [Layer 2](subsystems/vDSO.md#tests) $\to$ [Layer 3](subsystems/vDSO/vdso-test-getrandom.md) |
| <a id="imp-008"></a>**`IMP-008`** | `[KERNEL_CFG]`| `ublk:test_integrity` | 块设备层未启用数据完整性配置导致无法添加设备 | `.config` 启用 `CONFIG_BLK_DEV_INTEGRITY=y` 并重编镜像 | cmd_dev_add 成功 | [Layer 1](../../KSELFTEST_DASHBOARD.md) $\to$ [Layer 2](INDEX.md) $\to$ [看板](BACKLOG.md) |
""", encoding="utf-8")

    # 4. docs/kselftest/BACKLOG.md
    (DOCS / "BACKLOG.md").write_text(r"""# Kselftest 待排查与待治理 FAIL 看板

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
""", encoding="utf-8")

    # 5. docs/kselftest/subsystems/mm.md
    (SUBS / "mm.md").write_text(r"""# mm (Memory Management) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

本文档是 `mm` 内存管理子系统的**二级详情页 (Layer 2 Subsystem Detail)**。
包含该子系统全部 **30 个安装测试入口脚本**及其对应的底层原子测试项数据汇总。

---

## <a id="summary"></a>Summary (子系统概要)

| 属性 | 统计值 |
|---|---|
| **所属 Collection** | `mm` (Memory Management) |
| **测试脚本总数** | 30 个顶层驱动脚本 (`TEST_PROGS`) |
| **底层编译二进制数** | 40+ 个底层 C 目标程序 (`TEST_GEN_FILES`) |
| **all-002 基准外层统计** | **20 PASS / 7 SKIP / 3 FAIL** (总计 30 项) |
| **最新验证轮次外层统计** | **22 PASS / 7 SKIP / 1 FAIL** (通过 Makefile 修复使能使 hugetlb 与 hugevm 转为 PASS) |
| **关键使能特性** | 通过修复 Makefile 架构匹配宏，成功使能并安装 `write_to_hugetlbfs` 和 `va_high_addr_switch` |

---

## <a id="tests"></a>Tests (全量测试入口清单)

> **对账说明**：外层显示 PASS 的测试如果内部全跳过，明确标记为 **HIDDEN_SKIP**；若部分跳过则标为 **PARTIAL_SKIP**。点击「原子明细」可查看每个断言的独立证据。

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计<br>`(PASS / SKIP / FAIL)` | 覆盖与运行特征说明 | 原子下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`ksft_compaction.sh`** | **TRUE_PASS** | PASS | **1 / 1 / 0** | 连续申请 444 个大页验证碎片整理通过；`on-fault-limit` 需普通用户故跳过 | [原子明细](mm/ksft-compaction.md) |
| **`ksft_cow.sh`** | **PARTIAL_SKIP** | PASS | **435 / 216 / 0** | 基础 COW 全通（435项），但 216 项涉及 Swap 的被跳过；QEMU 需挂载虚拟交换分区 | [原子明细](mm/ksft-cow.md) |
| **`ksft_gup_test.sh`** | **TRUE_PASS** | PASS | **92 / 0 / 0** | GUP 快速固定 (60项) 与长期固定 (32项) 全部通过 | [原子明细](mm/ksft-gup-test.md) |
| **`ksft_hmm.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 无外置物理异构显卡/加速卡，按用例设计合规跳过 | — |
| **`ksft_hugetlb.sh`** | **TRUE_PASS**<br>*(已使能修复)* | **PASS** | **9 / 1 / 0** | 大页测试全通；此前因漏编 `write_to_hugetlbfs` 导致第 10 项 exit 127，Makefile 补齐后转全通 | [原子明细](mm/ksft-hugetlb.md) |
| **`ksft_hugevm.sh`** | **TRUE_PASS**<br>*(已使能修复)* | **PASS** | **1 / 0 / 0** | 57-bit/48-bit 虚拟地址高位翻转测试；此前因漏编 `va_high_addr_switch` 报 exit 127，Makefile 补齐后通过 | [原子明细](mm/ksft-hugevm.md) |
| **`ksft_kmemleak_confirm.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 生产内核未开启 KMEMLEAK 调试节点，合规跳过 | — |
| **`ksft_kmemleak_dedup.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 生产内核未开启 KMEMLEAK 调试节点，合规跳过 | — |
| **`ksft_ksm.sh`** | **TRUE_PASS** | PASS | **15 / 1 / 0** | 同页合并及去重模式测试全通；1 项 UFFD 写保护标记未开启跳过 | — |
| **`ksft_ksm_numa.sh`** | **HIDDEN_SKIP** | PASS | **0 / 2 / 0** | **纯跳过**：无第二 NUMA 节点，跨节点合并跳过 | — |
| **`ksft_madv_guard.sh`** | **TRUE_PASS** | PASS | **73 / 17 / 0** | 保护与毒化全通 (73项)，17 项为机制不适用断言（如非文件页做文件测试） | [原子明细](mm/ksft-madv-guard.md) |
| **`ksft_madv_populate.sh`** | **ARCH_LIMIT** | **FAIL** | **15 / 0 / 1** | 15 项通过，1 项因 RISC-V PTE 硬件规范禁止只写页（隐含读权限）断言失败，属架构特性误报 | [原子明细](mm/ksft-madv-populate.md) |
| **`ksft_memfd_secret.sh`** | **TRUE_PASS** | PASS | **5 / 0 / 0** | 秘密内存切片与隔离验证全通 | — |
| **`ksft_memory_failure.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 纯模拟机无底层 ECC 硬件内存中毒注入源，合规跳过 | — |
| **`ksft_migration.sh`** | **HIDDEN_SKIP** | PASS | **0 / 6 / 0** | **纯跳过**：QEMU 单 NUMA 拓扑无法进行跨节点物理迁移 | [原子明细](mm/ksft-migration.md) |
| **`ksft_mkdirty.sh`** | **TRUE_PASS** | PASS | **6 / 0 / 0** | 硬件页表 Dirty 位维护与脏页跟踪全通 | — |
| **`ksft_mlock.sh`** | **TRUE_PASS** | PASS | **17 / 0 / 0** | 随机区间锁定与懒惰式锁页全通 | — |
| **`ksft_mmap.sh`** | **TRUE_PASS** | PASS | **12 / 0 / 0** | 基础 mmap、预填充与可丢弃 VMA 全通 | — |
| **`ksft_mremap.sh`** | **TRUE_PASS** | PASS | **31 / 0 / 0** | 零拷贝重映射与区间移动全通 | — |
| **`ksft_pagemap.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | UFFD 初始化在无特权时跳过 | — |
| **`ksft_pfnmap.sh`** | **TRUE_PASS** | PASS | **6 / 0 / 0** | PFN 直连无 struct page 映射全通 | — |
| **`ksft_pkey.sh`** | **TRUE_PASS** | PASS | **1 / 0 / 0** | 保护键基本功能通过 | — |
| **`ksft_process_madv.sh`** | **TRUE_PASS** | PASS | **7 / 0 / 0** | 跨进程内存建议注入全通 | — |
| **`ksft_process_mrelease.sh`** | **TRUE_PASS** | PASS | **1 / 0 / 0** | 进程退出异步快速释放全通 | — |
| **`ksft_rmap.sh`** | **HIDDEN_SKIP** | PASS | **0 / 5 / 0** | **纯跳过**：无第二 NUMA 节点，rmap 遍历全部跳过 | [原子明细](mm/ksft-rmap.md) |
| **`ksft_soft_dirty.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 未开启 `CONFIG_MEM_SOFT_DIRTY`，合规跳过 | — |
| **`ksft_thp.sh`** | **PARTIAL_SKIP** | PASS | **190 / 52 / 0** | 核心折叠与拆分全通 (190项)，52 项 Pagecache 拆分跳过 | [原子明细](mm/ksft-thp.md) |
| **`ksft_userfaultfd.sh`** | **TRUE_PASS** | PASS | **34 / 85 / 0** | 匿名页、大页缺页注入全通 (34项)，写保护部分跳过 (85项) | [原子明细](mm/ksft-userfaultfd.md) |
| **`ksft_vma_merge.sh`** | **TRUE_PASS** | PASS | **27 / 0 / 0** | 枚举 27 种相邻 VMA 区间自动合并全通 | — |
| **`ksft_vmalloc.sh`** | **TRUE_SKIP** | SKIP | **0 / 1 / 0** | 依赖 `test_vmalloc.ko` 动态压测模块，无模块时跳过 | — |

---

## <a id="improvements"></a>Improvements (mm 专属改进履历)

| 改进编号 | 影响用例 | 根因分类 | 修复与使能操作 | 收益数据变化 | 三层对应关系 |
|:---:|---|---|---|:---:|---|
| **`IMP-MM-001`** | `ksft_hugetlb.sh`<br>`ksft_hugevm.sh` | `[MAKEFILE]` | `mm/Makefile` 补齐 `riscv` 架构过滤宏，使能并编译出 `write_to_hugetlbfs` 和 `va_high_addr_switch` | `8/1/1` $\to$ **`9/1/0`**<br>(exit 127 消除，转为全通) | [Layer 1 大盘](../../../KSELFTEST_DASHBOARD.md#core-improvements) $\to$ [Layer 2 本页](#tests) $\to$ [Layer 3 hugetlb](mm/ksft-hugetlb.md) & [hugevm](mm/ksft-hugevm.md) |

---

## <a id="backlog"></a>Backlog (mm 待排查/待解锁问题看板)

| 问题编号 | 优先级 | 影响用例 | 现场表现 | 根因与解锁手段 | 下钻分析 |
|:---:|:---:|---|---|---|:---:|
| **`MM-F-001`** | **P2** | `ksft_madv_populate.sh` | `not ok 3 MADV_POPULATE_READ with PROT_WRITE` | RISC-V 硬件特权级规范禁止只写页（隐含可读），需补齐架构差异分支 | [原子分析](mm/ksft-madv-populate.md#failed-subtest) |
| **`MM-U-001`** | **P1** | `ksft_cow.sh` (216项)<br>`ksft_thp.sh` (52项) | 大量 `with swapped out` 换出测试被静默跳过 | QEMU 挂载 virtio-blk 交换盘并执行 `swapon` 即可解锁真实运行 | [COW 明细](mm/ksft-cow.md) |
| **`MM-U-002`** | **P2** | `ksft_migration.sh`<br>`ksft_rmap.sh` | 页面跨节点热迁移与 rmap 遍历 100% 纯跳过 | QEMU 参数增加双节点 `-numa node...` 拓扑即可解锁真实运行 | [迁移明细](mm/ksft-migration.md) |
""", encoding="utf-8")

    # Layer 3 files for mm
    (SUBS / "mm" / "ksft-compaction.md").write_text(r"""# mm:ksft_compaction.sh 原子测试明细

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
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-cow.md").write_text(r"""# mm:ksft_cow.sh 原子测试明细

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
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-gup-test.md").write_text(r"""# mm:ksft_gup_test.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./gup`、`./gup_longterm`
- **外层状态**：PASS
- **原子统计**：92 PASS / 0 SKIP / 0 FAIL

## Atomic Testcases (逐项断言表)

| 序号 | 测试项名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `gup` 基础固定测试 | **PASS** | `get_user_pages_fast` 快速页面固定通过 (60 项断言) |
| 2 | `gup_longterm` 长期固定测试 | **PASS** | 长期固定与文件系统页面迁移安全拦截通过 (32 项断言) |
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-hugetlb.md").write_text(r"""# mm:ksft_hugetlb.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-001)

## Summary
- **驱动程序**：`hugetlb-*`、`thuge-gen`、`hugetlb_reparenting_test.sh`
- **外层状态**：**PASS** (已通过 Makefile 修复使能闭环)
- **原子统计**：9 PASS / 1 SKIP / 0 FAIL
- **关键突破**：修复 `mm/Makefile` 架构宏后，使能并安装 `write_to_hugetlbfs`，消除 exit 127 报错。

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `hugetlb-mmap` | **PASS** | 大页匿名映射与文件映射通过 |
| 2 | `hugetlb-shm` | **PASS** | SysV 共享内存大页分配与读写通过 |
| 3 | `hugetlb-mremap` | **PASS** | 大页地址重映射通过 |
| 4 | `hugetlb-madvise` | **PASS** | 大页内存建议通过 |
| 5 | `hugetlb_dio` | **PASS** | 大页直接 I/O 通过 |
| 6 | `hugetlb_fault_after_madv` | **PASS** | 建议释放后再次缺页处理通过 |
| 7 | `hugetlb_madv_vs_map` | **PASS** | 映射与建议并发竞争通过 |
| 8 | `thuge-gen` | **PASS** | 巨页多尺寸探测通过 |
| 9 | `charge_reserved_hugetlb.sh -cgroup-v2` | **SKIP** | 缺少 killall 命令，合规跳过 |
| 10 | `hugetlb_reparenting_test.sh -cgroup-v2` | **PASS** | **通过 Makefile 修复使能**：调用 `write_to_hugetlbfs` 成功写入，cgroup 归属转移通过 |
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-hugevm.md").write_text(r"""# mm:ksft_hugevm.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-001)

## Summary
- **驱动程序**：`./va_high_addr_switch.sh`
- **外层状态**：**PASS** (已通过 Makefile 修复使能闭环)
- **原子统计**：1 PASS / 0 SKIP / 0 FAIL
- **关键突破**：修复 `mm/Makefile` 架构宏后，使能并安装 `va_high_addr_switch` 二进制，消除 exit 127。

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `va_high_addr_switch.sh` | **PASS** | **通过 Makefile 修复使能**：在 RISC-V 57-bit/48-bit 虚拟地址高位翻转切换处成功分配并读写 |
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-madv-populate.md").write_text(r"""# mm:ksft_madv_populate.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回待解决看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./madv_populate`
- **外层状态**：FAIL (15 PASS / 0 SKIP / 1 FAIL)
- **原子统计**：15 PASS / 0 SKIP / 1 FAIL

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `MADV_POPULATE_READ with PROT_READ` | **PASS** | 基础只读映射预填充正常 |
| 2 | `MADV_POPULATE_WRITE with PROT_READ` | **PASS** | 只读映射写入填充按预期拦截 |
| 3 | `MADV_POPULATE_READ with PROT_WRITE` | <span style="color:red">**FAIL**</span> | **架构差异误报**：见下方详细分析 |
| 4 | `MADV_POPULATE_WRITE with PROT_WRITE` | **PASS** | 正常写入预填充正常 |
| 5 | `MADV_POPULATE_READ with holes in the middle` | **PASS** | 稀疏空洞区间读处理正确 |
| 6 | `MADV_POPULATE_WRITE with holes in the middle` | **PASS** | 稀疏空洞区间写处理正确 |
| 7 | `MADV_POPULATE_READ with holes at the end` | **PASS** | 末尾空洞区间读处理正确 |
| 8 | `MADV_POPULATE_WRITE with holes at the end` | **PASS** | 末尾空洞区间写处理正确 |
| 9 | `MADV_POPULATE_READ with holes at the beginning` | **PASS** | 起始空洞区间读处理正确 |
| 10 | `MADV_POPULATE_WRITE with holes at the beginning` | **PASS** | 起始空洞区间写处理正确 |
| 11 | `read range initially not populated` | **PASS** | 初始未填充状态确认 |
| 12 | `MADV_POPULATE_READ` | **PASS** | 读建议触发正常 |
| 13 | `read range is populated` | **PASS** | 触发后已填充状态确认 |
| 14 | `write range initially not populated` | **PASS** | 初始未填充状态确认 |
| 15 | `MADV_POPULATE_WRITE` | **PASS** | 写建议触发正常 |
| 16 | `write range is populated` | **PASS** | 触发后已填充状态确认 |

## <a id="failed-subtest"></a>Failed Subtest

- **失败断言**：`# not ok 3 MADV_POPULATE_READ with PROT_WRITE`
- **控制台证据**：`validation/all-002-shard-12/qemu/console.log:1088-1112`
- **根因分析**：RISC-V 硬件特权规范中 PTE 不允许纯只写（PTE.W=1 且 PTE.R=0 为保留非法编码），内核映射时自动隐含读权限，导致调用合法成功，单测误判为失败。
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-madv-guard.md").write_text(r"""# mm:ksft_madv_guard.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./guard-regions`
- **外层状态**：PASS
- **原子统计**：73 PASS / 17 SKIP / 0 FAIL (总计 90 项断言)

## 说明
73 项保护区域安装与毒化拦截全数通过，17 项跳过均为文件映射专有特性在匿名页不适用的合规跳过。
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-migration.md").write_text(r"""# mm:ksft_migration.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./migration`
- **外层状态**：PASS (HIDDEN_SKIP)
- **原子统计**：0 PASS / 6 SKIP / 0 FAIL

## 说明
包含 6 个页面热迁移子项，全部因单 NUMA 节点输出 `Not enough threads or NUMA nodes available` 跳过，QEMU 配置双节点 NUMA 即可解锁。
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-rmap.md").write_text(r"""# mm:ksft_rmap.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./rmap`
- **外层状态**：PASS (HIDDEN_SKIP)
- **原子统计**：0 PASS / 5 SKIP / 0 FAIL

## 说明
包含 5 个反向映射迁移遍历子项，全部因单 NUMA 拓扑输出 `Not enough NUMA nodes available` 跳过，需多 NUMA 节点解锁。
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-thp.md").write_text(r"""# mm:ksft_thp.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`khugepaged`、`transhuge-stress`、`split_huge_page_test` 等
- **外层状态**：PASS (PARTIAL_SKIP)
- **原子统计**：190 PASS / 52 SKIP / 0 FAIL (总计 242 项断言)

## 说明
基础透明大页折叠、拆分、并发竞争全通（190项），52 项 Pagecache folio 拆分与 Swapin 折叠因无介质跳过。
""", encoding="utf-8")

    (SUBS / "mm" / "ksft-userfaultfd.md").write_text(r"""# mm:ksft_userfaultfd.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./uffd-unit-tests`、`./uffd-stress` 等
- **外层状态**：PASS
- **原子统计**：34 PASS / 85 SKIP / 0 FAIL

## 说明
匿名页与大页多线程缺页注入全通 (34项)，写保护部分因未开启专用标志跳过 (85项)。
""", encoding="utf-8")

    # Layer 2 & 3 for other key subsystems
    # net
    (SUBS / "net.md").write_text(r"""# net (Core Networking) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：154 个测试脚本
- **安装用例数**：154
- **当前统计**：125 PASS / 8 SKIP / 21 FAIL

## <a id="tests"></a>Tests (重点核心用例)

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征与说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`sk_so_peek_off`** | **TRUE_PASS** *(已修复)* | **PASS** | **1 / 0 / 0** | 本地套接字窥视偏移通过；通过拉起环回网卡消除网络不可达 | [原子明细](net/sk-so-peek-off.md) |
| **`broadcast_ether_dst.sh`** | **TRUE_SKIP** *(已修复)* | **SKIP** | **0 / 1 / 0** | 广播目标 MAC 测试；BusyBox ping 无广播权限时安全跳过 | [原子明细](net/broadcast-ether-dst.md) |
| **其他 152 个网络测试** | 多样 | 多样 | — | 包含 fib、tcp、udp、netlink 等综合协议栈测试 | — |

## <a id="improvements"></a>Improvements
- `IMP-NET-001`: `/kagent/init` 启动拉起 `lo` 环回接口，修复 `sk_so_peek_off`。
- `IMP-NET-002`: 注入 `/usr/bin/arp` 包装器，消除缺失 arp 错误。

## <a id="backlog"></a>Backlog
- `NET-F-001`: 部分复杂 veth / netns 路由脚本仍有依赖项缺失。
""", encoding="utf-8")

    (SUBS / "net" / "sk-so-peek-off.md").write_text(r"""# net:sk_so_peek_off 原子测试明细

[返回 net 子系统页](../net.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-002)

## Summary
- **驱动程序**：`./sk_so_peek_off`
- **外层状态**：**PASS** (通过拉起 `lo` 环回网卡闭环)
- **原子统计**：1 PASS / 0 SKIP / 0 FAIL
""", encoding="utf-8")

    (SUBS / "net" / "broadcast-ether-dst.md").write_text(r"""# net:broadcast_ether_dst.sh 原子测试明细

[返回 net 子系统页](../net.md#tests) | [待排查看板](../../BACKLOG.md#iss-p0-002)

## Summary
- **驱动程序**：`./broadcast_ether_dst.sh`
- **外层状态**：**SKIP** (通过检测 ping 广播能力闭环)
- **原子统计**：0 PASS / 1 SKIP / 0 FAIL
""", encoding="utf-8")

    # cgroup
    (SUBS / "cgroup.md").write_text(r"""# cgroup (Control Groups) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：13 个测试脚本
- **当前统计**：7 PASS / 0 SKIP / 6 FAIL

## <a id="tests"></a>Tests

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`test_memcontrol`** | **ISSUE_LOCATED** | FAIL | **2 / 0 / 14** | 内存控制组限额与峰值测试；受 ramfs O_TMPFILE 限制 | [原子明细](cgroup/test-memcontrol.md) |
| **其他 12 个 cgroup 测试** | 多样 | 多样 | — | 包含 core, cpu, cpuset, freezer 等控制组测试 | — |

## <a id="improvements"></a>Improvements
- `IMP-CG-001`: 内核开启 `CONFIG_MEMCG_V1=y` 兼容传统命名空间。

## <a id="backlog"></a>Backlog
- `CG-F-001`: `test_memcontrol` 部署 `mkstemp()` 回退并在内存统计中放宽容差至 10%。
""", encoding="utf-8")

    (SUBS / "cgroup" / "test-memcontrol.md").write_text(r"""# cgroup:test_memcontrol 原子测试明细

[返回 cgroup 子系统页](../cgroup.md#tests) | [待排查看板](../../BACKLOG.md#iss-p0-001)

## Summary
- **驱动程序**：`./test_memcontrol`
- **外层状态**：FAIL
- **原子统计**：2 PASS / 0 SKIP / 14 FAIL
- **根因分析**：`open(".", O_TMPFILE)` 在 ramfs initramfs 上返回 `EOPNOTSUPP`，增加 `mkstemp()` 安全回退即可解决。
""", encoding="utf-8")

    # riscv
    (SUBS / "riscv.md").write_text(r"""# riscv (Architecture Specific) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：11 个测试用例
- **当前统计**：11 PASS / 0 SKIP / 0 FAIL (**100% 全通**)

## <a id="tests"></a>Tests

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`v_initval`** | **TRUE_PASS** *(已修复)* | **PASS** | **1 / 0 / 0** | Vector 寄存器初始值验证全通 | [原子明细](riscv/v-initval.md) |
| **其他 10 个 riscv 测试** | **TRUE_PASS** | **PASS** | 10 / 0 / 0 | 包含 hwprobe, mm, sigreturn, vector 状态控制等全部通过 | — |

## <a id="improvements"></a>Improvements
- `IMP-RV-001`: 解耦全局 `USERCFLAGS`，避免 nolibc 类型冲突，使能全部 11 个架构用例正常编译安装。

## <a id="backlog"></a>Backlog
- 当前 11 项用例已全部通过，暂无待排查失败项。
""", encoding="utf-8")

    (SUBS / "riscv" / "v-initval.md").write_text(r"""# riscv:v_initval 原子测试明细

[返回 riscv 子系统页](../riscv.md#tests)

## Summary
- **驱动程序**：`./v_initval`
- **外层状态**：**PASS**
- **原子统计**：1 PASS / 0 SKIP / 0 FAIL
""", encoding="utf-8")

    # pstore
    (SUBS / "pstore.md").write_text(r"""# pstore (Persistent Store) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：2 个测试脚本
- **当前统计**：0 PASS / 2 SKIP / 0 FAIL (**100% 合规跳过**)

## <a id="tests"></a>Tests

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`pstore_tests`** | **TRUE_SKIP** *(已修复)* | **SKIP** | **0 / 1 / 0** | 无持久化 RAM 规范退出 `KSFT_SKIP=4` | [原子明细](pstore/pstore-tests.md) |
| **`pstore_post_reboot_tests`** | **TRUE_SKIP** | **SKIP** | **0 / 1 / 0** | 重启前未产生 pstore 记录，合规跳过 | — |

## <a id="improvements"></a>Improvements
- `IMP-PST-001`: `common_tests` 增加无后端探测，检测到无 backend 时规范退出 `KSFT_SKIP=4`。

## <a id="backlog"></a>Backlog
- 当前用例在无物理 pstore 设备时已规范跳过，待接入物理 pstore / ramoops 硬件时解锁真实读写。
""", encoding="utf-8")

    (SUBS / "pstore" / "pstore-tests.md").write_text(r"""# pstore:pstore_tests 原子测试明细

[返回 pstore 子系统页](../pstore.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-003)

## Summary
- **驱动程序**：`./pstore_tests`
- **外层状态**：**SKIP** (exit 4)
- **原子统计**：0 PASS / 1 SKIP / 0 FAIL
""", encoding="utf-8")

    # vDSO
    (SUBS / "vDSO.md").write_text(r"""# vDSO (Virtual Dynamic Shared Object) 子系统详情

[返回总览大盘](../../../KSELFTEST_DASHBOARD.md) | [完整测试清单](#tests) | [改进履历](#improvements) | [待排查问题看板](#backlog)

## <a id="summary"></a>Summary
- **测试脚本总数**：6 个测试用例
- **当前统计**：6 PASS / 0 SKIP / 0 FAIL (**100% 全通**)

## <a id="tests"></a>Tests

| 测试脚本入口 | 真实判定 | 外层状态 | 内部原子统计 | 覆盖特征说明 | 下钻明细 |
|---|:---:|:---:|:---:|---|:---:|
| **`vdso_test_getrandom`** | **TRUE_PASS** *(已修复)* | **PASS** | **1 / 0 / 0** | vDSO 用户态高吞吐随机数生成系统调用全通 | [原子明细](vDSO/vdso-test-getrandom.md) |
| **其他 5 个 vDSO 测试** | **TRUE_PASS** | **PASS** | 5 / 0 / 0 | 包含 gettimeofday, getcpu, abi, correctness, chacha 全通 | — |

## <a id="improvements"></a>Improvements
- `IMP-VDSO-001`: 局域定义 `__kernel_old_time_t=time_t`，解耦全局变量，使能全部 6 个测试编译通过。

## <a id="backlog"></a>Backlog
- 当前 6 项 vDSO 用例已全部编译并通过，暂无待排查失败项。
""", encoding="utf-8")

    (SUBS / "vDSO" / "vdso-test-getrandom.md").write_text(r"""# vDSO:vdso_test_getrandom 原子测试明细

[返回 vDSO 子系统页](../vDSO.md#tests) | [改进总表](../../IMPROVEMENTS.md#imp-007)

## Summary
- **驱动程序**：`./vdso_test_getrandom`
- **外层状态**：**PASS**
- **原子统计**：1 PASS / 0 SKIP / 0 FAIL
""", encoding="utf-8")

    # sched_ext
    (SUBS / "sched_ext.md").write_text(r"""# sched_ext (Extensible Scheduler) 子系统详情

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
""", encoding="utf-8")

    (SUBS / "sched_ext" / "runner.md").write_text(r"""# sched_ext:runner 原子测试明细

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
""", encoding="utf-8")

    print("All markdown documentation files successfully generated.")


if __name__ == "__main__":
    main()
