"""Despierta a Nimbo con dos palmadas o diciendo «Nimbo, despierta».

  pythonw clap_launcher.py            escucha en segundo plano
  python  clap_launcher.py --probar   muestra las palmadas en pantalla, sin abrir nada
  python  clap_launcher.py --entrenar aprende cómo suenan tus palmadas

El sonido se analiza al vuelo en este equipo: no se graba ni se envía.
"""
import base64
import ctypes
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from icono import Icono

CARPETA = Path(__file__).resolve().parent.parent
PUERTO = 8790
PAGINA = f"http://127.0.0.1:{PUERTO}/"
FREELLMAPI = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "freellmapi-desktop" / "FreeLLMAPI.exe"
REGISTRO = CARPETA / "palmadas.log"
PERFIL = CARPETA / ".palmadas.json"     # timbre de las palmadas del usuario
sys.path.append(str(CARPETA))
import idiomas  # noqa: E402


def idioma():
    """El elegido en Ajustes. Se lee cada vez: puede cambiar con esto abierto."""
    try:
        elegido = json.loads((CARPETA / ".ajustes.json").read_text(encoding="utf-8")).get("idioma")
    except (OSError, ValueError, AttributeError):
        elegido = None
    return elegido if elegido in idiomas.NOMBRES else "es"


def tr(texto):
    return idiomas.traducir(texto, idioma())[0]


MI_VOZ = CARPETA / ".mivoz.json"        # cómo dice el usuario «Nimbo, despierta»
ENTRENANDO = "Local\\NimboEntrenando"

HZ = 16000
TROZO = 80                      # 5 ms por trozo de análisis
SEPARACION = (0.180, 0.750)     # segundos entre las dos palmadas
ENFRIAMIENTO = 4.0
VOLUMEN_MINIMO = 0.05           # pico mínimo de una palmada (1 = máximo del micrófono)


