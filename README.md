# KeyLock (`keylock-tray`)

Bloqueador completo de teclado para **Linux (Ubuntu 26.04 y Fedora)** con icono en la bandeja del sistema (**GNOME y KDE Plasma**), pensado para cuando tienes a tu hijo cerca y no quieres que toque ninguna tecla por accidente.

## Características

- **Bloqueo total a nivel de kernel (`EVIOCGRAB`)**: funciona igual en **Wayland y X11**, bloqueando letras, números, `Super`, `Alt+Tab`, `Ctrl+Alt+Supr`, atajos y teclas multimedia.
- **El ratón/touchpad sigue funcionando**: puedes mover el cursor y hacer clic para desbloquear en cualquier momento.
- **Un solo clic en la bandeja del sistema**:
  - 🟢 **Icono verde (candado abierto)** → teclado desbloqueado.
  - 🔴 **Icono rojo (candado cerrado)** → teclado bloqueado.
- **Menú contextual (clic derecho)**:
  - Bloquear / Desbloquear teclado.
  - Temporizador automático (5, 15 o 30 minutos).
  - Ver teclados detectados.
  - Ventana de control flotante (también aparece automáticamente si el escritorio no tiene bandeja SNI activa).
  - **Configuración…**: interruptores de **Iniciar al arrancar el sistema** y **Actualización automática**, además del botón **Buscar actualizaciones** (con descarga e instalación directa del `.deb` o `.rpm` desde GitHub Releases).
  - Salir (desbloquea el teclado automáticamente antes de cerrar).
- **Sin contraseñas en cada clic**: incluye un servicio systemd ligero y restringido (`keylock.service`) que escucha en `/run/keylock/control.sock` y solo acepta los comandos fijos `lock`, `unlock`, `toggle`, `status` y `list` de usuarios locales (`UID >= 1000`).
- **Seguro por diseño**: si el servicio se detiene o la app se cierra, el kernel libera el bloqueo automáticamente.

## Instalación

Descarga el paquete correspondiente desde la sección [Releases](https://github.com/cpm2608/keylock-tray/releases):

### Ubuntu 26.04 (y Debian/derivados)

```bash
sudo apt install ./keylock-tray_1.1.2_all.deb
```

### Fedora (GNOME y KDE Plasma)

```bash
sudo dnf install ./keylock-tray-1.1.2-1.noarch.rpm
```

> **Nota para GNOME en Fedora:** si aún no tienes habilitados los iconos en la barra superior, instala la extensión `gnome-shell-extension-appindicator` (se incluye como recomendada en ambos paquetes) y actívala. En **Ubuntu 26.04** y **KDE Plasma** funciona directamente desde el primer momento.

## Uso

Al instalar el paquete, `keylock` se añade al inicio automático de sesión y al menú de aplicaciones. También puedes abrirlo manualmente ejecutando:

```bash
keylock
```

### Comandos CLI

```bash
keylock --lock               # Bloquea el teclado
keylock --lock --timeout 300 # Bloquea por 5 minutos
keylock --unlock             # Desbloquea el teclado
keylock --toggle             # Alterna bloqueado/desbloqueado
keylock --status             # Muestra el estado actual
keylock --list               # Lista los teclados detectados
keylock --window             # Abre también la ventana flotante
```

## Compilar paquetes `.deb` y `.rpm`

```bash
bash packaging/build-deb.sh
bash packaging/build-rpm.sh
```

Los paquetes se generan en `dist/`.

## Seguridad y permisos

`keylock.service` corre aislado con systemd (`NoNewPrivileges=true`, `ProtectSystem=strict`, `ProtectHome=true`, `PrivateTmp=true`, `PrivateNetwork=true`) y no ejecuta comandos externos. Solo abre dispositivos de teclado en `/dev/input/event*` para aplicar `EVIOCGRAB` mientras el usuario mantiene el bloqueo activo.

## Licencia

[MIT](LICENSE)
