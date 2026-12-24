#!/bin/bash
set -euo pipefail
version=$1
mkdir -p release
case $(uname) in
Linux)
  root=build/deb
  mkdir -p "$root"/{DEBIAN,opt,usr/share/applications,usr/bin}
  cp -a dist/Jarvis "$root/opt/toingg-jarvis"
  ln -s /opt/toingg-jarvis/Jarvis "$root/usr/bin/toingg-jarvis"
  cat > "$root/DEBIAN/control" <<EOF
Package: toingg-jarvis
Version: $version
Architecture: $(dpkg --print-architecture)
Maintainer: PG-AGI <admin@pgagi.in>
Depends: libportaudio2, libc6 (>= 2.35)
Description: Toingg Jarvis desktop launcher
EOF
  cat > "$root/usr/share/applications/toingg-jarvis.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Toingg Jarvis
Exec=/usr/bin/toingg-jarvis
Terminal=true
Categories=Utility;
EOF
  out="release/Jarvis-$version-$(dpkg --print-architecture).deb"
  dpkg-deb --root-owner-group --build "$root" "$out"
  sudo apt-get install -y "./$out"
  (cd "$RUNNER_TEMP" && toingg-jarvis --check-package)
  ;;
Darwin)
  app=build/Jarvis.app
  mkdir -p "$app/Contents/MacOS"
  cp -R dist/Jarvis "$app/Contents/Resources"
  cat > "$app/Contents/MacOS/start" <<'EOF'
#!/bin/bash
bin="$(dirname "$0")/../Resources/Jarvis"
if [[ ${1:-} == --check-package ]]; then exec "$bin" "$@"; fi
exec /usr/bin/open -a Terminal "$bin"
EOF
  chmod +x "$app/Contents/MacOS/start"
  cat > "$app/Contents/Info.plist" <<EOF
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.toingg.jarvis</string>
<key>CFBundleName</key><string>Jarvis</string>
<key>CFBundleExecutable</key><string>start</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>$version</string>
<key>NSMicrophoneUsageDescription</key><string>Listen for the wake word.</string>
</dict></plist>
EOF
  plutil -lint "$app/Contents/Info.plist"
  zip="$PWD/release/Jarvis-$version-macOS-$(uname -m).zip"
  ditto -c -k --keepParent "$app" "$zip"
  cd "$RUNNER_TEMP"
  ditto -x -k "$zip" .
  ./Jarvis.app/Contents/MacOS/start --check-package
  ;;
*) exit 1 ;;
esac
