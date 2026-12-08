#!/bin/bash
# Bring up USB NCM Ethernet gadget (usb0) with static IP 192.168.42.1/24 for SSH/debug over USB-C
for _ in $(seq 1 60); do
  if ip link show usb0 >/dev/null 2>&1; then
    ip link set usb0 up
    ip addr replace 192.168.42.1/24 dev usb0
    exit 0
  fi
  sleep 0.5
done
exit 0
