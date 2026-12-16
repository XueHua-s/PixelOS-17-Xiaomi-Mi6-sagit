# sagit 内存扩展宿主回归

在主仓根目录执行，需 Python 3、支持 C++17 的宿主编译器和 `nm`。

```sh
python3 -B tools/memory-expansion/check.py
```

默认从 `patches/phase5-tuned/0104-init-memory-expansion.patch` 提取新建的
`init/sagit_memory.h`。开发时也可以直接传入本地头文件或补丁路径。

```sh
CXX=clang++ python3 -B tools/memory-expansion/check.py /path/to/sagit_memory.h
```

测试打印原头文件的 SHA-256，保留生产代码的所有函数和条件，只替换平台依赖。
`mock.h` 把属性、文件描述符、加密策略、剩余空间、loop、zram 和
`fs_mgr_swapon_all` 放在进程内模拟。编译器只在本目录下的独立临时目录生成
测试头和程序。执行前用 `nm` 检查程序未直接导入真实设备控制、删除或交换调用。
仅测试本项目已审核的源文件，导入检查不能隔离任意 C++ 代码。

测试会检查默认 3 GiB 与扩展 4 GiB、分配前后 5 GiB 和 4 GiB 的空间边界、
每次启动的加密描述符、文件独占及匿名化、loop 绑定前后的错误处理、重试条件、
状态写入与重复触发。若模拟内核同时拒绝开启自动清理和显式解绑，测试要求
上报错误并保留未解绑的模拟状态。内核拒绝重置时不再尝试启用第二次交换。

结果只验证 init 的控制流程。实际内核回写、F2FS 加密 I/O、SELinux 权限和
系统启动顺序仍需结合目标构建及设备验证。

## 设置与内核

在主仓根目录运行以下检查。第一条需要 JDK 17 或更新版本，分别核对手机与桌面设置页、四种语言资源和主用户交互。第二条在大小写敏感卷的临时目录中重放内核补丁，检查源码和并发模型。Linux 上可使用同卷的临时目录。两项检查都不会连接手机。

```sh
python3 -B tools/memory-expansion/check_memory_settings.py
TMPDIR=/Volumes/sagit-kernel python3 -B tools/memory-expansion/check-zram-writeback.py \
  repos/kernel/xiaomi/msm8998 patches/phase5-tuned/0101-zram-encrypted-writeback.patch
```

优化版签名和安装完成后，按[实机步骤](../../docs/phase2.md#验收内存扩展)验证，重点检查开关关闭时开机阶段的内存压力，以及开启时的加密读回和写入代价。
