# mm:ksft_madv_populate.sh 原子测试明细

[返回 mm 子系统页](../mm.md#tests) | [返回待解决看板](../mm.md#backlog)

## Summary
- **驱动程序**：`./madv_populate`
- **外层状态**：FAIL (15 PASS / 0 SKIP / 1 FAIL)
- **原子统计**：15 PASS / 0 SKIP / 1 FAIL

## Atomic Testcases (逐项断言表)

| 序号 | 原子子测试名称 | 结果 | 诊断说明 |
|:---:|---|:---:|---|
| 1 | `MADV_POPULATE_READ with PROT_READ` | **PASS** | 基础只读映射预填充正常 |
| 2 | `MADV_POPULATE_WRITE with PROT_READ` | **PASS** | 只读映射写入填充按预期拦截 |
| 3 | `MADV_POPULATE_READ with PROT_WRITE` | <span style="color:red">**FAIL**</span> | **架构差异误报**：见下方详细分析 |
| 4 | `MADV_POPULATE_WRITE with PROT_WRITE` | **PASS** | 正常写入预填充正常 |
| 5 | `MADV_POPULATE_READ with holes in the middle` | **PASS** | 稀疏空洞区间读处理正确 |
| 6 | `MADV_POPULATE_WRITE with holes in the middle` | **PASS** | 稀疏空洞区间写处理正确 |
| 7 | `MADV_POPULATE_READ with holes at the end` | **PASS** | 末尾空洞区间读处理正确 |
| 8 | `MADV_POPULATE_WRITE with holes at the end` | **PASS** | 末尾空洞区间写处理正确 |
| 9 | `MADV_POPULATE_READ with holes at the beginning` | **PASS** | 起始空洞区间读处理正确 |
| 10 | `MADV_POPULATE_WRITE with holes at the beginning` | **PASS** | 起始空洞区间写处理正确 |
| 11 | `read range initially not populated` | **PASS** | 初始未填充状态确认 |
| 12 | `MADV_POPULATE_READ` | **PASS** | 读建议触发正常 |
| 13 | `read range is populated` | **PASS** | 触发后已填充状态确认 |
| 14 | `write range initially not populated` | **PASS** | 初始未填充状态确认 |
| 15 | `MADV_POPULATE_WRITE` | **PASS** | 写建议触发正常 |
| 16 | `write range is populated` | **PASS** | 触发后已填充状态确认 |

## <a id="failed-subtest"></a>Failed Subtest

- **失败断言**：`# not ok 3 MADV_POPULATE_READ with PROT_WRITE`
- **控制台证据**：`validation/all-002-shard-12/qemu/console.log:1088-1112`
- **根因分析**：RISC-V 硬件特权规范中 PTE 不允许纯只写（PTE.W=1 且 PTE.R=0 为保留非法编码），内核映射时自动隐含读权限，导致调用合法成功，单测误判为失败。
