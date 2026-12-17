# Kselftest 改进总表 (Improvement Ledger)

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
