#!/usr/bin/env bash
# Tests audio-watchdog with a fake sound card and a fake pactl. Touches no real sound output.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
T="$(mktemp -d)"
W="$ROOT/audio-watchdog"
trap 'rm -rf -- "$T"' EXIT

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
pass() { printf 'PASS: %s\n' "$*"; }

mkdir -p "$T/asound/card9/pcm0p/sub0" "$T/bin"
S="$T/asound/card9/pcm0p/sub0/status"
cat > "$T/bin/pactl" <<'EOF'
#!/usr/bin/env bash
if [[ "$1" == list ]]; then
  printf 'Sink #5\n\tState: RUNNING\n\tName: alsa_output.fake-hdmi.pro-output-0\n\t\talsa.card = "9"\n\t\talsa.device = "0"\nSink #6\n\tState: SUSPENDED\n\tName: alsa_output.other\n\t\talsa.card = "8"\n\t\talsa.device = "0"\n'
else
  printf '%s\n' "$*" >> "$TEST_WATCHDOG_CALLS"
fi
EOF
cat > "$T/bin/fsleep" <<'EOF'
#!/usr/bin/env bash
if [[ -f "$TEST_WATCHDOG_FLOWING" ]]; then
  p="$(awk '/hw_ptr/{print $NF}' "$TEST_WATCHDOG_STATUS")"
  printf 'state: RUNNING\nhw_ptr      : %d\n' "$((p + 4800))" > "$TEST_WATCHDOG_STATUS"
fi
EOF
chmod +x "$T/bin/"*

run() {
  : > "$T/calls"
  TEST_WATCHDOG_CALLS="$T/calls" \
  TEST_WATCHDOG_STATUS="$S" \
  TEST_WATCHDOG_FLOWING="$T/flowing" \
  AW_ASOUND="$T/asound" AW_PACTL="$T/bin/pactl" AW_SLEEP="$T/bin/fsleep" \
    AW_INTERVAL=0 AW_ITER="$1" bash "$W" >/dev/null
  wc -l < "$T/calls"
}
expect_resets() {
  local label="$1" expected="$2" iterations="$3" calls resets
  calls="$(run "$iterations")"
  (( calls % 2 == 0 )) || fail "$label: unmatched suspend/resume calls ($calls)"
  resets=$((calls / 2))
  [[ "$resets" -eq "$expected" ]] || fail "$label: expected $expected resets, got $resets"
  pass "$label: $resets reset(s)"
}

# A moving pointer proves playback is flowing and must never trigger a reset.
touch "$T/flowing"
printf 'state: RUNNING\nhw_ptr      : 1000\n' > "$S"
expect_resets "healthy playback over six checks" 0 6

# A non-RUNNING ALSA subdevice is frozen even though PipeWire reports RUNNING.
rm -f "$T/flowing"
printf 'state: SETUP\nhw_ptr      : 9484792\n' > "$S"
expect_resets "stuck ALSA SETUP state" 1 6

# RUNNING with a stationary hardware pointer needs two consecutive failed checks.
printf 'state: RUNNING\nhw_ptr      : 5000\n' > "$S"
expect_resets "running sink with stationary hardware pointer" 1 3

# One strike alone is not enough to reset a sink.
printf 'state: RUNNING\nhw_ptr      : 5000\n' > "$S"
expect_resets "single failed check" 0 2

printf 'All audio watchdog simulation tests passed.\n'