class Detector:
    """Reconoce exactamente dos palmadas aisladas.

    Cada golpe debe subir de golpe, apagarse enseguida y tener el timbre de una palmada: ni sordo
    (mesa, puerta), ni solo agudo (teclas, clics), ni con tono (vasos, pitidos, voz). Los dos deben
    parecerse y estar rodeados de silencio. Si existe .palmadas.json (entrenar_palmadas.bat), además
    tienen que parecerse a las palmadas del usuario.
    """

    ANTES, DESPUES = 10, 36     # trozos que se miran alrededor de cada golpe (50 y 180 ms)
    CALMA = 0.78                # segundos sin otros golpes antes y después: más que SEPARACION,
                                # para que un ritmo constante no parezca una pareja
    VENTANA = np.hanning(1440)[720:].astype(np.float32)     # 45 ms que pierden peso poco a poco
    FRECUENCIAS = np.fft.rfftfreq(1024, 1 / HZ)
    BANDAS = np.searchsorted(FRECUENCIAS, (100, 400, 800, 1300, 2000, 3000, 4300, 6000, 7900))

    # Con esto la red pasa por alto un timbre raro, o descarta algo que solo parecía una palmada
    SALVA, VETA = 0.3, 0.75
    DISCUTIBLE = {"demasiado largo", "tiene tono", "golpe sordo", "chasquido", "timbre distinto",
                  "no suena a sus palmadas", "los dos golpes no se parecen"}

    # Hablar justo antes, o una palmada de más, no anula las palmadas si la red las oye con claridad
    REVISABLE, CLARA = {"más de dos golpes", "hay más ruido alrededor"}, 0.6

    def __init__(self, perfil=PERFIL, entrenando=False, oido=None):
        self.oido, self.oida = oido, None
        self.audio = deque(maxlen=int(2.4 * HZ / TROZO))    # para la red; nunca sale de la memoria
        self.entrenando = entrenando
        self.perfil, self.leido, self.huella = perfil, None, None
        self.resto = np.zeros(0, np.float32)
        self.previa = 0.0
        n = self.ANTES + self.DESPUES
        self.energia = [0.0] * n    # agudos por trozo
        self.sonido = [np.zeros(TROZO, np.float32)] * n
        self.historia = deque([0.0] * 560, 560)     # energía de los últimos 2,8 s
        self.fondo = 0.002
        self.t = 0                  # trozos analizados
        self.golpes = []            # [(instante, medidas)]
        self.ultimo_golpe = -10**9
        self.libre_desde = 0
        self.motivo = ""            # por qué se descartó la última pareja
        self.pareja = None

    def procesar(self, muestras):
        """Recibe audio int16 y devuelve True cuando se completan las dos palmadas."""
        x = np.concatenate([self.resto, muestras.astype(np.float32) / 32768])
        n = len(x) // TROZO
        self.resto = x[n * TROZO:]
        if not n:
            return False
        x = x[:n * TROZO]
        agudos = np.diff(x, prepend=np.float32(self.previa)).reshape(n, TROZO)
        self.previa = float(x[-1])
        energia = np.sqrt((agudos ** 2).mean(1))
        detectado = False
        for e, trozo in zip(energia.tolist(), x.reshape(n, TROZO)):
            detectado = self._trozo(e, trozo) or detectado
        return detectado

    def _trozo(self, e, trozo):
        for lista, valor in ((self.energia, e), (self.sonido, trozo)):
            lista.append(valor)
            del lista[0]
        self.audio.append(trozo)
        self.historia.append(e)
        self.t += 1
        self.fondo += (e - self.fondo) * (0.05 if e < self.fondo else 0.004)

        # El trozo que se juzga lleva detrás los 180 ms que permiten ver cómo se apaga
        i = self.ANTES
        ahora = self.t - self.DESPUES
        E = self.energia
        antes = sum(E[:i - 1]) / (i - 1)
        if E[i] > max(0.008, 4 * antes, 3 * self.fondo) and ahora - self.ultimo_golpe > 12:
            medidas = self._medir(antes)
            # Un golpe mucho más débil justo detrás de otro es su eco en la habitación
            eco = self.golpes and ahora - self.golpes[-1][0] < 90 and medidas["energia"] < 0.3 * self.golpes[-1][1]["energia"]
            if not eco:
                self.ultimo_golpe = ahora
                self.golpes.append((ahora, medidas))
                self.golpes = self.golpes[-4:]
        return self._pareja(ahora)

    def _medir(self, antes):
        i, E, ruido = self.ANTES, self.energia, self.fondo
        maximo = max(E[i:i + 5]) - ruido
        x = np.concatenate(self.sonido[i - 1:i + 8])
        P = np.abs(np.fft.rfft(x * self.VENTANA, 1024)) ** 2
        total = float(P[self.BANDAS[0]:].sum()) + 1e-12
        partes = np.add.reduceat(P, self.BANDAS)[:-1] / total
        k = self.BANDAS[0] + int(P[self.BANDAS[0]:].argmax())
        return {
            "pico": float(max(np.abs(t).max() for t in self.sonido[i:i + 5])), "energia": maximo,
            "largo": sum(v - ruido > 0.3 * maximo for v in E[i:]),
            "cola": (sum(E[-12:]) / 12 - ruido) / maximo, "previo": (antes - ruido) / maximo,
            "grave": float(partes[0]), "medio": float(partes[2:6].sum()), "agudo": float(partes[6:].sum()),
            "tono": float(P[max(0, k - 2):k + 3].sum()) / total,
            "timbre": np.maximum(10 * np.log10(partes + 1e-6), -30)
        }

    def _leer_huella(self):
        try:
            fecha = self.perfil.stat().st_mtime
            if fecha != self.leido:
                h = json.loads(self.perfil.read_text(encoding="utf-8"))
                self.huella = {**h, "centro": np.array(h["centro"]), "margen": np.array(h["margen"]), "topes": dict(h["topes"])}
                self.leido = fecha
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.huella = self.leido = None
        return self.huella

    # Medida: (valor normal en una palmada, valor imposible, qué es si no). Una rareza se perdona;
    # varias a la vez, no. Cada sala y cada micrófono cambian algo el sonido.
    RAREZAS = {"largo": (8, 15, "demasiado largo"), "cola": (0.1, 0.28, "demasiado largo"),
               "previo": (0.1, 0.25, "no parte del silencio"), "tono": (0.16, 0.32, "tiene tono"),
               "grave": (0.2, 0.55, "golpe sordo"), "agudo": (0.35, 0.72, "chasquido"), "medio": (0.5, 0.25, "timbre distinto")}

    # Medido con palmadas reales: las fuertes resuenan más en la habitación
    FUERTES = {"largo": (14, 32, "demasiado largo"), "cola": (0.2, 0.5, "demasiado largo"), "agudo": (0.45, 0.85, "chasquido")}

    def _pega(self, m, huella):
        """Lo que le falta a un golpe para ser una palmada, o ''."""
        if m["pico"] < (huella["pico"] * 0.35 if huella else VOLUMEN_MINIMO):
            return "flojo"
        if self.entrenando:
            return "demasiado largo" if m["largo"] > 34 else "no parte del silencio" if m["previo"] > 0.3 else ""
        if huella:
            lejos = float((np.abs(m["timbre"] - huella["centro"]) / huella["margen"]).mean())
            if lejos > huella["limite"]:
                return "no suena a sus palmadas"
            return next((self.RAREZAS[k][2] for k, tope in huella["topes"].items() if m[k] > tope), "")
        limites = {**self.RAREZAS, **self.FUERTES} if m["pico"] >= 0.4 else self.RAREZAS
        rarezas = {k: max(0.0, (m[k] - bien) / (mal - bien)) for k, (bien, mal, _) in limites.items()}
        peor = max(rarezas, key=rarezas.get)
        return self.RAREZAS[peor][2] if rarezas[peor] >= 1 or sum(rarezas.values()) > 1.2 else ""

    def _pareja(self, ahora):
        s = HZ / TROZO
        if len(self.golpes) < 2 or ahora < self.libre_desde:
            return False
        (a, ma), (b, mb) = self.golpes[-2:]
        if ahora - b < self.CALMA * s:
            return False            # aún podría llegar un tercer golpe
        # Una sílaba o un roce justo antes no es una tercera palmada
        anterior = self.golpes[-3][0] if len(self.golpes) > 2 and not self._pega(self.golpes[-3][1], self._leer_huella()) else -10**9
        self.golpes.clear()
        if SEPARACION[0] * s <= b - a <= SEPARACION[1] * s:
            huella = self._leer_huella()
            self.motivo = (self._pega(ma, huella) or self._pega(mb, huella) or self._conjunto(a, ma, b, mb, anterior))
            self.pareja = ma, mb
            self._escuchar_mejor(a)
            if not self.motivo:
                self.libre_desde = ahora + ENFRIAMIENTO * s
                return True
        # No era una pareja: el último golpe puede ser el primero de la siguiente
        self.golpes.append((b, mb))
        return False

    def _escuchar_mejor(self, a):
        """Segunda opinión de la red neuronal sobre la pareja que empieza en el trozo a."""
        self.oida = None
        if not self.oido or self.entrenando or self.motivo and self.motivo not in self.DISCUTIBLE | self.REVISABLE:
            return
        try:
            desde = max(0, len(self.audio) - (self.t - a) - 20)     # 0,1 s antes de la primera
            palmada, otra, cuanto = self.oida = self.oido.juzgar(np.concatenate(list(self.audio)[desde:]))
        except Exception:   # sin segunda opinión vale la primera
            return
        if self.motivo and palmada >= (self.CLARA if self.motivo in self.REVISABLE else self.SALVA) and palmada > cuanto:
            self.motivo = ""
        elif not self.motivo and cuanto >= self.VETA and palmada < 0.1:
            self.motivo = f"la red oye otra cosa ({otra})"

    def _conjunto(self, a, ma, b, mb, anterior):
        if a - anterior <= self.CALMA * HZ / TROZO:
            return "más de dos golpes"
        if max(ma["pico"], mb["pico"]) > 3 * min(ma["pico"], mb["pico"]) \
                or np.abs(ma["timbre"] - mb["timbre"]).mean() > 8:
            return "los dos golpes no se parecen"
        # Hablar, teclear o la música dejan sonido alrededor; dos palmadas, no
        umbral = self.fondo + 0.15 * min(ma["energia"], mb["energia"])
        inicio = self.t - len(self.historia) + 1
        sueltos = sum(e > umbral for k, e in enumerate(self.historia, inicio)
                      if not (-3 <= k - a <= 45 or -3 <= k - b <= 45))
        return "hay más ruido alrededor" if sueltos > 5 else ""


