# Nimbo Voice Assistant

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

### [⬇ Download Nimbo for Windows](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo-Setup-64bits.exe)

1. Open the file you downloaded.
2. Choose your language and press **Next** until it finishes.
3. Nimbo opens on its own and asks for your name and city.

Everything it needs is included: no Python or anything else to install. If Google Chrome is missing, the installer offers to add it. Windows 10 or 11, 64-bit, which is the usual one.

**Is your PC 32-bit?** Use [the 32-bit version](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo-Setup-32bits.exe). It does the same, but speaks with the Windows and Chrome voices and is slightly worse at telling claps apart. Check it in *Settings, System, About, System type*.

> If Windows says it “protected your PC”, press **More info**, then **Run anyway**. It appears because the installer has no paid signature.

## Install on Android

### [⬇ Download Nimbo for Android](https://github.com/losbrostrades047-glitch/nimbo-voice-assistant/releases/latest/download/Nimbo.apk)

1. Open the file on your phone and allow installing it.
2. Choose your language and press **Use on this phone**.

Android 8 or later. To use it together with your PC, see [Connect the phone](#connect-the-phone-to-the-pc).

## Talk about anything

Alarms, lists, music, weather and news work straight away. To chat about anything, Nimbo needs a free key:

1. Create it at [Groq](https://console.groq.com/keys).
2. Paste it in Nimbo, in *Settings, General, Intelligence* (on the phone, *Settings*).

Google Gemini and OpenRouter keys work too. The key is stored encrypted.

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

In *Settings*, **Language**, on the PC or the phone. English and Spanish have their own voice (except in the 32-bit version). The others use the voices of Windows, Chrome or the phone.

“Nimbo, wake up” needs the Windows speech recogniser for your language (*Windows Settings, Time & language, Speech*). If yours is not available, open `entrenar_voz.bat` and it learns the phrase from your own voice.

## Connect the phone to the PC

1. On the PC, open the Nimbo folder (paste `%LOCALAPPDATA%\Programs\Nimbo` in File Explorer) and run `permitir_movil.bat` once.
2. In Nimbo on the PC, open *Settings* and get the pairing code.
3. In the phone app, press *Connect to my PC* and type it.

Both must be on the same Wi‑Fi. Away from home, a private network such as Tailscale works.

## Optional files

They are in the Nimbo folder, `%LOCALAPPDATA%\Programs\Nimbo`.

| File | What it does |
|---|---|
| `activar_palmadas.bat` / `desactivar_palmadas.bat` | Start or stop listening for claps when Windows starts |
| `entrenar_palmadas.bat` / `entrenar_voz.bat` | Learn your claps or your voice |
| `permitir_movil.bat` | Let the phone connect to this PC |

## If something fails

| Problem | Solution |
|---|---|
| It does not hear you | Allow the microphone in Chrome and in *Windows Settings, Privacy, Microphone* |
| It misses “Nimbo, wake up” | Two claps are more reliable. Or open `entrenar_voz.bat` so it learns your voice |
| It only answers direct commands | The AI key is missing or wrong: *Settings, General, Intelligence* |
| The phone cannot find the PC | Same Wi‑Fi, Nimbo open on the PC, and `permitir_movil.bat` run once |

## For developers

- Without the installer: Python 3.13 64-bit, download the code and open `instalar.bat`. The installer is built with `instalador/crear.py` and Inno Setup.
- PC: `server.py` (Python standard library and Piper) and `nimbo-hud.html`. Tests: `.venv\Scripts\python -X utf8 pruebas.py`.
- Languages: `idiomas.tsv` holds every text, one column per language, and `ordenes.tsv` the English commands. Corrections are welcome.
- Android: `movil/construir.py` builds the app with the official tools, without Gradle. It expects a JDK in `.herramientas-android/jdk`, the *build-tools* in `.herramientas-android/build` and the platform in `.herramientas-android/plataforma`. The first time it creates a signature in `.movil`: keep it, you cannot update the app without it.

## Privacy, credits and licence

[Privacy](PRIVACY.md) · [Credits](CREDITOS.md) · [GPL-3.0](LICENSE), without warranty. The weather service is free for non-commercial use only.

Nimbo is not affiliated with any of the brands or services it mentions.
