#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#include "system/camerad/sensors/sensor.h"
#include "system/camerad/sensors/imx363_registers.h"
#include <media/msm_camsensor_sdk.h>

namespace {

// Sony IMX363 analog gain: gain = 1024 / (1024 - reg), reg in [0, 960] (1.0x .. 16.0x)
const float sensor_analog_gains_IMX363[] = {
  1.0000f, 1.0625f, 1.1250f, 1.1875f, 1.2500f, 1.3125f, 1.3750f, 1.4375f,
  1.5000f, 1.5625f, 1.6875f, 1.8125f, 1.9375f, 2.0000f, 2.1250f, 2.2500f,
  2.3750f, 2.5000f, 2.6250f, 2.7500f, 2.8750f, 3.0000f, 3.1250f, 3.3750f,
  3.6250f, 3.8750f, 4.0000f, 4.2500f, 4.5000f, 4.7500f, 5.0000f, 5.2500f,
  5.5000f, 5.7500f, 6.0000f, 6.2500f, 6.5000f, 7.0000f, 7.5000f, 8.0000f,
  8.5000f, 9.0000f, 9.5000f, 10.000f, 10.500f, 11.000f, 11.500f, 12.000f,
  12.500f, 13.000f, 13.500f, 14.000f, 14.500f, 15.000f, 16.000f
};

uint16_t gain_to_imx363_reg(float gain) {
  gain = std::clamp(gain, 1.0f, 16.0f);
  int reg = (int)std::lround(1024.0f - (1024.0f / gain));
  return (uint16_t)std::clamp(reg, 0, 960);
}

}  // namespace

IMX363::IMX363() {
  image_sensor = cereal::FrameData::ImageSensor::OX03C10;
  // Verified on live MIX 2S hardware: DIG_CROP_X_OFFSET=44 + RGRGRG gives true neutral white & red/blue alignment
  bayer_pattern = CAM_ISP_PATTERN_BAYER_RGRGRG;
  if (const char *bp = getenv("POLARIS_BAYER")) {
    const uint32_t pats[4] = {
      CAM_ISP_PATTERN_BAYER_RGRGRG,
      CAM_ISP_PATTERN_BAYER_GRGRGR,
      CAM_ISP_PATTERN_BAYER_BGBGBG,
      CAM_ISP_PATTERN_BAYER_GBGBGB,
    };
    int idx = atoi(bp);
    if (idx >= 0 && idx < 4) bayer_pattern = pats[idx];
  }
  pixel_size_mm = 0.0028f;  // 1.4um * 2 (2x2 binned)
  data_word = false;

  out_scale = 1;
  frame_width = 1928;
  frame_height = 1208;
  frame_stride = frame_width * 10 / 8;  // 2410 bytes (RAW10)

  extra_height = 0;
  frame_offset = 0;

  start_reg_array.assign(std::begin(start_reg_array_imx363), std::end(start_reg_array_imx363));
  init_reg_array.assign(std::begin(init_array_imx363), std::end(init_array_imx363));
  probe_reg_addr = 0x0016;
  probe_expected_data = 0x0363;  // Sony IMX363 chip ID on Xiaomi MIX 2S polaris
  bits_per_pixel = 10;
  mipi_format = CAM_FORMAT_MIPI_RAW_10;
  frame_data_type = CSI_RAW10;
  mclk_frequency = 24000000;  // 24 MHz

  readout_time_ns = 16000000;

  ev_scale = 150.0f;
  dc_gain_factor = 1.0f;
  dc_gain_min_weight = 1;
  dc_gain_max_weight = 1;
  dc_gain_on_grey = 0.9f;
  dc_gain_off_grey = 1.0f;

  exposure_time_min = 4;
  exposure_time_max = 3660;
  analog_gain_min_idx = 0;
  analog_gain_rec_idx = 0;
  analog_gain_max_idx = 42;  // up to ~9.5x
  analog_gain_cost_delta = -1;
  analog_gain_cost_low = 0.4f;
  analog_gain_cost_high = 6.4f;
  for (int i = 0; i <= analog_gain_max_idx; i++) {
    sensor_analog_gains[i] = sensor_analog_gains_IMX363[i];
  }
  min_ev = exposure_time_min * sensor_analog_gains[analog_gain_min_idx];
  max_ev = exposure_time_max * dc_gain_factor * sensor_analog_gains[analog_gain_max_idx];
  target_grey_factor = 0.01f;

  black_level = 64;  // Standard 10-bit Sony IMX black level (64/1023)

  // Xiaomi MIX 2S (polaris) hardware-calibrated neutral D65 WB gains (verified on live white reference):
  // Spectra 280 IFE WB (0x6fc/0x700) channel order: (G, B, R) in Q7 (1.0 = 0x80)
  uint32_t wb_g = 0x80, wb_b = 0xb6, wb_r = 0xb8;
  if (const char *wb = getenv("POLARIS_WB")) {
    unsigned int g, b, r;
    if (sscanf(wb, "%u,%u,%u", &g, &b, &r) == 3) {
      wb_g = g; wb_b = b; wb_r = r;
    }
  }
  wb_gains = {wb_g, wb_b, wb_r};

  // Xiaomi MIX 2S factory D65 (5500K-6500K) 3x3 CCM from com.qti.tuned.semco_imx363.bin (cc13_ipe),
  // permuted from (R,G,B) to Spectra 280 IFE internal (G,B,R) order in 12-bit signed Q7 (1.0 = 0x80):
  //   G =  1.5095*G - 0.3313*B - 0.1782*R
  //   B = -0.7530*G + 1.6930*B + 0.0600*R
  //   R = -0.7115*G - 0.0516*B + 1.7631*R
  color_correct_matrix = {
    0x000000c1, 0x00000fd6, 0x00000fe9,
    0x00000fa0, 0x000000d8, 0x00000008,
    0x00000fa5, 0x00000ff9, 0x000000e2,
  };
  for (int i = 0; i < 65; i++) {
    float fx = i / 64.0f;
    gamma_lut_rgb.push_back((uint32_t)(std::pow(fx, 1.0f / 2.2f) * 1023.0f + 0.5f));
  }
  prepare_gamma_lut();

  // Linear 10-bit -> 14-bit LUT (identity mapping, matches OS04C10 structure)
  linearization_lut = {
    0x02000000, 0x02000000, 0x02000000, 0x02000000,
    0x020007ff, 0x020007ff, 0x020007ff, 0x020007ff,
    0x02000bff, 0x02000bff, 0x02000bff, 0x02000bff,
    0x020017ff, 0x020017ff, 0x020017ff, 0x020017ff,
    0x02001bff, 0x02001bff, 0x02001bff, 0x02001bff,
    0x020023ff, 0x020023ff, 0x020023ff, 0x020023ff,
    0x00003fff, 0x00003fff, 0x00003fff, 0x00003fff,
    0x00003fff, 0x00003fff, 0x00003fff, 0x00003fff,
    0x00003fff, 0x00003fff, 0x00003fff, 0x00003fff,
  };
  linearization_pts = {0x07ff0bff, 0x17ff1bff, 0x1fff23ff, 0x27ff3fff};
  vignetting_lut.assign(221, 0x00800400);  // 17x13 unity rolloff mesh (1.0x)
}

