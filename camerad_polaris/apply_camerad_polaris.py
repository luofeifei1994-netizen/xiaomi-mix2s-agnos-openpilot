#!/usr/bin/env python3
"""Patch /data/openpilot/openpilot/system/camerad for Xiaomi MIX 2S (polaris) native Sony IMX363."""
from pathlib import Path

CAM_DIR = Path("/data/openpilot/openpilot/system/camerad")

# 1. sensor.h: declare IMX363 and wb_gains (G, B, R in Q7; 0x80 = 1.0x)
sh = CAM_DIR / "sensors/sensor.h"
txt = sh.read_text()
if "wb_gains" not in txt:
    anchor = "  std::vector<uint32_t> color_correct_matrix;  // 3x3"
    assert anchor in txt, "color_correct_matrix anchor not found in sensor.h"
    txt = txt.replace(anchor, anchor + "\n  std::vector<uint32_t> wb_gains = {0x80, 0x80, 0x80};  // (G, B, R) in Q7", 1)
    print("Added wb_gains to sensor.h")
if "class IMX363" not in txt:
    decl = """
class IMX363 : public SensorInfo {
public:
  IMX363();
  std::vector<i2c_random_wr_payload> getExposureRegisters(int exposure_time, int new_exp_g, bool dc_gain_enabled) const override;
  float getExposureScore(float desired_ev, int exp_t, int exp_g_idx, float exp_gain, int gain_idx) const override;
  int getSlaveAddress(int port) const override;
};
"""
    txt = txt + decl
    print("Patched sensor.h with IMX363")
sh.write_text(txt)

# 1b. ife.h: use sensor->wb_gains at 0x6fc/0x700 (G in [10:0], B in [26:16], R in [10:0] of 0x700)
ifeh = CAM_DIR / "cameras/ife.h"
itxt = ifeh.read_text()
old_wb = """  // white balance
  dst += write_cont(dst, 0x6fc, {
    0x00800080,
    0x00000080,
    0x00000000,
    0x00000000,
  });"""
new_wb = """  // white balance (G, B, R in Q7, 0x80 = 1.0x)
  uint32_t wb_g = s->wb_gains.size() == 3 ? s->wb_gains[0] : 0x80;
  uint32_t wb_b = s->wb_gains.size() == 3 ? s->wb_gains[1] : 0x80;
  uint32_t wb_r = s->wb_gains.size() == 3 ? s->wb_gains[2] : 0x80;
  dst += write_cont(dst, 0x6fc, {
    ((wb_b & 0x7ff) << 16) | (wb_g & 0x7ff),
    (wb_r & 0x7ff),
    0x00000000,
    0x00000000,
  });"""
if old_wb in itxt:
    itxt = itxt.replace(old_wb, new_wb, 1)
    ifeh.write_text(itxt)
    print("Patched ife.h with per-sensor white balance gains")

# 1c. spectra.h: add actuator_fd, actuator_dev_handle, initActuator()
sph = CAM_DIR / "cameras/spectra.h"
stxt = sph.read_text()
if "initActuator" not in stxt:
    stxt = stxt.replace(
        "  bool openSensor();",
        "  bool openSensor();\n  void initActuator();",
        1,
    )
    stxt = stxt.replace(
        "  unique_fd sensor_fd;",
        "  unique_fd sensor_fd;\n  unique_fd actuator_fd;\n  int32_t actuator_dev_handle = 0;",
        1,
    )
    sph.write_text(stxt)
    print("Patched spectra.h with actuator support")

# 2. SConscript: add sensors/imx363.cc
sc = CAM_DIR / "SConscript"
txt = sc.read_text()
if "sensors/imx363.cc" not in txt:
    txt = txt.replace("'sensors/os04c10.cc'", "'sensors/os04c10.cc', 'sensors/imx363.cc'")
    sc.write_text(txt)
    print("Patched SConscript")

# 3. spectra.cc: add IMX363 probe + polaris GPIO_VANA (power_seq_type=11) power sequence with exact buffer size
sp = CAM_DIR / "cameras/spectra.cc"
txt = sp.read_text()

if "new IMX363" not in txt:
    old_probe = """  if (!init_sensor_lambda(new OS04C10) &&
      !init_sensor_lambda(new OX03C10)) {"""
    new_probe = """  if (!init_sensor_lambda(new IMX363) &&
      !init_sensor_lambda(new OS04C10) &&
      !init_sensor_lambda(new OX03C10)) {"""
    assert old_probe in txt, "probe block not found"
    txt = txt.replace(old_probe, new_probe, 1)
    print("Patched openSensor() probe list in spectra.cc")

