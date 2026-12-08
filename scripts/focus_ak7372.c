// Test & hold tool for Xiaomi MIX 2S (polaris) Asahi Kasei AK7372 VCM actuator (/dev/v4l-subdev6)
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

enum {
  CAMERA_SENSOR_CMD_TYPE_PWR_UP = 2,
  CAMERA_SENSOR_CMD_TYPE_PWR_DOWN = 3,
  CAMERA_SENSOR_CMD_TYPE_I2C_INFO = 4,
  CAMERA_SENSOR_CMD_TYPE_I2C_RNDM_WR = 5,
  CAMERA_SENSOR_CMD_TYPE_WAIT = 9,
  CAMERA_SENSOR_WAIT_OP_SW_UCND = 3,
  CAMERA_SENSOR_I2C_TYPE_BYTE = 1,
  CAMERA_SENSOR_I2C_TYPE_WORD = 2,
  I2C_FAST_MODE = 1,
  CAM_ACTUATOR_PACKET_OPCODE_INIT = 0,
  CAM_ACTUATOR_PACKET_OPCODE_AUTO_MOVE_LENS = 1,
  CAM_ACTUATOR_PACKET_OPCODE_MANUAL_MOVE_LENS = 2,
};

static int do_cam_ctrl(int fd, uint32_t op_code, void *handle, uint32_t size) {
  struct cam_control cmd = {0};
  cmd.op_code = op_code;
  cmd.size = size;
  cmd.handle_type = CAM_HANDLE_USER_POINTER;
  cmd.handle = (uint64_t)handle;
  return ioctl(fd, VIDIOC_CAM_CONTROL, &cmd);
}

static void *cam_alloc(int crm_fd, uint32_t len, uint32_t *handle_out) {
  struct cam_mem_mgr_alloc_cmd req = {0};
  req.len = len;
  req.align = 8;
  req.flags = CAM_MEM_FLAG_KMD_ACCESS | CAM_MEM_FLAG_UMD_ACCESS | CAM_MEM_FLAG_CMD_BUF_TYPE;
  if (do_cam_ctrl(crm_fd, CAM_REQ_MGR_ALLOC_BUF, &req, sizeof(req)) != 0) {
    perror("CAM_REQ_MGR_ALLOC_BUF");
    return NULL;
  }
  *handle_out = req.out.buf_handle;
  void *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, req.out.fd, 0);
  close(req.out.fd);
  if (p == MAP_FAILED) {
    perror("mmap");
    return NULL;
  }
  memset(p, 0, len);
  return p;
}

static struct cam_cmd_power *pwr_wait(struct cam_cmd_power *p, int16_t ms) {
  struct cam_cmd_unconditional_wait *w =
      (struct cam_cmd_unconditional_wait *)((uint8_t *)p + sizeof(*p) +
                                            (p->count - 1) * sizeof(struct cam_power_settings));
  w->cmd_type = CAMERA_SENSOR_CMD_TYPE_WAIT;
  w->delay = ms;
  w->op_code = CAMERA_SENSOR_WAIT_OP_SW_UCND;
  return (struct cam_cmd_power *)(w + 1);
}

static int ak7372_move(int crm_fd, int act_fd, int32_t sess, int32_t dev, uint16_t dac) {
  // AK7372: 10-bit DAC (0..1023) left-shifted by 6 into reg 0x00 (MSB) & 0x01 (LSB)
  uint16_t shifted = (dac & 0x3FF) << 6;
  uint32_t pkt_hdl = 0, cmd_hdl = 0;
  uint32_t pkt_sz = sizeof(struct cam_packet) + sizeof(struct cam_cmd_buf_desc);
  struct cam_packet *pkt = cam_alloc(crm_fd, pkt_sz + 8, &pkt_hdl);
  if (!pkt) return -1;
  pkt->num_cmd_buf = 1;
  pkt->kmd_cmd_buf_index = -1;
  pkt->header.size = pkt_sz;
  pkt->header.op_code = CAM_ACTUATOR_PACKET_OPCODE_MANUAL_MOVE_LENS;

  struct cam_cmd_buf_desc *bd = (struct cam_cmd_buf_desc *)&pkt->payload;
  bd[0].size = bd[0].length = sizeof(struct i2c_rdwr_header) + 2 * sizeof(struct i2c_random_wr_payload);
  bd[0].type = CAM_CMD_BUF_I2C;
  struct cam_cmd_i2c_random_wr *wr = cam_alloc(crm_fd, bd[0].size, &cmd_hdl);
  bd[0].mem_handle = cmd_hdl;
  wr->header.count = 2;
  wr->header.op_code = 1;
  wr->header.cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_RNDM_WR;
  wr->header.addr_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
  wr->header.data_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
  wr->random_wr_payload[0].reg_addr = 0x00;
  wr->random_wr_payload[0].reg_data = (shifted >> 8) & 0xFF;
  wr->random_wr_payload[1].reg_addr = 0x01;
  wr->random_wr_payload[1].reg_data = shifted & 0xFF;

  struct cam_config_dev_cmd cfg = {0};
  cfg.session_handle = sess;
  cfg.dev_handle = dev;
  cfg.packet_handle = pkt_hdl;
  int ret = do_cam_ctrl(act_fd, CAM_CONFIG_DEV, &cfg, sizeof(cfg));
  printf("AK7372 move dac=%u (0x00=0x%02x, 0x01=0x%02x) -> ret=%d errno=%d\n",
         dac, (shifted >> 8) & 0xFF, shifted & 0xFF, ret, ret ? errno : 0);
  return ret;
}

