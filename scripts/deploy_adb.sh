#!/usr/bin/env bash
# Deploy yiway_tweaks.elyx to connected rooted Android device via ADB
# Disables duplicate standalone plugins WITHOUT deleting their files (safe rollback!)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ELYX="$ROOT/build/yiway_tweaks.elyx"
PKG="com.exteragram.messenger"
PLUGINS_DIR="/data/user/0/$PKG/files/plugins"
ELYX_DIR="$PLUGINS_DIR/ElyxPlugins"
PREFS="/data/user/0/$PKG/shared_prefs/plugin_settings.xml"

if [[ ! -f "$ELYX" ]]; then
  echo "Building yiway_tweaks.elyx first..."
  python3 "$ROOT/scripts/build_elyx.py"
fi

echo "[1/5] Pushing archive to device..."
adb push "$ELYX" /data/local/tmp/yiway_tweaks.elyx

echo "[2/5] Stopping exteraGram & backing up plugin_settings.xml..."
adb shell "su -c 'am force-stop $PKG && sleep 1 && cp -p $PREFS /data/local/tmp/plugin_settings.xml.pre_yiway'"

echo "[3/5] Installing unpacked Elyx plugin + archive..."
adb shell "su -c '
  UID=\$(stat -c %u $PLUGINS_DIR)
  GID=\$(stat -c %g $PLUGINS_DIR)
  mkdir -p $ELYX_DIR/archives
  rm -rf $ELYX_DIR/yiway_tweaks
  mkdir -p $ELYX_DIR/yiway_tweaks
  cp /data/local/tmp/yiway_tweaks.elyx $ELYX_DIR/archives/yiway_tweaks.elyx
  unzip -oq /data/local/tmp/yiway_tweaks.elyx -d $ELYX_DIR/yiway_tweaks
  rm -f /data/local/tmp/yiway_tweaks.elyx
  chown -R \$UID:\$GID $ELYX_DIR/yiway_tweaks $ELYX_DIR/archives/yiway_tweaks.elyx
  chmod -R u+rwX,go-rwx $ELYX_DIR/yiway_tweaks
  chmod 600 $ELYX_DIR/archives/yiway_tweaks.elyx
'"

echo "[4/5] Enabling yiway_tweaks and disabling duplicates (files kept!)..."
DUPS=(
  async_bg
  shareui_dkta
  shareui_exterium
  shareui_fservice
  Cherry_Badges
  anonymous_stickers
  auto_marquee
  cactus_export
  hirez_photo
  google_photo_picker
  local_contact_override
  LocalEditorPlus
  pill_stack_to_header
  relative_last_seen
  shortcuts
  zwyCompactPlugins
  material_settings_list
  link_guard
)

SED_EXPR=""
for id in "${DUPS[@]}"; do
  SED_EXPR+="s/name=\"plugin_enabled_${id}\" value=\"true\"/name=\"plugin_enabled_${id}\" value=\"false\"/g;"
done

adb shell "su -c '
  UID=\$(stat -c %u $PREFS)
  GID=\$(stat -c %g $PREFS)
  sed -i \"$SED_EXPR\" $PREFS
  if grep -q \"plugin_enabled_yiway_tweaks\" $PREFS; then
    sed -i \"s/name=\\\"plugin_enabled_yiway_tweaks\\\" value=\\\"false\\\"/name=\\\"plugin_enabled_yiway_tweaks\\\" value=\\\"true\\\"/g\" $PREFS
  else
    sed -i \"s|</map>|    <boolean name=\\\"plugin_enabled_yiway_tweaks\\\" value=\\\"true\\\" />\\n</map>|\" $PREFS
  fi
  chown \$UID:\$GID $PREFS
  chmod 660 $PREFS
  restorecon $PREFS 2>/dev/null || true
'"

echo "[5/5] Launching exteraGram and checking startup logs..."
adb shell "su -c 'logcat -c && monkey -p $PKG -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1'"
sleep 6
adb shell "su -c 'echo PID=\$(pidof $PKG); logcat -d | grep -iE \"yiway_tweaks|FATAL|ANR|AndroidRuntime\" | tail -n 30'"
echo "DONE!"
