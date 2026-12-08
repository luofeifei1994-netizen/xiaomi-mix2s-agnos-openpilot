// Probe Xiaomi MIX 2S (polaris) rear main Sony IMX363 (and aux S5K3M3 / front OV5675)
// over Qualcomm SDM845 CamX (/dev/v4l/by-path/platform-soc:qcom_cam-req-mgr-video-index0 + /dev/v4l-subdev8..10)
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <linux/videodev2.h>
#include <media/cam_defs.h>
#include <media/cam_req_mgr.h>
#include <media/cam_sensor.h>

#define CSLDeviceTypeImageSensor (0x01 << 24)
#define CAM_SENSOR_PACKET_OPCODE_SENSOR_PROBE 3
#define CAMERA_SENSOR_CMD_TYPE_PROBE 1
#define CAMERA_SENSOR_CMD_TYPE_PWR_UP 2
#define CAMERA_SENSOR_CMD_TYPE_PWR_DOWN 3
#define CAMERA_SENSOR_CMD_TYPE_I2C_INFO 4
#define CAMERA_SENSOR_CMD_TYPE_WAIT 9
#define CAMERA_SENSOR_I2C_TYPE_BYTE 1
#define CAMERA_SENSOR_I2C_TYPE_WORD 2
#define CAMERA_SENSOR_WAIT_OP_SW_UCND 1

static int alloc_cam_buf(int crm_fd, size_t size, uint32_t *out_hdl, void **out_ptr) {
  struct cam_mem_mgr_alloc_cmd cmd = {0};
  cmd.len = (size + 4095) & ~4095ULL;
  cmd.align = 4096;
  cmd.flags = CAM_MEM_FLAG_KMD_ACCESS | CAM_MEM_FLAG_UMD_ACCESS | CAM_MEM_FLAG_CMD_BUF_TYPE;
  cmd.num_hdl = 0;

  struct cam_control ctrl = {0};
  ctrl.op_code = CAM_REQ_MGR_ALLOC_BUF;
  ctrl.size = sizeof(cmd);
  ctrl.handle_type = CAM_HANDLE_USER_POINTER;
  ctrl.handle = (uint64_t)(uintptr_t)&cmd;

  if (ioctl(crm_fd, VIDIOC_CAM_CONTROL, &ctrl) < 0) {
    perror("CAM_REQ_MGR_ALLOC_BUF");
    return -1;
  }
  void *ptr = mmap(NULL, cmd.len, PROT_READ | PROT_WRITE, MAP_SHARED, cmd.out.fd, 0);
  close(cmd.out.fd);
  if (ptr == MAP_FAILED) {
    perror("mmap cam buf");
    return -1;
  }
  memset(ptr, 0, cmd.len);
  *out_hdl = (uint32_t)cmd.out.buf_handle;
  *out_ptr = ptr;
  return 0;
}

static struct cam_cmd_power *add_wait(struct cam_cmd_power *p, uint16_t ms) {
  struct cam_cmd_unconditional_wait *w = (struct cam_cmd_unconditional_wait *)(
      (uint8_t *)p + sizeof(*p) +
      (p->count > 1 ? (p->count - 1) * sizeof(struct cam_power_settings) : 0));
  w->cmd_type = CAMERA_SENSOR_CMD_TYPE_WAIT;
  w->delay = ms;
  w->op_code = CAMERA_SENSOR_WAIT_OP_SW_UCND;
  return (struct cam_cmd_power *)(w + 1);
}