if "GPIO_VANA" not in txt:
    old_pwr = """  //buf_desc[1].size = buf_desc[1].length = 148;
  buf_desc[1].size = buf_desc[1].length = 196;
  buf_desc[1].type = CAM_CMD_BUF_I2C;
  auto power_settings = m->mem_mgr.alloc<struct cam_cmd_power>(buf_desc[1].size, (uint32_t*)&buf_desc[1].mem_handle);

  // power on
  struct cam_cmd_power *power = power_settings.get();
  power->count = 4;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  power->power_settings[0].power_seq_type = 3; // clock??
  power->power_settings[1].power_seq_type = 1; // analog
  power->power_settings[2].power_seq_type = 2; // digital
  power->power_settings[3].power_seq_type = 8; // reset low
  power = power_set_wait(power, 1);

  // set clock
  power->count = 1;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  power->power_settings[0].power_seq_type = 0;
  power->power_settings[0].config_val_low = sensor->mclk_frequency;
  power = power_set_wait(power, 1);

  // reset high
  power->count = 1;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  power->power_settings[0].power_seq_type = 8;
  power->power_settings[0].config_val_low = 1;
  // wait 650000 cycles @ 19.2 mhz = 33.8 ms
  power = power_set_wait(power, 34);

  // probe happens here

  // disable clock
  power->count = 1;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  power->power_settings[0].power_seq_type = 0;
  power->power_settings[0].config_val_low = 0;
  power = power_set_wait(power, 1);

  // reset high
  power->count = 1;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  power->power_settings[0].power_seq_type = 8;
  power->power_settings[0].config_val_low = 1;
  power = power_set_wait(power, 1);

  // reset low
  power->count = 1;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  power->power_settings[0].power_seq_type = 8;
  power->power_settings[0].config_val_low = 0;
  power = power_set_wait(power, 1);

  // power off
  power->count = 3;
  power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  power->power_settings[0].power_seq_type = 2;
  power->power_settings[1].power_seq_type = 1;
  power->power_settings[2].power_seq_type = 3;"""

    new_pwr = """  buf_desc[1].size = buf_desc[1].length = 256;
  buf_desc[1].type = CAM_CMD_BUF_I2C;
  auto power_settings = m->mem_mgr.alloc<struct cam_cmd_power>(buf_desc[1].size, (uint32_t*)&buf_desc[1].mem_handle);

  struct cam_cmd_power *power = power_settings.get();
  if (sensor->probe_expected_data == 0x0363) {
    // Xiaomi MIX 2S (polaris) IMX363 power sequence (includes GPIO_VANA = 11)
    power->count = 5;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 3;  // VIO
    power->power_settings[1].power_seq_type = 1;  // VANA
    power->power_settings[2].power_seq_type = 2;  // VDIG
    power->power_settings[3].power_seq_type = 10; // SENSOR_CUSTOM_GPIO1 (2.8V VANA LDO)
    power->power_settings[3].config_val_low = 1;
    power->power_settings[4].power_seq_type = 8;  // RESET low
    power->power_settings[4].config_val_low = 0;
    power = power_set_wait(power, 2);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 0;  // MCLK 24MHz
    power->power_settings[0].config_val_low = sensor->mclk_frequency;
    power = power_set_wait(power, 2);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 8;  // RESET high
    power->power_settings[0].config_val_low = 1;
    power = power_set_wait(power, 10);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 8;  // RESET low
    power->power_settings[0].config_val_low = 0;
    power = power_set_wait(power, 2);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 0;  // MCLK off
    power->power_settings[0].config_val_low = 0;
    power = power_set_wait(power, 2);

    power->count = 4;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 10; // SENSOR_CUSTOM_GPIO1 off
    power->power_settings[1].power_seq_type = 2;  // VDIG off
    power->power_settings[2].power_seq_type = 1;  // VANA off
    power->power_settings[3].power_seq_type = 3;  // VIO off
    uint8_t *p_end = (uint8_t *)power + sizeof(*power) + (power->count - 1) * sizeof(struct cam_power_settings);
    buf_desc[1].size = buf_desc[1].length = (uint32_t)(p_end - (uint8_t *)power_settings.get());
  } else {
    buf_desc[1].size = buf_desc[1].length = 196;
    power->count = 4;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 3;
    power->power_settings[1].power_seq_type = 1;
    power->power_settings[2].power_seq_type = 2;
    power->power_settings[3].power_seq_type = 8;
    power = power_set_wait(power, 1);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 0;
    power->power_settings[0].config_val_low = sensor->mclk_frequency;
    power = power_set_wait(power, 1);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    power->power_settings[0].power_seq_type = 8;
    power->power_settings[0].config_val_low = 1;
    power = power_set_wait(power, 34);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 0;
    power->power_settings[0].config_val_low = 0;
    power = power_set_wait(power, 1);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 8;
    power->power_settings[0].config_val_low = 1;
    power = power_set_wait(power, 1);

    power->count = 1;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 8;
    power->power_settings[0].config_val_low = 0;
    power = power_set_wait(power, 1);

    power->count = 3;
    power->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    power->power_settings[0].power_seq_type = 2;
    power->power_settings[1].power_seq_type = 1;
    power->power_settings[2].power_seq_type = 3;
  }"""

    assert old_pwr in txt, "power sequence block not found"
    txt = txt.replace(old_pwr, new_pwr, 1)
    print("Patched power sequence in spectra.cc")