int main(int argc, char **argv) {
  int dac = argc > 1 ? atoi(argv[1]) : 400;
  int hold_sec = argc > 2 ? atoi(argv[2]) : 0;

  int crm_fd = open("/dev/v4l/by-path/platform-soc:qcom_cam-req-mgr-video-index0", O_RDWR | O_NONBLOCK);
  int act_fd = open("/dev/v4l-subdev6", O_RDWR | O_NONBLOCK);
  if (crm_fd < 0 || act_fd < 0) {
    perror("open crm/actuator");
    return 1;
  }

  struct cam_req_mgr_session_info sess = {0};
  if (do_cam_ctrl(crm_fd, CAM_REQ_MGR_CREATE_SESSION, &sess, sizeof(sess)) != 0) {
    perror("CREATE_SESSION");
    return 1;
  }

  struct cam_acquire_dev_cmd acq = {0};
  acq.session_handle = sess.session_hdl;
  acq.handle_type = CAM_HANDLE_USER_POINTER;
  acq.num_resources = 0;
  if (do_cam_ctrl(act_fd, CAM_ACQUIRE_DEV, &acq, sizeof(acq)) != 0) {
    perror("CAM_ACQUIRE_DEV actuator");
    return 1;
  }
  printf("Acquired actuator dev_hdl=0x%x sess=0x%x\n", acq.dev_handle, sess.session_hdl);

  // Build INIT packet: [0]=i2c_info (slave 0x18), [1]=power (VAF=4 up/down), [2]=i2c_wr (0x02=0x00 Active)
  uint32_t pkt_hdl = 0, h0 = 0, h1 = 0, h2 = 0;
  uint32_t pkt_sz = sizeof(struct cam_packet) + 3 * sizeof(struct cam_cmd_buf_desc);
  struct cam_packet *pkt = cam_alloc(crm_fd, pkt_sz + 8, &pkt_hdl);
  pkt->num_cmd_buf = 3;
  pkt->kmd_cmd_buf_index = -1;
  pkt->header.size = pkt_sz;
  pkt->header.op_code = CAM_ACTUATOR_PACKET_OPCODE_INIT;
  struct cam_cmd_buf_desc *bd = (struct cam_cmd_buf_desc *)&pkt->payload;

  // [0] i2c_info
  bd[0].size = bd[0].length = sizeof(struct cam_cmd_i2c_info);
  bd[0].type = CAM_CMD_BUF_I2C;
  struct cam_cmd_i2c_info *i2c = cam_alloc(crm_fd, bd[0].size, &h0);
  bd[0].mem_handle = h0;
  i2c->slave_addr = 0x18;  // AK7372 8-bit I2C write address
  i2c->i2c_freq_mode = I2C_FAST_MODE;
  i2c->cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_INFO;

  // [1] power up VAF (4) + wait 10ms + power down VAF (4)
  bd[1].type = CAM_CMD_BUF_I2C;
  struct cam_cmd_power *pwr0 = cam_alloc(crm_fd, 256, &h1);
  bd[1].mem_handle = h1;
  struct cam_cmd_power *p = pwr0;
  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_UP;
  p->power_settings[0].power_seq_type = 4;  // SENSOR_VAF (2.8V)
  p->power_settings[0].config_val_low = 1;
  p = pwr_wait(p, 10);
  p->count = 1;
  p->cmd_type = CAMERA_SENSOR_CMD_TYPE_PWR_DOWN;
  p->power_settings[0].power_seq_type = 4;
  p->power_settings[0].config_val_low = 0;
  uint8_t *pend = (uint8_t *)p + sizeof(*p);
  bd[1].size = bd[1].length = (uint32_t)(pend - (uint8_t *)pwr0);

  // [2] AK7372 init: 0x02 = 0x00 (Active Mode)
  bd[2].size = bd[2].length = sizeof(struct i2c_rdwr_header) + sizeof(struct i2c_random_wr_payload);
  bd[2].type = CAM_CMD_BUF_I2C;
  struct cam_cmd_i2c_random_wr *wr = cam_alloc(crm_fd, bd[2].size, &h2);
  bd[2].mem_handle = h2;
  wr->header.count = 1;
  wr->header.op_code = 1;
  wr->header.cmd_type = CAMERA_SENSOR_CMD_TYPE_I2C_RNDM_WR;
  wr->header.addr_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
  wr->header.data_type = CAMERA_SENSOR_I2C_TYPE_BYTE;
  wr->random_wr_payload[0].reg_addr = 0x02;
  wr->random_wr_payload[0].reg_data = 0x00;  // Active Mode

  struct cam_config_dev_cmd cfg = {0};
  cfg.session_handle = sess.session_hdl;
  cfg.dev_handle = acq.dev_handle;
  cfg.packet_handle = pkt_hdl;
  int ret = do_cam_ctrl(act_fd, CAM_CONFIG_DEV, &cfg, sizeof(cfg));
  printf("AK7372 INIT (slave=0x18, VAF=2.8V, 0x02=0x00) -> ret=%d errno=%d\n", ret, ret ? errno : 0);
  if (ret == 0) {
    usleep(20000);
    ak7372_move(crm_fd, act_fd, sess.session_hdl, acq.dev_handle, (uint16_t)dac);
    if (hold_sec > 0) {
      printf("Holding focus at DAC=%d for %d seconds...\n", dac, hold_sec);
      fflush(stdout);
      sleep(hold_sec);
    }
  }
  return ret != 0;
}
