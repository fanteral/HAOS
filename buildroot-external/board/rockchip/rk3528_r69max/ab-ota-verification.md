# R69MAX A/B 更新开发与验收

日期：2026-11-18。源码：Ubuntu `/work1/projects/operating-system`。

## 当前验收结论

| 项目 | 2026-11-18 结果 |
|---|---|
| 新 proper 的 eMMC 首次 bootstate 写入与完整读回 | 已修复，完整引导脚本实机通过 |
| 签名 OTA A → B | 已通过，自动从 p3 切至 p5 |
| 非当前 A 内核头部损坏 → 自动回退 B | 已通过，随后恢复头部并读回校验 |
| 签名 OTA B → A | 已通过，自动回到 p3 |
| Supervisor 自动 mark-good / activate | A、B 均有日志证据，无需用户手动确认 |
| 新版 fw 工具独立运行 | 原生 `/usr/sbin/fw_printenv`，无临时 PATH 服务覆盖 |
| Wi-Fi / 以太网 / MAC / 数据标记 / HA 网页 | 保留，最终 HTTP 200 |
| 源码脚本测试 / udev 语法 | 9 项通过；实机 udev 规则 1 项通过 |
| SD 镜像和 eMMC U 盘安装包 | 已构建，见文末产物与校验 |
| SD 与 eMMC 同时插入 | 晚间已通过 SD A/B 与目标路径检查，但 Supervisor 重复 OS 健康告警未通过 |
| 全新 SD 烧录冷启动、掉电与 watchdog | 仍需独立实机验收 |

当前设备运行新版 A：根为 `/dev/mmcblk1p3`，boot/overlay/data 分别为 p1/p7/p8；`BOOT_ORDER=A B`，两槽剩余次数均为 3。没有改写原机 SPL、BL31、旧 U-Boot 或 eMMC boot0/boot1。

本次证明的是本板自签名 OTA 的安装、选槽与内核加载失败回退。官方其他机型的 OTA 不适用于本板；发布服务、客户升级入口和生产签名管理仍需另行建设。

## 更新边界

正常 OTA 包只包含 `kernel.img` 和 `rootfs.img`。不包含共享 FAT、proper、厂商 SPL/FIT、GPT、overlay 或 data。引导程序升级另走维护流程，避免一次普通更新破坏两个槽共用的启动链。

```mermaid
flowchart TD
    V[保留厂商 SPL / BL31 / U-Boot] --> H[FAT boot.scr 校验并接力新版 proper]
    H --> P[新版 proper 执行 haos-boot.scr]
    E[p6: 32 KiB CRC bootstate] <--> P
    P --> A[p2: Image + DTB / p3: rootfs A]
    P --> B[p4: Image + DTB / p5: rootfs B]
    R[RAUC 写入非当前槽] --> A
    R --> B
    R <--> E
    A --> D[共享 overlay / data]
    B --> D
```

启动顺序由 `BOOT_ORDER` 决定，`BOOT_A_LEFT` / `BOOT_B_LEFT` 表示剩余尝试次数。每次尝试前将计数写回 p6；无法写入时停止，不带着错误状态启动。内核或 DTB 加载失败时继续下一槽。所有尝试耗尽时停留在引导环境，保留证据，不自动无限补满计数。成功进入系统后由 RAUC 确认正常，恢复该槽尝试次数。

## 源码改动

| 文件（相对 operating-system） | 改动 |
|---|---|
| `buildroot-external/board/rockchip/rk3528_r69max/uboot-ab.ush` | 读写 bootstate，按槽配对加载 Image、DTB、rootfs，动态取得 root PARTUUID |
| `.../uboot-proper/r69max-rk3528-auto_defconfig` | 开启 SquashFS / LZO，读取压缩 kernel 分区 |
| `.../uboot-proper/build.sh` | 校验并解包缓存 U-Boot 2026.04，交叉编译，根据实际文件长度/CRC生成接力脚本 |
| `.../meta`、`.../haos-hook.sh` | 将内核和 DTB 放进同一个 SquashFS；FAT 中的副本仅供旧引导救援 |
| `.../system.conf.gtpl` | RAUC 只管理 kernel/rootfs A/B |
| `.../manifest.raucm.gtpl`、`.../genimage.cfg` | 生成签名的双分区 OTA 包 |
| `.../rauc-hook` | 拒绝尚未迁移 A/B 引导的系统；检查根分区与槽设备同介质、bootstate 可读 |
| `.../rootfs-overlay/usr/lib/udev/rules.d/61-r69max-boot-medium.rules` | 同时保护 by-label 和 by-partlabel，避免 SD/eMMC 同名槽跨盘 |
| `buildroot-external/configs/rk3528_r69max_defconfig` | 安装 fw_printenv/fw_setenv |
| `buildroot-external/scripts/rauc.sh`、`scripts/hdd-image.sh` | 支持可选板级模板，其他板默认仍用原模板 |
| `build-emmc-image.sh` | 使用统一 proper 构建脚本；拒绝把旧固定 A 槽镜像当作 A/B 镜像安装 |