def entrenar(parejas=6):
    """Aprende cómo suenan las palmadas del usuario. Guarda medidas del timbre, nunca el sonido."""
    mutex = kernel32.CreateMutexW(None, False, ENTRENANDO)  # noqa: F841 (el detector de fondo espera)
    print(f"\n  Da DOS palmadas, como cuando llamas a Nimbo. Lo repetiremos {parejas} veces.\n"
          "  Hazlo desde donde sueles estar y deja un par de segundos entre cada vez.\n")
    detector, golpes = Detector(perfil=None, entrenando=True), []
    limite = time.monotonic() + 180
    for bloque in escuchar_microfono():
        detector.pareja = None
        if detector.procesar(bloque):
            detector.libre_desde = 0
            golpes += detector.pareja
            print(f"  [{len(golpes) // 2}/{parejas}] ¡Bien!", flush=True)
            if len(golpes) == parejas * 2:
                break
        elif detector.pareja:
            print(f"  No ha valido ({detector.motivo}). Otra vez.", flush=True)
        if time.monotonic() > limite:
            break
    if len(golpes) < parejas * 2:
        print("\n  No he podido terminar. Todo queda como estaba.")
        return
    PERFIL.write_text(json.dumps(crear_huella(golpes)), encoding="utf-8")
    print("\n  Listo: ya conozco tus palmadas.")


