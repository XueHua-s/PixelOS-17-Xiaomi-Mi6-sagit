# 小米 6 · Android 17 启动基线

适配对象为 `sagit`、arm64、Linux 4.4.302 与 PixelOS `seventeen`。本目录放平台补丁和静态校验工具。内核实现保存在独立的 `android_kernel_xiaomi_msm8998` 仓库，起点为 [LineageOS 22.2 的 7231883a](https://github.com/LineageOS/android_kernel_xiaomi_msm8998/commit/7231883a368604f90806e167890e00f515a9927c)。

## 平台补丁

三个补丁分别用 `git format-patch --full-index --no-signature --base=<上游提交> -1` 从独立工作树导出。[series](series) 中每行的第一列是 Android 源码中的 Git 项目，第二列是本目录中的补丁。

| 项目 | 已核查的 PixelOS 提交 | 生效条件及行为 |
| --- | --- | --- |
| system/bpf | [16da9ba0](https://github.com/PixelOS-AOSP/android_system_bpf/commit/16da9ba083bf8e7fe5c22fd8bf67a839ec22386c) | Rust loader 对 sagit 4.4.302 识别 3 份依赖 ring buffer 的对象。缺少 FUSE BPF 类型接口时保留普通 FUSE。先检查文件安装，其余关键加载错误仍按原逻辑处理。 |
| packages/modules/Connectivity | [12221cef](https://github.com/PixelOS-AOSP/android_packages_modules_Connectivity/commit/12221cef10c09c64c8af109a5361e65b13c4c794) | 只在 sagit 4.4.302 上按已回移的 4.19 网络 BPF 能力选择对象。37.0 的两个新程序分别处理入口与出口，覆盖 API 区间 `[26Q2,26Q4)` 和对象版本区间 `[4.19,5.4)`。内核版本、LTS 与位数检查保留真实值。 |
| system/core | [a2eb9b58](https://github.com/PixelOS-AOSP/android_system_core/commit/a2eb9b585295d0186a1df81f83feed6ab4b43b67) | 对 sagit 4.4.302 直接以空挂载参数建立 cgroup2。4.4 的 `kernel/cgroup.c` 遇到非空参数会返回 EINVAL。保留 MS_NODEV、MS_NOEXEC、MS_NOSUID、权限及其他设备原有的重试逻辑。 |

BPF 兼容路径要求 `ro.product.device=sagit`，且未设置 `ro.bpf.kver_override`。加载器仍检查程序与映射的初始 ID、BTF、JIT、固定路径和读写权限。新增 LPM trie 探针要求创建、写入、枚举和删除成功，清空后首次枚举须返回 ENOENT。任何失败会终止本次加载。netd 保留 socket 创建、IPv4/IPv6 bind、connect、UDP sendmsg/recvmsg 的 attach 与 query 校验。未伪造内核 uname，未提前写入加载完成标志。

套用时由控制仓的 [apply_patches.sh](../../scripts/apply_patches.sh) 同时读取 [phase1-platform/series](../phase1-platform/series)，其中还包含 Connectivity 的 Java/JNI 事件读取端兼容。下列命令在控制仓根执行，`ANDROID_BUILD_TOP` 指向 Windows WSL2 已同步的 Android 源码根目录。

```bash
scripts/apply_patches.sh --root "$ANDROID_BUILD_TOP" --check
scripts/apply_patches.sh --root "$ANDROID_BUILD_TOP"
```

若平台仓基准发生变化，需在相应项目上检查差异、刷新补丁和基准，再运行预检。

## 内核核查

| 路径 | 已实现或核实的行为 |
| --- | --- |
| `arch/arm64/configs/sagit_defconfig`、`Makefile` | 保留 arm64 和 32 位兼容。设备配置选用 `r563880c`、`LLVM_IAS=1`、`KERNEL_LTO=none`，内核基线使用 `-O2`。本机仅用宿主 Clang 做静态检查，WSL2 仍需实际验证该预编译工具链。 |
| `kernel/cgroup.c`、`kernel/cpuset.c`、`mm/memcontrol.c` | 已有 cgroup2 注册、controllers、subtree_control、procs、events。启用 memcg、swap 计数和 blkio。v2 的 memory.stat 汇总内核实际具备的子树内存、LRU 与缺页计数。v1 cpuset 可按 libprocessgroup 要求以 `noprefix,cpuset_v2_mode` 挂载，保留请求的 CPU 掩码。 |
| `kernel/sched/psi.c`、`kernel/sched/core.c`、`kernel/cgroup.c` | 回移调度和内存压力统计、系统及 cgroup 的 CPU、IO、memory 压力接口和 poll 触发器。有效配置为 PSI 开启，PSI_DEFAULT_DISABLED 关闭。 |
| `drivers/android/`、`include/uapi/linux/android/` | 更新 Binder 和 BinderFS，提供 FREEZE、GET_FROZEN_INFO、ENABLE_ONEWAY_SPAM_DETECTION。按 Android init 的 `stats=global` 挂载路径使用 BinderFS。4.4 缺少 SB_I_NODEV，限定特权挂载并保留 NOEXEC。 |
| `fs/fuse/Makefile`、`fs/fuse/inode.c` | 核实基线已有普通 FUSE 及 passthrough 协议代码。已检查构成 fuse.o 的 6 个 C 文件。未提供 `/sys/fs/fuse/bpf_prog_type_fuse`。 |
| `kernel/bpf/`、`net/core/filter.c`、`arch/arm64/net/bpf_jit_comp.c`、`net/ipv{4,6}/udp.c` | 启用 BPF syscall、强制 JIT、默认限制非特权 BPF、cgroup BPF、tc 分类器与动作、xt_bpf。补齐映射和程序 ID、BTF 类型与尺寸校验、LPM trie 遍历及删除、socket 地址挂钩和程序查询。UDP hook 支持过滤，禁止在选定地址族后改写地址。仅在兼容的上下文开放 skb helper。 |
| `fs/crypto/legacy_keyring.c`、`fs/crypto/keyinfo.c`、`fs/f2fs/{file,super}.c` | 为 F2FS v1 原始主密钥接入 ADD、REMOVE、REMOVE_ALL_USERS、GET_STATUS。按 superblock 隔离，变更操作检查 CAP_SYS_ADMIN。清除原始密钥，拒绝已撤销密钥的新访问，按受影响 inode 回收缓存，保留脏页正常回写。返回 FILES_BUSY 及 INCOMPLETELY_REMOVED，允许关闭文件后重试。相同描述符有在用 inode 时用内核 SHA-256 检查重新安装的密钥。ext4 维持原有实现。 |

F2FS 要求文件系统具备 encrypt 特性，设备树指定 `aes-256-xts:aes-256-cts:v1`，内核开启 F2FS xattr、FS_ENCRYPTION、AES、XTS、CTS 和 SHA-256。当前接口只接受 64 字节原始 v1 密钥。v2 标识符、包装密钥及未支持的 key ID 返回错误。未引入全局 drop_caches 操作。

## 上游来源

[UPSTREAM.tsv](UPSTREAM.tsv) 按提交记录作者、邮箱和标题，共 266 项。各项用于回移或接口适配，针对 4.4.302 的锁、内存管理和 Android 17 调用点做了调整。

- [xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998) 提供 [PSI](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/commit/13109ec4589d49f7d57e2d02e748ba9a6b6bf360)、[Binder 17 项](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/compare/9da121a79cced289a87a73e67e2faf19615e5315...9484cb613432dae1b9c42543d0e767ba3a426714)、[网络 BPF 230 项](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/compare/ba209d35ba7a9873b9491395a1b0746e0deadeb4...d2427b0e9801c2346eac1e6df9fe26d80e6654f6)。BPF 取自 `BACKPORT/BPF-4.19-Huexxx`，截止 d2427b0e。其后 3 项改写进程 uname 的提交已排除。
- 同仓 [fscrypt 接口](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/commit/0761ac51588fa073c3cd41227ea82f27031369b1) 作为 UAPI 和 F2FS 调用入口的来源，密钥持有与回收逻辑在本树独立实现。另参考 [lineage-24.0 的 LPM trie](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/blob/85c4ae19805374bbf8356fabe4cb76be16aa131a/kernel/bpf/lpm_trie.c) 的 12 项变更及 BTF 相关的 [108fb396](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/commit/108fb396f9e9a98e3a00b37da03deea914fca972)、[e98620eb](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/commit/e98620eb4304edc0338e994870802aa9d4a74dee)。
- 最后三项来自 Linux 主线 Waiman Long 的 [cpuset v2 挂载语义](https://github.com/torvalds/linux/commit/b8d1b8ee93df8ffbabbeadd65d39853cfad6d698)、[热插拔加锁顺序](https://github.com/torvalds/linux/commit/b8eb5fd5bdb4c03758b056c70e5e1d962ca89757) 和 [绑定期缓存](https://github.com/torvalds/linux/commit/e06b678e3b4e12fdaa0b51a7a5a54abc5dbd6469)。

## 静态校验与实际边界

在控制仓根执行 `patches/phase1-bpf-4.4/check-kernel.sh`。也可传入内核仓路径作为唯一参数。脚本在内核 Git 目录中创建临时输出，退出后自动清理。依赖 Bash、Git、GNU Make、Clang、bc 与 sed。它生成 Kconfig、asm-generic、版本及偏移量头文件，校验 Binder、BPF、fscrypt ABI，再按 [kernel-syntax.list](kernel-syntax.list) 调用 arm64 `clang -fsyntax-only`。文件列表固定，提交后和浅克隆下可重跑。

- 本机已通过 103 个 C 翻译单元的检查。其中 88 个属于改动文件，另 15 个涵盖 FUSE、F2FS、fscrypt、blkio、BPF 和 membarrier 依赖。另对 F2FS 的 file、inode、super 分别模拟关闭 F2FS 加密及关闭通用 FS_ENCRYPTION 两种预处理路径。
- 排除 21 个非目标 C 文件。其中 6 个归 x86 或 s390，3 个为 Documentation、samples 和宿主脚本，12 个依赖未启用的 KGDB/KDB、Binder 自测、VHOST_NET、CIFS、TASK_DELAY_ACCT、TRANSPARENT_HUGEPAGE、LWTUNNEL、MPLS、SUNRPC。内核宿主 Kconfig 工具有已有的格式串警告，宿主链接器缺少 arm64 勘误参数，调度器旧代码还会提示数组与空指针比较。
- 3 个补丁均在原始上游工作树做过 `git apply --check --whitespace=error`。Rust 源码通过 rustfmt 解析。使用模拟系统属性和 uname 的宿主 C++ 检查验证了 sagit 正例、其他设备、其他版本及设置 override 的反例。

WSL2 仍需验证完整链接、Android Soong、APEX 与 SELinux；真机需查 BPF verifier 和 JIT 日志、netd 强制挂钩、UID 防火墙、VPN、局域网访问、网络切换、Binder、FUSE、压力触发、CPU 热插拔和 FBE 多用户锁定/解锁与忙文件重试。4.4 缺少 ring buffer、SK_STORAGE 和新版 socket 选项挂钩，当前流量程序沿用 25Q2 的非 socket-storage 路径。依赖 5.10 的跨用户 loopback 检查及遥测不能据此视为已验证。当前已有 v1 freezer，cgroup v2 freezer 与调优留在 Phase 2。本目录的检查无法证明 ROM 已经启动。