## RAM 与磁盘状态

| RAM 地址 | 用途 |
|---|---|
| `0x007fffc0` | proper legacy 头；入口 `0x00800000` |
| `0x02000000` | 解压后的 Image；当前限制不超过 32 MiB |
| `0x04000000` | 启动脚本缓冲区 |
| `0x06000000` | bootstate 导入/导出的 32 KiB 临时缓冲区 |
| `0x08300000` | 所选槽的 DTB |

磁盘布局不变：p1 FAT，p2/p3 A，p4/p5 B，p6 bootstate，p7 overlay，p8 data。p6 前 32 KiB 使用 U-Boot CRC 环境格式，与 `/etc/fw_env.config` 的 `0x8000` 一致。第一次有效 A/B 启动在空状态区创建默认状态；既有无效状态不代表根分区损坏。

## 本轮验证记录

- 已通过：实际 A/B 脚本在模拟存储命令下的 9 项流程测试，覆盖首选槽、计数耗尽、加载失败回退、写失败停止、读回不一致停止及空状态初始化。不是硬件验收。
- 已通过：新版 proper 的 ARM64 编译，含 SquashFS/LZO；fw_printenv/fw_setenv 的目标平台编译。
- 已通过：在设备临时文件中读取 32 KiB CRC 环境，将顺序 A B 改为 B A 并重新读取。真实 p6 本轮初读没有有效环境。
- 已通过：测试前运行系统及 `/mnt/boot` 全在 eMMC，Wi-Fi 与以太网连接；测试用 Image/DTB 的 SHA-256 与现机 FAT 完全一致。
- 已通过：完整镜像与 OTA 包构建，OTA 签名验证；包内确实只有 kernel/rootfs 两项。kernel.img 中同时存在 32,414,208 字节 Image 和 65,974 字节 DTB。
- 已修复并通过：首次 bootstate 写入、32 KiB 完整读回，以及完整脚本从 A 槽加载内核/DTB 并启动。
- 已通过：实际 RAUC A→B→A、非当前槽加载失败回退、Supervisor 自动成功确认。

初始引导测试曾将 B 槽复制为 A 的内容；随后已用 RAUC 真正写入新版 B、A，并完成双向切槽。初期测试 proper 与脚本使用独立文件名；完整 A 槽验证后才替换自动入口，并保留原入口备份和 vendor 救援脚本。

## 验收项

1. 已完成：A 根为 p3，B 根为 p5，共享挂载同属 eMMC。
2. 已完成：RAUC 状态可读；Supervisor 自动确认后计数恢复为 3。
3. 已完成：真实签名包更新非当前槽；本轮版本号相同，以槽、根分区及原生工具变化验证新 rootfs。
4. 已完成：内核无法加载时自动回退；内核 panic/用户态挂死及连续重启后的所有耗尽路径仍待单独验证。
5. 已完成：切槽后 Wi-Fi、共享数据标记及 HA 网页正常；双介质和完整业务数据验收仍待补充。
6. 已完成：新版 SD 镜像构造 eMMC 安装包并静态校验；该新包的整盘覆盖安装和冷启动尚未重复验证。

首次从旧固定 A 槽版本迁移，需要重新制作镜像或按维护步骤迁移；普通 OTA 钩子会拒绝旧启动路径。此方案提供自行签名的板级更新机制，不意味着可以直接安装官方其他机型的 HAOS OTA。


### 修复前发现的问题（已解决）

新 proper 已能从 eMMC 的 p2 SquashFS 解压 Image 和 DTB，且手动启动现有 p3 成功。自动选槽脚本在 `mmc dev` 重新初始化 eMMC 后，首次 32 KiB 写入报错并正确停止；随后手动写入与完整读回比较成功。关闭 SDMA 改用 PIO 的对比版也复现首次写入失败，因此不能认定为 DMA 问题。当时因此暂停替换默认入口；问题现已通过下述节点限定的 DATA 通路复位补丁解决。

