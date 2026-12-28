# Nimbo

**English** · [Español](README.es.md)

A voice assistant for Windows and Android with an animated sphere. Free, open source, no ads, no accounts.

![Nimbo on the PC](docs/pc-en.jpg)

| | |
|---|---|
| **PC** | Wakes up with two claps or “Nimbo, wake up”. Plays music on Spotify, sets the volume, opens programs, keeps lists, alarms and reminders, gives the weather and the news. |
| **Phone** | Calls, WhatsApp, reminders, lists, weather and news. Works on its own or connected to your PC. |
| **Languages** | Spanish and English in full. French, Portuguese, German and Italian for the screens and conversation. |

<img src="docs/movil-en.jpg" width="240" alt="Nimbo on the phone: conversation"> <img src="docs/movil-hoy-en.jpg" width="240" alt="Nimbo on the phone: today">

## Install on Windows

You need Windows 10 or 11, Google Chrome and [Python 3.13, 64-bit](https://www.python.org/downloads/windows/) (keep the default options).

1. Press **Code**, then **Download ZIP**, and unzip it into a folder of yours, such as Documents.
2. Open `instalar.bat`. It asks for your language, downloads the libraries and the voice, and leaves a **Nimbo** shortcut on the desktop. If Windows shows a warning, choose *More info*, *Run anyway*.
3. Open **Nimbo**. The first time it asks for your name, your city and an AI key.

**About the AI key.** Direct commands work without one; talking about anything needs it. It is free at [Groq](https://console.groq.com/keys), and Google Gemini and OpenRouter keys work too. Paste it in *Settings, General, Intelligence*: it is stored encrypted on your PC.

## Install on Android

1. Download `Nimbo.apk` from **Releases** and open it on the phone (Android 8 or later). Allow installing from that source.
2. Choose your language and press *Use on this phone*, or *Connect to my PC*.

To connect it, open `permitir_movil.bat` on the PC once, then *Settings* on the PC to get the pairing code. Both must be on the same Wi‑Fi. Away from home, a private network such as Tailscale works.

## What you can say

| | |
|---|---|
| Time | “Set a timer for ten minutes”, “Wake me up at 7:30 am”, “Remind me tomorrow at 5 pm to buy bread” |
| Lists | “Add milk to the shopping list”, “What's on my shopping list?” |
| Music (PC) | “Play Queen on Spotify”, “Pause”, “Next song”, “Turn the volume up” |
| PC | “Open Chrome”, “How is the computer doing?”, “Lock the PC” |
| Phone | “Call mum”, “Send a WhatsApp to Ana saying I'm on my way”, “Take me to the station”, “Turn on the torch” |
| World | “What's the weather tomorrow?”, “News about space”, “What is 21% of 80?” |

Say “What can you do?” for more. Email, calendar, YouTube figures, games and study mode are only in Spanish for now: see [GUIA.md](GUIA.md).

## Change the language

In *Settings*, **Language**, on the PC or the phone. For the local English or Spanish voice, open `instalar.bat` again and choose that language. The others use the voices of Windows, Chrome or the phone.

“Nimbo, wake up” needs the Windows speech recogniser for your language (*Windows Settings, Time & language, Speech*). If yours is not available, open `entrenar_voz.bat` and it learns the phrase from your own voice.

## Optional files

| File | What it does |
|---|---|
| `activar_palmadas.bat` / `desactivar_palmadas.bat` | Start or stop listening for claps when Windows starts |
| `entrenar_palmadas.bat` / `entrenar_voz.bat` | Learn your claps or your voice |
| `permitir_movil.bat` | Let the phone connect to this PC |

## If something fails

| Problem | Solution |
|---|---|
| “Python is missing” | Install the 64-bit version from python.org and open `instalar.bat` again |
| It does not hear you | Allow the microphone in Chrome and in *Windows Settings, Privacy, Microphone* |
| It misses “Nimbo, wake up” | Two claps are more reliable. Or open `entrenar_voz.bat` so it learns your voice |
| It only answers direct commands | The AI key is missing or wrong: *Settings, General, Intelligence* |
| The phone cannot find the PC | Same Wi‑Fi, Nimbo open on the PC, and `permitir_movil.bat` run once |

## For developers

- PC: `server.py` (Python standard library and Piper) and `nimbo-hud.html`. Tests: `.venv\Scripts\python -X utf8 pruebas.py`.
- Languages: `idiomas.tsv` holds every text, one column per language, and `ordenes.tsv` the English commands. Corrections are welcome.
- Android: `movil/construir.py` builds the app with the official tools, without Gradle. It expects a JDK in `.herramientas-android/jdk`, the *build-tools* in `.herramientas-android/build` and the platform in `.herramientas-android/plataforma`. The first time it creates a signature in `.movil`: keep it, you cannot update the app without it.

## Privacy, credits and licence

[Privacy](PRIVACY.md) · [Credits](CREDITOS.md) · [GPL-3.0](LICENSE), without warranty. The weather service is free for non-commercial use only.

Nimbo is not affiliated with any of the brands or services it mentions.