# 4. Patch sensors_poke() alloc size (+8) for Linux 4.9.337 cam_sensor_i2c_pkt_parse strict >= check
old_poke = "int size = sizeof(struct cam_packet);\n  auto pkt = m->mem_mgr.alloc<struct cam_packet>(size,"
new_poke = "int size = sizeof(struct cam_packet);\n  auto pkt = m->mem_mgr.alloc<struct cam_packet>(size + 8,"
if old_poke in txt:
    txt = txt.replace(old_poke, new_poke, 1)
    print("Patched sensors_poke() alloc size (+8) in spectra.cc")

# 5. Add AK7372 VCM infinity-focus actuator bringup for Xiaomi MIX 2S (polaris) IMX363
if "void SpectraCamera::initActuator()" not in txt:
    act_impl = """
void SpectraCamera::initActuator() {
  if (sensor->probe_expected_data != 0x0363 || cc.camera_num != 0) return;

  actuator_fd = open_v4l_by_name_and_index("cam-actuator-driver", 0);
  if (actuator_fd < 0) {
    LOGE("polaris AK7372: failed to open cam-actuator-driver 0");
    return;
  }

  auto act_hdl = device_acquire(actuator_fd, session_handle, nullptr, 0);
  if (!act_hdl) {
    LOGE("polaris AK7372: CAM_ACQUIRE_DEV failed");
    return;
  }
  actuator_dev_handle = *act_hdl;

  int dac = 255;
  if (const char *env_dac = getenv("POLARIS_FOCUS_DAC")) {
    dac = std::clamp(atoi(env_dac), 0, 1023);
  }
  uint16_t shifted = (uint16_t)((dac & 0x3FF) << 6);

  // 1. INIT packet: slave=0x18, power up VAF(4)=2.8V, preload 0x00/0x01=DAC then 0x02=0x00 (Active Mode)
  // Matches exact Xiaomi MIX 2S com.qti.sensormodule.imx363.bin sequence (0x00, 0x01, 0x02=0x00)
  {
    uint32_t cam_packet_handle = 0;
    int size = sizeof(struct cam_packet) + sizeof(struct cam_cmd_buf_desc) * 3;
    auto pkt = m->mem_mgr.alloc<struct cam_packet>(size + 8, &cam_packet_handle);
    pkt->num_cmd_buf = 3;
    pkt->kmd_cmd_buf_index = -1;
    pkt->header.size = size;
    pkt->header.op_code = 0;  // CAM_ACTUATOR_PACKET_OPCODE_INIT

    struct cam_cmd_buf_desc *buf_desc = (struct cam_cmd_buf_desc *)&pkt->payload;

    // [0] i2c_info
    buf_desc[0].size = buf_desc[0].length = sizeof(struct cam_cmd_i2c_info);
    buf_desc[0].type = CAM_CMD_BUF_I2C;
    auto i2c_info = m->mem_mgr.alloc<struct cam_cmd_i2c_info>(buf_desc[0].size, (uint32_t *)&buf_desc[0].mem_handle);
    i2c_info->slave_addr = 0x18;  // Asahi Kasei AK7372 8-bit I2C address
    i2c_info->i2c_freq_mode = I2C_FAST_MODE;
    i2c_info->cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_INFO;

    // [1] power settings: VAF (4) up + 10ms wait, VAF down
    auto pwr_buf = m->mem_mgr.alloc<struct cam_cmd_power>(128, (uint32_t *)&buf_desc[1].mem_handle);
    buf_desc[1].type = CAM_CMD_BUF_I2C;
    struct cam_cmd_power *pwr = pwr_buf.get();
    pwr->count = 1;
    pwr->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
    pwr->power_settings[0].power_seq_type = 4;  // SENSOR_VAF (2.8V)
    pwr->power_settings[0].config_val_low = 1;
    pwr = power_set_wait(pwr, 10);
    pwr->count = 1;
    pwr->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
    pwr->power_settings[0].power_seq_type = 4;
    pwr->power_settings[0].config_val_low = 0;
    uint8_t *p_end = (uint8_t *)pwr + sizeof(*pwr);
    buf_desc[1].size = buf_desc[1].length = (uint32_t)(p_end - (uint8_t *)pwr_buf.get());

    // [2] AK7372 init: 0x00=MSB, 0x01=LSB, 0x02=0x00 (Active Mode), then re-write 0x00/0x01
    buf_desc[2].size = buf_desc[2].length = sizeof(struct i2c_rdwr_header) + 5 * sizeof(struct i2c_random_wr_payload);
    buf_desc[2].type = CAM_CMD_BUF_I2C;
    auto wr = m->mem_mgr.alloc<struct cam_cmd_i2c_random_wr>(buf_desc[2].size, (uint32_t *)&buf_desc[2].mem_handle);
    wr->header.count = 5;
    wr->header.op_code = 1;
    wr->header.cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_RNDM_WR;
    wr->header.addr_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
    wr->header.data_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
    wr->random_wr_payload[0].reg_addr = 0x00;
    wr->random_wr_payload[0].reg_data = (shifted >> 8) & 0xFF;
    wr->random_wr_payload[1].reg_addr = 0x01;
    wr->random_wr_payload[1].reg_data = shifted & 0xFF;
    wr->random_wr_payload[2].reg_addr = 0x02;
    wr->random_wr_payload[2].reg_data = 0x00;  // Active Mode
    wr->random_wr_payload[3].reg_addr = 0x00;
    wr->random_wr_payload[3].reg_data = (shifted >> 8) & 0xFF;
    wr->random_wr_payload[4].reg_addr = 0x01;
    wr->random_wr_payload[4].reg_data = shifted & 0xFF;

    int ret = device_config(actuator_fd, session_handle, actuator_dev_handle, cam_packet_handle);
    if (ret != 0) {
      LOGE("polaris AK7372: INIT failed ret=%d", ret);
      return;
    }
    LOGW("polaris AK7372: VAF 2.8V + Active Mode + DAC=%d (0x%04x) INIT success!", dac, shifted);
  }
}
"""
    anchor = "  LOG(\"-- Configuring sensor\");\n  sensors_i2c(sensor->init_reg_array.data(), sensor->init_reg_array.size(), CAM_SENSOR_PACKET_OPCODE_SENSOR_CONFIG, sensor->data_word);\n  return true;\n}"
    assert anchor in txt, "openSensor tail not found"
    txt = txt.replace(
        anchor,
        "  LOG(\"-- Configuring sensor\");\n  sensors_i2c(sensor->init_reg_array.data(), sensor->init_reg_array.size(), CAM_SENSOR_PACKET_OPCODE_SENSOR_CONFIG, sensor->data_word);\n  initActuator();\n  return true;\n}\n" + act_impl,
        1,
    )
    rel_anchor = "  ret = device_control(sensor_fd, CAM_RELEASE_DEV, session_handle, sensor_dev_handle);"
    if rel_anchor in txt:
        txt = txt.replace(
            rel_anchor,
            "  if (actuator_dev_handle > 0) {\n    device_control(actuator_fd, CAM_RELEASE_DEV, session_handle, actuator_dev_handle);\n    actuator_dev_handle = 0;\n  }\n" + rel_anchor,
            1,
        )
    print("Added AK7372 VCM initActuator() to spectra.cc")

sp.write_text(txt.replace("    .custom_csid = 0x0,\n", ""))
print("ALL CAMERAD POLARIS PATCHES APPLIED!")
