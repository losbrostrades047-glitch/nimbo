# Nimbo Voice Assistant

[English](README.md) · **Español**

Asistente de voz para Windows y Android con una esfera animada. Gratis, de código abierto, sin anuncios ni cuentas.

![Nimbo en el PC](docs/pc-es.jpg)

| | |
|---|---|
| **PC** | Se despierta con dos palmadas o diciendo «Nimbo, despierta». Pone música en Spotify, controla el volumen, abre programas, lleva listas, alarmas y recordatorios, da el tiempo y las noticias, y lee tu correo y tu calendario si los conectas. |
| **Móvil** | Llamadas, WhatsApp, recordatorios, listas, tiempo y noticias. Funciona solo o conectado a tu PC. |
| **Idiomas** | Español e inglés completos. Francés, portugués, alemán e italiano en las pantallas y la conversación. |

<img src="docs/movil-es.jpg" width="240" alt="Nimbo en el móvil: conversación"> <img src="docs/movil-hoy-es.jpg" width="240" alt="Nimbo en el móvil: hoy">

## Instalar en Windows

### [⬇ Descargar Nimbo para Windows](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo-Setup-64bits.exe)

1. Abre el archivo descargado.
2. Elige tu idioma y pulsa **Siguiente** hasta el final.
3. Nimbo se abre solo y te pide tu nombre y tu ciudad.

Lleva todo lo necesario dentro: no hay que instalar Python ni nada más. Si falta Google Chrome, el instalador te ofrece ponerlo. Windows 10 u 11 de 64 bits, que es lo normal.

**¿Tu PC es de 32 bits?** Usa [la versión de 32 bits](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo-Setup-32bits.exe). Hace lo mismo, pero habla con las voces de Windows y Chrome y distingue algo peor las palmadas. Se mira en *Configuración, Sistema, Información, Tipo de sistema*.

> Si Windows dice que «protegió su PC», pulsa **Más información** y luego **Ejecutar de todas formas**. Sale porque el instalador no lleva una firma de pago.

## Instalar en Android

### [⬇ Descargar Nimbo para Android](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo.apk)

1. Abre el archivo en el móvil y permite instalarlo.
2. Elige tu idioma y pulsa **Usar en este móvil**.

Android 8 o posterior. Para usarlo junto con tu PC, mira [Conectar el móvil](#conectar-el-móvil-con-el-pc).

## Para hablar de cualquier tema

Las alarmas, listas, música, tiempo y noticias funcionan desde el principio. Para conversar de cualquier cosa hace falta una clave gratuita:

1. Créala en [Groq](https://console.groq.com/keys).
2. Pégala en Nimbo, en *Ajustes, General, Inteligencia* (en el móvil, en *Ajustes*).

También valen las de Google Gemini y OpenRouter. La clave se guarda cifrada.

## Qué puedes decirle

| | |
|---|---|
| Tiempo y avisos | «Pon un temporizador de diez minutos», «Despiértame a las 7:30», «Recuérdame mañana a las 5 de la tarde comprar pan» |
| Listas | «Apunta leche en la compra», «Lista de la compra» |
| Música (PC) | «Pon Queen en Spotify», «Pausa», «Siguiente canción», «Sube el volumen» |
| PC | «Abre Chrome», «¿Cómo va el equipo?», «Bloquea el PC» |
| Móvil | «Llama a mamá», «Manda un WhatsApp a Ana diciendo que voy», «Llévame a la estación», «Enciende la linterna» |
| Mundo | «¿Qué tiempo hace mañana?», «Noticias del espacio», «¿Cuánto es el 21 % de 80?» |

La lista completa está en [GUIA.md](GUIA.md).

## Cambiar de idioma

En *Ajustes*, **Idioma**, en el PC o en el móvil. El español y el inglés tienen voz propia (salvo en la versión de 32 bits). Los demás usan las voces de Windows, Chrome o el móvil.

«Nimbo, despierta» necesita el reconocedor de voz de Windows de tu idioma (*Configuración, Hora e idioma, Voz*). Si no lo hay, abre `entrenar_voz.bat` y aprende la frase con tu propia voz.

## Conectar el móvil con el PC

1. En el PC, abre la carpeta de Nimbo (pega `%LOCALAPPDATA%\Programs\Nimbo` en el Explorador) y ejecuta una vez `permitir_movil.bat`.
2. En Nimbo del PC, abre *Ajustes* y saca el código.
3. En la app del móvil, pulsa *Conectar con mi PC* y escríbelo.

Los dos tienen que estar en la misma wifi. Fuera de casa sirve una red privada como Tailscale.

## Archivos opcionales

Están en la carpeta de Nimbo, `%LOCALAPPDATA%\Programs\Nimbo`.

| Archivo | Para qué |
|---|---|
| `activar_palmadas.bat` / `desactivar_palmadas.bat` | Que escuche las palmadas al iniciar Windows, o que deje de hacerlo |
| `entrenar_palmadas.bat` / `entrenar_voz.bat` | Que aprenda tus palmadas o tu voz |
| `permitir_movil.bat` | Que el móvil pueda conectarse a este PC |

## Si algo falla

| Problema | Solución |
|---|---|
| No te oye | Permite el micrófono en Chrome y en *Configuración, Privacidad, Micrófono* |
| No reacciona a «Nimbo, despierta» | Di «Oye Nimbo, despierta», que lo entiende mejor, o abre `entrenar_voz.bat` para que aprenda tu voz |
| Solo contesta a órdenes directas | Falta la clave de IA o no es válida: *Ajustes, General, Inteligencia* |
| El móvil no encuentra el PC | La misma wifi, Nimbo abierto en el PC y `permitir_movil.bat` ejecutado una vez |

## Para quien programa

- Sin el instalador: Python 3.13 de 64 bits, descarga el código y abre `instalar.bat`. El instalador se fabrica con `instalador/crear.py` e Inno Setup.
- PC: `server.py` (biblioteca estándar de Python y Piper) y `nimbo-hud.html`. Pruebas: `.venv\Scripts\python -X utf8 pruebas.py`.
- Idiomas: `idiomas.tsv` tiene todos los textos, una columna por idioma, y `ordenes.tsv` las órdenes en inglés. Las correcciones son bienvenidas.
- Android: `movil/construir.py` fabrica la app con las herramientas oficiales, sin Gradle. Espera un JDK en `.herramientas-android/jdk`, las *build-tools* en `.herramientas-android/build` y la plataforma en `.herramientas-android/plataforma`. La primera vez crea una firma en `.movil`: guárdala, sin ella no podrás actualizar la app.

## Privacidad, créditos y licencia

[Privacidad](PRIVACIDAD.md) · [Créditos](CREDITOS.md) · [GPL-3.0](LICENSE), sin garantía. El servicio del tiempo solo es gratuito para uso no comercial.

Nimbo no está afiliado a ninguna de las marcas o servicios que menciona.
