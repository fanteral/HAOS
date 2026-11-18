# R69MAX 主机 OpenSSH

## 当前状态

已修改 Ubuntu `/work1/projects/operating-system` 中的源码。按用户要求，自动镜像构建已停止；最终密码版镜像尚未编译完成，也未部署到设备。以下是新镜像的设计配置，不能据此认为当前设备已经能用 SSH 登录。

- 主机原生 OpenSSH `sshd`，由 systemd 启动，不在 Docker/App 内运行。
- 端口 22，用户名 root，首次初始化默认密码 **1234**。
- root UID 0，主机 shell，可操作 systemctl、Docker、RAUC 和存储设备，权限与串口登录主机 root 相同。
- 公钥登录保留为可选功能，客户自行管理。没有打包开发者个人公钥；此前临时导入 Mac 公钥已移除。
- 不再启用本板 Dropbear，清理增量构建残留的 Dropbear 程序/别名，并屏蔽其服务。

## 手动编译

在 Ubuntu 构建机执行：

```sh
cd /work1/projects/operating-system
./build-r69-rk3528.sh bash -ec 'make O=output_rk3528_r69max rk3528_r69max'
```

该命令经已有 `scripts/enter.sh` 构建环境同步板级配置并生成系统与镜像，不额外要求重编内核。现有 images 目录中的旧产物不是本次修改已经完成的证明，以这次手动构建成功后生成的文件为准。

构建后可用本板 `.raucb` 更新非当前槽，或按现有 SD/eMMC 流程生成安装介质。不要把其他机型的 HAOS 包用于本板。

## 登录及密码管理

新镜像启动、设备网络就绪后，从同网段电脑执行：

```sh
ssh root@192.168.3.168
```

输入默认密码 `1234`。实际 IP 以 DHCP 分配结果为准。

客户需要修改密码时，使用主机命令：

```sh
passwd
```

密码修改保留在 overlay，重启及 A/B OTA 不会把已修改的 root 密码重置为 1234。整盘重装覆盖 overlay 后，才会重新初始化出厂默认值。建议交付时告知客户修改出厂密码。

## 持久化实现

HAOS 根文件系统是 EROFS。为支持原生 BusyBox `passwd` 的原子更新，将 `/etc/passwd`、`/etc/shadow` 设为指向 `/mnt/overlay/etc/haos-auth/` 中对应文件的符号链接；只调整这两个账号文件，没有将整个 `/etc` 改为可写层。

`post-fakeroot.sh` 在 Buildroot 完成 mkusers 后，保存当前镜像完整账号模板，再设置链接。`r69-root-auth.service` 在 overlay 挂载后、主机登录和 sshd 前初始化账号文件。每次新系统启动时刷新镜像所属系统账号，并保留已有 root shadow 行，包括客户密码和密码日期。

factory root 密码在 Buildroot 配置中以 SHA-512 crypt 哈希保存，按 Buildroot 要求双写 `$`，不存明文密码字段。构建配置展开和密码哈希匹配已有独立回归检查。

持久目录：

| 路径 | 内容 |
|---|---|
| `/mnt/overlay/etc/haos-auth/passwd` | 本版本系统账号定义，0644 |
| `/mnt/overlay/etc/haos-auth/shadow` | root 持久密码与其他系统账号状态，0600 |
| `/mnt/overlay/etc/ssh/ssh_host_ed25519_key` | 每台设备首次运行生成的 SSH 主机私钥，0600 |
| `/mnt/overlay/etc/ssh/sshd_config.d/` | 可选客户配置 |
| `/root/.ssh/authorized_keys` | 可选客户公钥，既有 HAOS 持久挂载 |

主机私钥不会预置到镜像，也不会每次重启重新生成，因此正常 OTA 不应改变 SSH 主机指纹。

## 公钥导入行为

USB 的 CONFIG 卷或 boot 的 CONFIG 目录中可以提供 `authorized_keys`。OpenSSH 板型导入后启动 sshd；只导入网络配置而没有该文件时保留已有公钥。空的 `authorized_keys` 仅撤销公钥，不关闭密码登录。没有改变其他仍使用 Dropbear 的板型的原有行为。

客户可在持久配置中自行调整认证方式；OpenSSH 使用 `/usr/share/r69-openssh/sshd_config`，并首先加载持久目录中的配置片段。端口等允许多值的 OpenSSH 指令需要按其实际语义配置，不能假定所有片段都会覆盖默认值。

## 修改文件

以 `buildroot-external/board/rockchip/rk3528_r69max/` 为板级根目录：

- `rootfs-overlay/usr/share/r69-openssh/sshd_config`：22/root/密码登录和主机密钥路径。
- `rootfs-overlay/usr/lib/systemd/system/sshd.service.d/haos.conf`：原生服务启动、等待持久账号初始化；在 Docker/Supervisor 停止后才停止 SSH。
- `rootfs-overlay/usr/libexec/r69-openssh-prepare`：生成并保留每机主机密钥，校验 sshd 配置。
- `rootfs-overlay/usr/libexec/r69-root-auth-prepare`、`r69-root-auth.service`：初始化和跨升级保留 root 密码。
- `post-build.sh`：清理增量构建中的旧 Dropbear。
- `post-fakeroot.sh`：在 mkusers 完成后处理账号模板及持久链接。
- 板级 defconfig：选择 OpenSSH server/key utilities，默认 root 密码哈希及上述构建脚本。
- 共用 `rootfs-overlay/usr/sbin/haos-config`：按实际主机 SSH 服务导入配置；旧 Dropbear 板型保持原行为。

## 已做检查与待验收

已通过：SSH 配置导入的 5 种情形、主机密钥生成与重启不变性、目录/文件权限、增量 Dropbear 清理、root 密码初始化/升级保留/损坏保护、Make 哈希转义与默认密码匹配，以及 shell 语法和 git diff 检查。

先前 OpenSSH 程序本身交叉编译通过；按最终 root/1234 要求修改后的完整镜像，已依用户要求停止构建。

仍需在用户编译完成后实测：

1. `systemctl status sshd`、`ss -ltnp` 确认 22 端口由原生 sshd 监听。
2. 用 root/1234 登录；错误密码及空密码应被拒绝。
3. `id` 为 UID 0，PID 1 为 systemd，根分区为 HAOS 实际槽，确认处于主机环境。
4. 原生 `passwd` 能修改密码；重启及 A/B OTA 后新密码和主机指纹保留。
5. 公钥无预置，客户自配公钥后可登录；SFTP/SCP、服务启停和日志正常。

OpenSSH 提供运行中主机权限；内核或网络尚未启动时不能通过 SSH 操作 SPL/U-Boot。
