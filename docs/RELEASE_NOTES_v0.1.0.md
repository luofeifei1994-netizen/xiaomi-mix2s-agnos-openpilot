# v0.1.0 — 小米 MIX 2S (`polaris`) AGNOS 20.8 + 原生 openpilot 适配首版

本版本为小米 MIX 2S（SDM845 / `polaris`）完整移植 comma.ai **AGNOS 20.8**（Ubuntu 24.04 ARM64）并原生运行 **openpilot** 全栈的首个可复现快照版本。

## 本版核心适配成果

1. **AGNOS 20.8 底层系统完整启动**：
   - 基于 `LineageOS/android_kernel_xiaomi_sdm845` (`msm-4.9.337`) 补齐 systemd 255 / cgroups / OverlayFS / USB ConfigFS (ADB + NCM) / UVC / SocketCAN 内核特性，禁用 `ANDROID_PARANOID_NETWORK` 与 `dm-verity` 冲突。
   - 替换小米签名 `a630_zap` / `ipa_fws` / `CAMERA_ICP.elf`，实现高通全子系统（`a630_zap` / `cdsp` / `adsp` / `venus` / `ipa_fws` / `modem`）及 WCN3990 2.4G/5G Wi-Fi 全部 `ONLINE`。
2. **2160×1080 全屏横屏 `tizi` UI + 简体中文 100% 汉化 + Adreno 630 GPU 实跑**：
   - 修改 `polaris-mp*.dts` model 为 `Xiaomi MIX 2S polaris comma tizi`，原生全屏横屏渲染，`synaptics_dsx` 触控 1:1 对齐。
   - 补全 `app_zh-CHS.po` 全部缺失词条并重建 `NotoSansCJKsc-Regular.otf`（零豆腐块）。
   - Adreno 630 GPU（`tinygrad DEV=QCOM IMAGE=1 FLOAT16=1`）实测 `dmonitoring_model` ~10.3 ms/帧（~97 FPS），67 MB `driving_supercombo` ~25.5 ms/帧（~39 FPS，远超 20 Hz 实时线）。
3. **后置原生 Sony IMX363 + AK7372 VCM `camerad` 直通**：
   - 在原生 Spectra 280 IFE 管线中接入主摄 **Sony IMX363**（`1928×1208 RAW10 @ 20 Hz`），完成硬件 D65 白平衡标定（`wb_gains`）与 Bayer 相位对齐。
   - 接入 **Asahi Kasei AK7372** VCM 音圈马达驱动，支持清晰对焦锁定与开机持久化自启（`scripts/continue.sh`）。
4. **MetaDrive 3D 全原生 openpilot 闭环 HIL 仿真**：
   - PC 侧 3D 公路与交通流渲染双摄（40° 窄角 + 120° 广角）经 TCP 推流至手机 VisionIPC，手机端原生运行 `modeld` (Adreno 630) + `radard` + `plannerd` (ACADOS MPC) + `controlsd` + 2160×1080 中文 HUD，实车物理闭环控制转向/加减速/自动打灯变道。

## Release 附件与 SHA-256 校验

| 文件名 | 大小 | 说明 | SHA-256 |
|---|---:|---|---|
| `agnos-polaris-boot.img` | ~24.9 MiB | `msm-4.9.337` AGNOS 适配内核 + `comma tizi` DTB | `1DB4264808C7425568D037550EF7097FACEADBA322479529BDB7E6A610FAE3A1` |
| `agnos-polaris-system.img` | ~1.71 GiB | AGNOS 20.8 Ubuntu 24.04 ARM64 + `polaris` 固件与 overlay（Android sparse 格式） | `BD02620F2EA2BA566B6F6D4664A6975B892B05CB6C2BE6B4174081E969791BE7` |

> **注意**：`agnos-polaris-system.img` 为干净的 AGNOS 20.8 + `polaris` 系统底座；刷机前请务必仔细阅读 `README.md` 中的**安全红线**，**严禁**刷写基带/引导/校准分区。
