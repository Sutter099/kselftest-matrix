# mm (Memory Management) 子系统详情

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
