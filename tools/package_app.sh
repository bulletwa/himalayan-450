#!/bin/bash
# Builds "Himalayan 450.app" in ~/Applications, with a shortcut on the Desktop: the Godot engine and a snapshot of
# the game in one double-clickable app (kept off the Desktop itself, or macOS asks to let it read that folder).
# Run again after changes to the game; the app does not update itself.
#     tools/package_app.sh [destination.app]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GODOT="${GODOT:-$HOME/Applications/Godot.app}"
APP="${1:-$HOME/Applications/Himalayan 450.app}"
LIB="godot/bridge/target/release/libhimalayan_godot.dylib"
for need in "$GODOT" "$ROOT/params" "$ROOT/godot/.godot" "$ROOT/godot/assets/maker.glb"; do
  [ -e "$need" ] || { echo "missing: $need" >&2; exit 1; }
done
if [ -e "$APP" ]; then  # replace only an app this script built
  [ -d "$APP/Contents/Resources/game" ] || { echo "$APP exists and was not built here" >&2; exit 1; }
  rm -rf "$APP"
fi

ditto "$GODOT" "$APP"
RES="$APP/Contents/Resources"
GAME="$RES/game"
mkdir -p "$GAME/godot/bridge/target/release" "$GAME/research/references"
rsync -a --exclude bridge "$ROOT/godot/" "$GAME/godot/"

# The physics reads params/ from the folder it was compiled in, so it is compiled again from a copy of the sources
# inside the app. sim/ stays as an empty folder: the path it reads is sim/../params.
export PATH="$(dirname "$(rustup which --toolchain stable rustc)"):$PATH"
ditto "$ROOT/params" "$GAME/params"
rsync -a --exclude target "$ROOT/sim/" "$GAME/sim/"
rsync -a --exclude target "$ROOT/godot/bridge/" "$GAME/godot/bridge/"
cargo build --release --manifest-path "$GAME/godot/bridge/Cargo.toml" --target-dir "$ROOT/godot/bridge/target/app"
cp "$ROOT/godot/bridge/target/app/release/libhimalayan_godot.dylib" "$GAME/$LIB"
rm -rf "$GAME/sim/"* "$GAME/godot/bridge/src" "$GAME/godot/bridge/Cargo.toml" "$GAME/godot/bridge/Cargo.lock"
# the only files the game reads from outside godot/
cp "$ROOT/research/prices.csv" "$GAME/research/"
ditto "$ROOT/research/references/rider" "$GAME/research/references/rider"
ditto "$ROOT/research/references/hands" "$GAME/research/references/hands"

cat > "$APP/Contents/MacOS/launch" <<'LAUNCH'
#!/bin/sh
here="$(cd "$(dirname "$0")" && pwd)"
exec "$here/Godot" --path "$here/../Resources/game/godot" --fullscreen
LAUNCH
chmod +x "$APP/Contents/MacOS/launch"

ICONS="$(mktemp -d)/icon.iconset"
mkdir "$ICONS"
for s in 16 32 128 256 512; do
  sips -z $s $s "$ROOT/tools/app_icon.png" --out "$ICONS/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$ROOT/tools/app_icon.png" --out "$ICONS/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONS" -o "$RES/himalayan.icns"

PLIST="$APP/Contents/Info.plist"
set_key() { plutil -replace "$1" -string "$2" "$PLIST"; }
set_key CFBundleExecutable launch
set_key CFBundleName "Himalayan 450"
set_key CFBundleDisplayName "Himalayan 450"
set_key CFBundleIdentifier local.himalayan450.sim
set_key CFBundleIconFile himalayan.icns
for k in CFBundleIconName CFBundleDocumentTypes UTExportedTypeDeclarations CFBundleURLTypes; do
  plutil -remove $k "$PLIST" 2>/dev/null || true  # or Godot's icon stays, and the app claims Godot's files
done
codesign --force --deep --sign - "$APP" 2>&1 | grep -v "replacing existing signature" || true
codesign --verify "$APP"
[ $# -gt 0 ] || ln -sfn "$APP" "$HOME/Desktop/Himalayan 450.app"
echo "built $APP ($(du -sh "$APP" | cut -f1))"
