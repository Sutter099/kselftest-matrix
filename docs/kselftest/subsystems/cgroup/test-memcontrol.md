# cgroup:test_memcontrol 原子测试明细

[返回 cgroup 子系统页](../cgroup.md#tests) | [待排查看板](../../BACKLOG.md#iss-p0-001)

## Summary
- **驱动程序**：`./test_memcontrol`
- **外层状态**：FAIL
- **原子统计**：2 PASS / 0 SKIP / 14 FAIL
- **根因分析**：`open(".", O_TMPFILE)` 在 ramfs initramfs 上返回 `EOPNOTSUPP`，增加 `mkstemp()` 安全回退即可解决。