def entrenar_voz(veces=6):
    """Aprende cómo dice el usuario la llamada."""
    import mivoz
    mutex = kernel32.CreateMutexW(None, False, ENTRENANDO)  # noqa: F841 (el detector de fondo espera)
    print(f"\n  Di «Nimbo, despierta» {veces} veces, con tu voz de siempre.\n"
          "  Espera a que salga «¡Bien!» antes de repetirlo. Que no suene nada más.\n", flush=True)
    corta, modelos, limite = Llamada.__new__(Llamada), [], time.monotonic() + 120
    corta.fondo, corta.previos, corta.frase, corta.callado = 0.003, deque(maxlen=4), None, 0
    for bloque in escuchar_microfono():
        frase = corta.frase_corta(bloque)
        if frase is not None:
            m = mivoz.medir(frase)
            if m is None:
                print("  Muy corto. Otra vez.", flush=True)
            elif len(modelos) > 1 and mivoz.parecido(modelos, m) > 1.62:
                print("  Ha sonado distinto a las otras. Otra vez.", flush=True)
            else:
                modelos.append(m)
                print(f"  [{len(modelos)}/{veces}] ¡Bien!", flush=True)
                if len(modelos) == veces:
                    break
        if time.monotonic() > limite:
            break
    if len(modelos) < veces:
        print("\n  No he podido terminar: no oigo bien el micrófono o no se parecen. Todo queda como estaba.")
        return
    suyas, tope = mivoz.aprender(modelos)
    mivoz.guardar(MI_VOZ, modelos, tope)
    anotar(f"Voz entrenada: {' '.join(f'{x:.2f}' for x in suyas)}, límite {tope:.2f}")
    print("\n  Listo: ya conozco tu voz. Cierra la ventana de Nimbo y prueba a decirlo.")


def resumen(golpes):
    """Medidas de cada golpe para el registro, por si hay que afinar."""
    return " | ".join(" ".join(f"{k}={g[k]:.2g}" for k in ("pico", *Detector.RAREZAS)) for g in golpes)


def crear_huella(golpes):
    timbres = np.array([g["timbre"] for g in golpes])
    centro = np.median(timbres, 0)
    margen = np.maximum(3.0, 1.5 * np.median(np.abs(timbres - centro), 0))
    lejos = (np.abs(timbres - centro) / margen).mean(1)
    return {"centro": centro.tolist(), "margen": margen.tolist(),
            "topes": {"largo": max(g["largo"] for g in golpes) * 1.4 + 2, "cola": max(g["cola"] for g in golpes) + 0.1,
                      "tono": max(g["tono"] for g in golpes) + 0.1, "previo": 0.25},
            "limite": float(np.clip(1.3 * lejos.max(), 1.3, 2.2)), "pico": float(np.median([g["pico"] for g in golpes]))}


class Llamada:
    """Oye «Nimbo, despierta». Solo se analizan frases cortas y sueltas, en este equipo y sin guardarlas."""

    MINIMO, MAXIMO, SILENCIO = 5, 60, 7     # bloques de 100 ms

    def __init__(self):
        self.fondo, self.previos, self.frase, self.callado = 0.003, deque(maxlen=4), None, 0
        self.pendientes, self.oida, self.motor = queue.Queue(2), threading.Event(), None
        self.mia, self.leida = None, None
        threading.Thread(target=self._reconocer, daemon=True).start()

    def frase_corta(self, muestras):
        """Añade un bloque y devuelve la frase cuando acaba, si por su duración puede ser la llamada."""
        x = muestras.astype(np.float32) / 32768
        nivel = float(np.sqrt((x * x).mean())) if len(x) else 0.0
        self.fondo += (nivel - self.fondo) * (0.3 if nivel < self.fondo else 0.01)
        if self.frase is None:
            if nivel > max(0.005, 2.5 * self.fondo):
                self.frase, self.callado = [*self.previos, muestras], 0
                self.hablado = 1
            self.previos.append(muestras)
            return None
        self.callado = 0 if nivel > max(0.004, 1.8 * self.fondo) else self.callado + 1
        self.hablado += 1
        if self.hablado <= self.MAXIMO + self.SILENCIO:
            self.frase.append(muestras)
        if self.callado < self.SILENCIO and self.hablado < 150:
            return None
        frase, largo = self.frase, self.hablado - self.callado
        self.frase = None
        self.previos.clear()
        return np.concatenate(frase) if self.MINIMO <= largo <= self.MAXIMO else None

    def procesar(self, muestras):
        frase = self.frase_corta(muestras)
        if frase is not None and not buscar_ventana():      # con la ventana abierta ya escucha la página
            try:
                self.pendientes.put_nowait(frase)
            except queue.Full:
                pass
        if self.oida.is_set():
            self.oida.clear()
            return True
        return False

    def _suena_a_mi_voz(self, frase):
        """(¿es la llamada?, nota) comparando con entrenar_voz.bat. Sin entrenar, nunca."""
        try:
            import mivoz
            fecha = MI_VOZ.stat().st_mtime
            if fecha != self.leida:
                self.mia, self.leida = mivoz.leer(MI_VOZ), fecha
            medida = mivoz.medir(frase) if self.mia else None
            if medida is None:
                return False, ""
            d, limite = mivoz.parecido(self.mia[0], medida), self.mia[1]
            return d <= limite, f"mi voz {d:.2f} de {limite:.2f}" if d < limite + 0.15 else ""
        except (OSError, ValueError):
            return False, ""

    def _reconocer(self):
        self.pendientes.put(None)
        while True:
            frase = self.pendientes.get()
            try:
                if self.motor is None or self.motor.poll() is not None:
                    self.motor = subprocess.Popen(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(CARPETA / "despierta.ps1"), idioma()],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    if self.motor.stdout.readline().strip() != "listo":
                        raise OSError("sin reconocedor de voz")
                if frase is None:       # solo era para tenerlo ya cargado
                    continue
                mia, nota = self._suena_a_mi_voz(frase)
                if nota:
                    anotar(f"Llamada por voz: {'si' if mia else 'casi'} {nota}")
                if mia:
                    self.oida.set()
                    continue
                # Siempre al mismo volumen: hablar bajo o lejos no debe contar menos
                x = frase.astype(np.float32)
                x *= min(30, 16000 / max(1.0, float(np.abs(x).max())))
                self.motor.stdin.write(base64.b64encode(x.astype(np.int16).tobytes()).decode("ascii") + "\n")
                self.motor.stdin.flush()
                dice = self.motor.stdout.readline().strip()
                if dice != "no":        # nunca se anota lo que se ha dicho, solo la nota
                    anotar(f"Llamada por voz: {dice}")
                if dice.startswith("si"):
                    self.oida.set()
            except (OSError, ValueError) as e:
                anotar(f"No puedo escuchar la llamada por voz: {e}")
                time.sleep(60)


