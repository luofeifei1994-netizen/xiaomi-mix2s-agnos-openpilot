# 小米 MIX 2S（`polaris`）AGNOS 20.8 + 原生 openpilot 移植工程

将高通骁龙 845（SDM845）手机 **小米 MIX 2S（`polaris`）** 移植运行 comma.ai **AGNOS 20.8**（Ubuntu 24.04 ARM64 + 下游 `msm-4.9.337` 内核）及完整原生 **openpilot** 自动驾驶软件栈，实现：

- **原生 Adreno 630 KGSL / OpenCL / tinygrad GPU 实时推理**（`driving_supercombo` ~25.5 ms / ~39 FPS）
- **2160×1080 全屏横屏 `tizi` UI + 简体中文 100% 本地化 + Synaptics 触控 1:1 对齐**
- **原生高通 Spectra 280 `camerad` 直驱后置 Sony IMX363（1928×1208 @ 20 Hz）+ AK7372 VCM 音圈马达对焦**
- **WCN3990 2.4G/5G Wi-Fi、USB ConfigFS (ADB + NCM `192.168.42.1`)、USB-C Dual-Role OTG（Panda / UVC）**
- **PC MetaDrive 3D ↔ MIX 2S 全原生 openpilot 闭环硬件在环（HIL）仿真**（`modeld` + `radard` + `plannerd` ACADOS MPC + `controlsd`）

> ⚠️ **安全免责与刷机红线**
> - 本项目仅供技术研究、桌面硬件在环仿真与嵌入式系统学习。**请勿在未充分验证安全冗余与专用线束/Panda 硬件的情况下直接用于公共道路驾驶。**
> - **绝对禁止刷写**以下高通/小米关键分区：`xbl`、`abl`、`tz`、`aop`、`devcfg`、`hyp`、`keymaster`、`persist`、`modem`、`dsp`、`modemst1`、`modemst2`、`fsg`。

---

## 实机运行效果

| 2160×1080 简体中文主界面 | 简体中文设置界面（全字库零缺字） |
|---|---|
| ![中文主界面](docs/images/zh_home.jpg) | ![中文设置界面](docs/images/zh_settings.jpg) |

| 原生 Sony IMX363 + AK7372 对焦实时路径 | 真实道路视频 AI 感知实机推理 |
|---|---|
| ![原生 IMX363 实时画面](docs/images/imx363_live_onroad.jpg) | ![真实道路视频 AI 感知](docs/images/road_video_ai.jpg) |

| MetaDrive 3D 闭环 HIL（MIX 2S 全原生 openpilot HUD） | PC 侧 MetaDrive 3D 仿真前视画面 |
|---|---|
| ![MetaDrive HIL 手机端 HUD](docs/images/metadrive_hil_hud.jpg) | ![MetaDrive 3D 道路视角](docs/images/metadrive_hd_road.jpg) |

---

## 1. 已完成里程碑

- **阶段 1 — AGNOS 20.8 底层系统点亮**：
  - 基于 `LineageOS/android_kernel_xiaomi_sdm845` (`4.9.337`) + [`kernel/agnos_polaris.config`](kernel/agnos_polaris.config) 与 [`scripts/patch_kernel.py`](scripts/patch_kernel.py) 编译 `agnos-polaris-boot.img`。
  - 基于官方 AGNOS 20.8 `system.img` 注入小米签名 `a630_zap`/`ipa_fws`/`CAMERA_ICP.elf` 与 [`overlay/`](overlay/)，生成 `agnos-polaris-system.img`。
  - 冷启动拉起 AGNOS 20.8、ADB、USB NCM (`192.168.42.1`)、SSH、WCN3990 Wi-Fi，高通全部固件子系统（`a630_zap`/`cdsp`/`adsp`/`venus`/`ipa_fws`/`modem`）`ONLINE`。