镜像源码增加 bootstate 写后读回比较，以及 `panic=10`，使内核 panic 后重启并消耗下一次启动尝试。系统完全卡死或用户态故障的自动复位，仍需独立验证 watchdog/健康检查；启动计数本身不会检测所有挂死。


### 测试中断与恢复

串口 XMODEM 传输诊断版未成功，随后终端无响应。经物理断电重启恢复，后续已改用 HTTP 文件下载完成诊断和修复。此次传输目标仅为 RAM 的 `0x007fffc0`，未将诊断版设置为默认引导。当时原自动入口未替换；完成修复后才安装新入口。后续使用 Linux HTTP 下载独立诊断文件，避免重复串口传输。

构建日志：Ubuntu `/tmp/r69-ab-image-build.log`；签名/包内容核验：`/tmp/r69-ab-artifact-check.log`。修复前产物曾标为实验版。问题解决后已重新生成最终产物，其状态见本文开头及构建产物一节。


### 复位后继续验证：首次写入修复

诊断版捕获首次 CMD25 写入的 SDHCI 状态 `0x608010`，包含 DATA_CRC 与 DATA_END_BIT。低频及 PIO 仍能复现，不能归因于 SDMA。每次重新初始化后先复位 DATA 通路，连续三次首次写入成功；只复位 CMD 通路仍失败。

修复位于 `uboot-proper/patches/0001-sdhci-r69max-reset-data-before-write.patch`，在写命令准备 DMA/PIO 之前复位 DATA 通路并检查复位完成。由 proper 控制 DTS 中的 `r69max,reset-data-before-write` 属性显式启用，其他板保持原行为。统一 `build.sh` 从经过 SHA-256 校验的干净 U-Boot 源码应用补丁；不是修改安装后的临时二进制。

恢复 SDMA 的正式配置构建通过，并在实机完整脚本中验证首次 32 KiB 写入、读回比较、A 槽 Image/DTB 加载和 p3 启动。RAUC 成功把 A 标为 good、计数恢复为 3。旧根系统暂缺 fw 工具，验证阶段给 RAUC 服务配置了临时工具路径；新版 rootfs 已内置这些工具。

已安装修复版自动入口，原文件保留在设备 `/mnt/data/r69-ab/pre-ab-boot/`。RAUC 签名包向非当前 B 槽安装成功，返回 `INSTALL_RC=0`，状态变为 `BOOT_ORDER=B A`、A/B 计数均为 3；随后自动重启验证通过，见下文。

证据：`ab-verification/20261118-mmc-error-reset-test.txt`、`20261118-mmc-reset-isolation.txt`、`20261118-slot-a-fixed.txt`。寄存器对比支持“初始化后数据通路状态异常”的判断，但没有据此宣称已取得芯片级根因或官方勘误。


### OTA A → B 已通过

设备在 A 槽（p3）运行时，由 RAUC 安装经过本机信任链验证的更新包到 kernel.1/rootfs.1，返回成功。无需串口打断，重启后旧链自动接力修复版 proper，读取 `BOOT_ORDER=B A` 并从 p4/p5 启动。B 槽原生提供 `/usr/sbin/fw_printenv`；Wi-Fi 与以太网均连接，MAC 保持 `e6:80:52:a3:6b:da`，HA 网页 HTTP 200，持久化标记 SHA-256 保持 `62bdcb6ed2967097dfec2d3d9318cb50c2cac3fbbf75bf9bafd68fe1e7bebd2c`。

Supervisor 日志还确认自动执行了 `slot B - marked slot kernel.1 as good` 与 `slot B - activated slot kernel.1`。因此新版 rootfs 不依赖用户手动 mark-good；迁移旧根系统时用的临时工具路径不再需要。

证据：`ab-verification/20261118-ota-boot-b.txt`、`20261118-verify-b.txt`。下一项是可恢复的非当前 A 槽故障注入，随后用 RAUC 重新更新 A，完成 A→B→A。


### 故障回退与再次更新 A

在 B（p5）运行时，保存非当前 A 槽 kernel 分区首 512 字节及校验和，暂时清零这 512 字节；没有改动 A 根分区、FAT 或 loader。设置 A 优先且仅一次尝试，重启串口显示依次尝试 A、B，最终自动进入 p5。状态为 A 剩余 0 次，Supervisor 自动将 B 标为 good 并激活，B 恢复 3 次。

