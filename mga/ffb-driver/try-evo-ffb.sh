#!/usr/bin/env bash
# Temporarily load a built Saitek Cyborg Evo Force FFB module; no boot files are changed.
#   sudo bash try-evo-ffb.sh             test evo-universal
#   sudo bash try-evo-ffb.sh cyborg      test evo-cyborg
#   sudo bash try-evo-ffb.sh cyborg-v2  test evo-cyborg-v2
#   sudo bash try-evo-ffb.sh off         unload the test driver
set -u
cd "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID -eq 0 ]] || { echo "run it with sudo"; exit 1; }

HID_ROOT="${HID_SYSFS_ROOT:-/sys/bus/hid}"
GENERIC_DRIVER="$HID_ROOT/drivers/hid-generic"
TEST_DRIVER="$HID_ROOT/drivers/hid-universal-pidff"
DEV="$(grep -il "06a3" "$HID_ROOT"/devices/*/uevent 2>/dev/null | xargs -r grep -il "ffb5" | head -1 | xargs -r dirname)"
rebind_generic() {
  [[ -n "$DEV" ]] || return 0
  local id
  id="$(basename "$DEV")"
  if [[ ! -L "$DEV/driver" ]]; then
    if [[ -w "$GENERIC_DRIVER/bind" ]]; then
      printf '%s\n' "$id" > "$GENERIC_DRIVER/bind" || {
        echo "ERROR: could not rebind $id to hid-generic" >&2
        return 1
      }
      echo "device rebound to hid-generic"
    else
      echo "WARNING: hid-generic bind interface unavailable; device may remain unbound." >&2
    fi
  fi
}
unload() {
  if lsmod | grep -q '^hid_universal_pidff'; then
    rmmod hid_universal_pidff || {
      echo "ERROR: could not unload hid_universal_pidff (module may be in use)." >&2
      return 1
    }
    echo "driver unloaded"
  fi
  rebind_generic
}
case "${1:-universal}" in
  off) unload || exit 1; exit 0 ;;
  universal) KO=evo-universal/hid_universal_pidff.ko; NEXT=cyborg ;;
  cyborg) KO=evo-cyborg/hid_universal_pidff.ko; NEXT=cyborg-v2 ;;
  cyborg-v2) KO=evo-cyborg-v2/hid_universal_pidff.ko; NEXT=universal ;;
  *) echo "Usage: sudo bash $0 [universal|cyborg|cyborg-v2|off]"; exit 2 ;;
esac

[[ -s "$KO" ]] || { echo "missing $KO; build the requested variant first"; exit 1; }
unload || { echo "could not unload the previous test driver; refusing to continue" >&2; exit 1; }
insmod "$KO" || { echo "insmod failed; see: dmesg | tail"; exit 1; }
echo "loaded $KO"
sleep 2

# If hid-generic still owns this device, hand it to the newly loaded driver.
if [[ -n "$DEV" ]] && [[ "$(basename "$(readlink -f "$DEV/driver" 2>/dev/null || true)")" != hid-universal-pidff ]]; then
  id="$(basename "$DEV")"
  echo "$id" > "$GENERIC_DRIVER/unbind" 2>/dev/null || true
  echo "$id" > "$TEST_DRIVER/bind" 2>/dev/null || true
  sleep 2
fi

echo "--- kernel says:"
dmesg | tail -n 12 | grep -iE "pidff|saitek|ffb|hid" || true
N=/dev/input/by-id/usb-Saitek_Cyborg_Evo_Force-event-joystick
if [[ ! -e "$N" ]]; then
  echo "Could not find $N. Check the device event symlink and dmesg."
  exit 1
fi
EV="$(basename "$(readlink -f "$N")")"
echo "--- stick is /dev/input/$EV"
if grep -q "^B: FF=" "/sys/class/input/$EV/device/capabilities/ff" 2>/dev/null ||
   [[ "$(cat "/sys/class/input/$EV/device/capabilities/ff" 2>/dev/null)" != "0" ]]; then
  echo "Force feedback is on. Start at low strength and test the stick carefully (no sudo needed): fftest $N"
else
  echo "No force feedback yet. Try the other driver: sudo bash $0 $NEXT"
fi
