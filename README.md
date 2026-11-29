<div align="center">

<img src="notification_checker/assets/icon.svg" width="96" alt="Icono de Notification Checker">

# Notification Checker

**Tus notificaciones y visitas de Instagram, Facebook y TikTok en una sola app de escritorio.**

Hecha en Python + Qt (PySide6) para Linux. Bonita, rápida y sin enviar tus datos a ningún servidor de terceros.

[Descargar v1.0.0](https://github.com/izzancaanoo/notification-checker/releases/latest) ·
[Instalación](#instalación) ·
[Configuración](docs/CONFIGURAR_APPS.md)

<img src="docs/screenshots/bienvenida.png" width="820" alt="Pantalla de bienvenida">

</div>

## Qué hace

- **Bienvenida animada** con el nombre de tu cuenta.
- **Visitas de las últimas 24 h** de cada red, siempre visibles arriba a la derecha.
- **Todas tus notificaciones en una lista**:
  - comentarios y respuestas, menciones y etiquetas, mensajes de tu Página y mensajes directos de Instagram;
  - nuevos «me gusta», reacciones y seguidores;
  - las notificaciones de tu **perfil personal de Facebook y tus grupos**.
- **Historial completo**: al conectar una cuenta importa las notificaciones que ya tenías.
- **Filtros** por red, «Perfil y grupos» y «Solo sin leer». Las notificaciones se agrupan por día.
- **Asistente paso a paso** para conectar las cuentas: abre cada página, te dice qué pulsar y comprueba tus claves al momento.
- **Seguridad**: los tokens se guardan cifrados en el llavero del sistema (GNOME Keyring o KWallet), nunca en texto plano.
- Se actualiza sola cada 10 minutos. También puedes pulsar **F5**.

<p align="center">
  <img src="docs/screenshots/inicio.png" width="49%" alt="Inicio">
  <img src="docs/screenshots/notificaciones.png" width="49%" alt="Notificaciones">
</p>
<p align="center">
  <img src="docs/screenshots/cuentas.png" width="49%" alt="Cuentas">
  <img src="docs/screenshots/asistente.png" width="49%" alt="Asistente de configuración">
</p>

## Instalación

### Arch Linux y derivadas (Manjaro, EndeavourOS…)

```bash
sudo pacman -S --needed git base-devel
git clone https://github.com/izzancaanoo/notification-checker.git
cd notification-checker/packaging
makepkg -si
```

Esto instala las dependencias (`pyside6`, `qt6-webengine`, `python-keyring`). La app aparecerá en tu menú como **Notification Checker**. También puedes abrirla escribiendo `notification-checker` en una terminal.

Necesitas un **llavero** (Secret Service) para guardar los tokens. KDE ya trae KWallet. En otros escritorios:

```bash
sudo pacman -S gnome-keyring
```

### Otras distribuciones (con pipx)

```bash
pipx install https://github.com/izzancaanoo/notification-checker/releases/download/v1.0.0/notification_checker-1.0.0-py3-none-any.whl
notification-checker
```

pipx instala PySide6 desde PyPI. Para guardar los tokens necesitas `gnome-keyring` o `kwallet` instalados y en marcha.

### Desde el código fuente

```bash
git clone https://github.com/izzancaanoo/notification-checker.git
cd notification-checker
python -m venv .venv && . .venv/bin/activate
pip install .
notification-checker
```

## Configuración

Meta y TikTok solo dejan leer tus estadísticas a apps registradas. Por eso, **una sola vez**, tienes que crear tus propias apps de desarrollador. Son gratis y no necesitan revisión para usarlas con tus cuentas. El asistente de la app te guía paso a paso (unos 10 minutos en total):

1. Abre la app y ve a **Cuentas**.
2. Pulsa **Configurar y conectar** en *Facebook + Instagram* y sigue el asistente.
3. Haz lo mismo con *TikTok*.
4. Si quieres las notificaciones de tu **perfil personal y tus grupos de Facebook**, pulsa **Iniciar sesión en Facebook** en esa tarjeta. No hace falta crear ninguna app.

¿Prefieres leerlo todo antes? Tienes la guía completa en **[docs/CONFIGURAR_APPS.md](docs/CONFIGURAR_APPS.md)**.

### Requisitos de las cuentas
- **Instagram**: cuenta profesional (Empresa o Creador) vinculada a una Página de Facebook.
- **Facebook**: una Página que administres.
- **TikTok**: cualquier cuenta. La app usa el modo *Sandbox*, así que no necesitas verificar URLs ni pasar revisión.

## Qué datos muestra cada red

| Red | Visitas 24 h | Notificaciones |
|---|---|---|
| **Instagram** | Visitas al perfil | Comentarios y respuestas, menciones, mensajes directos, nuevos «me gusta» y seguidores |
| **Facebook (Página)** | Visitas a la Página | Comentarios y respuestas, mensajes de Messenger, reacciones y seguidores |
| **Facebook (perfil y grupos)** | — | Las mismas notificaciones que ves en facebook.com: comentarios, respuestas y menciones en grupos… |
| **TikTok** | Visualizaciones de tus vídeos en 24 h | Nuevos seguidores, comentarios y «me gusta» |

Algunas limitaciones vienen de las propias APIs:
- **«Me gusta» y seguidores**: las APIs solo dan totales. La app avisa de cuántos nuevos hay, pero no de quién.
- **TikTok**: no ofrece visitas al perfil ni el texto de los comentarios. Las visualizaciones de vídeos antiguos se completan tras 24 h de uso.
- **Facebook personal**: Meta no tiene API para perfiles personales ni para grupos. Por eso la app lee tu página de notificaciones con tu sesión, en un navegador integrado. Es uso personal y con poca frecuencia (cada 10 minutos), pero ten en cuenta que las normas de Facebook no permiten la lectura automatizada. Úsalo bajo tu responsabilidad.

## Privacidad y seguridad

- Los datos solo viajan entre tu equipo y los servidores oficiales de Meta y TikTok. No hay servidores intermedios.
- **App Secret, Client Secret y tokens** se guardan en el llavero del sistema (Secret Service). Si no hay un llavero seguro, la app se niega a guardarlos.
- La caché (perfiles, cifras, notificaciones) y la sesión de Facebook personal se guardan en `~/.local/share/notification-checker`, con permisos solo para tu usuario.
- **Desconectar** borra los tokens y revoca el acceso en Meta y TikTok.

## Para desarrolladores

```
notification_checker/
├── __main__.py           arranque, fuente y tema
├── storage.py            llavero (secretos) + estado JSON privado
├── oauth.py              servidor de callback en 127.0.0.1 + PKCE
├── providers/meta.py     Facebook + Instagram (Graph API v25)
├── providers/tiktok.py   TikTok (Login Kit Desktop)
├── facebook_web.py       notificaciones del perfil personal (QtWebEngine)
└── ui/                   ventana, vistas, asistente, animación y widgets
```

Para ver mensajes de depuración: `NC_DEBUG=1 notification-checker`.

## Licencia

[MIT](LICENSE). Este proyecto no está afiliado a Meta ni a TikTok. Instagram, Facebook y TikTok son marcas de sus respectivos propietarios.
