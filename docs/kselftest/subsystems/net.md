# net (Core Networking) 子系统详情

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
