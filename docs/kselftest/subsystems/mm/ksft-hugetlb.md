# mm:ksft_hugetlb.sh 原子测试明细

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
