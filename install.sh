#!/usr/bin/env bash
# Flexano installieren – einmal ausführen:  ./install.sh
# Richtet alles ein: Python-Umgebung, Pakete, den Befehl „flexano“ und das Symbol zum Anklicken.
# Deine Daten (Keys, Chats …) liegen getrennt in ~/.flexano und bleiben bei Updates erhalten.
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; X=$'\e[0m'; fi
say() { echo "  $*"; }

echo; say "${B}Flexano wird installiert …${X}"; echo
MAC=""; [ "$(uname -s)" = "Darwin" ] && MAC=1
if [ -n "$MAC" ]; then PYHINT="brew install python@3.12   (oder von https://www.python.org/downloads/)"; RC="$HOME/.zshrc"
else PYHINT="sudo apt install python3 python3-venv"; RC="$HOME/.bashrc"; fi

# 1) Python prüfen
PY=$(command -v python3 || true)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; then
  say "${R}✘ Python 3.10 oder neuer fehlt.${X} Installieren mit:  $PYHINT"; exit 1
fi
if ! "$PY" -c 'import venv, ensurepip' 2>/dev/null; then
  say "${R}✘ python3-venv fehlt.${X} Installieren mit:  $PYHINT"; exit 1
fi
say "${G}✔${X} Python $("$PY" -c 'import platform; print(platform.python_version())')"

# 2) Eigene Umgebung + Pakete
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip >/dev/null 2>&1 || true
say "Lade Pakete (beim ersten Mal 1–3 Minuten) …"
CONS=""; [ -f constraints.txt ] && CONS="-c constraints.txt"  # feste, geprüfte Paketversionen
.venv/bin/python -m pip install -q -r requirements.txt $CONS
# Flexano selbst in der Umgebung bekannt machen (wie „pip install -e .“, nur ohne Internet)
SITE=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo "$DIR" > "$SITE/flexano-programm.pth"
say "${G}✔${X} Pakete installiert"

# 3) Befehl „flexano“ (in ~/.local/bin)
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/flexano" <<SH
#!/bin/sh
# Flexano-Befehl (von install.sh angelegt) – Programm: $DIR
exec "$DIR/.venv/bin/python" -m flexano "\$@"
SH
chmod +x "$HOME/.local/bin/flexano"
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) grep -q 'HOME/.local/bin' "$RC" 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$RC"
     export PATH="$HOME/.local/bin:$PATH"; NEWPATH=1 ;;
esac
say "${G}✔${X} Befehl ${B}flexano${X} eingerichtet"

# 4) Symbol im Startmenü und auf dem Schreibtisch (Mac: im Programme-Ordner)
if [ -n "$MAC" ]; then
  APP="$HOME/Applications/Flexano.app"
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
  cat > "$APP/Contents/MacOS/Flexano" <<M
#!/bin/sh
exec "$HOME/.local/bin/flexano" start
M
  chmod +x "$APP/Contents/MacOS/Flexano"
  cat > "$APP/Contents/Info.plist" <<M
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Flexano</string><key>CFBundleIdentifier</key><string>app.flexano</string>
<key>CFBundleExecutable</key><string>Flexano</string><key>CFBundleIconFile</key><string>Flexano</string>
<key>CFBundlePackageType</key><string>APPL</string><key>LSUIElement</key><true/>
</dict></plist>
M
  # Symbol: PNG → icns (Bordmittel von macOS)
  SET="$(mktemp -d)/Flexano.iconset"; mkdir -p "$SET"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$DIR/flexano/web/brand/flexano-512.png" --out "$SET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/Flexano.icns" 2>/dev/null || true
  say "${G}✔${X} „Flexano“ liegt in deinem Programme-Ordner (Launchpad / Finder → Programme)"
else
# Symbol als App-Symbol installieren. Mit einem Dateipfad zeichnet der
# Desktop (z. B. Nemo) das Bild wie ein Vorschaubild mit weißen Ecken.
ICON="flexano"
for s in 64 192 512; do
  d="$HOME/.local/share/icons/hicolor/${s}x${s}/apps"; mkdir -p "$d"
  cp "$DIR/flexano/web/brand/flexano-$s.png" "$d/flexano.png"
done
gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
DESK=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
mkdir -p "$HOME/.local/share/applications"
for f in "$HOME/.local/share/applications/flexano.desktop" "$DESK/Flexano.desktop"; do
  [ -d "$(dirname "$f")" ] || continue
  cat > "$f" <<D
[Desktop Entry]
Type=Application
Name=Flexano
GenericName=KI-Assistent
Comment=Flexano starten und als Programm öffnen
Exec=$HOME/.local/bin/flexano start
Icon=$ICON
Terminal=false
StartupWMClass=Flexano
Categories=Utility;
Keywords=KI;AI;Assistent;Agent;
Actions=browser;stop;setup;

[Desktop Action browser]
Name=Im Browser öffnen
Exec=$HOME/.local/bin/flexano open

[Desktop Action stop]
Name=Flexano beenden
Exec=$HOME/.local/bin/flexano stop

[Desktop Action setup]
Name=Einrichtung
Exec=x-terminal-emulator -e $HOME/.local/bin/flexano setup
D
  chmod +x "$f"
  gio set "$f" metadata::trusted true 2>/dev/null || true
done
say "${G}✔${X} Symbol „Flexano“ im Startmenü und auf dem Schreibtisch"
fi

# 5) Kurz prüfen
.venv/bin/python -m flexano doctor >/dev/null 2>&1 || true
echo
say "${B}Fertig!${X} So geht's weiter:"
say "  • ${B}Doppelklick auf „Flexano“${X} (Schreibtisch oder Startmenü) – öffnet Flexano als eigenes Programm-Fenster"
say "  • Einrichten (KI-Anbieter, Telegram …): ${B}flexano setup${X} – oder einfach im Dashboard, der Assistent führt dich"
say "  • Alle Befehle: ${B}flexano hilfe${X}"
[ -n "$NEWPATH" ] && say "  ${Y}!${X} In neuen Terminal-Fenstern geht „flexano“ sofort, in diesem erst nach:  source $RC"
echo
if [ -t 0 ] && [ ! -f "$HOME/.flexano/settings.json" ]; then
  printf "  Jetzt einrichten? (J/n) "; read -r a
  case "$a" in n|N|nein) ;; *) exec "$HOME/.local/bin/flexano" setup ;; esac
fi
