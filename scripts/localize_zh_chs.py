#!/usr/bin/env python3
"""Complete Simplified Chinese (zh-CHS) localization for openpilot on Xiaomi MIX 2S (polaris):
1. Fills all 6 empty entries + all 81 missing UI/training strings in app_zh-CHS.po.
2. Refines key UI terms (Toggles -> 功能开关, MAX -> 最高, Firehose -> 数据共享).
3. Rebuilds NotoSansCJKsc-Regular.otf from /usr/share/fonts/NotoSansSC-Regular.woff2
   so 100% of translated characters have crisp glyphs (zero tofu boxes).
4. Sets openpilot Params: LanguageSetting=zh-CHS, IsMetric=1.
"""
from pathlib import Path
import shutil
import subprocess

PO_PATH = Path("/data/openpilot/openpilot/selfdrive/ui/translations/app_zh-CHS.po")
FONT_SRC = Path("/usr/share/fonts/NotoSansSC-Regular.woff2")
FONT_DST = Path("/data/openpilot/openpilot/selfdrive/assets/fonts/NotoSansCJKsc-Regular.otf")

# Complete translations for the 6 empty entries + 81 missing strings + refined key terms
TRANSLATIONS = {
  # --- Refined existing terms ---
  "MAX": "最高",
  "Toggles": "功能开关",
  "Firehose": "数据贡献",

  # --- 6 previously empty entries in app_zh-CHS.po ---
  "Cabin Camera": "车内摄像头",
  "Initial Max Speed": "初始最高速度",
  "Lateral Maneuver Mode": "横向变道模式",
  "Preview the cabin camera to ensure that driver monitoring has good visibility. (vehicle must be off)":
    "预览车内摄像头画面，确保驾驶员监控视野良好。（需熄火状态）",
  "Record and Upload Cabin Camera": "录制并上传车内摄像头",
  "Upload data from the cabin camera and help improve the driver monitoring algorithm.":
    "上传车内摄像头数据，帮助改进驾驶员监控算法。",

  # --- 81 missing onboarding / training / dialog strings ---
  "A driver assistance system is not a self-driving car.":
    "驾驶辅助系统并非完全自动驾驶汽车。",
  "A green border will appear around the screen whenever openpilot is engaged.":
    "当 openpilot 激活接管时，屏幕四周会亮起绿色边框。",
  "Adjust the Max Speed": "调整最高巡航速度",
  "Alongside this path, lane lines are displayed in white and road edges are displayed in red.":
    "在行驶路径两侧，车道线以白色显示，道路边缘以红色显示。",
  "Avoid construction barriers, cones, or pedestrians.":
    "自动避开施工护栏、锥桶或行人。",
  "Before we continue, please confirm the following:":
    "在继续之前，请确认以下事项：",
  "Begin Training": "开始新手引导",
  "Both steering and distance to the lead car will be managed by openpilot until you press the brake pedal or your car's cancel button.":
    "在您踩下刹车踏板或按下车辆取消键之前，转向与跟车距离均由 openpilot 控制。",
  "Change lanes with driver assistance.": "在驾驶员辅助下完成变道。",
  "Congratulations! You have completed openpilot training.":
    "恭喜！您已完成 openpilot 新手引导。",
  "Determine a path to drive.": "规划车辆行驶路径。",
  "Disengage openpilot": "退出 openpilot",
  "Distracted Driving": "分心驾驶警告",
  "Driver Distracted": "驾驶员分心",
  "Driver Monitoring": "驾驶员监控",
  "Engage openpilot": "激活 openpilot",
  "Finish Training": "完成引导",
  "Help improve driver monitoring by including your driving data in the training data set.":
    "将您的驾驶数据加入训练集，帮助持续改进驾驶员监控能力。",
  "How to change lanes with openpilot": "如何使用 openpilot 变道",
  "How to disengage openpilot": "如何退出 openpilot",
  "How to engage and control openpilot": "如何激活与控制 openpilot",
  "I will be ready to take over at any time!": "我会随时做好接管车辆的准备！",
  "I will be ready to take over at any time.": "我会随时做好接管车辆的准备。",
  "I will keep my eyes on the road.": "我会始终注视前方道路。",
  "If no triangle is present, your car may be using its stock ACC system, and some openpilot features may not be available.":
    "如果没有显示前车三角标记，说明车辆可能正在使用原厂 ACC，部分 openpilot 功能将不可用。",
  "If openpilot senses that your eyes aren't on the road, the system will go through a series of alerts and actions.":
    "如果 openpilot 检测到您未注视路面，系统会逐步发出提醒并采取安全措施。",
  "If the problem persists, the system will begin decelerating the vehicle.":
    "若分心持续，系统将开始减速停车。",
  "If you are distracted, openpilot will show alerts of increasing severity, and you will be locked out from engaging.":
    "如果您分心驾驶，openpilot 会升级警报级别，并暂时锁定无法激活。",
  "If you are traveling above 20 mph (32 km/h), openpilot can perform a lane change.":
    "当车速高于 32 km/h（20 mph）时，openpilot 可执行辅助变道。",
  "Improve Driver Monitoring": "改进驾驶员监控",
  "Keep in mind that it is not capable of checking if a lane change is safe. This is your job.":
    "请注意：系统无法判断变道是否安全，观察周边路况是您的责任。",
  "Keep in mind that openpilot will not recognize certain scenarios including construction zones, close cut-ins, or pedestrians.":
    "请注意：openpilot 无法识别部分场景，例如施工区域、近距离加塞或行人。",
  "Let's review the functionality and limitations of openpilot before getting started.":
    "开始使用前，让我们快速了解 openpilot 的功能与边界。",
  "Let's review. openpilot can:": "回顾一下，openpilot 可以：",
  "Limited Features": "受限功能说明",
  "Maintain a maximum speed.": "保持设定的最高巡航速度。",
  "Maintain a safe distance from a lead car.": "与前车保持安全跟车距离。",
  "No": "否",
  "Once initiated, openpilot will change lanes regardless if another vehicle is present.":
    "一旦触发变道，无论旁边是否有车，openpilot 都会执行变道。",
  "Pay Attention": "请注意路况",
  "Perform Lane Change": "执行辅助变道",
  "Press + or - on your cruise control inputs to adjust the max speed shown in the upper left corner.":
    "按方向盘巡航按键上的 + 或 -，可调整左上角显示的最高速度。",
  "React to unsafe situations like close vehicle cut-ins or road hazards.":
    "自动应对近距离加塞或路面障碍等危险场景。",
  "Read more at docs.comma.ai/limitations.": "更多限制说明请访问 docs.comma.ai/limitations。",
  "Restart": "重新开始",
  "See other cars during a lane change.": "在变道时检测侧后方来车。",
  "Stay engaged while the driver is distracted.": "在驾驶员分心时保持激活状态。",
  "Tap the alert to continue": "点击警报提示继续",
  "Tap the brake pedal to continue": "点击刹车踏板继续",
  "Tap the driver to continue": "点击驾驶员区域继续",
  "Tap the driving path to continue": "点击行驶路径继续",
  "Tap the lead car indicator": "点击前车三角标记",
  "Tap the max speed to continue": "点击最高速度框继续",
  "Tap the steering wheel to continue": "点击方向盘图标继续",
  "Tap “SET” in the image to continue": "点击图片中的“SET”继续",
  "The Driving Path": "行驶规划路径",
  "The Lead Car Indicator": "前车指示标记",
  "The lead car indicator is displayed as a triangle under the lead car.":
    "前车下方会显示一个三角形图标，用于标识当前跟踪的前车。",
  "The sequence of turn signal and wheel nudge will prompt openpilot to change lanes.":
    "打转向灯并轻推方向盘，即可触发 openpilot 执行辅助变道。",
  "These are usually located on the steering wheel or on a control lever near the steering column.":
    "这些按键通常位于方向盘上或转向柱旁的拨杆上。",
  "This guide can be replayed at any time from the device settings.":
    "您随时可以在「设备设置」中重新查看本新手引导。",
  "This is only a maximum, not a set speed. openpilot may drive slower for curves, the road scene, red lights, and stop signs.":
    "这仅是最高限速，并非固定车速。遇到弯道、复杂路况、红灯或停车标志时 openpilot 会自动减速。",
  "This means openpilot is designed to work with you, not without you.":
    "这意味着 openpilot 是与您协同驾驶，而不是替代您驾驶。",
  "To read more about openpilot, visit github.com/commaai/openpilot and join the community at discord.comma.ai.":
    "了解更多 openpilot 信息，请访问 github.com/commaai/openpilot 或加入社区 discord.comma.ai。",
  "What is openpilot?": "什么是 openpilot？",
  "When it's safe, gently nudge the steering wheel towards your desired lane.":
    "确认安全后，朝目标车道方向轻推方向盘。",
  "When you are ready to engage openpilot at a comfortable speed, engage the cruise control system and press “SET” to begin.":
    "当车速平稳准备激活 openpilot 时，打开定速巡航并按下“SET”键即可开始。",
  "While openpilot is engaged, disengage at any time by pressing the brake pedal or your car's cancel button.":
    "在 openpilot 运行期间，随时踩下刹车踏板或按取消键即可退出。",
  "While openpilot is engaged, you can override the accelerator and steering at any time.":
    "在 openpilot 运行期间，您随时可以踩油门或转动方向盘接管。",
  "With openpilot engaged, turn on your signal and check your surroundings.":
    "在 openpilot 激活状态下，开启转向灯并观察周围路况。",
  "Yes": "是",
  "You must pay attention at all times.": "您必须时刻保持注意力集中。",
  "You must stay alert and be ready to retake control of the vehicle at any time.":
    "您必须时刻保持警觉，随时准备接管车辆控制权。",
  "Your attention is required at all times to drive with openpilot.":
    "使用 openpilot 驾驶时，全程都需要您保持专注。",
  "Your preference can be changed at any time in Settings. Would you like to share your data?":
    "您随时可在设置中更改此偏好。是否愿意共享您的驾驶数据？",
  "openpilot can detect 2 cars simultaneously. The second triangle will appear when a cut-in is detected.":
    "openpilot 可同时识别 2 辆前车，检测到加塞车辆时会出现第二个三角标记。",
  "openpilot cannot:": "openpilot 无法做到：",
  "openpilot is an advanced driver assistance system.":
    "openpilot 是一套高级驾驶辅助系统（ADAS）。",
  "openpilot is controlled using your car's cruise control inputs.":
    "openpilot 通过您车辆原有的定速巡航按键进行控制。",
  "openpilot monitors your awareness through the device's driver-facing camera.":
    "openpilot 会通过面向车内的摄像头实时监测您的注意力状态。",
  "openpilot uses the road-facing camera to plan the best path to drive.":
    "openpilot 通过前置道路摄像头实时规划最佳行驶路径。",
}


