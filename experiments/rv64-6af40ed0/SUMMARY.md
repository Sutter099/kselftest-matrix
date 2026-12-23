# Pass rate by attempt

Archive order. PASS is divided by each attempt’s planned entry total. Targeted rates are not full-suite results. Missing verdicts stay in the denominator; N/A means no usable entry verdicts.

![Pass rate by attempt](trend.svg)

| Attempt | Version | Scope | Evidence | PASS | Planned | Installed | Missing | Pass rate | Input changes from prior attempt |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| [A01](runs/A01/manifest.json) | 7.4.0-rc7 #11 | Full | Incomplete | 5 | 1140 | 1140 | 1133 | 0.44% | — |
| [A02](runs/A02/manifest.json) | 7.4.0-rc7 #11 | Full | Incomplete | 148 | 1140 | 1140 | 65 | 12.98% | — |
| [A03](runs/A03/manifest.json) | 7.4.0-rc7 #11 | Full | Complete | 185 | 1140 | 1140 | 0 | 16.23% | Profile changed |
| [A04](runs/A04/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 1 | 1 | 1140 | 0 | 100.00% | — |
| [A05](runs/A05/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 0 | 1 | 1140 | 0 | 0.00% | — |
| [A06](runs/A06/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 6 | 13 | 1140 | 0 | 46.15% | — |
| [A07](runs/A07/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 0 | 4 | 1140 | 0 | 0.00% | — |
| [A08](runs/A08/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 1 | 1 | 1140 | 0 | 100.00% | — |
| [A09](runs/A09/manifest.json) | 7.4.0-rc7 #11 | Full | Incomplete | 236 | 1140 | 1140 | 22 | 20.70% | — |
| [A10](runs/A10/manifest.json) | 7.4.0-rc7 #11 | Full | Complete | 237 | 1140 | 1140 | 0 | 20.79% | — |
| [A11](runs/A11/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 1 | 1 | 1140 | 0 | 100.00% | — |
| [A12](runs/A12/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 0 | 1 | 1140 | 0 | 0.00% | — |
| [A13](runs/A13/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 0 | 1 | 1140 | 0 | 0.00% | — |
| [A14](runs/A14/manifest.json) | 7.4.0-rc7 #11 | Targeted | Complete | 0 | 1 | 1140 | 0 | 0.00% | — |

## Collections in the latest complete full run · A10

| # | Collection | PASS | FAIL | SKIP | TIMEOUT | XFAIL | Details |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | `acct` | 0 | 1 | 2 | 0 | 0 | [Open](ENTRIES.md#c1) |
| 2 | `alloc_tag` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c2) |
| 3 | `alsa` | 0 | 5 | 0 | 0 | 0 | [Open](ENTRIES.md#c3) |
| 4 | `amd-pstate` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c4) |
| 5 | `breakpoints` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c5) |
| 6 | `cachestat` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c6) |
| 7 | `capabilities` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c7) |
| 8 | `cgroup` | 5 | 3 | 4 | 1 | 0 | [Open](ENTRIES.md#c8) |
| 9 | `clone3` | 0 | 4 | 0 | 0 | 0 | [Open](ENTRIES.md#c9) |
| 10 | `connector` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c10) |
| 11 | `core` | 2 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c11) |
| 12 | `cpu-hotplug` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c12) |
| 13 | `cpufreq` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c13) |
| 14 | `damon` | 1 | 10 | 4 | 0 | 0 | [Open](ENTRIES.md#c14) |
| 15 | `dax` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c15) |
| 16 | `devices/error_logs` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c16) |
| 17 | `devices/probe` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c17) |
| 18 | `dmabuf-heaps` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c18) |
| 19 | `drivers/dma-buf` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c19) |
| 20 | `drivers/net` | 0 | 18 | 0 | 0 | 0 | [Open](ENTRIES.md#c20) |
| 21 | `drivers/net/bonding` | 1 | 5 | 1 | 7 | 2 | [Open](ENTRIES.md#c21) |
| 22 | `drivers/net/netconsole` | 0 | 2 | 6 | 0 | 0 | [Open](ENTRIES.md#c22) |
| 23 | `drivers/net/team` | 2 | 2 | 4 | 0 | 0 | [Open](ENTRIES.md#c23) |
| 24 | `drivers/net/virtio_net` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c24) |
| 25 | `drivers/ntsync` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c25) |
| 26 | `drivers/platform/x86/intel/ifs` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c26) |
| 27 | `dt` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c27) |
| 28 | `efivarfs` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c28) |
| 29 | `exec` | 7 | 12 | 0 | 0 | 0 | [Open](ENTRIES.md#c29) |
| 30 | `fchmodat2` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c30) |
| 31 | `filesystems` | 5 | 1 | 1 | 0 | 0 | [Open](ENTRIES.md#c31) |
| 32 | `filesystems/binderfs` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c32) |
| 33 | `filesystems/configfs` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c33) |
| 34 | `filesystems/empty_mntns` | 0 | 6 | 0 | 0 | 0 | [Open](ENTRIES.md#c34) |
| 35 | `filesystems/epoll` | 0 | 0 | 0 | 1 | 0 | [Open](ENTRIES.md#c35) |
| 36 | `filesystems/eventfd` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c36) |
| 37 | `filesystems/failfs` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c37) |
| 38 | `filesystems/fat` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c38) |
| 39 | `filesystems/file_stressor` | 0 | 0 | 0 | 1 | 0 | [Open](ENTRIES.md#c39) |
| 40 | `filesystems/freeze` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c40) |
| 41 | `filesystems/fscontext_ns` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c41) |
| 42 | `filesystems/fsmount_ns` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c42) |
| 43 | `filesystems/fuse` | 0 | 6 | 0 | 0 | 0 | [Open](ENTRIES.md#c43) |
| 44 | `filesystems/mntns_unbindable` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c44) |
| 45 | `filesystems/mount-notify` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c45) |
| 46 | `filesystems/mount_cycle` | 7 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c46) |
| 47 | `filesystems/move_mount` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c47) |
| 48 | `filesystems/nsfs` | 3 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c48) |
| 49 | `filesystems/open_tree_ns` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c49) |
| 50 | `filesystems/openat2` | 0 | 4 | 0 | 0 | 0 | [Open](ENTRIES.md#c50) |
| 51 | `filesystems/overlayfs` | 0 | 4 | 0 | 0 | 0 | [Open](ENTRIES.md#c51) |
| 52 | `filesystems/statmount` | 0 | 3 | 0 | 0 | 0 | [Open](ENTRIES.md#c52) |
| 53 | `filesystems/umount_propagation` | 3 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c53) |
| 54 | `filesystems/xattr` | 3 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c54) |
| 55 | `firmware` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c55) |
| 56 | `fpu` | 1 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c56) |
| 57 | `ftrace` | 1 | 0 | 0 | 1 | 0 | [Open](ENTRIES.md#c57) |
| 58 | `futex` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c58) |
| 59 | `gpio` | 0 | 1 | 3 | 0 | 0 | [Open](ENTRIES.md#c59) |
| 60 | `hid` | 0 | 2 | 11 | 0 | 0 | [Open](ENTRIES.md#c60) |
| 61 | `intel_pstate` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c61) |
| 62 | `iommu` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c62) |
| 63 | `ipc` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c63) |
| 64 | `ir` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c64) |
| 65 | `kcmp` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c65) |
| 66 | `kselftest_harness` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c66) |
| 67 | `kvm` | 10 | 1 | 3 | 8 | 0 | [Open](ENTRIES.md#c67) |
| 68 | `landlock` | 0 | 14 | 0 | 0 | 0 | [Open](ENTRIES.md#c68) |
| 69 | `lib` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c69) |
| 70 | `livepatch` | 0 | 0 | 8 | 0 | 0 | [Open](ENTRIES.md#c70) |
| 71 | `liveupdate` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c71) |
| 72 | `lkdtm` | 0 | 0 | 90 | 0 | 0 | [Open](ENTRIES.md#c72) |
| 73 | `lsm` | 1 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c73) |
| 74 | `membarrier` | 2 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c74) |
| 75 | `memfd` | 2 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c75) |
| 76 | `memory-hotplug` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c76) |
| 77 | `mincore` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c77) |
| 78 | `mm` | 10 | 9 | 7 | 4 | 0 | [Open](ENTRIES.md#c78) |
| 79 | `mount` | 2 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c79) |
| 80 | `mount_setattr` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c80) |
| 81 | `mqueue` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c81) |
| 82 | `mseal_system_mappings` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c82) |
| 83 | `nci` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c83) |
| 84 | `net` | 54 | 30 | 39 | 25 | 6 | [Open](ENTRIES.md#c84) |
| 85 | `net/af_unix` | 6 | 3 | 0 | 1 | 0 | [Open](ENTRIES.md#c85) |
| 86 | `net/can` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c86) |
| 87 | `net/forwarding` | 0 | 1 | 111 | 0 | 0 | [Open](ENTRIES.md#c87) |
| 88 | `net/hsr` | 0 | 3 | 1 | 1 | 0 | [Open](ENTRIES.md#c88) |
| 89 | `net/mptcp` | 5 | 1 | 2 | 3 | 0 | [Open](ENTRIES.md#c89) |
| 90 | `net/netfilter` | 0 | 1 | 32 | 1 | 0 | [Open](ENTRIES.md#c90) |
| 91 | `net/openvswitch` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c91) |
| 92 | `net/ovpn` | 0 | 12 | 0 | 0 | 0 | [Open](ENTRIES.md#c92) |
| 93 | `net/packetdrill` | 0 | 0 | 165 | 0 | 0 | [Open](ENTRIES.md#c93) |
| 94 | `net/ppp` | 0 | 0 | 3 | 0 | 0 | [Open](ENTRIES.md#c94) |
| 95 | `net/rds` | 1 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c95) |
| 96 | `net/tcp_ao` | 0 | 0 | 24 | 0 | 0 | [Open](ENTRIES.md#c96) |
| 97 | `nfsd` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c97) |
| 98 | `nolibc` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c98) |
| 99 | `pci_endpoint` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c99) |
| 100 | `pcie_bwctrl` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c100) |
| 101 | `perf_events` | 2 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c101) |
| 102 | `pid_namespace` | 4 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c102) |
| 103 | `pidfd` | 10 | 0 | 0 | 3 | 0 | [Open](ENTRIES.md#c103) |
| 104 | `pipe` | 0 | 0 | 0 | 1 | 0 | [Open](ENTRIES.md#c104) |
| 105 | `power_supply` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c105) |
| 106 | `proc` | 23 | 0 | 2 | 1 | 0 | [Open](ENTRIES.md#c106) |
| 107 | `pstore` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c107) |
| 108 | `ptrace` | 3 | 1 | 0 | 1 | 0 | [Open](ENTRIES.md#c108) |
| 109 | `rdma` | 0 | 0 | 6 | 0 | 0 | [Open](ENTRIES.md#c109) |
| 110 | `resctrl` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c110) |
| 111 | `riscv` | 11 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c111) |
| 112 | `rlimits` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c112) |
| 113 | `rseq` | 6 | 0 | 0 | 3 | 0 | [Open](ENTRIES.md#c113) |
| 114 | `rtc` | 0 | 0 | 0 | 1 | 0 | [Open](ENTRIES.md#c114) |
| 115 | `rust` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c115) |
| 116 | `seccomp` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c116) |
| 117 | `signal` | 2 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c117) |
| 118 | `size` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c118) |
| 119 | `splice` | 1 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c119) |
| 120 | `static_keys` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c120) |
| 121 | `sync` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c121) |
| 122 | `syscall_user_dispatch` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c122) |
| 123 | `sysctl` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c123) |
| 124 | `tc-testing` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c124) |
| 125 | `tdx` | 0 | 1 | 0 | 0 | 0 | [Open](ENTRIES.md#c125) |
| 126 | `timens` | 8 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c126) |
| 127 | `timers` | 3 | 0 | 0 | 6 | 0 | [Open](ENTRIES.md#c127) |
| 128 | `tmpfs` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c128) |
| 129 | `tpm2` | 0 | 0 | 3 | 0 | 0 | [Open](ENTRIES.md#c129) |
| 130 | `tty` | 0 | 2 | 0 | 0 | 0 | [Open](ENTRIES.md#c130) |
| 131 | `ublk` | 1 | 1 | 54 | 0 | 0 | [Open](ENTRIES.md#c131) |
| 132 | `uevent` | 1 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c132) |
| 133 | `user_events` | 4 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c133) |
| 134 | `vDSO` | 6 | 0 | 0 | 0 | 0 | [Open](ENTRIES.md#c134) |
| 135 | `x86/bugs` | 0 | 4 | 0 | 0 | 0 | [Open](ENTRIES.md#c135) |
| 136 | `zram` | 0 | 0 | 1 | 0 | 0 | [Open](ENTRIES.md#c136) |

## Fixed-baseline audit

Baseline A03 · latest comparable A10 · fixed denominator: 1140 entries. PASS change: +4.56 percentage points.

[Audit and limitations](README.md) · [Source](overview.json)
