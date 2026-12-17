# 游戏模式前台测试

当真机没有被 Android 识别的游戏时，用这个小应用核实游戏列表、档位和返回桌面时的恢复行为。应用声明 `android:appCategory="game"`，使用公开的 `GameManager.getGameMode()` 读取自身档位。只显示一个文本页面，记录模式编号及离开前台事件，无权限、联网、后台服务或实际游戏负载。不能据此推算帧率、温升和耗电。

## 编译

在 WSL2 已构建的优化版源码根目录运行。使用独立的一次性测试证书，脚本退出时删除测试密钥和密码文件。不会使用 ROM 签名卷，也不会安装应用。

```bash
cd ~/pixelos-17/tuned/source
bash ~/pixelos-sagit/tools/game-probe/build.sh
```

核对输出中的签名验证、游戏类别、路径和 SHA-256。只将此次生成的 `probe.apk` 复制到 USB 主机的私有目录，再校验哈希。不要用来源不明的同名 APK。

## 真机回归

1. 经操作者同意，在已解锁的优化版上操作。先确认当前用户为 0、产品为 sagit、增量号正确，记录温控和待机基准。检查 `adb -s SERIAL shell pm list packages -u org.sagit.qa.gameprobe`，若已有同名包则停止，不覆盖或卸载已有数据。
2. 用 `adb -s SERIAL install --user 0 probe.apk` 安装，不授予额外权限。确认系统承认游戏类别，进入 **设置 → 系统 → 游戏模式**，只选择 **Sagit 游戏模式测试**。保留全局通知、其他应用和用户的原有设置。
3. 分别选择省电、均衡、性能，再从桌面启动探针。比对页面、`cmd game list-modes org.sagit.qa.gameprobe` 与下方日志。Android 档位编号为 3、1、2。每档退出后检查前台恢复，下一次短时加载测试要与前次间隔至少 15 秒。
4. 记录每档进入时的 UFS 预读请求和退出恢复 128 KiB 的日志，以及可读取的调度、功率和温控状态。内核日志中的属性回调只能证明发起请求。实际写入、频率、低延迟 Wi-Fi、真实游戏负载及后台消息需要另测。
5. 在确认该包是本次新安装的探针后，退出并用 `adb -s SERIAL uninstall org.sagit.qa.gameprobe` 清理。再次查包、复查异常与日常状态。若曾安装失败，先核实本次身份，禁止删除原有应用。

```sh
adb -s SERIAL shell cmd game list-modes org.sagit.qa.gameprobe
adb -s SERIAL logcat -d -s SagitGameProbe:I
adb -s SERIAL logcat -b kernel -d | grep -F 'vendor.sagit.game.ufs='
python3 -B tools/probe_sagit.py -s SERIAL
```