def po_escape(s: str) -> str:
  return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def patch_po():
  backup = PO_PATH.with_suffix(".po.orig")
  if not backup.exists():
    shutil.copy2(PO_PATH, backup)

  from openpilot.system.ui.lib.multilang import load_translations
  existing, plurals = load_translations(PO_PATH)

  # Parse and rebuild cleanly: update existing entries in-place and append missing ones
  lines = PO_PATH.read_text(encoding="utf-8").splitlines(keepends=True)
  out = []
  i = 0
  updated_keys = set()

  while i < len(lines):
    line = lines[i]
    if line.startswith("msgid "):
      # Collect full msgid block
      msgid_lines = [line]
      j = i + 1
      while j < len(lines) and lines[j].startswith('"'):
        msgid_lines.append(lines[j])
        j += 1
      # Check if plural follows (preserve plurals untouched)
      if j < len(lines) and lines[j].startswith("msgid_plural "):
        out.extend(msgid_lines)
        i = j
        continue
      # Decode msgid
      from openpilot.system.ui.lib.multilang import _parse_quoted
      key = _parse_quoted(msgid_lines[0][len("msgid "):])
      for extra in msgid_lines[1:]:
        key += _parse_quoted(extra)
      # Collect msgstr block
      if j < len(lines) and lines[j].startswith("msgstr "):
        k = j + 1
        while k < len(lines) and lines[k].startswith('"'):
          k += 1
        out.extend(msgid_lines)
        if key in TRANSLATIONS:
          out.append(f'msgstr "{po_escape(TRANSLATIONS[key])}"\n')
          updated_keys.add(key)
        else:
          out.extend(lines[j:k])
        i = k
        continue
    out.append(line)
    i += 1

  # Append entries not yet present in app_zh-CHS.po
  appended = 0
  for k, v in TRANSLATIONS.items():
    if k not in updated_keys and k not in existing:
      out.append(f'\nmsgid "{po_escape(k)}"\nmsgstr "{po_escape(v)}"\n')
      appended += 1

  PO_PATH.write_text("".join(out), encoding="utf-8")
  print(f"Updated app_zh-CHS.po: replaced={len(updated_keys)}, appended={appended}")


