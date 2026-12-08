#!/bin/bash
# AGNOS boot.sh adapted for Xiaomi MIX 2S (polaris, SDM845, A-only)

INIT_TIMEOUT=120
PARTITION_TIMEOUT=5
MOUNT_TIMEOUT=10
SUBSYS_TIMEOUT=10

PIDS=()

function run_init {
  local name=$1
  (
    start=${EPOCHREALTIME/./}
    if ! read -r -t "$INIT_TIMEOUT" ret < <((set -e; "$name") >&2; echo $?); then
      echo -e "\e[31m$name timed out\e[0m"
      exit 1
    fi
    ms=$(( (${EPOCHREALTIME/./} - start) / 1000 ))
    printf -v took '%d.%02ds' $(( ms / 1000 )) $(( ms % 1000 / 10 ))
    if [ "$ret" != 0 ]; then
      echo -e "\e[31m$name failed in $took\e[0m"
      exit 1
    fi
    echo -e "\e[32m$name done in $took\e[0m"
  ) & PIDS+=($!)
}

function part_dev {
  local uevent start=$SECONDS
  until uevent=$(grep -lx "PARTNAME=$1" /sys/class/block/sd*/uevent 2>/dev/null); do
    (( SECONDS - start < PARTITION_TIMEOUT )) || { echo "no partition $1" >&2; return 1; }
    sleep 0.1
  done
  uevent=${uevent%/uevent}
  echo "/dev/${uevent##*/}"
}

function mount_part {
  local dev
  dev=$(part_dev "$1")
  mount "${@:3}" "$dev" "$2"
}

function wait_mount {
  local start=$SECONDS
  until mountpoint -q "$1"; do
    (( SECONDS - start < MOUNT_TIMEOUT )) || { echo "$1 not mounted"; return 1; }
    sleep 0.01
  done
}

# polaris is A-only: dsp, modem, persist, userdata, cache
function mount_dsp {
  mount_part dsp /dsp -o ro
}

function mount_firmware {
  mount_part modem /firmware -o ro
}

function mount_persist {
  mount_part persist /persist -o ro,discard,nosuid,nodev,noexec
}

