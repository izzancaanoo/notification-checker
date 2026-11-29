"""Contenido de los asistentes de Meta y TikTok."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLineEdit, QVBoxLayout

from ..providers import meta as meta_mod
from ..providers import tiktok as tiktok_mod
from .theme import C
from .widgets import label
from .wizard import ChecklistStep, ConnectStep, KeysStep, Step, button


class MetaConnectStep(ConnectStep):
    def __init__(self) -> None:
        super().__init__("¡Último paso! Conecta tus cuentas", "Conectar", "Conectar con Facebook")
        self.text("Se abrirá Facebook en tu navegador. Inicia sesión y, cuando te lo pregunte, "
                  "<b>marca tu Página y tu cuenta de Instagram</b> y acepta los permisos.")
        self.place_button()
        self.text("Si el navegador muestra <b>«URL bloqueada»</b>, revisa la URI del paso "
                  "«Inicio de sesión». Si muestra <b>«Invalid Scopes»</b>, añade en el paso "
                  "«Permisos» los que nombre el mensaje y vuelve a pulsar el botón.", "small")

        toggle = button("¿Sigue saliendo «Invalid Scopes» tras añadir los permisos?", "link")
        self.lay.addWidget(toggle, 0, Qt.AlignLeft)
        self.scopes_box = QFrame(objectName="card")
        v = QVBoxLayout(self.scopes_box)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        hint = label(
            "Algunas apps de tipo Empresa piden una <b>configuración</b>. En el panel de tu app ve a "
            "<b>Inicio de sesión con Facebook para empresas › Configuraciones › Crear</b>: tipo "
            "<i>Token de acceso de usuario</i>, marca tu Página, tu Instagram y todos los permisos que "
            "aparezcan de Páginas, Instagram e Insights. Pega aquí su <b>ID</b> y vuelve a conectar.",
            "muted", wrap=True)
        hint.setTextFormat(Qt.RichText)
        v.addWidget(hint)
        self.config = QLineEdit()
        self.config.setPlaceholderText("ID de configuración")
        v.addWidget(self.config)
        self.scopes_box.hide()
        toggle.clicked.connect(lambda: self.scopes_box.setVisible(not self.scopes_box.isVisible()))
        self.lay.addWidget(self.scopes_box)
        self.finish()

    def config_id(self) -> str:
        return self.config.text().strip()

    def show_error(self, text: str) -> None:
        super().show_error(text)
        if "scope" in text.lower() or "permiso" in text.lower():
            self.scopes_box.show()


def build_meta_steps(runner, verify: Callable[[dict], str], on_verified: Callable[[dict], None],
                     app_id: Callable[[], str]) -> tuple[list[Step], KeysStep, MetaConnectStep]:
    s1 = ChecklistStep("Antes de empezar", "Requisitos", [
        "Tu cuenta de <b>Instagram es profesional</b> (Empresa o Creador). En Instagram: "
        "<i>Configuración › Tipo de cuenta y herramientas › Cambiar a cuenta profesional</i>.",
        "Tienes una <b>Página de Facebook</b> que administras. "
        "<a href='https://www.facebook.com/pages/?category=your_pages' style='color:" + C["link"] + "'>Ver mis Páginas</a>",
        "Tu Instagram está <b>vinculado a esa Página</b>: en la Página, "
        "<i>Configuración › Cuentas vinculadas › Instagram › Conectar</i>.",
    ], "Lo tengo todo listo")
    s1.text("¿Por qué hay que crear una app? Meta solo deja leer tus estadísticas a apps registradas. "
            "La creas tú, para ti, y no necesita revisión: tarda unos 5 minutos.", "small")
    s1.finish()

    s2 = Step("Crea tu app en Meta", "Crear la app")
    s2.text("Se abrirá <b>Meta for Developers</b>. Si es tu primera vez, te pedirá registrarte como "
            "desarrollador (solo verificar tu correo o teléfono).")
    s2.open_button("Abrir Meta for Developers", "https://developers.facebook.com/apps/creation/")
    s2.instructions([
        "Escribe un nombre, por ejemplo <b>Notification Checker</b>, y tu correo.",
        "En <b>Caso de uso</b> elige <b>«Otro»</b> y pulsa <i>Siguiente</i>.",
        "Como tipo de app elige <b>«Empresa»</b> (Business).",
        "Pulsa <b>Crear app</b> (te pedirá tu contraseña de Facebook).",
    ])
    s2.finish()

    s3 = KeysStep("Copia las claves de tu app", "Claves", [
        ("app_id", "App ID", "123456789012345", False),
        ("app_secret", "App Secret", "Clave secreta de la app", True),
    ], verify, runner, on_verified)
    s3.open_button("Abrir mis apps", "https://developers.facebook.com/apps/")
    s3.instructions([
        "Entra en tu app y ve a <b>Configuración de la app › Básica</b>.",
        "Copia el <b>Identificador de la app</b> y pégalo abajo.",
        "En <b>Clave secreta de la app</b> pulsa <i>Mostrar</i>, cópiala y pégala abajo.",
    ])
    s3.place_fields()
    s3.text("Se comprueban solas al pegarlas y se guardan cifradas en tu llavero.", "small")
    s3.finish()

    s4 = Step("Activa el inicio de sesión con Facebook", "Inicio de sesión")
    s4.open_button("Abrir el panel de mi app",
                   lambda: f"https://developers.facebook.com/apps/{app_id()}/dashboard/")
    s4.instructions([
        "En el menú lateral pulsa <b>Añadir producto</b> (o <b>Casos de uso › Personalizar</b>) y añade "
        "<b>«Inicio de sesión con Facebook para empresas»</b>.",
        "Entra en su <b>Configuración</b> y activa <b>Inicio de sesión de OAuth del cliente</b> y "
        "<b>Inicio de sesión de OAuth web</b>.",
        "En <b>URI de redireccionamiento de OAuth válidos</b> pega esta dirección y pulsa "
        "<b>Guardar cambios</b>:",
    ])
    s4.copy("URI de redireccionamiento", meta_mod.REDIRECT_URI)
    s4.text("Si no acepta «http://», déjalo vacío: mientras la app esté en modo desarrollo, "
            "Meta permite localhost automáticamente.", "small")
    s4.finish()

    s5 = Step("Añade los permisos", "Permisos")
    s5.text("Meta solo deja pedir los permisos que hayas activado en tu app. Si falta alguno, "
            "al conectar verás <b>«Invalid Scopes»</b>.")
    s5.open_button("Abrir los casos de uso de mi app",
                   lambda: f"https://developers.facebook.com/apps/{app_id()}/use_cases/")
    s5.instructions([
        "Pulsa <b>Añadir caso de uso</b> y añade <b>«Administrar todo en tu Página»</b> "
        "(si ya lo tienes, sáltate esto).",
        "Añade también <b>«Administrar mensajes y contenido en Instagram»</b>; si te deja elegir, "
        "la opción <b>con inicio de sesión de Facebook</b>.",
        "En cada caso de uso pulsa <b>Personalizar</b> y, en <b>Permisos</b>, pulsa <b>Añadir</b> "
        "junto a cada permiso de la lista de abajo que no esté ya añadido.",
    ])
    s5.copy("Permisos necesarios", ", ".join(meta_mod.SCOPES))
    s5.text("En modo desarrollo funcionan al momento para ti: no hace falta pedir la revisión de Meta.",
            "small")
    s5.finish()

    s6 = MetaConnectStep()
    return [s1, s2, s3, s4, s5, s6], s3, s6


def build_tiktok_steps(runner, verify: Callable[[dict], str],
                       on_verified: Callable[[dict], None]) -> tuple[list[Step], KeysStep, ConnectStep]:
    s1 = Step("Crea tu app en TikTok", "Crear la app")
    s1.text("TikTok solo deja leer tus datos a apps registradas. La creas tú, para ti; "
            "con el modo Sandbox no hace falta esperar ninguna revisión.")
    s1.open_button("Abrir TikTok for Developers", "https://developers.tiktok.com/apps/")
    s1.instructions([
        "Inicia sesión con tu cuenta de TikTok y pulsa <b>Connect an app</b> (o <b>Create app</b>). "
        "Ponle un nombre y créala.",
        "<b>No rellenes el formulario de Production</b>: pide URLs de términos y privacidad "
        "<i>verificadas</i> (de una web tuya) y no lo necesitas.",
        "Arriba, cambia el selector de <b>Production</b> a <b>Sandbox</b> y pulsa <b>Create Sandbox</b>.",
        "Si el sandbox te pide datos básicos (icono, categoría, descripción), rellénalos; "
        "puedes pegar la descripción de abajo. En <b>Platforms</b> marca <b>Desktop</b>.",
    ])
    s1.copy("Descripción", "Panel personal para ver las estadísticas y la actividad de mi cuenta.")
    s1.text("En el Sandbox no hace falta verificar URLs ni pasar la revisión de TikTok.", "small")
    s1.finish()

    s2 = Step("Añade Login Kit y los permisos (en el Sandbox)", "Productos")
    s2.instructions([
        "Comprueba que arriba pone <b>Sandbox</b>.",
        "Pulsa <b>Add products</b>, añade solo <b>Login Kit</b> y pulsa <b>Done</b> "
        "(la antigua «Display API» ya no aparece: sus permisos están dentro de Login Kit).",
        "Ve a la sección <b>Scopes</b> (en el menú lateral o dentro de Login Kit), pulsa "
        "<b>Add scopes</b> y añade los permisos de abajo que falten.",
        "En <b>Login Kit › Redirect URI › Desktop</b> pega la dirección de abajo.",
    ])
    s2.copy("Permisos", tiktok_mod.SCOPES.replace(",", ", "))
    s2.copy("Redirect URI (Desktop)", tiktok_mod.REDIRECT_URI)
    s2.finish()

    s3 = Step("Añade tu cuenta como usuario de prueba", "Tu cuenta")
    s3.instructions([
        "En el Sandbox, ve a <b>Target Users</b> y pulsa <b>Add account</b>.",
        "Inicia sesión con tu cuenta de TikTok (la que quieres ver en la app) y acepta "
        "la invitación si te llega.",
    ])
    s3.text("Solo las cuentas añadidas aquí pueden conectarse a una app en Sandbox.", "small")
    s3.finish()

    s4 = KeysStep("Copia las claves del Sandbox", "Claves", [
        ("client_key", "Client key", "aw1b2c3d4e5f…", False),
        ("client_secret", "Client secret", "Client secret", True),
    ], verify, runner, on_verified)
    s4.instructions(["En la página del <b>sandbox</b> copia el <b>Client key</b> y el "
                     "<b>Client secret</b> y pégalos abajo."])
    s4.place_fields()
    s4.text("Se comprueban solas al pegarlas y se guardan cifradas en tu llavero.", "small")
    s4.finish()

    s5 = ConnectStep("¡Último paso! Conecta TikTok", "Conectar", "Conectar con TikTok")
    s5.text("Se abrirá TikTok en tu navegador. Inicia sesión y pulsa <b>Autorizar</b>.")
    s5.place_button()
    s5.finish()
    return [s1, s2, s3, s4, s5], s4, s5