std::vector<i2c_random_wr_payload> IMX363::getExposureRegisters(int exposure_time, int new_exp_g, bool dc_gain_enabled) const {
  uint16_t cit = (uint16_t)std::clamp(exposure_time, exposure_time_min, exposure_time_max);
  uint16_t gain_reg = gain_to_imx363_reg(sensor_analog_gains[std::clamp(new_exp_g, analog_gain_min_idx, analog_gain_max_idx)]);

  return {
    {0x0104, 0x01},                      // GROUPED_PARAMETER_HOLD = 1
    {0x0202, (uint32_t)(cit >> 8)},      // COARSE_INTEGRATION_TIME[15:8]
    {0x0203, (uint32_t)(cit & 0xFF)},    // COARSE_INTEGRATION_TIME[7:0]
    {0x0204, (uint32_t)(gain_reg >> 8)}, // ANA_GAIN_GLOBAL[15:8]
    {0x0205, (uint32_t)(gain_reg & 0xFF)},
    {0x0104, 0x00},                      // GROUPED_PARAMETER_HOLD = 0
  };
}

int IMX363::getSlaveAddress(int port) const {
  assert(port >= 0 && port <= 2);
  return (int[]){0x34, 0x20, 0x6C}[port];
}

float IMX363::getExposureScore(float desired_ev, int exp_t, int exp_g_idx, float exp_gain, int gain_idx) const {
  float score = std::abs(desired_ev - (exp_t * exp_gain));
  float m = exp_g_idx > analog_gain_rec_idx ? analog_gain_cost_high : analog_gain_cost_low;
  score += std::abs(exp_g_idx - (int)analog_gain_rec_idx) * m;
  score += ((1 - analog_gain_cost_delta) +
            analog_gain_cost_delta * (exp_g_idx - analog_gain_min_idx) / (analog_gain_max_idx - analog_gain_min_idx)) *
           std::abs(exp_g_idx - gain_idx) * 5.0f;
  return score;
}
