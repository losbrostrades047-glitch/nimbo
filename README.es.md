# Nimbo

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

Necesitas Windows 10 u 11, Google Chrome y [Python 3.13 de 64 bits](https://www.python.org/downloads/windows/) (deja las opciones que trae).

1. Pulsa **Code**, luego **Download ZIP**, y descomprímelo en una carpeta tuya, por ejemplo Documentos.
2. Abre `instalar.bat`. Te pregunta el idioma, descarga las librerías y la voz, y deja un acceso directo **Nimbo** en el escritorio. Si Windows muestra un aviso, elige *Más información*, *Ejecutar de todas formas*.
3. Abre **Nimbo**. La primera vez te pide tu nombre, tu ciudad y una clave de IA.

**Sobre la clave de IA.** Las órdenes directas funcionan sin ella; para hablar de cualquier tema hace falta. Es gratis en [Groq](https://console.groq.com/keys), y también valen las de Google Gemini y OpenRouter. Pégala en *Ajustes, General, Inteligencia*: se guarda cifrada en tu PC.

## Instalar en Android

1. Descarga `Nimbo.apk` desde **Releases** y ábrelo en el móvil (Android 8 o posterior). Permite instalar apps de ese origen.
2. Elige tu idioma y pulsa *Usar en este móvil* o *Conectar con mi PC*.

Para conectarlo, abre una vez `permitir_movil.bat` en el PC y saca el código en sus *Ajustes*. Los dos tienen que estar en la misma wifi. Fuera de casa sirve una red privada como Tailscale.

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

En *Ajustes*, **Idioma**, en el PC o en el móvil. Para tener la voz local en español o en inglés, abre otra vez `instalar.bat` y elige ese idioma. Los demás usan las voces de Windows, Chrome o el móvil.

«Nimbo, despierta» necesita el reconocedor de voz de Windows de tu idioma (*Configuración, Hora e idioma, Voz*). Si no lo hay, abre `entrenar_voz.bat` y aprende la frase con tu propia voz.

## Archivos opcionales

| Archivo | Para qué |
|---|---|
| `activar_palmadas.bat` / `desactivar_palmadas.bat` | Que escuche las palmadas al iniciar Windows, o que deje de hacerlo |
| `entrenar_palmadas.bat` / `entrenar_voz.bat` | Que aprenda tus palmadas o tu voz |
| `permitir_movil.bat` | Que el móvil pueda conectarse a este PC |

## Si algo falla

| Problema | Solución |
|---|---|
| «Falta Python» | Instala la versión de 64 bits de python.org y vuelve a abrir `instalar.bat` |
| No te oye | Permite el micrófono en Chrome y en *Configuración, Privacidad, Micrófono* |
| No reacciona a «Nimbo, despierta» | Di «Oye Nimbo, despierta», que lo entiende mejor, o abre `entrenar_voz.bat` para que aprenda tu voz |
| Solo contesta a órdenes directas | Falta la clave de IA o no es válida: *Ajustes, General, Inteligencia* |
| El móvil no encuentra el PC | La misma wifi, Nimbo abierto en el PC y `permitir_movil.bat` ejecutado una vez |

## Para quien programa

- PC: `server.py` (biblioteca estándar de Python y Piper) y `nimbo-hud.html`. Pruebas: `.venv\Scripts\python -X utf8 pruebas.py`.
- Idiomas: `idiomas.tsv` tiene todos los textos, una columna por idioma, y `ordenes.tsv` las órdenes en inglés. Las correcciones son bienvenidas.
- Android: `movil/construir.py` fabrica la app con las herramientas oficiales, sin Gradle. Espera un JDK en `.herramientas-android/jdk`, las *build-tools* en `.herramientas-android/build` y la plataforma en `.herramientas-android/plataforma`. La primera vez crea una firma en `.movil`: guárdala, sin ella no podrás actualizar la app.

## Privacidad, créditos y licencia

[Privacidad](PRIVACIDAD.md) · [Créditos](CREDITOS.md) · [GPL-3.0](LICENSE), sin garantía. El servicio del tiempo solo es gratuito para uso no comercial.

Nimbo no está afiliado a ninguna de las marcas o servicios que menciona.