- **阶段 2 — 全屏 `tizi` UI、简体中文化与 Adreno 630 GPU 实测**：
  - 将 `polaris-mp*.dts` 的 `model` 设为 `Xiaomi MIX 2S polaris comma tizi` 并将 `sde_rotator` 映射到 `/dev/video2`，官方 AGNOS 与 openpilot 原生 `2160×1080` 横屏全屏点亮，`synaptics_dsx` 触控 1:1 命中。
  - 使用 [`scripts/localize_zh_chs.py`](scripts/localize_zh_chs.py) 补齐 `app_zh-CHS.po` 缺失词条并重建 `NotoSansCJKsc-Regular.otf`，实现 100% 简体中文无缺字显示。
  - 真机编译 openpilot，实测 Adreno 630 GPU (`tinygrad DEV=QCOM IMAGE=1 FLOAT16=1`)：
    - `dmonitoring_model`：**~10.3 ms/帧（~97 FPS）**
    - 完整 67 MB `driving_supercombo`：**~25.5 ms/帧（~39 FPS，远超 20 Hz / 50 ms 实时线）**
- **阶段 3 — 后置原生 Sony IMX363 + AK7372 VCM `camerad` 直通**：
  - 使用 [`scripts/probe_imx363.c`](scripts/probe_imx363.c) 验证后置双摄上电与 CCI I2C 通信（主摄 Sony IMX363 `0x0363` + 副摄 Samsung S5K3M3 `0x30D3`）。
  - 在 [`camerad_polaris/`](camerad_polaris/) 实现原生 Spectra 280 IFE `IMX363` 传感器驱动（`1928×1208 RAW10 @ 20 Hz`、硬件 D65 白平衡增益 `wb_gains`、`GPIO_VANA` 供电序列与 AK7372 VCM 音圈对焦控制），并配合 [`scripts/continue.sh`](scripts/continue.sh) 实现开机持久化自启。
  - 提供 [`scripts/polaris_otg.sh`](scripts/polaris_otg.sh) 支持 USB-C Dual-Role Host/Device 切换（可外接 Panda / UVC 摄像头）。
- **阶段 4 — MetaDrive 3D 全原生 openpilot 闭环 HIL 仿真**：
  - PC 端 [`scripts/metadrive_hil_pc.py`](scripts/metadrive_hil_pc.py) 实时渲染 3 车道高速公路与 AI 交通流，输出 40° 窄角 + 120° 广角双摄图像经 TCP 发送至 MIX 2S。
  - MIX 2S 端 [`scripts/metadrive_hil_polaris.py`](scripts/metadrive_hil_polaris.py) 与 [`scripts/run_metadrive_hil.sh`](scripts/run_metadrive_hil.sh) 驱动完整原生 openpilot 栈：`VisionIPC → modeld (Adreno 630) → radard → plannerd (ACADOS MPC) → controlsd → 2160×1080 HUD`，并将实际控制量回传 MetaDrive 形成闭环，支持键盘触发自动打灯变道（`Q`/`E`）与巡航调速（`W`/`S`）。

---

## 2. 硬件与分区映射

| 分区 / 接口 | 官方 comma 3 (`tici`) | 小米 MIX 2S (`polaris`) | 适配策略 |
|---|---|---|---|
| 内核 | `agnos-kernel-sdm845` (4.9.103) | `LineageOS/android_kernel_xiaomi_sdm845` (4.9.337) + [`kernel/agnos_polaris.config`](kernel/agnos_polaris.config) | 保留全套 `polaris` 驱动，补齐 AGNOS/systemd 255 必需项并关闭 `ANDROID_PARANOID_NETWORK` |
| `boot` | `boot_a` / `boot_b` | `boot` (`sde45`, 64 MiB) | 建议先 `fastboot boot` 无损启动验证，稳定后再 `fastboot flash boot` |
| 根文件系统 `/` | `system_a` (2.0 GiB) | `system` (`sde48`, 3.0 GiB) | 官方 AGNOS 20.8 `system.img` + `polaris` 签名固件与 overlay |
| 数据分区 `/data` | `userdata` (ext4) | `userdata` (`sda21`, 47 GiB) | `fastboot format:ext4 userdata`（清除 Android FBE 加密） |
| 缓存 `/cache` | `cache` | `cache` (`sda20`, 256 MiB) | 沿用，首次启动自动挂载/格式化 |
| 固件 `/firmware` | `modem_a` | `modem` (`sde46`) | 只读挂载，保留原厂基带/WCN3990/CDSP/ADSP/Venus 固件 |
| DSP `/dsp` | `dsp_a` | `dsp` (`sde44`) | 只读挂载 |
| 校准 `/persist` | `persist` | `persist` (`sda14`) | 只读挂载，**绝不刷写** |
| 签名固件 | comma 签名 `a630_zap`/`ipa_fws` | 小米签名 `a630_zap`/`ipa_fws`/`CAMERA_ICP.elf` | 替换为 `polaris` 原厂签名固件，满足高通 Secure Boot PIL 校验 |
| USB Gadget | `a600000.dwc3` (NCM + ADB) | `a600000.dwc3` (NCM + ADB) | 原生兼容，附加 `usb0` 静态 IP `192.168.42.1/24` |
| 显示与背光 | `/dev/dri/card0` + `panel0-backlight` | `/dev/dri/card0` + `panel0-backlight` | 与 AGNOS `magic.py` / Raylib DRM-EGL 同路径 |
| 触控 | `/dev/input/by-path/platform-894000.i2c-event` | `synaptics_dsx` | `boot.sh` 自动将 `synaptics_dsx` 软链到 AGNOS 期望路径 |

