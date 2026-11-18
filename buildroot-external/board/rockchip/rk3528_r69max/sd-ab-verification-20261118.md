# SD 最新镜像 A/B 检查 — 2026-11-18

## 测试前状态

设备同时保留 SD 与 eMMC，两者均有 HAOS 分区表。当前启动参数为 `rauc.slot=A r69.ab=1 r69.boot_medium=sd`。实际挂载为 mmcblk0p3 `/`、p1 boot、p7 overlay、p8 data；mmcblk1 的 eMMC 分区均未挂载。

RAUC 所有 by-partlabel 链接，包括 kernel0/1、system0/1、bootstate，都解析至 mmcblk0。SD 的 B 槽 p4/p5 最初前四字节均为 0；因此 boot status good 不能单独证明 B 槽可启动。

在任何更新之前，对 eMMC p2、p3、p4、p5、p6 做了完整 SHA-256 快照。测试只更新 SD，并将与最终快照比较确认 eMMC 未被误写。

## 最终结果：SD 正常 A/B 更新与切槽通过

| 验收项 | 结果 |
|---|---|
| SD A → B 实际 OTA | 成功，根分区切为 mmcblk0p5 |
| SD B → A 实际 OTA | 成功，最终根分区为 mmcblk0p3 |
| 两次启动读取/写入 SD bootstate | 成功，32 KiB 写后读回一致 |
| Supervisor 自动 mark-good / activate | A、B 均有日志；最终 BOOT_ORDER=A B，两槽计数均为 3 |
| SD boot / overlay / data | 始终在 mmcblk0p1 / p7 / p8 |
| 所有 RAUC 分区链接 | 始终解析到 SD 的 p1–p6 |
| SD 数据标记 | 两次切槽后哈希校验通过 |
| eMMC kernel0/system0/kernel1/system1/bootstate | 完整分区 SHA-256 前后全部一致 |
| FAT 上 proper、两份引导脚本及 vendor 救援脚本 | proper-build.sha256 四项全部通过 |
| SD GPT | sgdisk -v 报 No problems found，保留已知的 32 项表非标准大小警告 |

使用本板 OTA 包 SHA-256 `17a937775d11ca44aac0f2a30fe4d912dfb6c495bf8e9bd26af7353d784add85`，两次安装均返回 `INSTALL_RC=0`。最终综合脚本输出 `SD_FINAL_VERIFY_OK`、`VERIFY_RC=0`。

### 实际分区布局

| SD 分区 | 大小 | 用途 |
|---|---:|---|
| mmcblk0p1 | 64 MiB | 共享 FAT、proper 与接力脚本 |
| mmcblk0p2 | 24 MiB | A 内核与 DTB，SquashFS |
| mmcblk0p3 | 256 MiB | A 系统，当前运行 |
| mmcblk0p4 | 24 MiB | B 内核与 DTB，SquashFS |
| mmcblk0p5 | 256 MiB | B 系统，已实际启动过 |
| mmcblk0p6 | 8 MiB | bootstate，前 32 KiB 为 CRC 环境 |
| mmcblk0p7 | 96 MiB | 共享 overlay |
| mmcblk0p8 | 14.1 GiB | 共享 data |

GPT 备份已在卡的末尾；data 最后扇区不在 2048 扇区边界的提示也被记录。本轮没有为消除提示而改动分区或文件系统。分区表报告的前部约 16 MiB 空隙包含原始 loader 保留区，不应拿来新建分区。

### Linux 设备编号变化

eMMC 在首次测试时为 mmcblk1，B 槽启动后变为 mmcblk2，最终 A 又为 mmcblk1。根据 sysfs 的 `device/type=MMC` 动态定位唯一 eMMC，再按分区号比较快照；没有依赖旧 Linux 编号，也没有要求用户输入 CID。产品代码使用 by-partlabel，避免该编号变化造成更新错盘。

## 独立发现的问题

Supervisor 通过 UDisks 的 GPT 分区名发现了两份 HAOS，报告 `duplicate_os_installation` 并将系统标为 unhealthy。udev 已防止 by-label/by-partlabel 跨盘，但没有改变磁盘上的分区名，所以不能据此认为 Supervisor 双介质健康检查也已通过。

测试前 HA Core 容器未运行，80/8123 均无响应；预置 Core 镜像 2026.11.1 被 Supervisor 识别，但 Core 启动没有完成。这里记录的是测试前状态，不能归因于本次 A/B 更新，也不能以 A/B 切槽成功代替应用层验收。

为减少已知 OpenVFD 停止等待，本轮仅在 `/run` 临时设置 5 秒停止超时；不改持久服务配置。Supervisor 停止仍按原服务超时处理。


## 应用层与验收边界

最终 Core 容器已运行，本机 `http://127.0.0.1:8123/` 跟随重定向后 HTTP 200；这说明最初未就绪的 Core 已完成启动，不再记录为最终持续故障。Mac 对 192.168.11.178:8123 的访问超时，因此本轮没有宣称跨网段客户端访问已通过。以太网为 connected，Wi-Fi 未连接。

Supervisor 的 duplicate_os_installation / unhealthy 告警在最终 A 仍存在。A/B 安装、引导和成功确认正常，不代表该健康告警已修复。没有改写 eMMC 分区名、关闭检查或隐藏第二块存储设备来绕过它。

本轮未对 SD 做故意破坏槽、内核 panic、用户态挂死或写入中掉电的故障注入；此前 eMMC 上的内核加载失败回退证据保留，但不冒充本轮 SD 故障测试。用户提供了已运行的新 SD；未由本轮重新烧录，也未采集其首次断电冷启动全流程。

## 证据

本地目录 `rk3528/ab-verification/`：

- `20261118-sd-ota-b.txt`、`20261118-sd-ota-b-continued.txt`：第一次重启、SD B 启动。
- `20261118-sd-verify-b.txt`：p5 根、SD 挂载与链接、B 自动成功确认。
- `20261118-sd-ota-back-a.txt`：第二次重启、SD A 启动。
- `20261118-sd-final-a.txt`：五个 eMMC 分区哈希、数据标记、引导文件、GPT、RAUC 最终状态。

设备保留 `/mnt/data/r69-sd-ab/` 下的安装日志、eMMC 快照校验和、数据标记和最终检查日志。本轮仅验证和记录，没有改动内核/DTS/引导源码，不需要因此重新编译。


### 最终 Supervisor API 核对

`ha resolution info` 确认当前 unhealthy 原因为 `duplicate_os_installation`；另有 `multiple_data_disks` issue，引用非启动 eMMC 的 p8。这是 Supervisor/UDisks 对两个物理安装和两个 data 卷的识别，不能用正确的 systemd 挂载和 RAUC 链接检查替代。没有执行其 rename/adopt data disk 建议，也没有更改 eMMC 卷标。证据为 `ab-verification/20261118-sd-supervisor-health.txt`。
