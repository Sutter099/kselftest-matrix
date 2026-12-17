# cgroup (Control Groups) 子系统详情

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