---

## 3. 目录结构

```text
.
├── README.md                          # 项目说明与适配文档
├── LICENSE                            # MIT 开源协议
├── start_metadrive_3d.bat             # Windows 一键启动 MetaDrive 3D 闭环 HIL 脚本
├── kernel/
│   └── agnos_polaris.config           # AGNOS / systemd 255 / USB Gadget / UVC / CAN 内核配置片段
├── overlay/
│   └── usr/
│       ├── comma/
│       │   ├── boot.sh                # A-only 分区挂载、触控软链、ADB/SSH 启动初始化
│       │   ├── polaris_usb_net.sh     # USB NCM 静态 IP (192.168.42.1/24) 配置
│       │   └── setup_keys.example     # SSH 公钥注入模板（构建前复制为 setup_keys）
│       ├── lib/systemd/system/
│       │   └── polaris-usb-net.service
│       └── sbin/
│           └── abctl                  # A-only 设备无操作桩脚本
├── camerad_polaris/
│   ├── apply_camerad_polaris.py       # 自动给 openpilot camerad 打入 IMX363 + WB + AK7372 补丁
│   ├── imx363.cc                      # 原生 Sony IMX363 传感器参数与曝光/增益/白平衡配置
│   └── imx363_registers.h             # IMX363 1928×1208 RAW10 20Hz 初始化寄存器序列
├── scripts/
│   ├── build_kernel.sh                # 编译 msm-4.9.337 并打包 agnos-polaris-boot.img
│   ├── build_rootfs.sh                # 基于官方 AGNOS 20.8 镜像注入固件/overlay 生成 system.img
│   ├── patch_kernel.py                # 屏蔽 ABL dm-0 参数并注入 comma tizi 设备树 model
│   ├── flash_agnos.ps1                # Windows Fastboot 一键刷机/无损引导脚本
│   ├── continue.sh                    # /data/continue.sh 持久化开机自启脚本（IMX363+modeld+UI）
│   ├── localize_zh_chs.py             # 100% 简体中文翻译与 NotoSansSC 字体重建脚本
│   ├── polaris_otg.sh                 # USB-C Host/Device 角色切换脚本
│   ├── probe_imx363.c / focus_ak7372.c# 高通 CamX CCI 传感器探测与 AK7372 VCM 对焦调试工具
│   ├── metadrive_hil_pc.py            # PC 侧 MetaDrive 3D 双摄闭环 HIL 客户端
│   ├── metadrive_hil_polaris.py       # MIX 2S 侧 VisionIPC + 100Hz 车辆物理桥接服务端
│   ├── run_metadrive_hil.sh           # MIX 2S 侧启动全原生 openpilot HIL 栈脚本
│   ├── play_video_openpilot.py        # 真实行车视频推流至 openpilot VisionIPC 演示脚本
│   └── ...                            # 其余内核对比、sparse 转换、OpenCL/KGSL 验证工具
└── docs/
    ├── RELEASE_NOTES_v0.1.0.md        # 首版发布说明与镜像 SHA-256 校验值
    └── images/                        # 实机与 HIL 演示截图
```

---

## 4. 快速开始

