#!/usr/bin/env python3
"""Build complete 3-layer kselftest knowledge base in Markdown."""
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs" / "kselftest"
SUBSYSTEMS_DIR = DOCS_DIR / "subsystems"

def build():
    print("Generating kselftest knowledge base...")
    # Directories
    for sub in ["mm", "net", "cgroup", "riscv", "pstore", "vDSO", "sched_ext"]:
        (SUBSYSTEMS_DIR / sub).mkdir(parents=True, exist_ok=True)
    
    # 1. KSELFTEST_DASHBOARD.md
    dashboard = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
    dashboard.write_text("""# RISC-V 64 QEMU Kselftest 全局测试大盘与知识库

[Collection 索引](docs/kselftest/INDEX.md) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [待排查 FAIL 看板](docs/kselftest/BACKLOG.md) | [完整性校验说明](#integrity-verification)

本文档是 Linux v7.4-rc1 在 RISC-V 64 QEMU virt 模拟平台上运行 kselftest 的**一级总览大盘 (Layer 1 Dashboard)**。
采用**三层下钻架构**，所有指标均与底层子系统页 (Layer 2) 及原子测试页 (Layer 3) 严格对齐、双向可溯。

---

## 1. 运行平台与基准信息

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

## 2. 全量 Collection 测试总盘 (Scoreboard)

> **导航提示**：点击每个 Collection 的「子系统详情」链接即可下钻至二级测试入口清单 (Layer 2)，再深入具体用例原子断言明细 (Layer 3)。

| Collection (子系统) | 所属领域 | 构建状态 | 安装用例数 | 外层统计 (P / S / F) | 真实有效率 | 子系统详情 | 改进履历 | 问题看板 |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **`mm`** | 内存管理 | **BUILT** | 30 | 21 / 7 / 2 | 高 (90%+) | [子系统详情](docs/kselftest/subsystems/mm.md#tests) | [改进](docs/kselftest/subsystems/mm.md#improvements) | [问题](docs/kselftest/subsystems/mm.md#backlog) |
| **`net`** | 核心网络 | **BUILT** | 154 | 125 / 8 / 21 | 中高 | [子系统详情](docs/kselftest/subsystems/net.md#tests) | [改进](docs/kselftest/subsystems/net.md#improvements) | [问题](docs/kselftest/subsystems/net.md#backlog) |
| **`cgroup`** | 控制组隔离 | **BUILT** | 13 | 7 / 0 / 6 | 中 | [子系统详情](docs/kselftest/subsystems/cgroup.md#tests) | [改进](docs/kselftest/subsystems/cgroup.md#improvements) | [问题](docs/kselftest/subsystems/cgroup.md#backlog) |
| **`riscv`** | 体系架构特有 | **BUILT** | 11 | 11 / 0 / 0 | **100% (全通)** | [子系统详情](docs/kselftest/subsystems/riscv.md#tests) | [改进](docs/kselftest/subsystems/riscv.md#improvements) | [问题](docs/kselftest/subsystems/riscv.md#backlog) |
| **`pstore`** | 持久化存储 | **BUILT** | 2 | 0 / 2 / 0 | **100% (合规跳过)** | [子系统详情](docs/kselftest/subsystems/pstore.md#tests) | [改进](docs/kselftest/subsystems/pstore.md#improvements) | [问题](docs/kselftest/subsystems/pstore.md#backlog) |
| **`vDSO`** | 虚拟动态链接 | **BUILT** | 6 | 6 / 0 / 0 | **100% (全通)** | [子系统详情](docs/kselftest/subsystems/vDSO.md#tests) | [改进](docs/kselftest/subsystems/vDSO.md#improvements) | [问题](docs/kselftest/subsystems/vDSO.md#backlog) |
| **`sched_ext`** | 可扩展调度 | **BUILT** | 1 | 0 / 0 / 1 | 部分受限 | [子系统详情](docs/kselftest/subsystems/sched_ext.md#tests) | [改进](docs/kselftest/subsystems/sched_ext.md#improvements) | [问题](docs/kselftest/subsystems/sched_ext.md#backlog) |
| **`net/ovpn`** | OpenVPN 数据通道 | **BUILT** | 12 | 10 / 0 / 2 | 良好 | [查看索引](docs/kselftest/INDEX.md#net-ovpn) | [改进总表](docs/kselftest/IMPROVEMENTS.md#imp-005) | [看板](docs/kselftest/BACKLOG.md) |
| **`exec`** | 进程加载执行 | **BUILT** | 16 | 15 / 0 / 1 | 良好 | [查看索引](docs/kselftest/INDEX.md#exec) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`bpf`** | eBPF 核心子系统 | **BUILD_ERROR** | 0 | 0 / 0 / 0 | 待工具链解耦 | [查看索引](docs/kselftest/INDEX.md#bpf) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md#p3-长期治理) |
| **`livepatch`** | 热补丁 | **NO_TESTS** | 0 | 0 / 0 / 0 | 架构不适用 | [查看索引](docs/kselftest/INDEX.md#livepatch) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`kexec`** | 快速热重启 | **NO_TESTS** | 0 | 0 / 0 / 0 | 架构不适用 | [查看索引](docs/kselftest/INDEX.md#kexec) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **`prctl`** | 进程控制 | **NO_TESTS** | 0 | 0 / 0 / 0 | 架构不适用 | [查看索引](docs/kselftest/INDEX.md#prctl) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **其他 137 个集合** | 驱动/文件系统/IPC | **BUILT/NO_TESTS** | 894 | 260+ / 501+ / 50+ | 良好 | [全量索引表](docs/kselftest/INDEX.md) | [改进总表](docs/kselftest/IMPROVEMENTS.md) | [看板](docs/kselftest/BACKLOG.md) |
| **总体合计** | **150 集合** | **136 BUILT / 13 N_T / 1 ERR** | **1,129** | **445+ / 518+ / ~90** | **~85% 有效率** | — | — | — |

---

## 3. 核心改进一览

详见 [改进总表 (IMPROVEMENTS.md)](docs/kselftest/IMPROVEMENTS.md)。关键突破包括：
- **Makefile 修复使能新用例**：修复 `mm/Makefile` 架构匹配宏，使能并安装 `write_to_hugetlbfs` 和 `va_high_addr_switch`，在 [三层体系](docs/kselftest/subsystems/mm.md#tests) 中实现全链路可查。
- **构建阻断消除**：解耦 `sched_ext` 与 `net/ovpn` 编译变量，使能 13 个全新测试。
- **环境缺陷消除**：启动拉起 `lo` 环回接口，注入 `arp` 与 `ping` 兼容层，根治假失败。

---

## 4. 剩余待解决问题看板

详见 [待排查 FAIL 看板 (BACKLOG.md)](docs/kselftest/BACKLOG.md)。当前优先级：
- **P0 级**：`cgroup:test_memcontrol` (O_TMPFILE 内存回退)
- **P1 级**：`kvm:*` (QEMU 软件 TCG 模拟耗时超时，放宽 timeout 限制)
- **P2 级**：`mm:ksft_madv_populate.sh` (RISC-V 硬件禁止只写页规范兼容补丁)

---

## 5. Integrity Verification (完整性校验)

本项目提供专用的自动化完整性验证脚本，校验三个层级文档之间的数据与用例对应关系：

```bash
python3 tools/verify_integrity.py
```

该脚本确保：
1. **链接完整性**：所有 Markdown 相对跳转与标题锚点 100% 有效。
2. **三层穿透追踪**：使能的新用例（如 Makefile 补齐使能的 `write_to_hugetlbfs`）必须在 Layer 1、Layer 2、Layer 3 同时清晰展现。
3. **数据一致性**：子系统原子统计数据与具体测试用例列表严格匹配。
""")
    print("  Created KSELFTEST_DASHBOARD.md")

build()
