"""Control del PC: volumen, música, brillo, bloqueo y capturas. Lista cerrada de acciones, sin comandos libres."""
import ctypes
import re
import struct
import subprocess
import threading
import time
import zlib
from ctypes import wintypes
from pathlib import Path

from conexiones import ErrorConexion
from tareas import a_cifras, plano

TECLAS = {"pausa": 0xB3, "siguiente": 0xB0, "anterior": 0xB1, "parar": 0xB2}


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, texto):
        super().__init__()
        ctypes.oledll.ole32.CLSIDFromString(texto, ctypes.byref(self))


def _metodo(objeto, indice, *tipos):
    tabla = ctypes.cast(ctypes.cast(objeto, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    funcion = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipos)(tabla[indice])

    def llamar(*datos):
        if funcion(objeto, *datos) < 0:
            raise ErrorConexion("Windows no me deja cambiar el volumen ahora mismo.")
    return llamar


def _soltar(o):
    if o:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(ctypes.cast(o, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[2])(o)


def _con_altavoz(hacer, interfaz="{5CDF2C82-841E-4546-9722-0CF74078229A}"):
    """Abre el altavoz predeterminado (IAudioEndpointVolume), llama a «hacer» y lo suelta."""
    ole = ctypes.windll.ole32
    ole.CoInitializeEx(None, 0)
    objetos = [ctypes.c_void_p() for _ in range(3)]
    try:
        if ole.CoCreateInstance(ctypes.byref(_GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 1,
                                ctypes.byref(_GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), ctypes.byref(objetos[0])) < 0:
            raise ErrorConexion("No encuentro los altavoces.")
        _metodo(objetos[0], 4, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)(0, 1, ctypes.byref(objetos[1]))
        _metodo(objetos[1], 3, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)(
            ctypes.byref(_GUID(interfaz)), 1, None, ctypes.byref(objetos[2]))
        return hacer(objetos[2])
    finally:
        for o in reversed(objetos):
            _soltar(o)
        ole.CoUninitialize()


def leer_volumen():
    def leer(o):
        v = ctypes.c_float()
        _metodo(o, 9, ctypes.c_void_p)(ctypes.byref(v))
        return round(v.value * 100)
    return _con_altavoz(leer)


def poner_volumen(n):
    n = max(0, min(100, int(n)))
    _con_altavoz(lambda o: (_metodo(o, 7, ctypes.c_float, ctypes.c_void_p)(n / 100, None),
                            _metodo(o, 14, wintypes.BOOL, ctypes.c_void_p)(False, None)))
    return n


def silenciar(si):
    _con_altavoz(lambda o: _metodo(o, 14, wintypes.BOOL, ctypes.c_void_p)(bool(si), None))


def _programa(pid):
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    nombre, n = ctypes.create_unicode_buffer(400), wintypes.DWORD(400)
    if p := k.OpenProcess(0x1000, False, pid):
        k.QueryFullProcessImageNameW(p, 0, nombre, ctypes.byref(n))
        k.CloseHandle(p)
    return nombre.value.lower().rsplit("\\", 1)[-1]


def volumen_spotify(calcular):
    """Volumen de Spotify en el mezclador de Windows (0 a 1). «calcular» recibe el actual y da el nuevo, o None."""
    def mirar(gestor):
        lista, cuantas, vistos = ctypes.c_void_p(), ctypes.c_int(), []
        _metodo(gestor, 5, ctypes.c_void_p)(ctypes.byref(lista))
        try:
            _metodo(lista, 3, ctypes.c_void_p)(ctypes.byref(cuantas))
            for i in range(cuantas.value):
                sesion, control, volumen = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
                try:
                    _metodo(lista, 4, ctypes.c_int, ctypes.c_void_p)(i, ctypes.byref(sesion))
                    _metodo(sesion, 0, ctypes.c_void_p, ctypes.c_void_p)(ctypes.byref(_GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")), ctypes.byref(control))
                    pid = wintypes.DWORD()
                    _metodo(control, 14, ctypes.c_void_p)(ctypes.byref(pid))
                    if _programa(pid.value) != "spotify.exe":
                        continue
                    _metodo(sesion, 0, ctypes.c_void_p, ctypes.c_void_p)(ctypes.byref(_GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")), ctypes.byref(volumen))
                    v = ctypes.c_float()
                    _metodo(volumen, 4, ctypes.c_void_p)(ctypes.byref(v))
                    vistos.append(v.value)
                    if (nuevo := calcular(v.value)) is not None:
                        _metodo(volumen, 3, ctypes.c_float, ctypes.c_void_p)(max(0.0, min(1.0, nuevo)), None)
                finally:
                    for o in (volumen, control, sesion):
                        _soltar(o)
        finally:
            _soltar(lista)
        return vistos
    return _con_altavoz(mirar, "{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")


class Atenuador:
    """Baja Spotify mientras Nimbo habla y lo deja como estaba, aunque la página se cierre a medias."""
    PARTE, MAXIMO = 0.22, 20

    def __init__(self, archivo):
        self.archivo = Path(archivo)     # si el servidor se corta a medias, al volver se repone el volumen
        self.cerrojo = threading.Lock()
        self.antes = self.reloj = None
        try:
            self.antes = float(self.archivo.read_text())
        except (OSError, ValueError):
            pass

    def bajar(self):
        with self.cerrojo:
            if self.reloj:
                self.reloj.cancel()
            if self.antes is None:
                v = volumen_spotify(lambda v: None)
                if not v or v[0] < 0.05:
                    return
                self.antes = v[0]
                self.archivo.write_text(str(v[0]))
                self._mover(v[0] * self.PARTE)
            self.reloj = threading.Timer(self.MAXIMO, self.subir)
            self.reloj.daemon = True
            self.reloj.start()

    def subir(self):
        with self.cerrojo:
            if self.reloj:
                self.reloj.cancel()
                self.reloj = None
            if self.antes is None:
                return
            baja, antes = self.antes * self.PARTE, self.antes
            # si entretanto lo ha movido el usuario, manda lo suyo
            v = volumen_spotify(lambda v: None)
            if v and abs(v[0] - baja) < 0.02:
                self._mover(antes)
            if v:       # con Spotify cerrado se guarda para cuando vuelva
                self.antes = None
                self.archivo.unlink(missing_ok=True)

    @staticmethod
    def _mover(meta):
        """En seis pasos, para que no se note el corte."""
        desde = (volumen_spotify(lambda v: None) or [meta])[0]
        for i in range(1, 7):
            volumen_spotify(lambda v, i=i: desde + (meta - desde) * i / 6)
            time.sleep(0.02)


def tecla(nombre):
    codigo = TECLAS[nombre]
    ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
    ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)


def ventana(mini):
    """Encoge la ventana de Nimbo en una esquina, por encima de las demás, o la devuelve a pantalla completa."""
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int] * 4, wintypes.UINT]
    u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    v = u.FindWindowW("Chrome_WidgetWin_1", "Nimbo")
    if not v:
        raise ErrorConexion("Eso solo puedo hacerlo en mi propia ventana.")
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    u.PostMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    u.IsIconic.argtypes = [ctypes.c_void_p]

    def completa():
        r = wintypes.RECT()
        u.GetWindowRect(v, ctypes.byref(r))
        return (r.left, r.top, r.right, r.bottom) == (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))

    def f11(quiero):
        u.PostMessageW(v, 0x100, 0x7A, 0x00570001)
        u.PostMessageW(v, 0x101, 0x7A, -0x3FA8FFFF)
        fin = time.monotonic() + 2
        while completa() != quiero and time.monotonic() < fin:
            time.sleep(0.05)
        time.sleep(0.2)

    if u.IsIconic(v):
        u.ShowWindow(v, 9)
    if completa():
        if not mini:
            return
        f11(False)      # a pantalla completa, Chrome no deja cambiar el tamaño
    zona = wintypes.RECT()
    u.SystemParametersInfoW(0x30, 0, ctypes.byref(zona), 0)     # pantalla sin la barra de tareas
    libre_x, libre_y = zona.right - zona.left, zona.bottom - zona.top
    ancho, alto = (320, 340) if mini else (min(1200, libre_x), min(800, libre_y))
    x, y = (zona.right - ancho - 8, zona.bottom - alto - 8) if mini else (zona.left + (libre_x - ancho) // 2, zona.top + (libre_y - alto) // 2)
    u.ShowWindow(v, 9)      # por si estaba minimizada o maximizada
    u.SetWindowPos(v, ctypes.c_void_p(-1 if mini else -2), x, y, ancho, alto, 0x40)
    if not mini:
        f11(True)


def _powershell(guion, espera=8):
    """Solo para guiones fijos de este archivo; lo único variable son números enteros."""
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", guion], capture_output=True, text=True,
                           timeout=espera, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        raise ErrorConexion("Windows no ha contestado a tiempo.") from None
    if r.returncode:
        raise ErrorConexion("Este equipo no permite hacer eso.")
    return r.stdout.strip()


def leer_brillo():
    return int(_powershell("$ErrorActionPreference='Stop'; (Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness | "
                           "Select-Object -First 1).CurrentBrightness"))


def poner_brillo(n):
    n = max(5, min(100, int(n)))    # nunca a oscuras del todo
    _powershell("$ErrorActionPreference='Stop'; Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | "
                f"Select-Object -First 1 | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1; Brightness=[byte]{n}}} | Out-Null")
    return n


def mas_pesados():
    """Programas que más procesador usan durante un segundo."""
    datos = _powershell("$a=@{}; Get-Process | ForEach-Object { $a[$_.Id]=$_.CPU }; Start-Sleep -Milliseconds 1000; "
                        "Get-Process | Where-Object { $_.CPU -and $a.ContainsKey($_.Id) } | Group-Object ProcessName | ForEach-Object { "
                        "$c=0; $m=0; foreach($p in $_.Group){ $c+=$p.CPU-$a[$p.Id]; $m+=$p.WorkingSet64 }; "
                        "'{0}|{1}|{2}' -f $_.Name,[int]($c*100/[Environment]::ProcessorCount),[int]($m/1MB) }", 15)
    filas = [f.split("|") for f in datos.splitlines() if f.count("|") == 2]
    return sorted(((n, int(c), int(m)) for n, c, m in filas if n not in ("Idle", "powershell")), key=lambda x: (-x[1], -x[2]))[:6]


class _Cabecera(ctypes.Structure):
    _fields_ = [("tam", wintypes.DWORD), ("ancho", wintypes.LONG), ("alto", wintypes.LONG), ("planos", wintypes.WORD), ("bits", wintypes.WORD),
                ("comp", wintypes.DWORD), ("bytes", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG), ("u", wintypes.DWORD), ("i", wintypes.DWORD)]


def captura(carpeta):
    """Guarda la pantalla en PNG dentro de la carpeta indicada y devuelve el nombre."""
    png = pantalla()
    destino = Path(carpeta)
    destino.mkdir(exist_ok=True)
    nombre = time.strftime("captura %Y-%m-%d %H.%M.%S.png")
    (destino / nombre).write_bytes(png)
    return nombre


def pantalla():
    """Lo que se ve ahora, en PNG."""
    import numpy as np
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f in (user.GetDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
        f.restype = ctypes.c_void_p
    gdi.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    gdi.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi.CreateCompatibleDC.argtypes = gdi.DeleteDC.argtypes = gdi.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi.BitBlt.argtypes = [ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    user.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    ancho, alto = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    pantalla = user.GetDC(None)
    copia = gdi.CreateCompatibleDC(pantalla)
    mapa = gdi.CreateCompatibleBitmap(pantalla, ancho, alto)
    try:
        previo = gdi.SelectObject(copia, mapa)
        gdi.BitBlt(copia, 0, 0, ancho, alto, pantalla, 0, 0, 0x00CC0020)
        gdi.SelectObject(copia, previo)
        datos = np.empty((alto, ancho, 4), np.uint8)
        c = _Cabecera(40, ancho, -alto, 1, 32)
        if gdi.GetDIBits(copia, mapa, 0, alto, datos.ctypes.data, ctypes.byref(c), 0) != alto:
            raise ErrorConexion("No he podido capturar la pantalla.")
    finally:
        gdi.DeleteObject(mapa)
        gdi.DeleteDC(copia)
        user.ReleaseDC(None, pantalla)
    filas = np.zeros((alto, ancho * 3 + 1), np.uint8)
    filas[:, 1:] = datos[:, :, 2::-1].reshape(alto, -1)
    trozo = lambda t, v: struct.pack(">I", len(v)) + t + v + struct.pack(">I", zlib.crc32(t + v))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas.tobytes(), 3)) + trozo(b"IEND", b""))


def responder(mensaje, carpeta):
    """Órdenes sobre el PC. Devuelve {"texto", ...} o None."""
    t = re.sub(r"^\W*(?:(?:oye|hola|nimbo|por favor|puedes|venga)\b[\s,]*)+|[\s,.!?]*(?:\b(?:por favor|nimbo|gracias)\b[\s.!?]*)*$", "",
               plano(a_cifras(mensaje)))
    n = re.search(r"\b(\d{1,3})\b", t)
    musica = r"(?: (?:la|el|esta|este|lo))?(?: (?:musica|cancion|video|spotify|youtube|reproduccion|tema|pista))"
    if re.search(r"\b(volumen|sonido)\b", t) or t == "quita el silencio" or re.fullmatch(r"(?:sube|baja)(?:lo|le)?(?: (?:un poco|mucho|mas|al maximo|a tope))?|(?:sube|baja)(?:me)? (?:un poco |mucho )?la musica(?: un poco| mucho| al maximo)?|mas (?:alto|bajo)|ponlo al \d{1,3}|(?:pon|ponlo) (?:al maximo|a tope)|silencia(?:lo)?(?: el (?:pc|ordenador))?|mutea(?:lo)?|desmutea(?:lo)?", t):
        if re.search(r"\b(tu voz|avisos?)\b", t):
            return None
        if re.match(r"(?:quita|activa|vuelve a poner|devuelve|recupera|desmutea|reactiva)\b", t) and not re.match(r"quita(?:me)? (?:el )?(?:volumen|sonido)", t) or "quita el silencio" in t:
            silenciar(False)
            return {"texto": "Con sonido."}
        if re.match(r"(?:silencia|mutea|quita|apaga|corta)", t):
            silenciar(True)
            return {"texto": "Silenciado.", "mudo": True}
        if n and re.search(r"\b(?:al?|en|pon|ponlo)\b|volumen \d", t) and not re.search(r"\b(?:sube|baja)\w* (?:el volumen )?(?:un )?\d+$", t):
            return {"texto": f"Volumen al {poner_volumen(int(n[1]))} por ciento."}
        if re.search(r"\b(maximo|tope)\b", t):
            return {"texto": f"Volumen al {poner_volumen(100)} por ciento."}
        if re.search(r"\b(mitad|medio)\b", t):
            return {"texto": f"Volumen al {poner_volumen(leer_volumen() // 2 if re.match(r'(?:baja|reduce)', t) else 50)} por ciento."}
        if re.search(r"\b(minimo)\b", t):
            return {"texto": f"Volumen al {poner_volumen(5)} por ciento."}
        if m := re.match(r"(sube|mas alto|aumenta|baja|mas bajo|reduce|menos)", t):
            paso = int(n[1]) if n else 25 if "mucho" in t else 6 if "poco" in t else 12
            return {"texto": f"Volumen al {poner_volumen(leer_volumen() + (paso if m[1] in ('sube', 'mas alto', 'aumenta') else -paso))} por ciento."}
        if re.match(r"(?:que volumen|cual es el volumen|a cuanto|cuanto volumen|como esta el volumen)\b(?! de)", t):
            return {"texto": f"El volumen está al {leer_volumen()} por ciento."}
        return None
    if re.search(r"\bbrillo\b", t):
        if n:
            nuevo = int(n[1]) if not re.match(r"(?:sube|baja)\w* (?:el brillo )?(?:un )?\d+$", t) else leer_brillo() + (int(n[1]) if t.startswith("sube") else -int(n[1]))
        elif re.search(r"\b(maximo|tope)\b", t):
            nuevo = 100
        elif re.search(r"\b(minimo)\b", t):
            nuevo = 10
        elif re.search(r"\b(mitad|medio)\b", t):
            nuevo = 50
        elif m := re.match(r"(sube|aumenta|mas|baja|reduce|menos)", t):
            nuevo = leer_brillo() + (20 if m[1] in ("sube", "aumenta", "mas") else -20)
        else:
            return {"texto": f"El brillo está al {leer_brillo()} por ciento."} if re.match(r"(?:que brillo|cual es el brillo|a cuanto|cuanto brillo|como esta el brillo)\b(?! de)", t) else None
        return {"texto": f"Brillo al {poner_brillo(nuevo)} por ciento."}
    if re.fullmatch(rf"(?:pausa|pausala|pausalo|pausa{musica}|para{musica}|deten{musica}|quita{musica})", t):
        tecla("pausa")
        return {"texto": "Hecho."}
    if re.fullmatch(rf"(?:reanuda|continua|sigue con|dale al play|play|quita la pausa|reproduce)(?:{musica})?|pon la musica|sigue la musica", t):
        tecla("pausa")
        return {"texto": "Hecho."}
    if re.fullmatch(r"(?:(?:pon|pasa|salta|cambia)(?:me)?(?: a| de)? ?)?(?:la |esta )?(?:siguiente|proxima|otra)?(?: ?(?:cancion|tema|pista))?", t) \
            and re.search(r"siguiente|proxima|otra cancion|(?:pasa|salta|cambia)\w* (?:de |la |esta )?(?:cancion|tema|pista)", t):
        tecla("siguiente")
        return {"texto": "Siguiente."}
    if re.fullmatch(r"(?:(?:pon|vuelve a)(?:me)? )?(?:la )?(?:cancion |pista )?anterior(?: cancion| pista)?", t) and re.search(r"cancion|pista|pon|vuelve", t):
        tecla("anterior")
        time.sleep(0.15)
        tecla("anterior")   # la primera pulsación solo vuelve al principio
        return {"texto": "La anterior."}
    if re.fullmatch(r"bloquea(?:me)?(?: el (?:pc|ordenador|equipo)| la pantalla| la sesion)", t):
        return {"texto": "Bloqueado.", "despues": ctypes.windll.user32.LockWorkStation}
    if re.fullmatch(r"(?:haz|hazme|toma|saca|sacame)(?: una| un| 1)? (?:captura|foto|pantallazo)(?: de (?:la )?pantalla)?|captura(?: la)? pantalla|pantallazo", t):
        captura(Path(carpeta) / "capturas")
        return {"texto": "Captura guardada en la carpeta capturas de Nimbo."}
    if re.search(r"\b(?:que|quien|cual)\b.*\b(?:ralentiza\w*|ralentizando|consume|consumiendo|gasta|gastando|usa mas|frena\w*|lento)\b", t) \
            and re.search(r"\b(?:pc|ordenador|equipo|procesador|cpu|memoria|programa|lento)\b", t):
        p = mas_pesados()
        if not p:
            return {"texto": "No veo ningún programa destacado."}
        return {"texto": f"El que más trabaja ahora es {p[0][0]}, con un {p[0][1]} por ciento del procesador.",
                "panel": {"titulo": "Programas más pesados", "filas": [{"titulo": f"{a} · {c} %", "detalle": f"{m} MB de memoria", "peso": c} for a, c, m in p]}}
    return None