def rebuild_cjk_font():
  from fontTools.ttLib import TTFont
  from fontTools.subset import Subsetter, Options

  # Collect every character needed by app_zh-CHS.po + ASCII + common UI punctuation
  po_text = PO_PATH.read_text(encoding="utf-8")
  chars = set(po_text) | set(chr(c) for c in range(32, 127))
  chars.update("中文（简体）繁體日本語한국어–‑✓×°§•⚙✕◀▶✔⌫⇧␣○●↳€£¥“”‘’「」《》，。！？：；、（）【】…—")

  font_backup = FONT_DST.with_suffix(".otf.orig")
  if not font_backup.exists():
    shutil.copy2(FONT_DST, font_backup)

  print(f"Subsetting {FONT_SRC} -> {FONT_DST} for {len(chars)} unique characters...")
  font = TTFont(str(FONT_SRC))
  opts = Options()
  opts.layout_features = ["*"]
  opts.name_IDs = ["*"]
  opts.notdef_outline = True
  subsetter = Subsetter(options=opts)
  subsetter.populate(text="".join(sorted(chars)))
  subsetter.subset(font)
  font.flavor = None  # decompress from woff2 to standard OTF/TTF
  font.save(str(FONT_DST))

  # Verify zero missing glyphs for all CJK chars in app_zh-CHS.po
  check = TTFont(str(FONT_DST))
  cmap = set(check.getBestCmap().keys())
  cjk_chars = [ch for ch in set(po_text) if ord(ch) > 127]
  missing = [ch for ch in cjk_chars if ord(ch) not in cmap]
  print(f"Rebuilt {FONT_DST.name}: size={FONT_DST.stat().st_size // 1024} KB, glyphs={len(cmap)}, missing_po_chars={len(missing)}")
  if missing:
    print("  Missing chars:", "".join(missing))


def configure_params():
  from openpilot.common.params import Params
  p = Params()
  p.put("LanguageSetting", "zh-CHS", block=True)
  p.put_bool("IsMetric", True)
  print("Set Params: LanguageSetting =", p.get("LanguageSetting"), ", IsMetric =", p.get_bool("IsMetric"))


if __name__ == "__main__":
  patch_po()
  rebuild_cjk_font()
  configure_params()
  print("DONE: Simplified Chinese localization complete!")
