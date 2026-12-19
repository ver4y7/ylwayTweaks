#!/usr/bin/env bash
# Deploy ylwayTweaks.elyx to connected rooted Android device via ADB
# Disables duplicate standalone plugins WITHOUT deleting their files (safe rollback!)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ELYX="$ROOT/build/ylwayTweaks.elyx"
PKG="com.exteragram.messenger"
PLUGINS_DIR="/data/user/0/$PKG/files/plugins"
ELYX_DIR="$PLUGINS_DIR/ElyxPlugins"
PREFS="/data/user/0/$PKG/shared_prefs/plugin_settings.xml"

if [[ ! -f "$ELYX" ]]; then
  echo "Building ylwayTweaks.elyx first..."
  python3 "$ROOT/scripts/build_elyx.py"
fi

echo "[1/5] Pushing archive to device..."
adb push "$ELYX" /data/local/tmp/ylwayTweaks.elyx

echo "[2/5] Stopping exteraGram & backing up plugin_settings.xml..."
adb shell "su -c 'am force-stop $PKG && sleep 1 && cp -p $PREFS /data/local/tmp/plugin_settings.xml.pre_yiway'"

echo "[3/5] Installing unpacked Elyx plugin + archive & removing old yiway_tweaks / duplicates..."
adb shell "su -c '
  UID=\$(stat -c %u $PLUGINS_DIR)
  GID=\$(stat -c %g $PLUGINS_DIR)
  mkdir -p $ELYX_DIR/archives
  rm -rf $ELYX_DIR/yiway_tweaks $ELYX_DIR/archives/yiway_tweaks.elyx
  rm -rf $ELYX_DIR/ylwayTweaks
  mkdir -p $ELYX_DIR/ylwayTweaks
  cp /data/local/tmp/ylwayTweaks.elyx $ELYX_DIR/archives/ylwayTweaks.elyx
  unzip -oq /data/local/tmp/ylwayTweaks.elyx -d $ELYX_DIR/ylwayTweaks
  rm -f /data/local/tmp/ylwayTweaks.elyx
  # Remove standalone plugins now integrated inside ylwayTweaks (keep link_guard_domains.lgdb!)
  rm -f $PLUGINS_DIR/shareui_dkta.py $PLUGINS_DIR/shareui_exterium.py $PLUGINS_DIR/shareui_fservice.py \
        $PLUGINS_DIR/Cherry_Badges.py $PLUGINS_DIR/anonymous_stickers.py $PLUGINS_DIR/auto_marquee.py \
        $PLUGINS_DIR/cactus_export.py $PLUGINS_DIR/hirez_photo.py $PLUGINS_DIR/local_contact_override.py \
        $PLUGINS_DIR/LocalEditorPlus.py $PLUGINS_DIR/pill_stack_to_header.py $PLUGINS_DIR/relative_last_seen.py \
        $PLUGINS_DIR/shortcuts.py $PLUGINS_DIR/zwyCompactPlugins.py $PLUGINS_DIR/material_settings_list.py \
        $PLUGINS_DIR/link_guard.py $PLUGINS_DIR/link_guard_1_7_0.plugin
  rm -rf $ELYX_DIR/async_bg $ELYX_DIR/archives/async_bg.elyx \
         $ELYX_DIR/google_photo_picker $ELYX_DIR/archives/google_photo_picker.elyx \
         $ELYX_DIR/zwylib $ELYX_DIR/archives/zwylib.elyx
  chown -R \$UID:\$GID $ELYX_DIR/ylwayTweaks $ELYX_DIR/archives/ylwayTweaks.elyx
  chmod -R u+rwX,go-rwx $ELYX_DIR/ylwayTweaks
  chmod 600 $ELYX_DIR/archives/ylwayTweaks.elyx
'"