### 4.1 刷入预编译 AGNOS 镜像（推荐）

1. 前提：小米 MIX 2S 已解锁 Bootloader，建议提前备份原厂 `boot` 镜像。
2. 从本仓库 **GitHub Releases (`v0.1.0`)** 下载：
   - `agnos-polaris-boot.img`
   - `agnos-polaris-system.img`
   并将两者放入项目根目录下的 `output/` 文件夹，核对 `docs/RELEASE_NOTES_v0.1.0.md` 中的 SHA-256。
3. 手机进入 Fastboot 模式（电源键 + 音量下键），使用 USB 线连接电脑（若黑屏提示 `Press any key to shutdown`，请换用 USB 2.0 集线器/接口）。
4. 先以**无损方式**测试启动（刷入 `system` 并格式化 `userdata`/`cache`，但暂不覆盖原厂 `boot` 分区）：
   ```powershell
   .\scripts\flash_agnos.ps1
   ```
5. 验证系统正常启动后，如需固化开机直接进 AGNOS：
   ```powershell
   .\scripts\flash_agnos.ps1 -BootOnly -FlashBootPermanent
   ```
6. 系统启动后，可通过 ADB 或 USB NCM 网络（`ssh comma@192.168.42.1`）接入设备。

### 4.2 从源码自行构建镜像

1. 在 Linux 编译机上准备：
   - `LineageOS/android_kernel_xiaomi_sdm845` 内核源码与 ARM64 GCC 9.2 工具链
   - 官方 AGNOS 20.8 `system.raw.img` 与从小米 MIX 2S 提取的签名固件（`a630_zap.*`、`ipa_fws.*`、`CAMERA_ICP.elf`）
2. （可选）将 `overlay/usr/comma/setup_keys.example` 复制为 `overlay/usr/comma/setup_keys` 并填入你的 SSH 公钥。
3. 运行：
   ```bash
   python3 scripts/patch_kernel.py
   bash scripts/build_kernel.sh
   sudo bash scripts/build_rootfs.sh
   ```

### 4.3 部署原生 IMX363 `camerad` 与简体中文 UI

在 MIX 2S 上部署并编译 openpilot 到 `/data/openpilot` 后：

```bash
# 1. 打入 Sony IMX363 + 白平衡 + AK7372 对焦补丁并重新编译 camerad
cp camerad_polaris/imx363.cc camerad_polaris/imx363_registers.h /data/openpilot/openpilot/system/camerad/sensors/
python3 camerad_polaris/apply_camerad_polaris.py
cd /data/openpilot && scons -j8 openpilot/system/camerad/camerad

# 2. 100% 简体中文化 + 字库重建
python3 scripts/localize_zh_chs.py

# 3. 安装持久化开机自启入口
cp scripts/continue.sh /data/continue.sh
chmod +x /data/continue.sh
```

### 4.4 运行 MetaDrive 3D 全原生 openpilot 闭环 HIL

1. 将 `scripts/metadrive_hil_polaris.py` 与 `scripts/run_metadrive_hil.sh` 复制到手机 `/data/openpilot/`。
2. 在 PC 端创建 Python 环境并安装 `metadrive-simulator`、`opencv-python`、`numpy`。
3. 连接手机（USB NCM `192.168.42.1` 或同一局域网 Wi-Fi），在 PC 运行：
   ```bash
   python scripts/metadrive_hil_pc.py --host 192.168.42.1 --render --traffic 0.04 --cruise 70
   ```
   （Windows 可直接双击 [`start_metadrive_3d.bat`](start_metadrive_3d.bat)）
   - `Q` / `←`：打左转向灯，触发 openpilot AI 自动向左变道
   - `E` / `→`：打右转向灯，触发 openpilot AI 自动向右变道
   - `W` / `↑`、`S` / `↓`：实时增减巡航车速（30–120 km/h）
   - `R`：重置车辆位置

---

## 5. 致谢

- [comma.ai](https://github.com/commaai) — openpilot 与 AGNOS
- [LineageOS](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) — 小米 SDM845 (`polaris`) 下游内核维护
- [MetaDrive](https://github.com/metadriverse/metadrive) — 轻量化 3D 自动驾驶仿真引擎