随后按备份校验恢复 A 首扇区并读回比较成功，再从 B 通过 RAUC 更新非当前 A 槽，返回 `INSTALL_RC=0`，顺序变为 `A B`，A/B 计数均为 3。最后一次自动重启至新版 A 已通过，见下文。

证据：`ab-verification/20261118-fallback-a-to-b.txt`、`20261118-fallback-verify-and-restore.txt`。这验证的是内核文件系统加载失败回退，不等同于验证用户态卡死、运行中掉电或整块 eMMC 硬件失效。


### 最终 A 槽验收

`ab-verification/20261118-ota-back-a.txt` 确认旧链自动接力修复版 proper，并加载 A。`20261118-final-a.txt` 确认 p3 根、p1/p7/p8 共享挂载、原生环境工具、A/B 计数均为 3、Wi-Fi/以太网连接及数据标记不变。Supervisor 日志于 08:53:56 自动记录 A 槽 mark-good 和 activate；没有手动 mark-good。最终 HA 网页 HTTP 200。所有故障注入均已撤销，A、B 都已安装新版 rootfs。

## 构建产物

Ubuntu 目录 `/work1/projects/operating-system/output_rk3528_r69max/images/`：

- `haos_rk3528-r69max-19.0.dev0.img.xz`：SD 整盘镜像，包含本次 proper 补丁与 A/B 脚本；烧录后仍执行原文档中的 `sgdisk -S 32 -e` 和分区校验。
- `haos_rk3528-r69max-19.0.dev0.raucb`：本板签名 OTA，仅 kernel/rootfs，不更新共享引导区。
- `emmc-ab-20261118/`：含 eMMC 整盘安装镜像、安装器和 SHA256SUMS；已通过包内校验和 GPT 检查。该新包没有在本轮再次覆盖安装现有 eMMC。

eMMC 包含 32 项 GPT，适配现有厂商 SPL 的内存限制。sgdisk 的“低于 GPT 最小条目表大小”警告仍会出现，这是已知的非标准布局限制，不能将 `No problems found` 理解为完全符合 GPT 规范。

完整镜像由更新后的统一 proper 构建脚本重新生成；SD 版本使用 mmc1，eMMC 包使用 mmc0，均包含节点限定的数据通路复位补丁。镜像构建成功不替代上述尚未执行的全新介质测试。

## 后续手动安装本板 OTA

在 HAOS 主机 shell 中操作，先把匹配本板、由本机信任证书签名的包放到 data 分区：

```sh
rauc info /mnt/data/update.raucb
rauc install /mnt/data/update.raucb
# 仅在上一步明确返回安装成功后重启
reboot
```

重启后检查 `cat /proc/cmdline`、`rauc status` 和 `fw_printenv BOOT_ORDER BOOT_A_LEFT BOOT_B_LEFT`。Supervisor 会在正常启动后确认当前槽；不要在尚未确认系统健康时手工把失败槽标记为 good。开发版本号相同的两次测试，以启动槽和根分区变化作为切槽证据。

## 剩余边界

- 未验证内核 panic、用户态挂死及实际 watchdog 自动复位；本轮失败注入只覆盖内核文件系统无法加载。
- 未验证掉电发生于写状态/系统分区/共享 FAT 迁移过程中的所有恢复路径。
- 初轮未覆盖 SD；晚间补充了最新 SD 的实际 A/B 与双介质目标路径检查，尚未覆盖本轮重新烧录冷启动和新 eMMC 安装器的整盘覆盖安装。
- 原有 OpenVFD 停止服务有约 90 秒等待，本轮测试使用仅存在于 `/run` 的 5 秒停止超时；最后重启后临时覆盖已消失，未据此声称此独立问题已修复。


## 2026-11-18 晚间：最新 SD 实机补充验收

最新 SD 在 eMMC 同时保留的情况下，已通过真实签名 OTA A→B→A；两次启动均确认读取 SD bootstate、对应根为 p5/p3，所有共享挂载和 RAUC 链接仍在 SD。eMMC 两个 kernel、两个 rootfs 和 bootstate 五分区的 SHA-256 全部未变。

同时发现 Supervisor 仍以 UDisks GPT 分区名识别出两份 OS 并报 unhealthy；它与跨盘更新是两项不同问题。最新 SD 的正常切槽和双介质目标选择已验收，但不能将整机健康/SD 故障恢复也标为完成。详情见本地 [SD A/B 验证记录](sd-ab-verification-20261118.md)。