static int probe_sensor(int crm_fd, const char *subdev_path, int cam_id,
                        uint16_t slave_addr, uint16_t reg_addr, uint16_t expected_id,
                        uint32_t mclk_hz, int data_type, const char *label) {
  int sfd = open(subdev_path, O_RDWR | O_NONBLOCK);
  if (sfd < 0) {
    fprintf(stderr, "[%s] open(%s) failed: %s\n", label, subdev_path, strerror(errno));
    return -1;
  }

  size_t pkt_sz = sizeof(struct cam_packet) + sizeof(struct cam_cmd_buf_desc) * 2;
  uint32_t pkt_hdl = 0;
  struct cam_packet *pkt = NULL;
  if (alloc_cam_buf(crm_fd, pkt_sz, &pkt_hdl, (void **)&pkt) < 0) {
    close(sfd);
    return -1;
  }

  pkt->num_cmd_buf = 2;
  pkt->kmd_cmd_buf_index = -1;
  pkt->header.op_code = CSLDeviceTypeImageSensor | CAM_SENSOR_PACKET_OPCODE_SENSOR_PROBE;
  pkt->header.size = pkt_sz;

  struct cam_cmd_buf_desc *desc = (struct cam_cmd_buf_desc *)&pkt->payload;

  // Cmd buf 0: I2C info + probe
  desc[0].size = desc[0].length = sizeof(struct cam_cmd_i2c_info) + sizeof(struct cam_cmd_probe);
  desc[0].type = CAM_CMD_BUF_LEGACY;
  struct cam_cmd_i2c_info *i2c_info = NULL;
  if (alloc_cam_buf(crm_fd, desc[0].size, (uint32_t *)&desc[0].mem_handle, (void **)&i2c_info) < 0) {
    close(sfd);
    return -1;
  }
  struct cam_cmd_probe *probe = (struct cam_cmd_probe *)(i2c_info + 1);
  i2c_info->slave_addr = slave_addr;
  i2c_info->i2c_freq_mode = 1; // FAST 400kHz
  i2c_info->cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_INFO;

  probe->camera_id = cam_id;
  probe->data_type = data_type;
  probe->addr_type = CAMERA_SENSOR_I2C_TYPE_WORD;
  probe->op_code = 3;
  probe->cmd_type = CAMERA_SENSOR_CMD_TYPE_PROBE;
  probe->reg_addr = reg_addr;
  probe->expected_data = expected_id;
  probe->data_mask = 0;

  // Cmd buf 1: power up -> mclk -> reset high -> (probe) -> power down
  // polaris-camera-sensor-mtp.dtsi regulators: cam_vio(3), cam_vana(1), cam_vdig(2), cam_clk(0), reset(8)
  desc[1].size = desc[1].length = 256;
  desc[1].type = CAM_CMD_BUF_I2C;
  struct cam_cmd_power *pwr_base = NULL;
  if (alloc_cam_buf(crm_fd, 256, (uint32_t *)&desc[1].mem_handle, (void **)&pwr_base) < 0) {
    close(sfd);
    return -1;
  }

  struct cam_cmd_power *p = pwr_base;
  // Power up regulators + VANA GPIO + reset low
  p->count = 5;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  p->power_settings[0].power_seq_type = 3; // VIO
  p->power_settings[1].power_seq_type = 1; // VANA
  p->power_settings[2].power_seq_type = 2; // VDIG
  p->power_settings[3].power_seq_type = 11; // GPIO VANA
  p->power_settings[3].config_val_low = 1;
  p->power_settings[4].power_seq_type = 8; // RESET low
  p->power_settings[4].config_val_low = 0;
  p = add_wait(p, 2);

  // Enable MCLK 24MHz
  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  p->power_settings[0].power_seq_type = 0; // MCLK
  p->power_settings[0].config_val_low = mclk_hz;
  p = add_wait(p, 2);

  // Release reset high
  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  p->power_settings[0].power_seq_type = 8; // RESET high
  p->power_settings[0].config_val_low = 1;
  p = add_wait(p, 10);

  // Power down sequence (executed by kernel after probe)
  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  p->power_settings[0].power_seq_type = 8; // RESET low
  p->power_settings[0].config_val_low = 0;
  p = add_wait(p, 2);

  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  p->power_settings[0].power_seq_type = 0; // MCLK off
  p->power_settings[0].config_val_low = 0;
  p = add_wait(p, 2);

  p->count = 4;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  p->power_settings[0].power_seq_type = 11; // GPIO VANA off
  p->power_settings[1].power_seq_type = 2;  // VDIG off
  p->power_settings[2].power_seq_type = 1;  // VANA off
  p->power_settings[3].power_seq_type = 3;  // VIO off
  uint8_t *p_end = (uint8_t *)p + sizeof(*p) + (p->count - 1) * sizeof(struct cam_power_settings);
  desc[1].size = desc[1].length = (uint32_t)(p_end - (uint8_t *)pwr_base);

  struct cam_control ctrl = {0};
  ctrl.op_code = CAM_SENSOR_PROBE_CMD;
  ctrl.size = 0;
  ctrl.handle_type = CAM_HANDLE_MEM_HANDLE;
  ctrl.handle = pkt_hdl;

  int ret = ioctl(sfd, VIDIOC_CAM_CONTROL, &ctrl);
  printf("[%s] subdev=%s cam_id=%d slave=0x%02x reg=0x%04x exp=0x%04x -> ret=%d (%s)\n",
         label, subdev_path, cam_id, slave_addr, reg_addr, expected_id,
         ret, ret == 0 ? "MATCHED!" : strerror(errno));
  close(sfd);
  return ret;
}

int main(void) {
  int crm_fd = open("/dev/v4l/by-path/platform-soc:qcom_cam-req-mgr-video-index0", O_RDWR | O_NONBLOCK);
  if (crm_fd < 0) {
    perror("open cam-req-mgr");
    return 1;
  }
  printf("Opened cam-req-mgr fd=%d\n", crm_fd);

  // Rear Main: Sony IMX363 (cell-index=0 -> v4l-subdev8, slave 0x34, chip_id reg 0x0016 = 0x0363)
  probe_sensor(crm_fd, "/dev/v4l-subdev8", 0, 0x34, 0x0016, 0x0363, 24000000, CAMERA_SENSOR_I2C_TYPE_WORD, "IMX363_0x34");

  // Rear Aux: Samsung S5K3M3 (cell-index=1 -> v4l-subdev9, slave 0x20, chip_id reg 0x0000 = 0x30D3)
  probe_sensor(crm_fd, "/dev/v4l-subdev9", 1, 0x20, 0x0000, 0x30d3, 24000000, CAMERA_SENSOR_I2C_TYPE_WORD, "S5K3M3_0x20");

  // Front: OmniVision OV5675 (cell-index=2 -> v4l-subdev10, slave 0x6C or 0x20, chip_id reg 0x300B = 0x5675)
  probe_sensor(crm_fd, "/dev/v4l-subdev10", 2, 0x6c, 0x300b, 0x5675, 24000000, CAMERA_SENSOR_I2C_TYPE_WORD, "OV5675_0x6C");
  probe_sensor(crm_fd, "/dev/v4l-subdev10", 2, 0x20, 0x300b, 0x5675, 24000000, CAMERA_SENSOR_I2C_TYPE_WORD, "OV5675_0x20");

  close(crm_fd);
  return 0;
}
