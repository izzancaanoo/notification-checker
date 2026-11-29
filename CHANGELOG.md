# Cambios

## 1.0.1

- Versión para Windows: `NotificationChecker-windows.exe`, sin instalación. Los tokens se
  guardan en el Administrador de credenciales de Windows y la app se actualiza sola.
- La animación de bienvenida dice cuántas notificaciones nuevas tienes desde tu última visita,
  con un desglose por tipo («2 comentarios · 1 mención»). La intro espera hasta 10 s al
  recuento; si alguna red tarda más, el aviso aparece después como mensaje.
- Facebook (perfil y grupos) se actualiza unos 3 segundos más rápido: ya no espera un tiempo
  fijo a que cargue la página, sino a que aparezcan las notificaciones.
- Notificaciones con texto claro e igual para todas las redes: un titular que dice qué ha
  pasado («Nuevo comentario en tu foto», «Te han etiquetado en una foto»), debajo quién y
  en qué grupo, y el texto citado aparte, sin los restos de la interfaz de Facebook.
- Modo claro y oscuro: selector «Sistema / Claro / Oscuro» en la barra lateral. «Sistema»
  sigue el tema del escritorio y cambia solo cuando lo cambias en tu escritorio. La elección
  se guarda y se aplica al momento, sin reiniciar.
- Actualizaciones automáticas: al abrir la app busca si hay una versión nueva en GitHub y
  avisa con las novedades. Permite descargarla e instalarla (con verificación SHA-256),
  tras lo cual la app se reinicia sola, o saltar esa versión. También se puede buscar a mano
  desde «Buscar actualizaciones», en la barra lateral.
  - Paquete de Arch: se instala el `.pkg.tar.zst` de la release con `pkexec pacman -U`.
  - pipx: se instala el `.whl` de la release.
  - Windows: se reemplaza el `.exe` por el nuevo.
- Notificaciones clasificadas por categorías:
  Mensajes directos, Comentarios en tus publicaciones, Respuestas a comentarios,
  Menciones y etiquetas, Me gusta y reacciones, Seguidores y amistades, Compartidos,
  Grupos, Eventos y cumpleaños, Tu actividad y Otras.
- La vista «Notificaciones» abre con un resumen por categoría (las más recientes de cada una)
  y chips con el recuento para ver una categoría completa.
- La pantalla de inicio muestra una tarjeta por categoría con las notificaciones sin leer;
  al pulsarla se abre esa categoría.
- Las respuestas a comentarios tienen su propio tipo e icono (también las ya guardadas).
- Facebook (perfil y grupos): se detectan contenidos compartidos, eventos y cumpleaños,
  y «reaccionó a tu comentario» ya se clasifica como reacción y no como comentario.

## 1.0.0

Primera versión pública.

- Panel con las visitas de las últimas 24 h de Instagram, Facebook y TikTok.
- Lista unificada de notificaciones:
  - comentarios y respuestas, menciones, mensajes de la Página y mensajes directos de Instagram;
  - nuevos «me gusta», reacciones y seguidores.
- Notificaciones del perfil personal y los grupos de Facebook, mediante un navegador integrado.
- Importación del historial al conectar cada cuenta.
- Asistente paso a paso para crear las apps de desarrollador de Meta y TikTok, con comprobación automática de las claves.
- Tokens cifrados en el llavero del sistema (Secret Service).
- Animación de bienvenida, filtros, agrupación por día y fotos de perfil en las notificaciones.
- Paquete para Arch Linux (PKGBUILD) y wheel para pipx.
