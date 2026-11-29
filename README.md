<div align="center">

<img src="notification_checker/assets/icon.svg" width="96" alt="Icono de Notification Checker">

# Notification Checker

**Tus notificaciones y visitas de Instagram, Facebook y TikTok en una sola app de escritorio.**

Hecha en Python + Qt (PySide6) para Linux y Windows. Bonita, rápida y sin enviar tus datos a ningún servidor de terceros.

[Descargar v1.0.1](https://github.com/izzancaanoo/notification-checker/releases/latest) ·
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
- **Textos claros**: cada notificación dice qué ha pasado («Nuevo comentario en tu foto»), quién y dónde, en lugar de copiar la frase de Facebook o Instagram.
- **Resumen al abrir**: la animación de bienvenida te dice cuántas notificaciones nuevas tienes desde tu última visita.
- **Clasificadas por categorías**: mensajes directos, comentarios en tus publicaciones, respuestas, menciones y etiquetas, «me gusta» y reacciones, seguidores y amistades, compartidos, grupos, eventos y cumpleaños, tu actividad y otras. La pantalla de inicio muestra cuántas hay sin leer en cada una.
- **Modo claro y oscuro**: elige «Sistema», «Claro» u «Oscuro» abajo en la barra lateral.
- **Actualizaciones automáticas**: al abrir la app comprueba si hay una versión nueva en GitHub, te enseña las novedades y la descarga, la instala y reinicia la app con un clic (o te deja saltar esa versión).
- **Filtros** por red, «Perfil y grupos», categoría y «Solo sin leer». Dentro de cada categoría se agrupan por día.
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

### Windows

1. Descarga **`NotificationChecker-windows.exe`** de la [última versión](https://github.com/izzancaanoo/notification-checker/releases/latest).
2. Guárdalo en una carpeta tuya (por ejemplo, *Documentos*) y ábrelo. No necesita instalación.

Como el ejecutable no está firmado, Windows SmartScreen puede avisar la primera vez: pulsa **Más información › Ejecutar de todas formas**. La primera apertura tarda unos segundos más. Los tokens se guardan en el **Administrador de credenciales de Windows** y las actualizaciones se instalan solas desde la propia app.

### Arch Linux y derivadas (Manjaro, EndeavourOS…)

Con el paquete ya compilado de la release:

```bash
sudo pacman -U https://github.com/izzancaanoo/notification-checker/releases/download/v1.0.1/notification-checker-1.0.1-1-any.pkg.tar.zst
```

O compilándolo tú:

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
pipx install https://github.com/izzancaanoo/notification-checker/releases/download/v1.0.1/notification_checker-1.0.1-py3-none-any.whl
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
├── updater.py            busca e instala nuevas versiones desde GitHub
└── ui/                   ventana, vistas, asistente, animación y widgets
```

Para ver mensajes de depuración: `NC_DEBUG=1 notification-checker`.
Para que no busque actualizaciones al arrancar: `NC_NO_UPDATE_CHECK=1 notification-checker`.

**Publicar una versión:** sube la versión en `pyproject.toml`, `notification_checker/__init__.py` y `packaging/PKGBUILD`, ejecuta `packaging/release.sh` y adjunta los tres archivos de `dist/` a la release. Al publicarla, GitHub Actions compila el `.exe` de Windows y lo añade a la release (`.github/workflows/windows.yml`). La app instalada usa el `.pkg.tar.zst` (Arch), el `.whl` (pipx) o el `.exe` (Windows) para actualizarse sola.

## Licencia

[MIT](LICENSE). Este proyecto no está afiliado a Meta ni a TikTok. Instagram, Facebook y TikTok son marcas de sus respectivos propietarios.
