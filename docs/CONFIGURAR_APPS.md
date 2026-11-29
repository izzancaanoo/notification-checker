# Guía: crear las apps de desarrollador (Meta y TikTok)

> **Lo más cómodo es seguir el asistente de la app** (Cuentas › *Configurar y conectar*): abre cada
> página, te dice qué pulsar y comprueba tus claves. Esta guía explica lo mismo con más detalle.

Necesitas **dos apps de desarrollador**:

| App | Cubre | Qué pegas en Notification Checker |
|---|---|---|
| App de **Meta** | Facebook (Página) **e** Instagram (cuenta profesional) | App ID, App Secret y, opcionalmente, Configuration ID |
| App de **TikTok** | TikTok | Client key y Client secret |

Para las notificaciones de tu **perfil personal y tus grupos de Facebook** no hace falta ninguna app: ver el [apartado 3](#3-facebook-personal-perfil-y-grupos).

Las dos apps se quedan en **modo desarrollo / sandbox**. Para usarlas con **tus propias cuentas** no hace falta pasar la revisión de Meta ni la de TikTok.

> Las consolas de Meta y TikTok cambian de diseño a menudo. Si un botón no se llama exactamente así, busca la opción equivalente: los conceptos (redirect URI, permisos/scopes, claves) no cambian.

---

## 0. Requisitos previos

1. **Instagram**: la cuenta tiene que ser **profesional** (Empresa o Creador).
   En la app de Instagram: *Configuración › Tipo de cuenta y herramientas › Cambiar a cuenta profesional*.
2. **Facebook**: necesitas una **Página** (no un perfil personal) de la que seas administrador.
3. **Vincula Instagram con la Página**. En Facebook, entra en la Página y ve a
   *Configuración › Cuentas vinculadas › Instagram › Conectar*. También puedes hacerlo desde Meta Business Suite.
   Sin este paso la app solo verá Facebook.
4. **TikTok**: cualquier cuenta sirve. Una cuenta Business o Creator da más datos.
5. En Arch, un **llavero** para guardar los tokens: `gnome-keyring` (GNOME/Hyprland/Sway…) o `kwallet` (KDE).

---

## 1. App de Meta (Facebook + Instagram)

### 1.1 Registrarte como desarrollador
1. Entra en **https://developers.facebook.com** con tu cuenta de Facebook (la que administra la Página).
2. Pulsa **Empezar / Get Started**, acepta los términos y verifica tu teléfono o correo.

### 1.2 Crear la app
1. Ve a **Mis apps › Crear app**.
2. Escribe un nombre (por ejemplo `Notification Checker personal`) y tu correo de contacto.
3. En **Caso de uso**, elige **«Otro»** y después el tipo de app **«Empresa» (Business)**.
   Si el asistente te muestra casos de uso concretos, puedes marcar también
   *«Administrar todo en tu Página»* y *«Administrar mensajes y contenido en Instagram»*.
4. Si te pide un **portfolio comercial (Business Manager)**, puedes elegir el tuyo o seguir sin él.
5. Pulsa **Crear app** y confirma tu contraseña.

### 1.3 Copiar App ID y App Secret
1. Dentro de la app, ve a **Configuración de la app › Básica**.
2. Copia el **Identificador de la app (App ID)**.
3. En **Clave secreta de la app (App Secret)**, pulsa *Mostrar*, introduce tu contraseña y cópiala.
   Trátala como una contraseña: no la compartas ni la subas a Git.
4. En esa misma página, rellena **URL de la política de privacidad** si te la pide. Para uso personal vale cualquier URL tuya, por ejemplo un gist o una página de GitHub.

### 1.4 Añadir el inicio de sesión con Facebook
1. En el panel izquierdo, pulsa **Añadir producto** (o *Casos de uso › Personalizar*).
2. Añade **«Inicio de sesión con Facebook para empresas»** (*Facebook Login for Business*).
   En apps antiguas se llama simplemente **«Inicio de sesión con Facebook»**.
3. Ve a ese producto, **Configuración**, y asegúrate de que estén activados:
   - **Inicio de sesión de OAuth del cliente**: Sí
   - **Inicio de sesión de OAuth web**: Sí
4. En **URI de redireccionamiento de OAuth válidos**, añade exactamente:
   ```
   http://localhost:8765/meta/callback/
   ```
   Mientras la app esté en **modo desarrollo**, Meta acepta `localhost`. Si la consola rechaza `http://`, déjalo vacío: las redirecciones a localhost se permiten automáticamente en desarrollo.
5. Guarda los cambios.

### 1.5 Permisos
La app pide estos permisos al conectar:

```
public_profile, pages_show_list, pages_read_engagement, pages_read_user_content,
read_insights, pages_messaging, business_management,
instagram_basic, instagram_manage_comments, instagram_manage_insights,
instagram_manage_messages
```

Para los **mensajes directos de Instagram**, además, en la app de Instagram activa
*Configuración › Mensajes y respuestas a historias › Controles de mensajes › Herramientas conectadas ›
Permitir acceso a los mensajes*.

En **modo desarrollo** todos funcionan para las personas que tienen un **rol** en la app (tú eres administrador), así que **no necesitas App Review**.

**Tienes que añadirlos a tu app**, o al conectar verás «Invalid Scopes»:
1. Ve a **Casos de uso** y añade **«Administrar todo en tu Página»** y **«Administrar mensajes y contenido en Instagram»** (con inicio de sesión de Facebook).
2. En cada uno pulsa **Personalizar** y, en **Permisos**, pulsa **Añadir** junto a cada permiso de la lista. Deben quedar como **«Listo para prueba»**.

Si añades un permiso después de haber conectado, **vuelve a conectar** desde la app para que el token lo incluya. Si falta alguno, la app te lo dice.

### 1.6 (Opcional) Crear una «Configuración» de Facebook Login for Business
Algunas apps de tipo Empresa **ignoran el parámetro `scope`** y exigen una configuración:

1. **Facebook Login for Business › Configuraciones › Crear configuración**.
2. Nombre: `Notification Checker`. Variante: **General**. Tipo de token: **Token de acceso de usuario**.
3. Activos: tus **Páginas** y tu **cuenta de Instagram**.
4. Permisos: marca los de la lista del paso 1.5.
5. Al terminar, copia el **ID de configuración** y pégalo en el campo *Configuration ID* de la app.

Si el inicio de sesión funciona sin él, puedes dejar el campo vacío.

### 1.7 Conectar en Notification Checker
1. Abre la app, ve a **Cuentas** y pulsa **Configurar y conectar** en *Facebook + Instagram*.
2. En el asistente, pega **App ID** y **App Secret** (se comprueban solos). Si creaste un **Configuration ID**, pégalo en el último paso.
3. Pulsa **Conectar con Facebook**. Se abre el navegador:
   - inicia sesión,
   - selecciona **tu Página** y **tu cuenta de Instagram**,
   - acepta los permisos.
4. Verás «¡Listo!» en el navegador. Vuelve a la app.
   Si administras varias Páginas, la app te pregunta cuál usar.

Esto es lo que hace la app por dentro:
`code` → token de usuario corto → **token de larga duración (60 días)** → **token de Página** (no caduca mientras no cambies la contraseña ni revoques el acceso). Solo se guarda en el llavero.

---

## 2. App de TikTok

### 2.1 Cuenta de desarrollador
1. Entra en **https://developers.tiktok.com** e inicia sesión con tu cuenta de TikTok, o con un correo.
2. Si te lo pide, crea una **organización** o usa tu cuenta individual.

### 2.2 Crear la app
1. Ve a **Manage apps › Connect an app** (o *Create app*).
2. Rellena:
   - **App icon** (1024×1024) y **App name**
   - **Category**: *Utilities* o *Business*
   - **Description**: «Panel personal para ver estadísticas de mi cuenta»
   - **Platforms**: marca **Desktop**.
   - **No rellenes las URLs de Terms of Service / Privacy Policy de Production**: TikTok exige que estén
     *verificadas* (que la web sea tuya; un enlace a tiktok.com da «This URL is not verified»).
     En el **Sandbox** (paso 2.5) no hace falta, así que puedes saltarte el formulario de Production
     y crear el sandbox directamente.

### 2.3 Añadir productos y scopes
1. En **Add products**, añade solo **Login Kit**. La antigua «Display API» ya no aparece como producto;
   sus permisos se piden desde Login Kit.
2. En la sección **Scopes** (menú lateral o dentro de Login Kit), pulsa *Add scopes* y asegúrate de tener:
   ```
   user.info.basic, user.info.profile, user.info.stats, video.list
   ```
   Si alguno no aparece, pulsa *Add scopes*.

### 2.4 Redirect URI (Login Kit › Desktop)
En **Login Kit › Redirect URI › Desktop**, añade:
```
http://localhost:8766/tiktok/callback/
```
TikTok solo permite `localhost` o `127.0.0.1` con puerto en apps de escritorio. La app usa PKCE con el reto en hexadecimal, como exige TikTok Desktop.

### 2.5 Sandbox: usarla sin revisión
1. Arriba en la página de la app, cambia de **Production** a **Sandbox** y crea un sandbox.
2. En el sandbox, ve a **Target Users › Add account** y añade **tu cuenta de TikTok**.
   Acepta la invitación desde la app de TikTok si te la pide.
3. Repite los pasos 2.3 y 2.4 dentro del sandbox: tiene su propia configuración.
4. Copia el **Client key** y el **Client secret** del **sandbox**.

Si prefieres la versión de producción, pulsa **Submit for review**. TikTok revisa la app en unos días.

### 2.6 Conectar en Notification Checker
1. En **Cuentas**, pega el **Client key** y el **Client secret**.
2. Pulsa **Conectar con TikTok** y autoriza en el navegador.
3. El token de acceso dura 24 h. La app lo renueva sola con el *refresh token*, que dura 365 días.

### 2.7 Limitaciones de TikTok (importante)
La API pública de TikTok (Display API) **no ofrece visitas al perfil ni la bandeja de notificaciones**. Por eso la app hace esto:

- **Visitas 24 h (≈)**: suma las **visualizaciones de vídeos ganadas en las últimas 24 h**. Las calcula comparando instantáneas horarias que guarda en local. Necesita unas horas de histórico, así que el primer día verás «Calculando» o una cifra parcial.
- **Notificaciones**: la app **detecta actividad** entre actualizaciones: nuevos seguidores, nuevos comentarios en cada vídeo y «me gusta» ganados. No puede mostrar el texto de los comentarios.

Si tienes una cuenta **TikTok Business** y quieres datos oficiales (`profile_views` diarios, texto de comentarios), hace falta la **TikTok API for Business** (business-api.tiktok.com). Usa otra app y otro flujo; se puede añadir como proveedor más adelante.

---

## 3. Facebook personal (perfil y grupos)

Las notificaciones de tu **perfil personal** (comentarios, respuestas y menciones en grupos, etc.)
**no están en ninguna API de Meta**: se cerraron para perfiles personales en 2018 y la API de Grupos
se retiró en 2024. Por eso la app las lee de *facebook.com/notifications* con tu sesión, en un navegador
integrado que no se ve:

1. En **Cuentas**, pulsa **Iniciar sesión en Facebook** en la tarjeta *Facebook personal · perfil y grupos*.
2. Inicia sesión con tu perfil personal. La ventana se cierra sola al detectar la sesión.
3. La primera vez importa tus notificaciones; después, se actualizan cada 10 minutos.

- La sesión se guarda solo en tu equipo (`~/.local/share/notification-checker/web`). **Desconectar** la borra.
- Las normas de Facebook no permiten la lectura automatizada. La app lo hace solo para ti y con poca
  frecuencia, pero úsalo bajo tu responsabilidad.
- Si Facebook cambia el diseño de su web y dejan de aparecer, la app te avisará.

---

## 4. Seguridad de los tokens

- **App Secret, Client secret y todos los tokens** se guardan con `keyring` en el **Secret Service** del sistema: GNOME Keyring o KWallet, cifrado con tu sesión.
  Si no hay un llavero seguro, la app **se niega** a guardarlos. No hay *fallback* a texto plano.
- En disco (`~/.local/share/notification-checker/`, carpeta `0700`, ficheros `0600`) solo queda **caché no secreta**: perfiles, cifras, notificaciones y avatares.
- El servidor OAuth local escucha **solo en 127.0.0.1**, comprueba el parámetro `state` contra CSRF y se cierra al recibir la respuesta.
- **Desconectar** borra los tokens del llavero y **revoca** el acceso en Meta y TikTok.
- Para borrar también el App ID y los secretos, abre **Seahorse** (GNOME) o **KWalletManager** (KDE) y elimina las entradas `notification-checker`, o ejecuta:
  ```bash
  python -c "import keyring; [keyring.delete_password('notification-checker', k) for k in ('meta','tiktok')]"
  ```

---

## 5. Problemas frecuentes

| Síntoma | Solución |
|---|---|
| «URL bloqueada» / «redirect_uri no coincide» (Meta) | Revisa el paso 1.4: la URI debe ser exactamente `http://localhost:8765/meta/callback/`, con la barra final. |
| «No se encontró ninguna Página» | No marcaste la Página al dar permisos. Desconecta, vuelve a conectar y selecciónala. O falta `pages_show_list`. |
| Solo aparece Facebook | La cuenta de IG no es profesional o no está vinculada a esa Página (paso 0.3). |
| Instagram/Facebook «Sin datos» de visitas | Meta tarda hasta 48 h en procesar insights, y algunas métricas requieren un mínimo de actividad. Pasa el ratón sobre la cifra para ver qué métrica se usó o qué error dio. |
| `Invalid Scopes: …` (Meta) | Los permisos que nombra el mensaje no están añadidos en la app. Ve a **Casos de uso**, añade «Administrar todo en tu Página» y «Administrar mensajes y contenido en Instagram», y en cada uno ve a **Personalizar › Permisos › Añadir** con los permisos del mensaje. Si aun así falla, usa el paso 1.6 (Configuration ID). |
| `redirect_uri` o `client_key` inválido (TikTok) | ¿Estás usando las claves del **sandbox** con la URI registrada **en el sandbox**? ¿Tu cuenta está en *Target Users*? |
| `scope_not_authorized` (TikTok) | Añade los 4 scopes del paso 2.3 y vuelve a conectar. |
| «No se pudo abrir el puerto local» | Otra instancia está esperando autorización. Ciérrala o cancela. |
| «Llavero no disponible» | `sudo pacman -S gnome-keyring` (o `kwallet`), asegúrate de que se inicia con tu sesión y vuelve a abrir la app. |
| «La sesión de Meta ha caducado» | Ocurre si cambias la contraseña de Facebook o revocas el acceso. Pulsa **Volver a conectar** en Cuentas. |
| No salen las notificaciones de mis grupos | Esas llegan a tu perfil personal: inicia sesión en la tarjeta **Facebook personal · perfil y grupos** (apartado 3). |

Para ver más detalle en la terminal: `NC_DEBUG=1 notification-checker`.
