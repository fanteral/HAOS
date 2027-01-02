# RK3528-Motherboard 的 Home Assistant OS 移植

这是以官方 Home Assistant OS `19.0` 为基线、参考
[kidd8509/homeassistant-r69max-rk3528](https://github.com/kidd8509/homeassistant-r69max-rk3528)
的 RK3528 主线移植，并新增 `rk3528-motherboard` 板级支持的分支。

`RK3528-Motherboard` 是这套固件使用的通用板型标识，不是二手机器的销售型号。
适用硬件为 **RK3528、4GB RAM、64GB/128GB eMMC、AIC8800D80 的板子**。
本仓库补充了板级设备树、U-Boot proper、A/B 与 RAUC 启动链、eMMC 首刷工具和
AIC8800D80 蓝牙支持。

> 当前 **19.0 已在实机启动**：eMMC 已启用 HS200（200MHz 上限）并读写正常，
> A/B 两槽均已安装该正式镜像。Ethernet、蓝牙和 Home Assistant 前端可用。本板没有
> 可用 RTC，相关支持已移除；Wi-Fi 连接、HDMI 音频和 USB3 外设仍需验收。

---

## 存储与启动形态

本板**没有 SD/TF 卡槽**，只从 eMMC 启动。实机 Linux 的 MMC 编号为：

- `mmc0`：RK3528 的 SD 主机，控制器存在但没有卡；
- `mmc1`：eMMC（`mmcblk1`）；
- `mmc2`：AIC8800D80 SDIO Wi-Fi（不是 SD 卡槽）。

内核 DTS 保留了厂商 DTB 中的 `&sdmmc` 和 SD 稳压器，使 Linux 的编号继续是
`mmc0=SD 主机 / mmc1=eMMC / mmc2=Wi-Fi`。这不是在等待 SD 卡，也不是启动介质。
`&sdio0` 则是 Wi-Fi 的 SDIO 总线。

镜像按 **eMMC 启动形态**构建：`haos-hook.sh` 调用
`uboot-proper/build.sh ... emmc`，因此：

- 第一级 U-Boot 从 eMMC 的 FAT 分区读取 `boot.scr`；
- `boot.scr` 把控制权交给本仓库构建的 U-Boot proper；
- U-Boot proper 的启动命令和 handoff 脚本都使用 eMMC（U-Boot `devnum 0`）；
- Linux 中 eMMC 仍然是 `mmcblk1`。

第一级 `u-boot.itb` 在 eMMC 上有两份：8 MiB 主份和 10 MiB 备份。Rockchip
SPL 会从固定偏移回退到第二份；厂商镜像两份都写，缺少 10 MiB 备份时启动链
会停在 MaskROM。镜像生成的 `image-spl-spl.cfg` 现在会同时写入两份。

系统默认使用 **zram 作为 swap**：板级 `zram-swap.service` 在启动时把约 25% RAM
配置为 lz4 压缩的 zram swap，镜像同时禁用 eMMC swapfile 单元。这样内存压力下
的换页不会写回 eMMC，避免 swap 成为额外磨损来源。

---

## 当前状态

### 已完成

- 19.0 已通过 GitHub Actions 构建并实机刷入：eMMC 启动、Ethernet、HDMI 输出和
  Home Assistant 前端正常；
- 主机调试 SSH 配置使用官方 Dropbear（端口 22222），需通过 FAT32 `CONFIG` U 盘根目录的
  `authorized_keys` 导入公钥后启用；
- 内核补丁 `0001`–`0005` 可干净应用到 Linux **6.18.70**：
  - hwrng、Rockchip USB2 PHY 简化/clkout、RK3528 USB PHY；
  - RK3528 显示/HDMI/VOP 支持。
- 新增蓝牙补丁 `0006-bluetooth-rk3528-motherboard.patch`：
  - 主线内核中新增一个板级 `rfkill` 驱动，负责 AIC8800D80 的 BT reset 和 UART2 RTS
    引脚复用脉冲，等价于厂商 `bluetooth-platdata`/`rfkill-bt` 中本板需要的部分；
  - 内核配置启用 `CONFIG_BT_HCIUART_H4` 与 `CONFIG_BT_RK3528_MOTHERBOARD`。
- 内核 DTS（含蓝牙节点）用 dtc 1.7.2 编译通过；
- U-Boot 2026.04 的 sdhci 补丁可应用，U-Boot proper DTS 编译通过；
- 厂商第一级 U-Boot 的启动命令包含 `distro_bootcmd` 与 `boot.scr`，
  “FAT boot.scr → U-Boot proper → A/B 槽”的接力路径在机制上成立；
- 第一级 loader（`idbloader.img`、`u-boot.itb`）的 SHA256 已固定并在构建时校验；
  `u-boot.itb` 会同时写入 8 MiB 主份和 10 MiB 备份；
- 已添加 `rk3528-bluetooth.service`、复位驱动模块、UART 就绪检查和
  Supervisor 启动保护；Supervisor 在蓝牙不可用时仍会继续启动；
- 已添加带厂商保留区保护、前置备份和回读校验的 eMMC 首刷脚本；
- GitHub Actions 工作流 YAML 通过解析检查。
- 2027-01-02 实机测试通过：温度约 39.4°C，热区和 CPU cooling device 正常；
  AIC8800 Wi-Fi 以 SDIO SDR104、约 148.5MHz 工作并生成 `wlan0`；蓝牙 `hci0`
  上电并发现附近设备；USB2 主机正常枚举 Zigbee 适配器；红色电源灯点亮。
- 2027-01-02 正式镜像验证：eMMC 以 HS200 运行（上限 200MHz/实际 198MHz、8-bit、
  1.8V、driver type B）；直接 I/O 写约 107–123MiB/s、读约 137–155MiB/s，256MiB
  清缓存回读 SHA-256 一致，启动和压力测试期间没有 MMC/ext4 错误。A/B 两槽均安装
  同一正式镜像并分别启动通过；离线 e2fsck 对 overlay/data 两个分区完整检查，均为
  rc=0，无需修复。
- 整盘 IMG 同时写入 A/B 两槽，首次启动以 A 为主、B 为可启动 fallback；RAUC 仍
  一次只更新非活动槽。
- 已确认本板没有可用 RTC：主板实拍没有纽扣电池座，I2C1 访问全部超时且系统中没有
  `/dev/rtc0`。已移除 HYM8563 节点、I2C1 启用和 RTC 重试服务，避免保留无效的设备树
  节点和启动服务。

### 尚未完成

- **蓝牙配对/音频**：HCI 初始化、上电和设备发现已验证；配对、音频和重连仍需实机确认；
- **Wi-Fi 连接质量**：AIC8800 SDIO 驱动、固件和 `wlan0` 已验证，当前 `wlan0` 未配置连接；
  关联、吞吐和重连仍需实机确认；
- **HDMI 音频**当前没有接显示器，USB3 外设和 PWM6 主电源灯仍待验证；
- **USB 3.0 速率**：DTS 已接入 USB2 OTG PHY 与 Naneng combo PHY 的 USB3 通道，
  xHCI SuperSpeed root hub 已以 5000M 出现，仍需要用 USB3 外设确认实际枚举；
- **eMMC HS400 不启用**：此前测试出现过 `invalid driver type, default to driver type B`
  和 ext4 写入错误，已回退；当前主线驱动缺少 RK3528 专用的 HS400 tap/delay 调谐。
  当前使用已验证的 HS200（200MHz、1.8V、8-bit、driver type B）；
- 模拟 AV、前部显示、红外不在当前适配范围内。

---

## 硬件与软件基线

| 项目 | 值 |
| --- | --- |
| 板型标识 | `RK3528-Motherboard`（`BOARD_ID=rk3528-motherboard`） |
| SoC | Rockchip RK3528（4×Cortex-A53） |
| 内存 / 存储 | 4GB RAM、64GB/128GB eMMC（无 SD/TF 槽） |
| 有线 | GMAC1（`ffbe0000`），RTL8211F，PHY 地址 1，复位 GPIO4_C3，`tx_delay=0x30` |
| Wi-Fi | AIC8800D80，SDIO；使能/复位 GPIO1_A7，150MHz |
| 蓝牙 | UART2（`ttyS2`），reset GPIO1_C2，RTS GPIO1_B2，H4 1500000，硬件流控 |
| 显示/音频 | HDMI 输出与 HDMI 音频；模拟 AV 暂未启用 |
| 指示灯 | 红色电源灯 GPIO4_B3，默认点亮；PWM6 主电源灯待验证 |
| RTC | 无可用 RTC；相关节点、I2C1 启用和重试服务已移除，时间依赖 NTP |
| 内核 | 上游 Linux 6.18.70 + RK3528 补丁 0001–0009 |
| U-Boot | 第一级：厂商 loader；第二级：官方 U-Boot 2026.04 |
| 启动/更新 | A/B 槽、RAUC、bootstate 分区（p6） |
| HAOS | 19.0，Supervisor machine `qemuarm-64`，aarch64 |
| DTS compatible | `"rockchip,rk3528"`（不包含任何渠道/厂商销售型号） |
| OS-Agent board | `RK3528Motherboard` |

---

## 板级文件与实现

板级目录：`buildroot-external/board/rockchip/rk3528_motherboard/`

- `dts/rockchip/rk3528-motherboard.dts`、`rk3528-motherboard-display.dtsi`：
  主线内核设备树；
- `loader/`：厂商第一级 **持久** bootloader、来源说明、`COPYING.rkbin` 和 SHA256；
- `uboot-proper/`：U-Boot 2026.04 的板级 DTS、defconfig、构建脚本和 sdhci 补丁；
- `uboot-ab.ush` / `uboot-boot.ush`：A/B 启动和救援脚本；
- `meta`、`genimage.cfg`、`system.conf.gtpl`、`manifest.raucm.gtpl`、`rauc-hook`；
- `kernel-peripherals.config`：eMMC、蓝牙等板级内核配置；
- `rootfs-overlay/`：
  - `usr/libexec/rk3528-bluetooth`：等待 AIC Wi-Fi 驱动和 UART2 就绪，触发一次
    BT 电源时序后用 `btattach -B /dev/ttyS2 -P h4 -S 1500000` 挂载 HCI；
    服务本身排在 `aic8800-r69-load.service` 之后，避免在 AIC 固件初始化完成前复位；
  - `usr/libexec/rk3528-bluetooth-ready`：等待 `hci0`、解除 rfkill 并执行
    `bluetoothctl power on`；带 `--optional` 时失败不会阻止 Supervisor；
  - `usr/lib/systemd/system/rk3528-bluetooth.service`：开机服务；
  - `usr/lib/systemd/system/haos-supervisor.service.d/20-rk3528-bluetooth.conf`：
    Supervisor 启动前的可选检查；
  - `etc/modules-load.d/rk3528-bluetooth.conf`：加载 `hci_uart` 和板级 BT 电源驱动；
  - `etc/systemd/system/multi-user.target.wants/rk3528-bluetooth.service`：启用服务；
  - `etc/systemd/system/serial-getty@ttyS2.service -> /dev/null`：禁止 UART2 上的登录提示
    抢占蓝牙串口；
  - `usr/lib/udev/rules.d/61-rk3528-boot-medium.rules`：避免另一启动介质的标签冲突。
- `patches/linux/0001..0006`：RK3528 主线内核支持与蓝牙电源驱动；
- 配置文件：`buildroot-external/configs/rk3528_motherboard_defconfig`。

启动变量统一使用通用前缀：

- `rk3528.ab=1`：表明 A/B 引导链已启用，RAUC hook 用它拒绝旧布局的在线升级；
- `rk3528.boot_medium=emmc`：启动介质；
- `rk3528-ab-layout.txt` / `rk3528-ab-v1`：镜像布局标记，供后续兼容性检查使用。

`meta` 中的关键字段：

```sh
BOARD_ID=rk3528-motherboard
BOARD_NAME="RK3528-Motherboard"
KERNEL_FILE=rk3528-motherboard-kernel
```

---

## GitHub Actions 构建

### 1. 准备仓库

1. 把本目录推送到 GitHub 仓库。**仓库必须公开**：Supervisor 需匿名读取 Release 才能在线升级。
2. 确认 Actions 已启用。
3. 在 Settings → Secrets and variables → Actions 设置 RAUC 密钥（见下）。

### 2. 生成并保存 RAUC 密钥（只需一次）

RAUC 密钥决定设备是否接受以后的 OTA。**首次刷入的镜像和以后所有包必须使用同一套密钥**；
丢失私钥或更换密钥只能整机重刷。

```bash
# 在仓库根目录执行；生成 key.pem / cert.pem
./buildroot-external/scripts/generate-signing-key.sh cert.pem key.pem

# 备份到安全的地方，不要提交到 Git
```

在 GitHub 仓库设置两个 Secrets：

- `RAUC_CERTIFICATE`：`cert.pem` 的全部内容（包含 `BEGIN/END CERTIFICATE` 也可以；只填 base64 主体也能识别）
- `RAUC_PRIVATE_KEY`：`key.pem` 的全部内容（包含 `BEGIN/END PRIVATE KEY` 也可以；只填 base64 主体也能识别）

> 手动触发构建时，如果 Secrets 未设置，工作流会生成一次性自签名密钥，只适合临时验证，
> **不要用这种镜像发布 OTA**。正式 Release 构建会强制要求这两个 Secrets。

> 仓库启用了 GitHub Actions lockfile（`.github/workflows/actions.lock`）。以后修改任何
> workflow 的 `uses:` 引用后，需要同步运行 `gh actions-lock` 重新生成 lockfile，
> 否则 GitHub 会在启动 job 之前以 `startup_failure` 拒绝运行。

### 3. 手动构建测试

Actions → **OS build** → Run workflow：

- `boards`：`rk3528-motherboard`（默认）
- `publish`：`false`（fork 上不支持 R2 发布）
- `run_tests`：`false`
- `hassio_channel`：
  - `default`：手动构建走 **dev** 通道；
  - `beta`：beta 通道（当前包含支持自定义更新源的 Supervisor 2026.12.5）；
  - `stable`：stable 通道。

构建完成后，Actions run 页面应包含：

- `haos_rk3528-motherboard-<version>.img.xz`：eMMC 启动形态整盘镜像
- `haos_rk3528-motherboard-<version>.raucb`：RAUC 升级包

工作流会自动：

- 把 `BR2_PACKAGE_HASSIO_OS_UPDATE_REPO` 设为当前 GitHub 仓库；
- 下载 U-Boot 2026.04 源码包（SHA256
  `fcf947fe716e77b698208adb5c2fd7240fc629ca46df8e1ed35d64cbbe42219d`）到构建缓存；
- 补全 Git 历史，供 Makefile 计算 `SOURCE_DATE_EPOCH`。

Buildroot 对象缓存（`/mnt/cache/cc`）会在 `rk3528-motherboard` 分支构建成功后保存，
下一次构建通过 `restore-keys` 复用最近一次缓存。首次构建或缓存过期时仍需全量编译；
缓存保存失败不会影响镜像与 Release 的生成。

### 4. 发布 Release（用于在线升级）

1. 版本号由 `buildroot-external/meta` 决定（当前 `19.0`）；
   **Release tag 必须等于该版本号**，例如 `19.0`。
2. 在 GitHub 创建 Release，tag 为 `19.0`，发布（不能是 draft）。
   - pre-release → 走 beta 通道；
   - 正式版 → 走 stable 通道。
3. 工作流在 `release: published` 上构建并上传资产。
4. 资产名必须为
   `haos_rk3528-motherboard-<version>.raucb`（由 HAOS 构建名和 `BOARD_ID` 生成）。

### 5. 在线升级的前提

- HAOS **19.0** 的 OS 侧包含 `SUPERVISOR_OS_UPDATE_REPO` 支持；
- Supervisor 侧该能力在 **2026.12.5** 才合入。截至 2026-12-31：
  - stable 仍是 2026.12.4，beta 是 2026.12.5。
- 因此：
  - 想**立即测试**在线升级，构建时选 `beta`（或 `dev`）；
  - stable 镜像要等 Supervisor 自动升级到 2026.12.5 后，才会从本仓库读取 OS 更新。
    期间 HA Core、Supervisor 和官方加载项仍正常更新。
- Supervisor 只把 **OS** 更新指向本仓库；Core/加载项仍走官方通道。
- Release tag 只能是 `19.0`、`19.0.rc1`、`19.0.dev0` 这类格式，不能是 `19.0.1`。
- 使用自定义 OS 更新源后，Supervisor 会把系统标记为 `custom_update_source`（unsupported），
  这是功能标记，不是系统不可用。
- Release 必须是公开仓库中的非 draft 发布，设备必须能访问 `api.github.com` 和 `github.com`。

### 6. 自动跟随上游 stable（全自动正式版）

仓库包含 `.github/workflows/upstream-sync.yaml`，每天 UTC 03:17（北京时间 11:17）检查
[home-assistant/operating-system](https://github.com/home-assistant/operating-system) 的
最新 stable Release；只跟随非 prerelease、非 draft 的最新正式版。

流程：

1. 查找上游最新 stable tag（当前 19.0）。
2. 如果本仓库已有带 `.raucb` 资产的同名 Release 则跳过；如果同名 Release 存在但缺少
   `.raucb`（例如上次构建/上传中途失败），会重试。
3. 将上游 tag 合并进 `rk3528-motherboard`。有合并冲突就停止，不推送、不构建、不发布。
4. 确认合并后的 `buildroot-external/meta` 版本等于该上游 tag，然后推送默认分支。
5. 通过 `GITHUB_TOKEN` 触发 `workflow_dispatch`，启动 `OS build`，传入
   `boards=rk3528-motherboard`、`hassio_channel=stable`、`auto_release=true`、
   `release_version=<version>`。
6. `OS build` 跳过 dev 后缀，按 stable 通道构建；只有 build job 成功后，后续 job 才创建
   stable GitHub Release，并上传 `.img.xz`、`.raucb` 和 `SHA256SUMS`。

说明：

- 19.0 是当前手动基线，不会被这个定时流程自动发布。首次想要发布 19.0 stable，可在
  `OS build` 手动运行时设置 `auto_release=true`、`release_version=19.0`、
  `hassio_channel=stable`；也可以按第 4 节手动创建 Release。未来上游 stable 新版本自动处理。
- 同步和构建都使用仓库自带的 `GITHUB_TOKEN`。`workflow_dispatch` 是 GitHub 允许由
  `GITHUB_TOKEN` 触发的例外，因此不需要额外 PAT。
- 如果上游同步时出现合并冲突、版本不匹配或构建失败，workflow 会失败并停止，不会发布
  Release；需要人工处理后重跑。默认分支可能已经包含合并后的上游代码。
- `upstream-sync.yaml` 已在 `.github/workflows/actions.lock` 中登记。修改该 workflow 的
  `uses:` 后仍须更新 lockfile。
- 手动运行同步 workflow 时可设置 `dry_run=true`，只检查并报告，不合并、不推送、不触发构建。
- 上游 stable 目前仍是 19.0；这套流程还没有遇到第一个真实的新上游版本，首次自动更新需
  结合 Actions 运行结果观察。

---

## 首次刷入 eMMC 与回滚

本板没有 SD/TF 槽，镜像已按 **eMMC 启动形态**构建。第一次必须通过 USB MaskROM/Loader
写一次 eMMC，之后才能使用 A/B 在线升级。

### 刷写前

- **备份原厂 18.4 系统与 HA 数据**；保留已获取的厂商 18.3 首刷包用于救砖。
- 从本仓库取得首刷工具，不再依赖在线厂商下载地址：
  - `tools/usb-loader.bin`：RAM 下载 loader，SHA256
    `7eaf294dd9f7e569e5788f91925fad443455a91d5153cffbe1c58f6038562239`；
  - `tools/rkdeveloptool/macos-arm64/rkdeveloptool`：macOS arm64 工具，SHA256
    `1a328d45b3fc840e254cfb4ba410549f2e8003c0323f12350fd0048c430aca14`；
  - 同目录保留 `COPYING.rkdeveloptool` 和 `rkdeveloptool-source.tar.xz`。
- 按原有硬件流程让盒子进入 MaskROM/Loader，并用 USB 连接电脑。
- 厂商/RKSS 扇区 `[7168,10240)` 必须保留；**不能**用 `rkdeveloptool wl 0` 一次写完整盘。

### 推荐：使用刷写脚本

```sh
python3 tools/flash-emmc.py haos_rk3528-motherboard-19.0.img.xz
```

脚本会：

- 流式解压并校验镜像，把镜像分成 `[0,7168)` 和 `[10240,end)` 两段；
- 确认镜像中被跳过的区域是全零；
- 核对 RK3528 USB ID 与芯片，下载仓库内的 RAM loader；
- 备份前 16MiB 以及厂商/RKSS 区域；
- 写入两段，并对全部已写扇区回读校验，必要时有限次数重试修复；
- 确认厂商/RKSS 区域未变化后才重启盒子。

默认使用仓库内的 macOS arm64 工具；其他平台可用 `--tool PATH` 指定兼容的
`rkdeveloptool`。`--yes` 可跳过交互确认。脚本及工具说明见
[`tools/README.md`](tools/README.md)。

### Windows：使用 RKDevTool（Rockchip 官方图形工具）

RKDevTool 可以在 Windows 上完成首次刷机，但它**没有**自动备份与回读校验，必须手动
避开厂商/RKSS 扇区 `[7168,10240)`。推荐使用 Radxa 镜像的
[DriverAssistant v5.14](https://dl.radxa.com/tools/windows/DriverAssitant_v5.14.zip)
和 [RKDevTool v2.96 中文版](https://dl.radxa.com/tools/windows/RKDevTool_Release_v2.96_zh.zip)
（或你已有的、支持“强制按地址写”的 RKDevTool 版本）。

> RKDevTool **不会自动解压** `.img.xz`，请使用下面的脚本处理；也不要直接把解压后的
> 整盘镜像写到 `0x00000000`，因为镜像的 `[7168,10240)` 是全零，会把本机厂商/RKSS
> 数据擦掉。`0xCCCCCCCC` 是 Loader 的 RAM 地址，不是 eMMC 上的写入地址，
> Loader 不会因此持久化到闪存。

1. 安装驱动：解压 DriverAssistant，管理员运行 `DriverInstall.exe` → `Install Driver`。
2. 在 Windows 上拆分镜像（需要 Python 3，以及 Release 里的 `.img.xz` 和仓库里的
   `tools/usb-loader.bin`、`tools/prepare-rkdevtool.py`）：

   ```powershell
   py tools\prepare-rkdevtool.py haos_rk3528-motherboard-19.0.img.xz --output-dir rkdevtool-out
   ```

   脚本会确认镜像中间区域全零，并生成：

   | 文件 | RKDevTool 地址（512 字节扇区） |
   |---|---|
   | `rkdevtool-head.img` | `0x00000000` |
   | `rkdevtool-system.img` | `0x00002800` |

3. 让盒子进入 MaskROM，并用 USB 连接电脑。打开 RKDevTool，界面应显示
   “发现一个MASKROM设备”；存储选择 **eMMC**。
4. **先备份**：切到“高级功能”，`Boot` 选择 `tools\usb-loader.bin`，点击“下载”；
   然后在“导出镜像”中填入起始扇区 `0`、扇区数 `32768`，保存为
   `device-backup-16MiB.img`（包含引导区和厂商/RKSS 区域）。也可以再单独导出
   起始扇区 `7168`、扇区数 `3072` 作为厂商区备份。
5. 切到“下载镜像”：
   - `Loader` 行选择 `tools\usb-loader.bin`，地址保持/设为 `0xCCCCCCCC`
     （RAM 地址，**不要**写成 0）；
   - 勾选“强制按地址写”，右键添加两行：
     - 地址 `0x00000000` → `rkdevtool-out\rkdevtool-head.img`
     - 地址 `0x00002800` → `rkdevtool-out\rkdevtool-system.img`
   - 确认只勾选 Loader 和这两行，点击“执行”，等待写入完成；期间不要断电或拔 USB。
   - **RKDevTool 的地址单位是 512 字节扇区**，第二段是 `0x00002800`，不是字节地址
     `0x00500000`。不要添加覆盖 `[7168,10240)` 的行。
6. 写入完成后设备会自动重启；首次启动等待几分钟，接独立电源和网线。

验证（建议）：重新进入 MaskROM，在“高级功能”里下载 loader 后“导出镜像”
起始扇区 `0`、扇区数 `7168`，其内容应与 `rkdevtool-head.img` 的 SHA256 一致；
起始扇区 `7168`、扇区数 `3072` 应与你备份的厂商区一致。Windows 可用
`Get-FileHash -Algorithm SHA256 <文件>` 计算哈希。

### 可选：合并厂商区后只写一行

如果你希望像“整盘写入”一样只在 `0x00000000` 写一行，可以先把本机厂商区备份合并
回镜像。前提是**先读出本机厂商区**（不能凭空生成）：

1. 按上面的步骤进入 MaskROM，在“高级功能”里下载 `usb-loader.bin`；
2. “导出镜像”起始扇区 `7168`、扇区数 `3072`，保存为 `vendor-7168-10240.img`
   （也可以直接传第 4 步的 `device-backup-16MiB.img`）；
3. 生成带厂商区的整盘镜像：

   ```powershell
   py tools\prepare-rkdevtool.py haos_rk3528-motherboard-19.0.img.xz --vendor vendor-7168-10240.img --output-dir rkdevtool-out
   ```

   生成 `rkdevtool-full.img`；
4. 在“下载镜像”里保留 Loader 行（`usb-loader.bin`，地址 `0xCCCCCCCC`），只添加一行
   地址 `0x00000000` → `rkdevtool-out\rkdevtool-full.img`，勾选“强制按地址写”后执行。

合并后的 `rkdevtool-full.img` 含本机厂商/RKSS 数据，不要公开或分享；没有备份时请使用
上面的两行方案。

### 手动方式（不使用脚本时）

以下命令假设已进入 MaskROM/Loader，并在仓库根目录执行；`xz` 需要已安装。

```sh
RK=./tools/rkdeveloptool/macos-arm64/rkdeveloptool

$RK db tools/usb-loader.bin               # 下载 RAM loader
sleep 2
$RK rl 0 32768 backup-head16M.bin         # 备份前 16MiB（含引导区和保留区）

xz -dk haos_rk3528-motherboard-19.0.img.xz
dd if=haos_rk3528-motherboard-19.0.img of=image-head.bin bs=512 count=7168
dd if=haos_rk3528-motherboard-19.0.img of=image-system.bin bs=512 skip=10240

$RK wl 0 image-head.bin
$RK wl 10240 image-system.bin
$RK rd
```

- 第一段是 sector `0..7167`，第二段从 sector `10240` 开始；中间的厂商/RKSS 扇区保持原样。
- 镜像内已包含厂商第一级 loader 和以 **eMMC 模式**构建的 U-Boot proper。
- 如果 `rl` 报告存储未就绪，等待几秒重试；如果写入失败，请使用你保存的厂商 18.3
  首刷包恢复，**不要混用其他 RK3528 板子的 loader**。
- 拔掉 USB 刷机线，接独立电源和网线；首次启动等待几分钟。
- 启动链：MaskROM → 第一级 U-Boot → FAT 中的 `boot.scr` → U-Boot proper →
  A/B 槽。第一级与 U-Boot proper 均从 eMMC 读取；Linux 中 eMMC 是 `mmcblk1`。

> 这是第一次刷入。之后在 HA 中通过自定义 Release 的 RAUC 升级 OS，不需要再拆机。
> 原厂系统使用另一套 RAUC 密钥，不能直接在线升级到本镜像；必须先完成这一次整机写入。
> 19.0 已完成实机首次刷入和启动；首次操作仍建议保留完整日志和备份。

> 本板整盘 IMG 会同时写入 A/B 两个系统槽（kernel0/system0 与 kernel1/system1）。
> 首次启动仍以 A 为活动槽，B 是已预置且可启动的 fallback。之后的 RAUC 仍只写非活动槽；
> 要让现有设备的两个槽都换成新版本，需要分别执行两次 OTA。

---

## 蓝牙实现说明

AIC8800D80 的 Wi-Fi 和蓝牙共用组合芯片：

- Wi-Fi 走 SDIO，由 `aic8800_fdrv` 模块加载；
- 蓝牙走 UART2，以 HCI H4 协议、1500000 波特率挂载；
- 板载 BT reset 是 GPIO1_C2（高有效），UART RTS 是 GPIO1_B2（低有效）。

厂商 6.1 内核依靠 `bluetooth-platdata`/`rfkill-bt` 驱动做 `bt_default` 的复位和
RTS pinmux 脉冲；主线 6.18 没有该驱动，且只有在内核里切换 pinmux 才能在复位后把
RTS 交还给 UART。因此本仓库新增了最小板级驱动
`patches/linux/0006-bluetooth-rk3528-motherboard.patch`：

1. 注册名为 `bt_default` 的 rfkill，初始为 blocked，reset 保持低电平；
2. 首次解除阻塞时：reset 低 20ms → 高；RTS 切到 GPIO，低 100ms → 高，再切回 UART；
3. 用户态随后执行 `btattach`，等 `hci0` 出现后解除 rfkill 并 `bluetoothctl power on`。

如果蓝牙没有启动，通过主机 SSH（端口 22222）或 Terminal & SSH 加载项检查：

```sh
journalctl -u rk3528-bluetooth -b
lsmod | grep -E 'bt_rk3528|hci_uart|aic8800'
dmesg | grep -iE 'bluetooth|aic8800|ttyS2'
ls /sys/class/bluetooth /sys/class/rfkill
```

---

## 已知缺口

1. **完整硬件验收尚未完成**：启动、Ethernet、HDMI、HA 前端、温度传感器、Wi-Fi 基础链路、
   蓝牙 HCI/发现、USB2 主机和红灯已验证；Wi-Fi 连接、HDMI 音频、USB3 外设和 PWM6 主灯
   仍需确认。
2. **蓝牙配对/音频未验证**：`rfkill` 时序、`btattach`、HCI 固件加载、上电和设备发现已通过；
   配对、音频和控制仍需实机测试。
3. **AIC8800 Wi-Fi MAC 仍使用 R69MAX 命名空间**：
   `aic8800-r69-load` 以 `r69max-wifi-v1:<eMMC CID>` 生成稳定 MAC。功能上可用，
   但命名仍来自参考板；如果已有机型刷过此固件，重新命名会改变 MAC，需要另行评估。
4. **USB3.0 外设未验收**：DTS 使用 USB2 OTG PHY 与 Naneng combo PHY 的 USB3 通道，
   且不再限制为 high-speed；xHCI SuperSpeed root hub 已报告 5000M，但尚未接入 USB3 外设。
5. **eMMC HS400 不启用**：200MHz HS400 enhanced strobe 会导致该 TWSC eMMC 报告
   invalid driver type 并出现 ext4/I/O 写入错误；当前主线驱动也缺少 RK3528 专用调谐。
   当前使用已验证的 HS200（200MHz 上限、1.8V、8-bit、driver type B）。
6. **Host SSH**：使用官方 Dropbear（端口 22222），没有密码登录；需通过 `CONFIG` U 盘导入
   `authorized_keys` 后才启动。未启用默认 root 密码。
7. **旧 R69MAX 目标已移除**：R69MAX 板级目标、旧构建脚本和其专用显示包已从仓库删除，
   Actions 只构建 `rk3528-motherboard`。本板 Wi-Fi 仍依赖 `aic8800-r69` 驱动包，因此该
   包名中的 `r69` 保留。
8. **无可用 RTC**：主板实拍没有纽扣电池座；I2C1 访问全部超时，系统始终没有 `/dev/rtc0`。
   已移除 HYM8563 节点、I2C1 启用和 RTC 重试服务。系统时间依赖联网 NTP：断电后到 NTP
   同步前可能不准，并且不支持 RTC 唤醒。

---

## 来源与许可

- 上游 HAOS 为 Apache-2.0；R69MAX 移植补丁来自公开仓库
  <https://github.com/kidd8509/homeassistant-r69max-rk3528>（其仓库未附 LICENSE，
  公开分发前请确认许可或只保留独立编写并注明来源的部分）。
- 第一级 loader（`idbloader.img`、`u-boot.itb`）、RAM loader 和 macOS
  `rkdeveloptool` 来自厂商 18.3 首刷包；保留了 `COPYING.rkbin`、
  `COPYING.rkdeveloptool` 和 `rkdeveloptool-source.tar.xz`。这些是厂商/上游二进制，
  不是本仓库从源码构建的。U-Boot 为 GPL-2.0-or-later。
- 厂商 18.4 DTB/DTS、RK3528 SoC dtsi 以及厂商蓝牙/升级脚本仅用于分析，本仓库没有
  直接复制其完整源码树。
- 新增内核蓝牙驱动位于 `drivers/bluetooth/bt_rk3528_motherboard.c`，按
  GPL-2.0-or-later 标识；实现的触发流程参考了公开的 Rockchip `rfkill-bt` 驱动行为。
- Actions 工作流改编自 <https://github.com/jianyun8023/operating-system> 的单板构建方式。