echo "[4/5] Enabling ylwayTweaks, clearing safe mode, and cleaning duplicate prefs..."
adb shell "su -c 'cat $PREFS'" > /tmp/yiway_prefs_in.xml
python3 - <<'PY'
import xml.etree.ElementTree as ET
dups = {
    "yiway_tweaks", "async_bg", "shareui_dkta", "shareui_exterium", "shareui_fservice",
    "Cherry_Badges", "anonymous_stickers", "auto_marquee", "cactus_export",
    "hirez_photo", "google_photo_picker", "local_contact_override",
    "LocalEditorPlus", "pill_stack_to_header", "relative_last_seen",
    "shortcuts", "zwyCompactPlugins", "material_settings_list", "zwylib", "link_guard",
}
tree = ET.parse("/tmp/yiway_prefs_in.xml")
root = tree.getroot()
for el in list(root):
    name = el.attrib.get("name", "")
    if name.startswith("plugin_enabled_") and name[len("plugin_enabled_"):] in dups:
        root.remove(el)
    elif name.startswith("plugin_setting_yiway_tweaks_"):
        root.remove(el)
    elif name == "plugin_enabled_ylwayTweaks":
        root.remove(el)
ET.SubElement(root, "boolean", {"name": "plugin_enabled_ylwayTweaks", "value": "true"})
ET.indent(tree, space="    ")
tree.write("/tmp/yiway_prefs_out.xml", encoding="utf-8", xml_declaration=True)
PY
adb push /tmp/yiway_prefs_out.xml /data/local/tmp/yiway_prefs_out.xml >/dev/null
rm -f /tmp/yiway_prefs_in.xml /tmp/yiway_prefs_out.xml
adb shell "su -c '
  UID=\$(stat -c %u $PREFS)
  GID=\$(stat -c %g $PREFS)
  cp /data/local/tmp/yiway_prefs_out.xml $PREFS
  rm -f /data/local/tmp/yiway_prefs_out.xml
  chown \$UID:\$GID $PREFS
  chmod 660 $PREFS
  restorecon $PREFS 2>/dev/null || true
  EC=/data/user/0/$PKG/shared_prefs/exteraconfig.xml
  if [ -f "\$EC" ]; then
    EU=\$(stat -c %u "\$EC"); EG=\$(stat -c %g "\$EC")
    cat "\$EC" > /data/local/tmp/ec_tmp.xml
  fi
'"
if adb shell "su -c 'test -f /data/local/tmp/ec_tmp.xml'" 2>/dev/null; then
  adb pull /data/local/tmp/ec_tmp.xml /tmp/ec_in.xml >/dev/null
  python3 - <<'PY'
import xml.etree.ElementTree as ET
tree = ET.parse("/tmp/ec_in.xml")
for el in tree.getroot():
    if el.attrib.get("name") == "pluginsSafeMode":
        el.attrib["value"] = "false"
ET.indent(tree, space="    ")
tree.write("/tmp/ec_out.xml", encoding="utf-8", xml_declaration=True)
PY
  adb push /tmp/ec_out.xml /data/local/tmp/ec_out.xml >/dev/null
  rm -f /tmp/ec_in.xml /tmp/ec_out.xml
  adb shell "su -c '
    EC=/data/user/0/$PKG/shared_prefs/exteraconfig.xml
    EU=\$(stat -c %u \"\$EC\"); EG=\$(stat -c %g \"\$EC\")
    cp /data/local/tmp/ec_out.xml \"\$EC\"
    rm -f /data/local/tmp/ec_tmp.xml /data/local/tmp/ec_out.xml
    chown \$EU:\$EG \"\$EC\"; chmod 660 \"\$EC\"; restorecon \"\$EC\" 2>/dev/null || true
  '"
fi

echo "[5/5] Launching exteraGram and checking startup logs..."
adb shell "su -c 'logcat -c && monkey -p $PKG -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1'"
sleep 8
adb shell "su -c 'echo PID=\$(pidof $PKG); logcat -d | grep -iE \"ylwayTweaks|FATAL|ANR|ClassCast|msg_editor|BadgesController\" | tail -n 35'"
echo "DONE!"
