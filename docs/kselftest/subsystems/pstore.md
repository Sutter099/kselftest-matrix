# pstore (Persistent Store) 子系统详情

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
