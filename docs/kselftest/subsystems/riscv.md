# riscv (Architecture Specific) 子系统详情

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
