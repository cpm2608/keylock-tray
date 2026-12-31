Name:           keylock-tray
Version:        1.2.1
Release:        1%{?dist}
Summary:        Bloqueador completo de teclado con icono en la bandeja del sistema
License:        MIT
URL:            https://github.com/cpm2608/keylock-tray
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       gtk3
Requires:       systemd
Recommends:     gnome-shell-extension-appindicator

%description
KeyLock bloquea el teclado por completo mediante EVIOCGRAB (compatible con
Wayland y X11, tanto en GNOME como en KDE Plasma) manteniendo el ratón activo.
El icono de la bandeja cambia entre rojo (bloqueado) y verde (desbloqueado)
y permite bloquear o desbloquear con un solo clic. Ideal para evitar toques
accidentales cuando hay niños cerca.

%prep
%setup -q

%build
# Python puro, no requiere compilación.

%install
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/keylock/keylock
mkdir -p %{buildroot}/usr/share/keylock/icons
mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/apps
mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/status
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/etc/xdg/autostart
mkdir -p %{buildroot}/usr/lib/systemd/system

install -m 0644 keylock/*.py %{buildroot}/usr/share/keylock/keylock/
install -m 0755 bin/keylock %{buildroot}/usr/bin/keylock
install -m 0755 bin/keylockd %{buildroot}/usr/bin/keylockd

install -m 0644 data/icons/keylock.svg %{buildroot}/usr/share/keylock/icons/
install -m 0644 data/icons/keylock-locked.svg %{buildroot}/usr/share/keylock/icons/
install -m 0644 data/icons/keylock-unlocked.svg %{buildroot}/usr/share/keylock/icons/
install -m 0644 data/icons/keylock.svg %{buildroot}/usr/share/icons/hicolor/scalable/apps/
install -m 0644 data/icons/keylock-locked.svg %{buildroot}/usr/share/icons/hicolor/scalable/status/
install -m 0644 data/icons/keylock-unlocked.svg %{buildroot}/usr/share/icons/hicolor/scalable/status/

install -m 0644 data/keylock.desktop %{buildroot}/usr/share/applications/keylock.desktop
install -m 0644 data/keylock-autostart.desktop %{buildroot}/etc/xdg/autostart/keylock-autostart.desktop
install -m 0644 data/keylock.service %{buildroot}/usr/lib/systemd/system/keylock.service

%post
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    systemctl daemon-reload >/dev/null 2>&1 || :
    if [ $1 -eq 1 ]; then
        systemctl enable --now keylock.service >/dev/null 2>&1 || :
    else
        systemctl try-restart keylock.service >/dev/null 2>&1 || :
    fi
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor >/dev/null 2>&1 || :
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || :
fi

%preun
if [ $1 -eq 0 ]; then
    if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
        systemctl disable --now keylock.service >/dev/null 2>&1 || :
    fi
fi

%postun
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    systemctl daemon-reload >/dev/null 2>&1 || :
fi

%files
%license LICENSE
%doc README.md
/usr/bin/keylock
/usr/bin/keylockd
/usr/share/keylock/
/usr/share/icons/hicolor/scalable/apps/keylock.svg
/usr/share/icons/hicolor/scalable/status/keylock-locked.svg
/usr/share/icons/hicolor/scalable/status/keylock-unlocked.svg
/usr/share/applications/keylock.desktop
%config(noreplace) /etc/xdg/autostart/keylock-autostart.desktop
/usr/lib/systemd/system/keylock.service

%changelog
* Wed Dec 30 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.2.1-1
- Reemplaza el ejecutable portable de Windows 11 por un instalador nativo Inno Setup (KeyLock-Setup-x64.exe).

* Wed Dec 30 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.2.0-1
- Añade versión nativa para Windows 11 (KeyLock-Windows-x64.exe) compilada vía GitHub Actions.

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.1.4-1
- Release de prueba para verificar actualización y reinicio automático.

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.1.3-1
- Reinicia automáticamente la aplicación al finalizar la instalación de una actualización.

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.1.2-1
- Evita que LayoutUpdated y AboutToShow cierren/reinicien el submenú "Bloquear con temporizador".

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.1.1-1
- Corrige la serialización de com.canonical.dbusmenu GetLayout para que el menú de clic derecho abra correctamente en GNOME y KDE.
- Añade la opción "Iniciar al arrancar el sistema" en Configuración.

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.1.0-1
- Nuevo menú de Configuración con "Actualización automática" y "Buscar actualizaciones" desde GitHub Releases.

* Fri Dec 25 2026 cpm2608 <179247908+cpm2608@users.noreply.github.com> - 1.0.0-1
- Primera versión estable con soporte para Ubuntu 26.04 y Fedora (GNOME y KDE).