# ---------- Micrófono (API waveIn de Windows) ----------

class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD), ("nSamplesPerSec", wintypes.DWORD),
                ("nAvgBytesPerSec", wintypes.DWORD), ("nBlockAlign", wintypes.WORD),
                ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]


class WAVEHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD), ("dwBytesRecorded", wintypes.DWORD),
                ("dwUser", ctypes.c_size_t), ("dwFlags", wintypes.DWORD), ("dwLoops", wintypes.DWORD),
                ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


winmm = ctypes.WinDLL("winmm")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateEventW.restype = kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
winmm.waveInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.POINTER(WAVEFORMATEX),
                             ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
for _f in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
    getattr(winmm, _f).argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
for _f in ("waveInStart", "waveInReset", "waveInClose"):
    getattr(winmm, _f).argtypes = [wintypes.HANDLE]


def escuchar_microfono():
    """Genera bloques de 100 ms. Termina si el micrófono falla o deja de dar sonido."""
    evento = kernel32.CreateEventW(None, False, False, None)
    mango = wintypes.HANDLE()
    formato = WAVEFORMATEX(1, 1, HZ, HZ * 2, 2, 16, 0)
    # 0xFFFFFFFF: micrófono predeterminado de Windows; 0x50000: avisar mediante un evento
    if winmm.waveInOpen(ctypes.byref(mango), 0xFFFFFFFF, ctypes.byref(formato), evento, 0, 0x50000):
        kernel32.CloseHandle(evento)
        return
    tam = HZ // 10 * 2
    memorias = [ctypes.create_string_buffer(tam) for _ in range(6)]
    cabeceras = [WAVEHDR(ctypes.addressof(m), tam) for m in memorias]
    try:
        for c in cabeceras:
            winmm.waveInPrepareHeader(mango, ctypes.byref(c), ctypes.sizeof(c))
            winmm.waveInAddBuffer(mango, ctypes.byref(c), ctypes.sizeof(c))
        if winmm.waveInStart(mango):
            return
        i = 0
        while True:
            if not cabeceras[i].dwFlags & 1:                        # 1: bloque lleno
                if kernel32.WaitForSingleObject(evento, 3000):      # el proceso duerme aquí
                    return
                continue
            c = cabeceras[i]
            datos = np.frombuffer(memorias[i].raw[:c.dwBytesRecorded], np.int16)
            if winmm.waveInAddBuffer(mango, ctypes.byref(c), ctypes.sizeof(c)):
                return
            i = (i + 1) % len(cabeceras)
            yield datos
    finally:
        winmm.waveInReset(mango)
        for c in cabeceras:
            winmm.waveInUnprepareHeader(mango, ctypes.byref(c), ctypes.sizeof(c))
        winmm.waveInClose(mango)
        kernel32.CloseHandle(evento)


# ---------- Arranque de Nimbo ----------

