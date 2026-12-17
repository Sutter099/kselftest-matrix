# mm:ksft_hugevm.sh 原子测试明细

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
