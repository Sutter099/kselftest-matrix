# mm:ksft_madv_guard.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests)

## Summary
- **驱动程序**：`./guard-regions`
- **外层状态**：PASS
- **原子统计**：73 PASS / 17 SKIP / 0 FAIL (总计 90 项断言)

## 说明
73 项保护区域安装与毒化拦截全数通过，17 项跳过均为文件映射专有特性在匿名页不适用的合规跳过。
