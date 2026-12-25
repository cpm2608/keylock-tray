#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.1.1"
PKG_NAME="keylock-tray"
ARCH="all"
STAGE_DIR="$(mktemp -d)"
OUT_DIR="${ROOT_DIR}/dist"

trap 'rm -rf "${STAGE_DIR}"' EXIT

mkdir -p "${OUT_DIR}"
chmod 0755 "${STAGE_DIR}"
mkdir -p "${STAGE_DIR}/DEBIAN"
mkdir -p "${STAGE_DIR}/usr/bin"
mkdir -p "${STAGE_DIR}/usr/share/keylock/keylock"
mkdir -p "${STAGE_DIR}/usr/share/keylock/icons"
mkdir -p "${STAGE_DIR}/usr/share/icons/hicolor/scalable/apps"
mkdir -p "${STAGE_DIR}/usr/share/icons/hicolor/scalable/status"
mkdir -p "${STAGE_DIR}/usr/share/applications"
mkdir -p "${STAGE_DIR}/etc/xdg/autostart"
mkdir -p "${STAGE_DIR}/usr/lib/systemd/system"

# Copiar código Python
install -m 0644 "${ROOT_DIR}"/keylock/*.py "${STAGE_DIR}/usr/share/keylock/keylock/"

# Copiar ejecutables
install -m 0755 "${ROOT_DIR}/bin/keylock" "${STAGE_DIR}/usr/bin/keylock"
install -m 0755 "${ROOT_DIR}/bin/keylockd" "${STAGE_DIR}/usr/bin/keylockd"

# Copiar iconos
install -m 0644 "${ROOT_DIR}/data/icons/keylock.svg" "${STAGE_DIR}/usr/share/keylock/icons/"
install -m 0644 "${ROOT_DIR}/data/icons/keylock-locked.svg" "${STAGE_DIR}/usr/share/keylock/icons/"
install -m 0644 "${ROOT_DIR}/data/icons/keylock-unlocked.svg" "${STAGE_DIR}/usr/share/keylock/icons/"
install -m 0644 "${ROOT_DIR}/data/icons/keylock.svg" "${STAGE_DIR}/usr/share/icons/hicolor/scalable/apps/"
install -m 0644 "${ROOT_DIR}/data/icons/keylock-locked.svg" "${STAGE_DIR}/usr/share/icons/hicolor/scalable/status/"
install -m 0644 "${ROOT_DIR}/data/icons/keylock-unlocked.svg" "${STAGE_DIR}/usr/share/icons/hicolor/scalable/status/"

# Copiar .desktop, autostart y servicio systemd
install -m 0644 "${ROOT_DIR}/data/keylock.desktop" "${STAGE_DIR}/usr/share/applications/keylock.desktop"
install -m 0644 "${ROOT_DIR}/data/keylock-autostart.desktop" "${STAGE_DIR}/etc/xdg/autostart/keylock-autostart.desktop"
install -m 0644 "${ROOT_DIR}/data/keylock.service" "${STAGE_DIR}/usr/lib/systemd/system/keylock.service"

# Control
cat > "${STAGE_DIR}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, systemd
Recommends: gnome-shell-extension-appindicator
Maintainer: cpm2608 <179247908+cpm2608@users.noreply.github.com>
Homepage: https://github.com/cpm2608/keylock-tray
Description: Bloqueador completo de teclado con icono en la bandeja del sistema
 KeyLock bloquea el teclado por completo mediante EVIOCGRAB (compatible con
 Wayland y X11, tanto en GNOME como en KDE Plasma) manteniendo el ratón activo.
 El icono de la bandeja cambia entre rojo (bloqueado) y verde (desbloqueado)
 y permite bloquear/desbloquear con un solo clic. Ideal cuando hay niños cerca.
EOF

# postinst
cat > "${STAGE_DIR}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
        systemctl daemon-reload || true
        systemctl enable --now keylock.service || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
fi
exit 0
EOF
chmod 0755 "${STAGE_DIR}/DEBIAN/postinst"

# prerm
cat > "${STAGE_DIR}/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "deconfigure" ]; then
    if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
        systemctl disable --now keylock.service || true
    fi
fi
exit 0
EOF
chmod 0755 "${STAGE_DIR}/DEBIAN/prerm"

# postrm
cat > "${STAGE_DIR}/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    systemctl daemon-reload || true
fi
exit 0
EOF
chmod 0755 "${STAGE_DIR}/DEBIAN/postrm"

# conffiles
cat > "${STAGE_DIR}/DEBIAN/conffiles" <<'EOF'
/etc/xdg/autostart/keylock-autostart.desktop
EOF

DEB_FILE="${OUT_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "${STAGE_DIR}" "${DEB_FILE}"
echo "Paquete DEB generado: ${DEB_FILE}"
