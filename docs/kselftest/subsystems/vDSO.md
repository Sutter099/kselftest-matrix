# vDSO (Virtual Dynamic Shared Object) 子系统详情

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
