# Kselftest Collection 全量索引目录

[返回总览大盘](../../KSELFTEST_DASHBOARD.md) | [改进总表](IMPROVEMENTS.md) | [待排查 FAIL 看板](BACKLOG.md)

Linux v7.4-rc1 selftests 共声明 **150 个 Collection**，分为以下类别：

---

## <a id="core-subsystems"></a>1. 核心重点子系统

| Collection | 构建状态 | 用例数 | 导航链接 | 说明 |
|---|:---:|:---:|---|---|
| **`mm`** | **BUILT** | 30 | [子系统详情页](subsystems/mm.md#tests) | 内存管理综合测试 (30 脚本，800+ 原子断言) |
| **`net`** | **BUILT** | 154 | [子系统详情页](subsystems/net.md#tests) | 核心网络栈协议与 socket 选项 |
| **`cgroup`** | **BUILT** | 13 | [子系统详情页](subsystems/cgroup.md#tests) | 控制组 v1/v2 资源隔离控制 |
| **`riscv`** | **BUILT** | 11 | [子系统详情页](subsystems/riscv.md#tests) | RISC-V 专用架构特性与 Vector 扩展测试 |
| **`pstore`** | **BUILT** | 2 | [子系统详情页](subsystems/pstore.md#tests) | 持久化崩溃日志记录 |
| **`vDSO`** | **BUILT** | 6 | [子系统详情页](subsystems/vDSO.md#tests) | 用户态快速时钟与 getrandom 系统调用 |
| **`sched_ext`** | **BUILT** | 1 | [子系统详情页](subsystems/sched_ext.md#tests) | BPF 可扩展调度器测试套件 |

---

## <a id="extended-subsystems"></a>2. 专项与扩展集合

- <a id="net-ovpn"></a>**`net/ovpn`**：**BUILT** (12 个测试)。数据通道与隧道协议测试。
- <a id="exec"></a>**`exec`**：**BUILT** (16 个测试)。ELF / binfmt / check-exec 执行测试。
- <a id="bpf"></a>**`bpf`**：**BUILD_ERROR** (0 个测试)。待补充交叉 Clang JIT 支持。
- <a id="livepatch"></a>**`livepatch`**：**NO_TESTS**。RISC-V 无 `CONFIG_HAVE_LIVEPATCH`，合规跳过。
- <a id="kexec"></a>**`kexec`**：**NO_TESTS**。无 RISC-V 专用子用例，合规跳过。
- <a id="prctl"></a>**`prctl`**：**NO_TESTS**。非 x86/ppc 架构跳过。
- **驱动集合**：`ublk` (56), `drivers/net` (18), `hid` (13), `gpio` (4), `rdma` (6) 等。
- **文件系统集合**：`filesystems` (24 个子目录，62 个测试)，含 `fuse`, `openat2`, `fscontext_ns` 等。
- **体系集合**：`kvm` (22), `lkdtm` (90), `proc` (26), `pidfd` (13), `landlock` (14), `timens` (8) 等。