function mount_data {
  mount_part userdata /data -o discard,noatime,nodiratime,nosuid,nodev
  chown comma: /data
  rm -rf /data/tmp
  mkdir -p /data/etc/netplan /data/etc/NetworkManager/system-connections /data/etc/ssh /data/ssh /data/tmp \
    /data/persist/hlos_rfs/shared /data/persist/rfs/shared \
    /data/persist/rfs/msm/adsp /data/persist/rfs/msm/mpss
  touch /data/etc/timezone /data/etc/localtime
  chown comma: /data/ssh /data/tmp

  # Ensure ADB & SSH bringup access is enabled on polaris port
  if [ ! -e /data/params/d ]; then
    mkdir -p /data/params/d_tmp
    ln -sfn /data/params/d_tmp /data/params/d
  fi
  if [ ! -f /data/params/d/AdbEnabled ]; then
    echo -n 1 > /data/params/d/AdbEnabled
  fi
  if [ ! -f /data/params/d/SshEnabled ]; then
    echo -n 1 > /data/params/d/SshEnabled
  fi
  if [ ! -s /data/params/d/GithubSshKeys ] && [ -s /usr/comma/setup_keys ]; then
    cp /usr/comma/setup_keys /data/params/d/GithubSshKeys
  fi
  chown -R comma: /data/params

  # Ensure SSH host keys exist in /data/etc/ssh on freshly formatted userdata
  [ -f /data/etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -q -t ed25519 -N "" -f /data/etc/ssh/ssh_host_ed25519_key || true
  [ -f /data/etc/ssh/ssh_host_rsa_key ] || ssh-keygen -q -t rsa -b 2048 -N "" -f /data/etc/ssh/ssh_host_rsa_key || true
  [ -f /data/etc/ssh/ssh_host_ecdsa_key ] || ssh-keygen -q -t ecdsa -N "" -f /data/etc/ssh/ssh_host_ecdsa_key || true
}

function mount_cache {
  local opts=(-t ext4 -o relatime,data=ordered,noauto_da_alloc,discard,noexec,nodev,nosuid)
  if ! mount_part cache /cache "${opts[@]}"; then
    mkfs.ext4 -F -q "$(part_dev cache)"
    mount_part cache /cache "${opts[@]}"
  fi
  chown comma: /cache
}

function mount_tmp {
  mount -t tmpfs -o rw,nosuid,nodev,size=150M,nr_inodes=1M,mode=1777 tmpfs /tmp
  mount -o remount,nr_inodes=1M /dev/shm
}

function mount_var {
  mount -t tmpfs -o rw,nosuid,nodev,size=128M,mode=755 tmpfs /var
  mkdir /var/log
  mount -t tmpfs -o rw,nosuid,nodev,size=128M,mode=755 tmpfs /var/log
  systemd-tmpfiles --create /usr/comma/tmpfiles.conf || true
}

function mount_home {
  mount -t tmpfs -o rw,nosuid,nodev,size=100M,mode=1777 tmpfs /rwtmp
  mkdir /rwtmp/home_work /rwtmp/home_upper
  mount -t overlay overlay -o lowerdir=/usr/default/home,upperdir=/rwtmp/home_upper,workdir=/rwtmp/home_work /home
}

function wait_restart_levels {
  local start=$SECONDS
  while true; do
    if grep -qvx RELATED /sys/bus/msm_subsys/devices/subsys*/restart_level 2>/dev/null; then
      :
    elif [ "$?" = 1 ]; then
      return 0
    fi
    (( SECONDS - start < PARTITION_TIMEOUT )) || { echo "restart levels not set"; return 0; }
    sleep 0.01
  done
}

function wait_subsys {
  local d state start=$SECONDS
  for d in /sys/bus/msm_subsys/devices/subsys*; do
    [ "$(< "$d/name")" = "$1" ] && break
  done
  [ -f "$d/name" ] && [ "$(< "$d/name")" = "$1" ] || { echo "no subsystem $1"; return 1; }
  until state=$(< "$d/state"); [ "$state" = ONLINE ]; do
    (( SECONDS - start < SUBSYS_TIMEOUT )) || { echo "$1 is $state"; return 1; }
    sleep 0.01
  done
}

function set_restart_levels {
  echo related | tee /sys/bus/msm_subsys/devices/subsys*/restart_level > /dev/null 2>&1 || true
}

function start_venus {
  wait_mount /firmware
  local start=$SECONDS
  until [ -e /dev/video33 ]; do
    (( SECONDS - start < SUBSYS_TIMEOUT )) || { echo "no /dev/video33"; return 0; }
    sleep 0.05
  done
  : < /dev/video33 || true
}

function start_cdsp {
  wait_mount /firmware
  wait_restart_levels
  if [ -e /sys/kernel/boot_cdsp/boot ]; then
    echo 1 > /sys/kernel/boot_cdsp/boot || true
    wait_subsys cdsp || true
  fi
}

function start_sound {
  # polaris uses Tavil WCD934x audio codec; boot ADSP cleanly without comma-3 MI2S amp
  wait_mount /firmware
  wait_restart_levels
  if [ -e /sys/module/subsystem_restart/parameters/enable_debug ]; then
    echo 1 > /sys/module/subsystem_restart/parameters/enable_debug || true
  fi
  if [ -e /sys/kernel/boot_adsp/boot ]; then
    echo 1 > /sys/kernel/boot_adsp/boot || true
    wait_subsys adsp || true
  fi
  find /dev/snd -maxdepth 1 -type c -exec chgrp audio {} + -exec chmod 660 {} + 2>/dev/null || true
}

function set_firmware_timeout {
  [ -e /sys/class/firmware/timeout ] && echo 5 > /sys/class/firmware/timeout || true
}

function set_hostname {
  local serial
  serial=$(sed -e 's/^.*androidboot.serialno=//' -e 's/ .*$//' /proc/cmdline)
  echo "polaris-agnos-${serial:-0000}" > /proc/sys/kernel/hostname
}

function setup_devices {
  set +e
  local efs=(modemst1 modemst2 fsc fsg)
  local parts=("${efs[@]}" persist ssd userdata boot system cache modem dsp)
  local pattern
  pattern="^PARTNAME=($(IFS='|'; echo "${parts[*]}"))\$"

  local found start=$SECONDS
  while mapfile -t found < <(grep -HE "$pattern" /sys/class/block/sd*/uevent 2>/dev/null); do
    (( ${#found[@]} < ${#parts[@]} && SECONDS - start < PARTITION_TIMEOUT )) || break
    sleep 0.05
  done

  chgrp gpu /dev/adsprpc-smd /dev/ion /dev/kgsl-3d0 /dev/dri/{card,controlD,renderD}* 2>/dev/null
  chgrp input /dev/input/{event,mouse}* /dev/input/mice 2>/dev/null
  chgrp video /dev/media* /dev/v4l-subdev* /dev/video* 2>/dev/null
  chgrp disk /dev/sd* /dev/sg* 2>/dev/null
  chgrp dialout /dev/ttyMSM* 2>/dev/null
  chmod 660 /dev/adsprpc-smd /dev/ion /dev/kgsl-3d0 /dev/dri/{card,controlD,renderD}* \
    /dev/media* /dev/v4l-subdev* /dev/video* /dev/sd* /dev/sg* /dev/ttyMSM* 2>/dev/null
  chmod 666 /dev/input/{event,mouse}* /dev/input/mice /dev/fuse /dev/net/tun 2>/dev/null
  chmod 664 /dev/rfkill 2>/dev/null

  local attr video_attrs=()
  for attr in /sys/class/backlight/panel0-backlight/{brightness,bl_power}; do
    [ -e "$attr" ] && video_attrs+=("$attr")
  done
  if (( ${#video_attrs[@]} > 0 )); then
    chgrp video "${video_attrs[@]}" 2>/dev/null
    chmod 664 "${video_attrs[@]}" 2>/dev/null
  fi

  mkdir -p /dev/disk/by-partlabel /dev/block/bootdevice/by-name /dev/input/by-path /dev/v4l/by-path

  local line path dev name
  for line in "${found[@]}"; do
    IFS== read -r path name <<< "$line"
    dev=${path%/uevent:PARTNAME}
    dev=${dev##*/}
    ln -sf "../../../$dev" "/dev/block/bootdevice/by-name/$name"
    ln -sf "../../$dev" "/dev/disk/by-partlabel/$name"
  done

  # Map polaris touchscreen (synaptics_dsx or ft5x46) to AGNOS expected touch path
  for ev in /sys/class/input/event*; do
    if [ -f "$ev/device/name" ]; then
      case "$(cat "$ev/device/name" 2>/dev/null)" in
        synaptics_dsx*|ft5x46*|fts*)
          ln -sf "../${ev##*/}" /dev/input/by-path/platform-894000.i2c-event
          break
          ;;
      esac
    fi
  done

  # AGNOS raylib hardcodes /dev/video2 for sde_rotator; swap device nodes if sde_rotator registered elsewhere
  for v in /sys/class/video4linux/video*; do
    if [ "$(cat "$v/name" 2>/dev/null)" = "sde_rotator" ]; then
      local vname=${v##*/}
      if [ "$vname" != "video2" ] && [ -e "/dev/$vname" ] && [ -e /dev/video2 ]; then
        mv /dev/video2 /dev/.video2_orig
        mv "/dev/$vname" /dev/video2
        mv /dev/.video2_orig "/dev/$vname"
      fi
      break
    fi
  done

  path=$(ls -d /sys/devices/platform/soc/soc:qcom,cam-req-mgr/video4linux/video* 2>/dev/null | head -n 1)
  [ -n "$path" ] && ln -sf "../../${path##*/}" /dev/v4l/by-path/platform-soc:qcom_cam-req-mgr-video-index0
  path=$(ls -d /sys/devices/platform/cam_sync/video4linux/video* 2>/dev/null | head -n 1)
  if [ -n "$path" ]; then
    local cdev=${path##*/}
    [ "$cdev" = "video2" ] && [ -e /dev/video0 ] && cdev="video0"
    ln -sf "../../$cdev" /dev/v4l/by-path/platform-cam_sync-video-index0
  fi
  [ -e /dev/video33 ] && ln -sf ../../video33 /dev/v4l/by-path/platform-aa00000.qcom_vidc-video-index1

  return 0
}

# Skip comma-3 specific GPIOs on Xiaomi MIX 2S (polaris)
function setup_gpios {
  return 0
}

run_init mount_dsp
run_init mount_firmware
run_init mount_persist
run_init mount_data
run_init mount_cache
run_init mount_tmp
run_init mount_var
run_init mount_home
run_init set_restart_levels
run_init start_venus
run_init start_cdsp
run_init start_sound
run_init set_firmware_timeout
run_init set_hostname
run_init setup_devices
run_init setup_gpios

RET=0
for pid in "${PIDS[@]}"; do
  wait "$pid" || RET=1
done
exit $RET
