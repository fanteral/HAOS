# R69MAX HDMI / AV 音频复核 — 2026-11-18

## 结果

- HDMI：用户确认已出声。初始测试流指向 HDMI，但该 sink 持续 SUSPENDED，硬件 PCM 为 closed；显式 `pactl suspend-sink ... 0` 后硬件进入 RUNNING，用户听到左右交替声音。静音为 no，音量为 100%。不应把所有 SUSPENDED 都视为故障：正常空闲挂起可以自动恢复，本轮异常是活动测试流仍无法唤醒输出。
- AV：未通过实际出声验收。PulseAudio S16/48kHz 以及绕过 PulseAudio 的 ALSA S32/48kHz 都完成左右声道播放，用户仍未听到声音。
- 用户当前接线：耳机用四段转三段转换头，不是已经确认针序兼容的电视盒 AV 转接线。针序不匹配是待排除的硬件因素，尚未确定本机插孔实际针序，不能直接断言一定是线的问题。

## AV 软件证据与限制

声卡 0 为 R69MAX AV，声卡 1 为 R69MAX HDMI。AV PCM 正常 RUNNING，48kHz 双声道，播放指针推进。SAI2 与 codec MCLK 均为 12.288MHz；功放控制 GPIO0_A0 为高，与采集的原厂 DTS 对应配置一致。模拟寄存器 a0/b0 为 0x3f，a4/b4 为 0x31，输出增益 0dB，符合当前驱动上电及解除静音路径。

这些证据没有替代插孔上的模拟电压/音频波形测量，也没有证明转接头接地位置正确。尚不能据此宣布 AV 驱动完全正常或已找到 AV 无声的最终根因。没有修改未知 GPIO、寄存器或增加模拟增益来猜测修复。

## HDMI 复测命令

在 HAOS 主机 shell 执行：

```sh
docker exec hassio_audio pactl suspend-sink alsa_output.platform-hdmi-sound.stereo-fallback 0
docker exec -e PULSE_SINK=alsa_output.platform-hdmi-sound.stereo-fallback hassio_audio speaker-test -D pulse -c 2 -r 48000 -t sine -f 440 -l 2
```

当前默认输出仍为 AV；上述命令明确选择 HDMI，因此不依赖默认输出设置。本轮没有修改默认设备偏好。

## AV 复测命令

先确认 AV 转接线针序与这台盒子相符，再将模拟左右声道送到音箱输入：

```sh
docker exec hassio_audio pactl suspend-sink alsa_output.platform-av-sound.stereo-fallback 0
docker exec -e PULSE_SINK=alsa_output.platform-av-sound.stereo-fallback hassio_audio speaker-test -D pulse -c 2 -r 48000 -t sine -f 880 -l 2
```

直接 ALSA 测试必须先临时释放 PulseAudio 对设备的占用，并保证测试结束恢复：

```sh
docker exec hassio_audio sh -c '
  pactl suspend-sink alsa_output.platform-av-sound.stereo-fallback 1 || exit 1
  trap "pactl suspend-sink alsa_output.platform-av-sound.stereo-fallback 0" EXIT
  speaker-test -D hw:AV,0 -F S32_LE -c 2 -r 48000 -t sine -f 660 -l 2
'
```

不要把为直接 ALSA 测试而执行的 suspend-sink 1 留在运行环境中。这次直接测试已恢复 AV，最终 HDMI/AV 均为 IDLE，未处于手动挂起状态。

## 下一步实物验收

使用与本机针序匹配的四段 AV 线。若线型或针序没有资料，用万用表记录插头 Tip/Ring1/Ring2/Sleeve 到各 RCA 插头中心与外壳的导通关系，再核对盒子的地与音频输出；不能只按转换头外观或四段数量判断兼容。接线确认后重复 AV 测试；若仍无声，再以示波器或原系统在相同线材下的对照测试区分模拟硬件和软件路径。

设备日志保留在 `/mnt/data/r69-ab/hdmi-audio-test.log`、`av-audio-test.log`、`av-audio-repeat.log`、`av-s32-direct.log`。本轮没有进行内核或 DTS 源码修改，不需要为 HDMI 恢复重新编译系统。
