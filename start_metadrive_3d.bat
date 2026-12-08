@echo off
chcp 65001 >nul
title MetaDrive 3D Closed-Loop HIL - Xiaomi MIX 2S Native openpilot
echo ========================================================================
echo  Xiaomi MIX 2S AGNOS 20.8 + MetaDrive 3D Full Native openpilot HIL
echo  - 3-Lane Highway (2.3 km/lap, R=240m) + Zero Ego-Car Camera Occlusion
echo  - Full MIX 2S Stack: modeld (Adreno 630) + radard + plannerd MPC + controlsd
echo  - Controls: [Q/Left]=左变道  [E/Right]=右变道  [W/Up]=加速  [S/Down]=减速  [R]=重置
echo ========================================================================
if defined METADRIVE_PYTHON (
    "%METADRIVE_PYTHON%" "%~dp0scripts\metadrive_hil_pc.py" --render --traffic 0.04 --cruise 70 %*
) else if exist "%USERPROFILE%\.conda\envs\metadrive_hil\python.exe" (
    "%USERPROFILE%\.conda\envs\metadrive_hil\python.exe" "%~dp0scripts\metadrive_hil_pc.py" --render --traffic 0.04 --cruise 70 %*
) else (
    python "%~dp0scripts\metadrive_hil_pc.py" --render --traffic 0.04 --cruise 70 %*
)
pause