def anotar(texto):
    linea = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {texto}"
    if sys.stdout:
        print(linea, flush=True)
    try:
        if REGISTRO.exists() and REGISTRO.stat().st_size > 100_000:
            REGISTRO.write_text("", encoding="utf-8")
        with REGISTRO.open("a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except OSError:
        pass


def direccion_freellmapi():
    """Servidor y puerto de IA_URL en .env (no se lee nada más)."""
    try:
        for linea in (CARPETA / ".env").read_text(encoding="utf-8-sig").splitlines():
            clave, _, valor = linea.partition("=")
            if clave.strip() == "IA_URL":
                url = urlsplit(valor.strip().strip("\"'"))
                return url.hostname, url.port or (443 if url.scheme == "https" else 80)
    except (OSError, ValueError):
        pass
    return "127.0.0.1", 31415


def freellmapi_responde():
    try:
        socket.create_connection(direccion_freellmapi(), timeout=1).close()
        return True
    except OSError:
        return False


def servidor_responde():
    try:
        with urllib.request.urlopen(PAGINA, timeout=2) as r:
            return b"Nimbo" in r.read(4096)
    except OSError:
        return False


def arrancar_freellmapi():
    if not FREELLMAPI.is_file():
        anotar(f"No encuentro FreeLLMAPI en {FREELLMAPI}")
        return
    anotar(f"Arranco FreeLLMAPI: {FREELLMAPI}")
    subprocess.Popen([str(FREELLMAPI)], cwd=FREELLMAPI.parent, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


servidor = {"proceso": None, "parado": False}


def arrancar_servidor():
    anotar(f"Arranco server.py en el puerto {PUERTO}")
    viejo = CARPETA / "server.log"
    try:
        os.replace(viejo, CARPETA / "server.anterior.log")     # si se cayó, aquí queda el motivo
    except OSError:
        pass
    with viejo.open("w", encoding="utf-8") as registro:
        servidor["proceso"] = subprocess.Popen([str(CARPETA / ".venv" / "Scripts" / "python.exe"), str(CARPETA / "server.py"),
                          "--port", str(PUERTO)], cwd=CARPETA, stdin=subprocess.DEVNULL, stdout=registro,
                         stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1"},
                         creationflags=subprocess.CREATE_NO_WINDOW)


def parar_servidor():
    p = servidor["proceso"]
    if p and p.poll() is None:
        # python.exe del entorno es un lanzador: hay que cerrar también a su hijo
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def globos():
    try:
        with urllib.request.urlopen(PAGINA + "api/globos", timeout=3) as r:
            return json.load(r)["globos"]
    except (OSError, ValueError, KeyError):
        return []


def vigilar(avisar=lambda texto: None):
    """Si server.py se cae o se queda colgado, lo vuelve a poner en marcha. De paso, recoge los avisos pendientes."""
    fallos = 0
    while True:
        time.sleep(15)
        fallos = 0 if servidor_responde() else fallos + 1
        for texto in [] if fallos else globos():
            avisar(texto)
            time.sleep(6)
        muerto = fallos > 0 and servidor["proceso"] is not None and servidor["proceso"].poll() is not None
        if (fallos >= 3 or muerto) and not servidor["parado"]:
            anotar("server.py no responde; lo reinicio")
            parar_servidor()
            arrancar_servidor()
            esperar(servidor_responde, 40)
            fallos = -4     # margen: un equipo cargado no entra en un bucle de reinicios


def abrir_ventana():
    """Nimbo en su propia ventana, sin pestañas ni barra de direcciones."""
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        exe = Path(os.environ.get(base, "")) / "Google" / "Chrome" / "Application" / "chrome.exe"
        if exe.is_file():
            antes = ventanas_chrome()
            # La opción permite que hable sin un clic previo; solo cuenta si Chrome estaba cerrado
            subprocess.Popen([str(exe), "--autoplay-policy=no-user-gesture-required", 
                              "--window-size=1200,800", f"--app={PAGINA}?autostart=1"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if apertura()["completa"]:
                threading.Thread(target=pantalla_completa, args=(antes,), daemon=True).start()
            return
    anotar("No encuentro Chrome")


def ventanas_chrome():
    """Ventanas de chrome.exe, también las que aún no se ven (Spotify usa la misma clase: se mira el programa)."""
    u, salida = ctypes.WinDLL("user32"), set()
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def ver(v, _):
        clase = ctypes.create_unicode_buffer(40)
        u.GetClassNameW(v, clase, 40)
        if clase.value == "Chrome_WidgetWin_1":
            pid, nombre, n = wintypes.DWORD(), ctypes.create_unicode_buffer(400), wintypes.DWORD(400)
            u.GetWindowThreadProcessId(v, ctypes.byref(pid))
            if p := k.OpenProcess(0x1000, False, pid.value):
                k.QueryFullProcessImageNameW(p, 0, nombre, ctypes.byref(n))
                k.CloseHandle(p)
            if nombre.value.lower().endswith("\\chrome.exe"):
                salida.add(v)
        return True
    u.EnumWindows(ver, 0)
    return salida


def transparente(ventana, si):
    u = ctypes.WinDLL("user32")
    u.GetWindowLongPtrW.argtypes, u.GetWindowLongPtrW.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
    estilo = u.GetWindowLongPtrW(ventana, -20)
    if si and not estilo & 0x80000:
        u.SetWindowLongPtrW(ventana, -20, estilo | 0x80000)
        u.SetLayeredWindowAttributes(ventana, 0, 0, 2)
    elif not si and estilo & 0x80000:
        u.SetLayeredWindowAttributes(ventana, 0, 255, 2)
        u.SetWindowLongPtrW(ventana, -20, estilo & ~0x80000)


def pantalla_completa(antes):
    """La ventana nueva queda transparente hasta estar a pantalla completa: no se la ve pequeña ni cambiar de tamaño.

    Chrome ignora --start-fullscreen si ya estaba abierto; por eso se hace desde fuera.
    """
    nuevas, lista = set(), threading.Event()

    def agrandar():
        try:
            if esperar(buscar_ventana, 20):
                time.sleep(0.3)
                cargar_musica()     # deja la carpeta de Nimbo a mano para importar
                import equipo
                equipo.ventana(False)
        except Exception as e:  # la ventana normal también sirve
            anotar(f"Sin pantalla completa: {e}")
        finally:
            lista.set()

    threading.Thread(target=agrandar, daemon=True).start()
    try:
        while not lista.is_set():
            nuevas |= ventanas_chrome() - antes
            for v in nuevas:
                transparente(v, True)
            time.sleep(0.05 if buscar_ventana() else 0.005)
    finally:
        for v in nuevas:
            transparente(v, False)


def buscar_ventana():
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    return user32.FindWindowW("Chrome_WidgetWin_1", "Nimbo")


def ventana_abierta():
    """Trae al frente la ventana de Nimbo si ya existe."""
    user32 = ctypes.WinDLL("user32")
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsIconic.argtypes = user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    ventana = buscar_ventana()
    if ventana:
        if user32.IsIconic(ventana):
            user32.ShowWindow(ventana, 9)
        user32.SetForegroundWindow(ventana)
    return bool(ventana)


class _Tocado(ctypes.Structure):
    _fields_ = [("tam", wintypes.UINT), ("cuando", wintypes.DWORD)]


def hay_alguien():
    """¿Se ha usado el teclado o el ratón en el último medio minuto?"""
    t = _Tocado(ctypes.sizeof(_Tocado))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(t))
    return (kernel32.GetTickCount() - t.cuando) & 0xFFFFFFFF < 30_000


def entrenando():
    mutex = kernel32.OpenMutexW(0x100000, False, ENTRENANDO)
    if mutex:
        kernel32.CloseHandle(mutex)
    return bool(mutex)


def esperar(condicion, segundos):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.3)
    return False


def apertura():
    """Lo elegido en los ajustes: palmadas, voz, canción y pantalla."""
    cargar_musica()
    import apertura as modulo
    return modulo.leer(CARPETA)


def cargar_musica():
    if str(CARPETA) not in sys.path:
        sys.path.append(str(CARPETA))
    import musica
    return musica


def poner_cancion(uri, intentada):
    """Directa si Spotify está abierto; si no, lo abre y la busca."""
    try:
        musica = cargar_musica()
        try:
            musica._cli("play", uri, espera=4)
            anotar("Spotify: suena la canción")
            return
        except musica.ErrorConexion:
            intentada.set()
        musica.preparar(60)
        musica._cli("play", uri)
        anotar("Spotify abierto: suena la canción")
        ventana_abierta()   # Spotify se pone delante al arrancar
    except Exception as e:  # sin música, Nimbo se abre igual
        anotar(f"Sin música: {e}")
    finally:
        intentada.set()


def preparar_spotify():
    """Lo deja abierto y minimizado, para que la canción de las palmadas suene antes."""
    exe = Path(os.environ.get("APPDATA", "")) / "Spotify" / "Spotify.exe"
    if not exe.is_file() or not apertura()["uri"]:
        return
    cargar_musica()     # ya cargado cuando lleguen las palmadas
    time.sleep(10)      # que no compita con el arranque de Windows y de server.py
    lista = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Spotify.exe", "/NH"], capture_output=True, text=True, errors="replace",
                           stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    if "spotify.exe" not in lista.lower():
        subprocess.Popen([str(exe), "--minimized"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        anotar("Spotify abierto y minimizado")


def despertar(motivo="Dos palmadas", cancion=False):
    anotar(motivo)
    try:
        uri = cancion and apertura()["uri"]
        if uri and not buscar_ventana():
            # Lo primero, y la ventana espera a que suene: a la vez, Chrome retrasa la canción varios segundos
            intentada = threading.Event()
            threading.Thread(target=poner_cancion, args=(uri, intentada), daemon=True).start()
            intentada.wait(2)
        if not freellmapi_responde():
            arrancar_freellmapi()  # no se espera: los saludos y las órdenes sencillas no lo necesitan
        if not servidor_responde():
            arrancar_servidor()
            if not esperar(servidor_responde, 40):
                anotar("server.py no responde; mira server.log")
                return
        if ventana_abierta():
            anotar("Ya estaba abierta")
            return
        abrir_ventana()
        anotar("Ventana abierta")
    except OSError as e:
        anotar(f"No se ha podido arrancar: {e!r}")


def main():
    if "--abrir" in sys.argv:  # acceso directo del escritorio
        return despertar("Abierto desde el icono")
    if "--entrenar" in sys.argv:
        return entrenar()
    if "--entrenar-voz" in sys.argv:
        return entrenar_voz()
    probar = "--probar" in sys.argv
    if not probar:
        mutex = kernel32.CreateMutexW(None, False, "Local\\NimboPalmadas")  # noqa: F841 (se mantiene abierto)
        if ctypes.get_last_error() == 183:
            return  # ya hay otro escuchando
    anotar("Escucho palmadas" + (" (prueba: no abre nada; Ctrl+C para salir)" if probar else ""))
    if not probar and not servidor_responde():
        arrancar_servidor()  # ya preparado, las palmadas abren la página al instante
    activo = {"escucha": True}
    if not probar:
        def salir():
            servidor["parado"] = True
            anotar("Cerrado desde el icono")
            icono.quitar()
            parar_servidor()
            os._exit(0)

        def reiniciar():
            anotar("Reinicio pedido desde el icono")
            parar_servidor()
            arrancar_servidor()

        icono = Icono(CARPETA / "nimbo.ico", lambda: despertar("Abierto desde el icono o el atajo"), [
            (tr("Abrir Nimbo") + "\tCtrl+Alt+N", lambda: despertar("Abierto desde el icono"), None),
            (tr("Escuchar palmadas y «Nimbo, despierta»"), lambda: activo.update(escucha=not activo["escucha"]), lambda: activo["escucha"]),
            (tr("Reiniciar el servidor"), reiniciar, None), (tr("Cerrar Nimbo del todo"), salir, None)], anotar)
        threading.Thread(target=vigilar, args=(icono.avisar,), daemon=True).start()
        threading.Thread(target=preparar_spotify, daemon=True).start()
    llamada = Llamada()
    try:
        from oido import Oido
        oido = Oido()
    except Exception as e:  # sin el modelo se sigue como siempre
        oido = None
        anotar(f"Sin red de sonidos: {type(e).__name__}")
    red = lambda d: "" if not d.oida else f" | red: palmada={d.oida[0]:.2f} {d.oida[1]}={d.oida[2]:.2f}"  # noqa: E731
    avisado, perdido, contado = False, 0.0, False
    while True:
        detector = Detector(oido=oido)
        for bloque in escuchar_microfono():
            if avisado:
                anotar("Micrófono recuperado")
                avisado = False
            detector.pareja = None
            if not activo["escucha"]:
                continue
            if llamada.procesar(bloque) and not entrenando() and apertura()["voz"]:
                if probar:
                    anotar("¡Nimbo, despierta!")
                else:
                    despertar("Nimbo, despierta")
                    break
            if detector.procesar(bloque):
                if entrenando() or not apertura()["palmadas"]:
                    continue
                if probar:
                    anotar("¡Dos palmadas!")
                else:
                    anotar(f"Aceptado: {resumen(detector.pareja)}{red(detector)}")
                    despertar(cancion=True)
                    break  # descarta el sonido acumulado mientras arrancaba
            elif detector.pareja and detector.motivo != "flojo":
                anotar(f"Descartado: {detector.motivo} {resumen(detector.pareja)}{red(detector)}")
        else:
            if not avisado:
                anotar("Micrófono no disponible; reintento")
                avisado, espera, perdido = True, 0.5, time.monotonic()
            if not probar and not contado and activo["escucha"] and time.monotonic() - perdido > 60 and hay_alguien():
                contado = True      # una sola vez, y cuando haya alguien para leerlo
                icono.avisar(tr("No encuentro el micrófono, así que no oigo palmadas. Ábrame con Ctrl+Alt+N y escríbame."))
            time.sleep(espera)
            espera = min(espera * 2, 10)
            continue
        time.sleep(ENFRIAMIENTO)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
