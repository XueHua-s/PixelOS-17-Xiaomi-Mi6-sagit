# 小米 6（sagit）PixelOS 17 优化版更新日志

## 1797686751（2026-12-20）

- **修复便携式 Wi-Fi 热点**：内核反向移植 `close_range(2)` 系统调用并修复 `qcacld-3.0` 随机 MAC 热点反复开关后的 MAC 槽位泄漏。
- **默认内存扩展策略**：默认开启内存压缩（ZRAM）与 2 GiB 每启动加密闪存扩展，支持在「设置 → 系统 → 内存扩展」中独立调节或关闭。
- **保留数据无痛升级**：支持通过 PixelOS Recovery 直接保留全部用户应用与数据升级。

---

项目主页与完整说明：https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit
