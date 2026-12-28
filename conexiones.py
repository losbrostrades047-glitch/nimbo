"""Internet y cuentas de Nimbo: el tiempo, noticias, búsquedas, correo y calendario.

Los ajustes se guardan en .ajustes.json. Las contraseñas y direcciones privadas van cifradas
con DPAPI: solo se pueden descifrar desde esta cuenta de Windows, y nunca vuelven a la página.
El contenido del correo y del calendario no se envía al modelo de lenguaje. Un correo solo sale
cuando el usuario confirma el borrador, con un clic o diciendo «envíalo».
"""

import base64
import ctypes
import email
import email.policy
import html
import imaplib
import json
import os
import re
import smtplib
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from datetime import datetime, timedelta, timezone, tzinfo
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

import idiomas


class ZonaDelEquipo(tzinfo):
    """La hora de este ordenador, con sus cambios de verano. Vale en cualquier país."""

    @staticmethod
    def _local(d):
        return time.localtime(time.mktime((d.year, d.month, d.day, d.hour, d.minute, d.second, d.weekday(), 0, -1)))

    def utcoffset(self, d):
        return timedelta(seconds=self._local(d).tm_gmtoff) if d else None

    def dst(self, d):
        return timedelta(hours=1) if d and self._local(d).tm_isdst > 0 else timedelta(0)

    def tzname(self, d):
        return self._local(d).tm_zone if d else "local"

    def fromutc(self, d):
        s = (d.replace(tzinfo=None) - datetime(1970, 1, 1)) // timedelta(seconds=1)
        return datetime(*time.localtime(s)[:6], d.microsecond, tzinfo=self)


# Nombre de la zona en Windows -> nombre universal, que trae las reglas del cambio de hora
ZONAS = dict(x.split("=") for x in """Romance=Europe/Madrid;W. Europe=Europe/Berlin;Central Europe=Europe/Budapest;Central European=Europe/Warsaw;GMT=Europe/London;Greenwich=Atlantic/Reykjavik
E. Europe=Europe/Chisinau;FLE=Europe/Kiev;GTB=Europe/Bucharest;Turkey=Europe/Istanbul;Russian=Europe/Moscow;Israel=Asia/Jerusalem;South Africa=Africa/Johannesburg;Morocco=Africa/Casablanca
W. Central Africa=Africa/Lagos;Egypt=Africa/Cairo;Eastern=America/New_York;Central=America/Chicago;Mountain=America/Denver;US Mountain=America/Phoenix;Pacific=America/Los_Angeles
Alaskan=America/Anchorage;Hawaiian=Pacific/Honolulu;Atlantic=America/Halifax;Newfoundland=America/St_Johns;Central Standard Time (Mexico)=America/Mexico_City;Central America=America/Guatemala
SA Pacific=America/Bogota;SA Western=America/La_Paz;SA Eastern=America/Cayenne;Venezuela=America/Caracas;Pacific SA=America/Santiago;Paraguay=America/Asuncion;Argentina=America/Buenos_Aires
Montevideo=America/Montevideo;E. South America=America/Sao_Paulo;Cuba=America/Havana;Azores=Atlantic/Azores;India=Asia/Kolkata;China=Asia/Shanghai;Tokyo=Asia/Tokyo;Korea=Asia/Seoul
Singapore=Asia/Singapore;Arabian=Asia/Dubai;Arab=Asia/Riyadh;AUS Eastern=Australia/Sydney;E. Australia=Australia/Brisbane;AUS Central=Australia/Darwin;Cen. Australia=Australia/Adelaide
W. Australia=Australia/Perth;New Zealand=Pacific/Auckland""".replace("\n", ";").split(";"))


def zona_del_equipo():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation") as k:
            nombre = winreg.QueryValueEx(k, "TimeZoneKeyName")[0].split("\0")[0]
        return ZoneInfo(ZONAS.get(nombre) or ZONAS[nombre.removesuffix(" Standard Time")])
    except (ImportError, OSError, KeyError, ValueError):
        return ZonaDelEquipo()


MADRID = zona_del_equipo()      # la hora de aquí, sea donde sea
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SERVIDORES = {
    "gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
    "yahoo.com": "imap.mail.yahoo.com", "yahoo.es": "imap.mail.yahoo.com",
    "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com",
}
ENVIO = {"imap.gmail.com": ("smtp.gmail.com", 465), "imap.mail.yahoo.com": ("smtp.mail.yahoo.com", 465),
         "imap.mail.me.com": ("smtp.mail.me.com", 587)}
VOCES = ("cine", "local", "george", "daniel")
DIRECCION = re.compile(r"[^\s@\"\\<>,;:()]+@[^\s@\"\\<>,;:()]+\.[^\s@\"\\<>,;:().]{2,}")
MICROSOFT = re.compile(r"@(outlook|hotmail|live|msn)\.", re.I)


class ErrorConexion(Exception):
    """Mensaje apto para decirlo en voz alta, sin datos secretos."""


# ---------- Ajustes cifrados ----------

class _Blob(ctypes.Structure):
    _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(funcion, datos):
    entrada = _Blob(len(datos), ctypes.cast(ctypes.create_string_buffer(datos, len(datos)), ctypes.POINTER(ctypes.c_char)))
    salida = _Blob()
    # 1 = sin ventanas de Windows
    if not getattr(ctypes.windll.crypt32, funcion)(ctypes.byref(entrada), None, None, None, None, 1, ctypes.byref(salida)):
        raise ErrorConexion("Windows no ha podido proteger o leer esa clave.")
    try:
        return ctypes.string_at(salida.p, salida.n)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(salida.p, ctypes.c_void_p))


def cifrar(texto):
    return base64.b64encode(_dpapi("CryptProtectData", texto.encode("utf-8"))).decode("ascii")


def descifrar(texto):
    return _dpapi("CryptUnprotectData", base64.b64decode(texto)).decode("utf-8")


# Servicios de IA que se pueden poner desde los ajustes: comienzo de la clave, dirección y modelos preferidos
SERVICIOS_IA = {"Groq": (("gsk_",), "https://api.groq.com/openai/v1", ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile")),
                "Gemini": (("AIza", "AQ."), "https://generativelanguage.googleapis.com/v1beta/openai", ("gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash")),
                "OpenRouter": (("sk-or-",), "https://openrouter.ai/api/v1", ())}


def probar_ia(clave):
    """Comprueba la clave pidiendo la lista de modelos y la devuelve cifrada, lista para guardar."""
    nombre = next((n for n, (inicios, *_) in SERVICIOS_IA.items() if clave.startswith(inicios)), None)
    if not nombre or not re.fullmatch(r"[\w.-]{20,300}", clave):
        raise ErrorConexion("Esa clave no parece de Groq, Google ni OpenRouter.")
    _, base, preferidos = SERVICIOS_IA[nombre]
    try:
        if nombre == "OpenRouter":      # su lista de modelos es pública: la clave se mira aparte
            _pedir_ia(base + "/key", clave)
        hay = [str(m.get("id", "")).removeprefix("models/") for m in json.loads(_pedir_ia(base + "/models", clave)).get("data", [])]
    except urllib.error.HTTPError as e:
        raise ErrorConexion("Esa clave no funciona. Revísala." if e.code in (400, 401, 403) else "La IA no responde ahora mismo.") from None
    except (OSError, ValueError):
        raise ErrorConexion("La IA no responde ahora mismo. Comprueba tu conexión.") from None
    modelos = [m for m in preferidos if m in hay] or [m for m in hay if m.endswith(":free")][:3]
    if not modelos:
        raise ErrorConexion("Esa clave no tiene ningún modelo disponible.")
    return {"proveedor": nombre, "clave": cifrar(clave), "modelos": modelos}


def _pedir_ia(url, clave):
    with urllib.request.build_opener(_SinSaltos).open(urllib.request.Request(url, headers={"Authorization": f"Bearer {clave}", "User-Agent": "nimbo/1.0"}), timeout=10) as r:
        return r.read(8_000_000)


class _SinSaltos(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None     # la clave no se reenvía a otro sitio


def _corto(valor, maximo, que):
    valor = re.sub(r"\s+", " ", str(valor or "")).strip()
    if len(valor) > maximo or any(ord(c) < 32 for c in valor):
        raise ErrorConexion(f"{que}: no es válido.")
    return valor


def rescatar(archivo, dentro):
    """Un archivo de datos dañado se aparta, y se recupera el de la última copia diaria que se lea bien."""
    try:
        os.replace(archivo, archivo.with_suffix(f".dañado-{int(time.time())}"))
    except OSError:
        pass
    for copia in sorted((archivo.parents[dentro.count("/")] / "copias").glob("diaria-*"), reverse=True):
        try:
            datos = json.loads((copia / dentro).read_text(encoding="utf-8"))
            if isinstance(datos, dict):
                print(f"{dentro} estaba dañado: recuperado de {copia.name}.", flush=True)
                return datos
        except (OSError, ValueError):
            continue
    print(f"{dentro} estaba dañado y no hay copia: empieza de cero.", flush=True)
    return {}


class Ajustes:
    def __init__(self, archivo, trato):
        self.archivo = Path(archivo)
        self.cerrojo = threading.RLock()
        self.datos = {"trato": trato, "ciudad": None, "correos": [], "calendarios": [], "webs": [], "buscador": "",
                      "contactos": [], "canales": [], "programas": [], "voz": "cine", "youtube": {}, "idioma": "", "ia": {},
                      "avisos": {"activos": True, "desde": "23:00", "hasta": "09:00"}, "apertura": {}}
        try:
            self.datos.update(json.loads(self.archivo.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (ValueError, TypeError):
            self.datos.update(rescatar(self.archivo, ".ajustes.json"))
        except OSError as e:
            print(f"No se han podido leer los ajustes ({type(e).__name__}).", flush=True)
        idiomas.poner_base(self.datos["idioma"])

    def _guardar(self, **cambios):
        with self.cerrojo:
            nuevos = {**self.datos, **cambios}
            temporal = self.archivo.with_suffix(".tmp")
            temporal.write_text(json.dumps(nuevos, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporal, self.archivo)
            self.datos = nuevos
        idiomas.poner_base(nuevos["idioma"])

    def publicos(self):
        """Lo que ve la página: ningún secreto, ni siquiera cifrado."""
        d = self.datos
        return {
            "trato": d["trato"], "ciudad": (d["ciudad"] or {}).get("nombre", ""),
            "correos": [{"id": c["id"], "nombre": c["direccion"]} for c in d["correos"]],
            "calendarios": [{"id": c["id"], "nombre": c["nombre"]} for c in d["calendarios"]],
            "webs": [{"id": w["id"], "nombre": w["nombre"], "detalle": urlsplit(w["url"]).hostname} for w in d["webs"]],
            "contactos": [{"id": x["id"], "nombre": x["nombre"], "detalle": x["direccion"]} for x in d["contactos"]],
            "canales": [{"id": x["id"], "nombre": x["nombre"]} for x in d["canales"]],
            "programas": [{"id": x["id"], "nombre": x["nombre"]} for x in d["programas"]],
            "buscador": bool(d["buscador"]), "voz": d["voz"], "idioma": d["idioma"], "ia": d["ia"].get("proveedor", ""),
            "youtube": [{"id": "canal", "nombre": d["youtube"]["canal"]}] if d["youtube"].get("token") else [],
            "avisos": d["avisos"],
            "youtube_archivo": bool(d["youtube"].get("cliente")),
        }

    def aplicar(self, peticion):
        """Ejecuta un cambio pedido desde el panel y devuelve un mensaje de confirmación."""
        accion = peticion.get("accion")
        if accion == "perfil":
            trato = _corto(peticion.get("trato"), 40, "El nombre")
            if re.search(r"[^\w\s.'-]", trato):
                raise ErrorConexion("El nombre solo puede llevar letras.")
            texto = _corto(peticion.get("ciudad"), 60, "La ciudad")
            ciudad = self.datos["ciudad"] if texto and texto == (self.datos["ciudad"] or {}).get("nombre") \
                else buscar_ciudad(texto) if texto else None
            self._guardar(trato=trato, ciudad=ciudad)
            return "Perfil guardado."
        if accion == "correo":
            return self._anadir_correo(peticion)
        if accion == "calendario":
            nombre = _corto(peticion.get("nombre"), 40, "El nombre") or "Calendario"
            url = str(peticion.get("url") or "").strip().replace("webcal://", "https://", 1)
            if not re.match(r"https://[^\s/@]+\.[^\s/@]+/", url) or len(url) > 1000:
                raise ErrorConexion("Pega la dirección secreta en formato iCal: empieza por https:// y acaba en .ics.")
            if "BEGIN:VCALENDAR" not in descargar(url, 8_000_000)[:2000]:
                raise ErrorConexion("Esa dirección no contiene un calendario.")
            self._sumar("calendarios", {"nombre": nombre, "url": cifrar(url)})
            return "Calendario conectado."
        if accion == "web":
            nombre = _corto(peticion.get("nombre"), 40, "El nombre")
            url = str(peticion.get("url") or "").strip()
            if url and "://" not in url:
                url = "https://" + url
            partes = urlsplit(url)
            if not nombre or partes.scheme != "https" or "." not in (partes.hostname or "") or "@" in partes.netloc \
                    or re.search(r"[\s\"<>\\^`{|}]", url) or len(url) > 500:
                raise ErrorConexion("Hacen falta un nombre y una dirección https:// válida.")
            self._sumar("webs", {"nombre": nombre, "url": url})
            return f"Listo. Di «abre {nombre}»."
        if accion == "contacto":
            nombre = _corto(peticion.get("nombre"), 40, "El nombre")
            direccion = _corto(peticion.get("direccion"), 120, "La dirección").lower()
            if not nombre or not DIRECCION.fullmatch(direccion):
                raise ErrorConexion("Hacen falta un nombre y una dirección de correo válida.")
            self._sumar("contactos", {"nombre": nombre, "direccion": direccion})
            return f"Listo. Di «envía un correo a {nombre} diciendo…»."
        if accion == "idioma":
            if peticion.get("idioma") not in idiomas.NOMBRES:
                raise ErrorConexion("Ese idioma no está disponible.")
            self._guardar(idioma=peticion["idioma"])
            return "Guardado."
        if accion == "estrenar":
            self._guardar(estrenado=True)
            return ""
        if accion == "ia":
            clave = _corto(peticion.get("clave"), 300, "La clave")
            self._guardar(ia=probar_ia(clave) if clave else {})
            return "Listo: ya puedo conversar." if clave else "Clave quitada."
        if accion == "voz":
            if peticion.get("voz") not in VOCES:
                raise ErrorConexion("Esa voz no existe.")
            self._guardar(voz=peticion["voz"])
            return "Voz guardada."
        if accion == "avisos":
            desde, hasta = (str(peticion.get(k) or "") for k in ("desde", "hasta"))
            if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", h) for h in (desde, hasta)):
                raise ErrorConexion("Hacen falta dos horas válidas.")
            self._guardar(avisos={"activos": peticion.get("activos") != "no", "globos": peticion.get("activos") == "si", "desde": desde, "hasta": hasta})
            return "Avisos guardados."
        if accion == "buscador":
            clave = str(peticion.get("clave") or "").strip()
            if clave:
                buscar_tavily(clave, "prueba")
            self._guardar(buscador=cifrar(clave) if clave else "")
            return "Búsqueda ampliada activada." if clave else "Búsqueda ampliada desactivada."
        if accion == "quitar" and peticion.get("lista") in ("correos", "calendarios", "webs", "contactos", "canales", "programas"):
            lista = peticion["lista"]
            with self.cerrojo:
                self._guardar(**{lista: [x for x in self.datos[lista] if x["id"] != peticion.get("id")]})
            return "Quitado."
        raise ErrorConexion("No conozco ese ajuste.")

    def _sumar(self, lista, elemento):
        with self.cerrojo:
            if len(self.datos[lista]) >= 20:
                raise ErrorConexion("Ya hay demasiados. Quita alguno antes.")
            self._guardar(**{lista: self.datos[lista] + [{"id": uuid.uuid4().hex[:12], **elemento}]})

    def _anadir_correo(self, peticion):
        direccion = _corto(peticion.get("direccion"), 120, "La dirección").lower()
        if not re.fullmatch(r"[^\s@\"\\]+@[^\s@\"\\]+\.[^\s@\"\\]+", direccion):
            raise ErrorConexion("Esa dirección de correo no es válida.")
        if MICROSOFT.search(direccion):
            raise ErrorConexion("Outlook y Hotmail ya no permiten esta conexión. "
                                "Puedes reenviar ese correo a una cuenta de Gmail y conectar esa.")
        servidor = _corto(peticion.get("servidor"), 120, "El servidor").lower() \
            or SERVIDORES.get(direccion.split("@")[1], "")
        if not servidor:
            raise ErrorConexion("No conozco ese proveedor. Escribe su servidor IMAP.")
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", servidor):
            raise ErrorConexion("Ese servidor IMAP no es válido.")
        clave = str(peticion.get("clave") or "").strip()
        if servidor == "imap.gmail.com":
            clave = clave.replace(" ", "")  # Google la enseña en grupos de cuatro letras
        if not clave:
            raise ErrorConexion("Falta la contraseña de aplicación.")
        cuenta = {"direccion": direccion, "servidor": servidor, "clave": cifrar(clave)}
        conectar_correo(cuenta).logout()  # solo se guarda si funciona
        with self.cerrojo:
            self._guardar(correos=[c for c in self.datos["correos"] if c["direccion"] != direccion])
            self._sumar("correos", cuenta)
        return "Cuenta conectada."


# ---------- Red ----------

class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_cliente = urllib.request.build_opener(_SinRedirecciones)
_cache = {}


def descargar(url, maximo=2_000_000, datos=None, cabeceras=None, espera=7):
    try:
        peticion = urllib.request.Request(url, data=datos, headers={"User-Agent": "asistente-local/1.0", **(cabeceras or {})})
        with _cliente.open(peticion, timeout=espera) as r:
            cuerpo = r.read(maximo + 1)
    except urllib.error.HTTPError as e:
        raise ErrorConexion("Esa página ha rechazado la petición." if e.code not in (401, 403)
                            else "Esa clave o dirección no tiene permiso.") from None
    except (OSError, ValueError):
        raise ErrorConexion("No hay conexión con ese servicio ahora mismo.") from None
    if len(cuerpo) > maximo:
        raise ErrorConexion("La respuesta es demasiado grande.")
    return cuerpo.decode("utf-8", "replace")


def _recordado(clave, segundos, funcion):
    guardado = _cache.get(clave)
    if guardado and time.monotonic() - guardado[0] < segundos:
        return guardado[1]
    valor = funcion()
    if len(_cache) > 100:
        _cache.clear()
    _cache[clave] = (time.monotonic(), valor)
    return valor


def hablable(texto, maximo=170):
    """Texto ajeno preparado para decirse: sin direcciones, símbolos raros ni párrafos enteros."""
    texto = re.sub(r"https?://\S+|www\.\S+", "", str(texto))
    texto = re.sub(r"[^\w\s.,;:¿?¡!%€$'\"()/+-]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip(" .,;:-")
    if len(texto) <= maximo:
        return texto
    texto = texto[:maximo].rsplit(" ", 1)[0]
    # Mejor acabar en una pausa natural que a media frase
    pausa = max(texto.rfind(c) for c in ".;:,")
    if pausa > maximo * 0.5:
        texto = texto[:pausa]
    return re.sub(r"(?: (?:de|del|la|el|los|las|un|una|y|o|a|al|en|con|por|para|que|su|sus))+$", "", texto).strip(" .,;:-")


# ---------- El tiempo (Open-Meteo) ----------

CIELO = {0: "cielo despejado", 1: "cielo casi despejado", 2: "nubes y claros", 3: "cielo cubierto", 45: "niebla",
         48: "niebla helada", 51: "llovizna débil", 53: "llovizna", 55: "llovizna intensa", 56: "llovizna helada",
         57: "llovizna helada", 61: "lluvia débil", 63: "lluvia", 65: "lluvia fuerte", 66: "lluvia helada",
         67: "lluvia helada", 71: "nieve débil", 73: "nieve", 75: "nieve intensa", 77: "nieve granulada",
         80: "chubascos débiles", 81: "chubascos", 82: "chubascos fuertes", 85: "chubascos de nieve",
         86: "chubascos de nieve", 95: "tormenta", 96: "tormenta con granizo", 99: "tormenta con granizo"}


def buscar_ciudad(nombre):
    def pedir():
        r = json.loads(descargar("https://geocoding-api.open-meteo.com/v1/search?" + urlencode(
            {"name": nombre, "count": 20, "language": idiomas.actual()}))).get("results")
        if not r:
            raise ErrorConexion(f"No encuentro la ciudad {hablable(nombre, 40)}.")
        r = [x for x in r if str(x.get("feature_code", "")).startswith("PPL")] or r     # ciudades antes que países
        # Valencia, Córdoba o Mérida son antes las de España que sus tocayas de América
        mejor = max(r, key=lambda x: (x.get("country_code") == "ES" and idiomas.actual() == "es" and (x.get("population") or 0) > 15000, x.get("population") or 0))
        return {"nombre": mejor["name"], "lat": mejor["latitude"], "lon": mejor["longitude"], "zona": mejor.get("timezone") or "UTC"}
    return _recordado(("ciudad", nombre.lower(), idiomas.actual()), 86400, pedir)


def fecha_de(texto):
    """«mañana», «el jueves»… → fecha. Sin día reconocible, hoy."""
    hoy = datetime.now(MADRID).date()
    t = str(texto or "").lower().translate(str.maketrans("áéíóú", "aeiou"))
    if "pasado mañana" in t:
        return hoy + timedelta(2)
    if re.search(r"\bmañana\b", t):
        return hoy + timedelta(1)
    if m := re.search(rf"\b(\d{{1,2}}) de ({'|'.join(MESES)})\b", t) or re.search(r"\bdia (\d{1,2})()\b", t):
        for n in range(24):     # la próxima vez que caiga ese día
            año, mes = hoy.year + (hoy.month - 1 + n) // 12, (hoy.month - 1 + n) % 12 + 1
            try:
                f = hoy.replace(year=año, month=mes, day=int(m[1]))
            except ValueError:
                continue
            if f >= hoy and (not m[2] or MESES[mes - 1] == m[2]):
                return f
    for i, dia in enumerate(DIAS):
        if re.search(rf"\b{dia.translate(str.maketrans('áéíóú', 'aeiou'))}\b", t):
            return hoy + timedelta((i - hoy.weekday()) % 7)
    return hoy


def nombre_dia(d):
    falta = (d - datetime.now(MADRID).date()).days
    return {0: "hoy", 1: "mañana", 2: "pasado mañana"}.get(falta, "el " + (DIAS[d.weekday()] if falta < 7 else f"{d.day} de {MESES[d.month - 1]}"))


def _prevision(ciudad):
    """ciudad: nombre o el diccionario guardado en ajustes."""
    c = ciudad if isinstance(ciudad, dict) else buscar_ciudad(ciudad)

    def pedir():
        return json.loads(descargar("https://api.open-meteo.com/v1/forecast?" + urlencode({
            "latitude": c["lat"], "longitude": c["lon"], "timezone": "auto", "forecast_days": 8,
            "current": "temperature_2m,weather_code", "hourly": "precipitation_probability",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})))
    return c, _recordado(("tiempo", c["lat"], c["lon"]), 600, pedir)


def tiempo_semana(ciudad):
    """(ciudad, [{dia, cielo, max, min, lluvia}]) de los próximos siete días."""
    c, d = _prevision(ciudad)
    d = d["daily"]
    return c["nombre"], [{"dia": datetime.fromisoformat(f).date(), "cielo": CIELO.get(w, ""), "max": round(a), "min": round(b), "lluvia": p or 0}
                         for f, w, a, b, p in list(zip(d["time"], d["weather_code"], d["temperature_2m_max"], d["temperature_2m_min"],
                                                       d["precipitation_probability_max"]))[:7] if a is not None and b is not None]


def lluvia_por_horas(ciudad):
    """(ciudad, [(hora, probabilidad)]) desde ahora."""
    c, d = _prevision(ciudad)
    ya = datetime.now(MADRID).replace(tzinfo=None) - timedelta(hours=1)
    return c["nombre"], [(f, p or 0) for f, p in ((datetime.fromisoformat(f), p) for f, p in zip(d["hourly"]["time"], d["hourly"]["precipitation_probability"])) if f > ya]


def tiempo(ciudad, dia=None):
    c, d = _prevision(ciudad)
    dia = dia or datetime.now(MADRID).date()
    dias = d["daily"]
    try:
        i = dias["time"].index(dia.isoformat())
    except ValueError:
        raise ErrorConexion("Solo tengo previsión para los próximos siete días.") from None
    return {"ciudad": c["nombre"], "dia": nombre_dia(dia), "es_hoy": dia == datetime.now(MADRID).date(),
            "ahora": round(d["current"]["temperature_2m"]), "cielo_ahora": CIELO.get(d["current"]["weather_code"], ""),
            "cielo": CIELO.get(dias["weather_code"][i], ""), "max": round(dias["temperature_2m_max"][i]),
            "min": round(dias["temperature_2m_min"][i]), "lluvia": dias["precipitation_probability_max"][i] or 0}


# ---------- Noticias y búsquedas ----------

def noticias(tema="", cuantas=5, periodo="7d"):
    tema = str(tema or "").strip()[:80]
    hl, pais = idiomas.PRENSA[idiomas.actual()]
    edicion = {"hl": hl, "gl": pais, "ceid": f"{pais}:{hl[:2]}"}
    url = ("https://news.google.com/rss/search?" + urlencode({"q": f"{tema} when:{periodo}", **edicion})
           if tema else "https://news.google.com/rss?" + urlencode(edicion))

    def pedir():
        try:
            raiz = ET.fromstring(descargar(url))
        except ET.ParseError:
            raise ErrorConexion("Las noticias no están disponibles ahora mismo.") from None
        salida = []
        for n in list(raiz.iter("item"))[:12]:
            medio = (n.findtext("source") or "").strip()
            titulo = (n.findtext("title") or "").strip().removesuffix(" - " + medio)
            enlace = n.findtext("link") or ""
            salida.append({"titulo": titulo, "medio": medio, "fecha": (n.findtext("pubDate") or "")[5:16],
                           "url": enlace if enlace.startswith("https://") else ""})
        return salida
    return _recordado(("noticias", tema.lower(), periodo, hl), 300, pedir)[:cuantas]


def wikipedia(consulta):
    r = json.loads(descargar(f"https://{idiomas.actual()}.wikipedia.org/w/api.php?" + urlencode({
        "action": "query", "generator": "search", "gsrsearch": consulta, "gsrlimit": 3, "prop": "extracts",
        "exintro": 1, "explaintext": 1, "exchars": 450, "exlimit": 3, "format": "json"})))
    paginas = sorted(r.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"])
    return [{"titulo": p["title"], "texto": p.get("extract", "")[:450], "medio": "Wikipedia",
             "url": f"https://{idiomas.actual()}.wikipedia.org/?curid={p['pageid']}"} for p in paginas]


def buscar_tavily(clave, consulta):
    r = json.loads(descargar("https://api.tavily.com/search", datos=json.dumps(
        {"query": consulta, "max_results": 4, "search_depth": "basic"}).encode("utf-8"),
        cabeceras={"Authorization": f"Bearer {clave}", "Content-Type": "application/json"}, espera=10))
    return [{"titulo": x.get("title", ""), "texto": x.get("content", "")[:450],
             "medio": urlsplit(x.get("url", "")).hostname or "", "url": x["url"] if x.get("url", "").startswith("https://") else ""}
            for x in r.get("results", [])]


def en_paralelo(tareas):
    """{nombre: función} → {nombre: resultado o ErrorConexion}, sin que un fallo estropee el resto."""
    def una(f):
        try:
            return f()
        except ErrorConexion as e:
            return e
        except Exception as e:
            print(f"Conexión: fallo inesperado ({type(e).__name__})", flush=True)
            return ErrorConexion("Ese servicio ha contestado algo inesperado.")
    if not tareas:
        return {}
    with ThreadPoolExecutor(len(tareas)) as grupo:
        return dict(zip(tareas, grupo.map(una, tareas.values())))


def buscar(consulta, clave_cifrada=""):
    consulta = str(consulta).strip()[:200]
    if not consulta:
        raise ErrorConexion("Falta qué buscar.")
    if clave_cifrada:
        try:
            return buscar_tavily(descifrar(clave_cifrada), consulta)
        except ErrorConexion:
            pass  # sin saldo o sin servicio: quedan las fuentes abiertas
    r = en_paralelo({"wiki": lambda: wikipedia(consulta), "noticias": lambda: noticias(consulta, 5, "1y")})
    if all(isinstance(x, ErrorConexion) for x in r.values()):
        raise r["wiki"]
    return [x for v in r.values() if not isinstance(v, ErrorConexion) for x in v]


# ---------- Correo (IMAP, solo lectura) ----------

def conectar_correo(cuenta):
    try:
        c = imaplib.IMAP4_SSL(cuenta["servidor"], 993, ssl_context=ssl.create_default_context(), timeout=8)
    except (OSError, imaplib.IMAP4.error):
        raise ErrorConexion("No puedo conectar con el servidor de correo.") from None
    try:
        c.login(cuenta["direccion"], descifrar(cuenta["clave"]))
        return c
    except (imaplib.IMAP4.error, UnicodeError):
        c.shutdown()
        raise ErrorConexion("El correo ha rechazado la contraseña. En Gmail hace falta una contraseña de aplicación.") from None
    except OSError:
        raise ErrorConexion("El servidor de correo ha cortado la conexión.") from None


def _persona(valor):
    nombre, direccion = email.utils.parseaddr(str(valor or ""))
    return hablable(nombre or direccion.split("@")[0], 40) or "remitente desconocido"


def _cuerpo(mensaje):
    parte = mensaje.get_body(preferencelist=("plain", "html"))
    if not parte:
        return ""
    try:
        texto = parte.get_content()
    except (LookupError, ValueError, KeyError):
        return ""
    if parte.get_content_type() == "text/html":
        texto = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", texto)
        texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    return hablable(texto, 350)


def leer_cuenta(cuenta, cuantos=5, con_texto=False, de="", texto=""):
    """Correos sin leer (o los últimos, si se pide leer uno). No los marca como leídos."""
    c = conectar_correo(cuenta)
    try:
        c.select("INBOX", readonly=True)
        texto = re.sub(r"[^\w .@-]", " ", sin_tildes(texto)).strip()[:60].encode("ascii", "ignore").decode()
        desde = (datetime.now(MADRID) - timedelta(30 if con_texto else 7)).strftime("%d-%b-%Y")
        if texto and cuenta["servidor"] == "imap.gmail.com":
            _, r = c.uid("SEARCH", "X-GM-RAW", f'"{texto}"')
        elif texto:
            _, r = c.uid("SEARCH", "TEXT", f'"{texto}"')
        elif con_texto:
            _, r = c.uid("SEARCH", "SINCE", desde)
        elif cuenta["servidor"] == "imap.gmail.com":  # sin promociones ni avisos de redes
            _, r = c.uid("SEARCH", "X-GM-RAW", '"category:primary is:unread newer_than:7d"')
        else:
            _, r = c.uid("SEARCH", "UNSEEN", "SINCE", desde)
        ids = (r[0] or b"").split()
        total, salida = len(ids), []
        for uid in reversed(ids[-(25 if de else 1 if con_texto else cuantos):]):
            _, partes = c.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID)])")
            m = email.message_from_bytes(next(p[1] for p in partes if isinstance(p, tuple)), policy=email.policy.default)
            uno = {"de": _persona(m["From"]), "asunto": hablable(m["Subject"] or "sin asunto", 90) or "sin asunto",
                   "cuenta": cuenta["direccion"], "uid": uid.decode(), "direccion": email.utils.parseaddr(str(m["From"] or ""))[1],
                   "mensaje_id": re.sub(r"\s", "", str(m["Message-ID"] or ""))[:300]}
            if de and de not in sin_tildes(uno["de"] + " " + str(m["From"])):
                continue
            if con_texto:
                _, partes = c.uid("FETCH", uid, "(BODY.PEEK[]<0.200000>)")
                uno["texto"] = _cuerpo(email.message_from_bytes(
                    next(p[1] for p in partes if isinstance(p, tuple)), policy=email.policy.default))
            salida.append(uno)
            if con_texto:
                break
        return {"total": total, "correos": salida}
    except (OSError, imaplib.IMAP4.error, StopIteration):
        raise ErrorConexion("No he podido leer la bandeja de entrada.") from None
    finally:
        try:
            c.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def sin_tildes(texto):
    return str(texto).lower().translate(str.maketrans("áéíóúü", "aeiouu"))


def correo(cuentas, **opciones):
    r = en_paralelo({c["direccion"]: (lambda c=c: leer_cuenta(c, **opciones)) for c in cuentas})
    bien = [x for x in r.values() if not isinstance(x, ErrorConexion)]
    if not bien:
        raise next(iter(r.values()))
    return {"total": sum(x["total"] for x in bien), "correos": [m for x in bien for m in x["correos"]],
            "fallos": [d for d, x in r.items() if isinstance(x, ErrorConexion)]}


def _carpeta(c, marca):
    """Nombre real de una carpeta especial: en español, «Enviados» no se llama «Sent»."""
    _, lineas = c.list()
    for linea in lineas or []:
        m = re.match(rb'\((.*?)\) (?:"[^"]*"|NIL) (.+)$', linea or b"")
        if m and marca.encode() in m[1]:
            nombre = m[2].decode("ascii", "ignore")
            return nombre if nombre.startswith('"') else f'"{nombre}"'
    raise ErrorConexion("Esa cuenta no tiene la carpeta necesaria.")


def buscar_destinatario(cuenta, nombre):
    """Dirección de alguien a quien ya se ha escrito. Los remitentes no cuentan: cualquiera puede firmar como otro."""
    c = conectar_correo(cuenta)
    try:
        c.select(_carpeta(c, "\\Sent"), readonly=True)
        clave = re.sub(r"[^a-z0-9 ñ]", "", sin_tildes(nombre)).strip()
        _, r = c.uid("SEARCH", "TO", '"' + clave.encode("ascii", "ignore").decode() + '"')
        for uid in reversed((r[0] or b"").split()[-10:]):
            _, partes = c.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (TO)])")
            m = email.message_from_bytes(next(p[1] for p in partes if isinstance(p, tuple)), policy=email.policy.default)
            for quien, direccion in email.utils.getaddresses([str(m["To"] or "")]):
                if clave and re.search(rf"\b{re.escape(clave)}\b", sin_tildes(quien + " " + re.sub(r"[._@-]", " ", direccion))):
                    return direccion
    except (OSError, imaplib.IMAP4.error, StopIteration):
        pass
    finally:
        try:
            c.logout()
        except (OSError, imaplib.IMAP4.error):
            pass
    return ""


def marcar(cuenta, uid, archivar=False):
    c = conectar_correo(cuenta)
    try:
        c.select("INBOX")
        if archivar:  # a «Todos»: sale de la bandeja, no se borra
            bien, _ = c.uid("MOVE", uid, _carpeta(c, "\\All"))
        else:
            bien, _ = c.uid("STORE", uid, "+FLAGS", "(\\Seen)")
        if bien != "OK":
            raise ErrorConexion("El correo no ha aceptado el cambio.")
    except (OSError, imaplib.IMAP4.error):
        raise ErrorConexion("El correo no ha aceptado el cambio.") from None
    finally:
        try:
            c.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def enviar(cuenta, para, asunto, texto, responde_a=""):
    para = str(para or "").strip().lower()
    asunto = re.sub(r"\s+", " ", str(asunto or "")).strip()[:200]
    texto = str(texto or "").strip()
    if not DIRECCION.fullmatch(para):
        raise ErrorConexion("Falta una dirección válida del destinatario.")
    if not texto or len(texto) > 8000:
        raise ErrorConexion("El correo está vacío o es demasiado largo.")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = cuenta["direccion"], para, asunto or "(sin asunto)"
    m["Date"] = email.utils.localtime()
    m["Message-ID"] = email.utils.make_msgid(domain=cuenta["direccion"].split("@")[1])
    if re.fullmatch(r"<[^<>\s]+>", responde_a):
        m["In-Reply-To"] = m["References"] = responde_a
    m.set_content(texto)
    servidor, puerto = ENVIO.get(cuenta["servidor"], (re.sub(r"^imap", "smtp", cuenta["servidor"]), 465))
    contexto = ssl.create_default_context()
    entregando = False
    s = None
    try:
        if puerto == 465:
            s = smtplib.SMTP_SSL(servidor, puerto, timeout=15, context=contexto)
        else:
            s = smtplib.SMTP(servidor, puerto, timeout=15)
            s.starttls(context=contexto)
        s.login(cuenta["direccion"], descifrar(cuenta["clave"]))
        entregando = True
        s.send_message(m)
    except smtplib.SMTPAuthenticationError:
        raise ErrorConexion("El correo ha rechazado la contraseña al enviar.") from None
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
        raise ErrorConexion("El servidor ha rechazado el correo. No se ha enviado.") from None
    except (OSError, smtplib.SMTPException):
        raise ErrorConexion("Se ha cortado la conexión al enviar. Mire en Enviados antes de repetirlo." if entregando
                            else "No puedo conectar para enviar. No se ha enviado.") from None
    finally:
        if s:
            s.close()
    return para


class Buzon:
    """El borrador pendiente de confirmar y el último correo leído. Solo en memoria."""

    def __init__(self):
        self.cerrojo = threading.Lock()
        self.borrador = None
        self.leido = None

    def leido_ahora(self):
        return self.leido if self.leido and time.monotonic() - self.leido["t"] < 900 else None

    def leer(self, correo):
        self.leido = {**correo, "t": time.monotonic()}

    def crear(self, cuenta, para, asunto, texto, responde_a=""):
        with self.cerrojo:
            self.borrador = {"id": uuid.uuid4().hex, "cuenta": cuenta["direccion"], "para": para, "asunto": asunto,
                             "texto": texto, "responde_a": responde_a, "t": time.monotonic()}
            return self.publico()

    def publico(self):
        return {k: self.borrador[k] for k in ("id", "cuenta", "para", "asunto", "texto")}

    def pendiente(self):
        b = self.borrador
        return b if b and time.monotonic() - b["t"] < 900 else None

    def editar(self, peticion):
        with self.cerrojo:
            b = self.pendiente()
            if not b or b["id"] != peticion.get("id"):
                raise ErrorConexion("Ese borrador ya no está pendiente.")
            for campo, maximo in (("para", 200), ("asunto", 200), ("texto", 8000)):
                if isinstance(peticion.get(campo), str):
                    b[campo] = peticion[campo][:maximo]
            b["t"] = time.monotonic()

    def enviar(self, cuentas):
        with self.cerrojo:  # se retira antes de enviar: dos confirmaciones no lo mandan dos veces
            b, self.borrador = self.pendiente(), None
        if not b:
            raise ErrorConexion("No hay ningún borrador pendiente.")
        cuenta = next((x for x in cuentas if x["direccion"] == b["cuenta"]), None)
        try:
            if not cuenta:
                raise ErrorConexion("Esa cuenta ya no está conectada.")
            return enviar(cuenta, b["para"], b["asunto"], b["texto"], b["responde_a"])
        except ErrorConexion:
            with self.cerrojo:
                self.borrador = self.borrador or b  # para corregirlo y reintentar
            raise


# ---------- Calendario (iCal, solo lectura) ----------

def _momento(valor, parametros):
    """DTSTART de iCal → (fecha, hora local o None si dura todo el día)."""
    if re.fullmatch(r"\d{8}", valor):
        return datetime.strptime(valor, "%Y%m%d").date(), None
    d = datetime.strptime(valor.rstrip("Z"), "%Y%m%dT%H%M%S")
    zona = MADRID
    if valor.endswith("Z"):
        zona = timezone.utc
    elif m := re.search(r"TZID=\"?([^;:\"]+)", parametros):
        try:
            zona = ZoneInfo(m[1])
        except Exception:  # zonas con nombre de Windows
            pass
    d = d.replace(tzinfo=zona).astimezone(MADRID)
    return d.date(), d.strftime("%H:%M")


def _ocurre(inicio, regla, dia):
    """¿Cae en «dia» un evento que empezó en «inicio» y se repite según «regla»?"""
    if dia < inicio:
        return False
    if not regla:
        return dia == inicio
    r = dict(p.split("=", 1) for p in regla.split(";") if "=" in p)
    if "UNTIL" in r and dia > _momento(r["UNTIL"], "")[0]:
        return False
    cada = int(r.get("INTERVAL", 1))
    codigos = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
    dias = re.findall(r"(-?\d+)?(MO|TU|WE|TH|FR|SA|SU)", r.get("BYDAY", ""))

    def toca(d):
        meses = (d.year - inicio.year) * 12 + d.month - inicio.month
        if r["FREQ"] == "DAILY":
            return (d - inicio).days % cada == 0 and (not dias or codigos[d.weekday()] in [x[1] for x in dias])
        if r["FREQ"] == "WEEKLY":
            semanas = ((d - timedelta(d.weekday())) - (inicio - timedelta(inicio.weekday()))).days // 7
            return semanas % cada == 0 and codigos[d.weekday()] in ([x[1] for x in dias] or [codigos[inicio.weekday()]])
        if r["FREQ"] == "MONTHLY":
            if meses % cada:
                return False
            if dias:
                ultimo = (d + timedelta(7)).month != d.month
                return any(c == codigos[d.weekday()] and (not n or int(n) == (d.day - 1) // 7 + 1 or (n == "-1" and ultimo))
                           for n, c in dias)
            return str(d.day) in r["BYMONTHDAY"].split(",") if "BYMONTHDAY" in r else d.day == inicio.day
        return r["FREQ"] == "YEARLY" and (d.month, d.day) == (inicio.month, inicio.day) and (d.year - inicio.year) % cada == 0

    if not toca(dia):
        return False
    if "COUNT" in r:
        veces = sum(toca(inicio + timedelta(i)) for i in range(min((dia - inicio).days, 4000) + 1))
        return veces <= int(r["COUNT"])
    return True


def eventos(texto, dia):
    lineas = re.sub(r"\r?\n[ \t]", "", texto).splitlines()
    lista, actual, dentro = [], None, ""
    for linea in lineas:
        if linea == "BEGIN:VEVENT":
            actual = {"exdate": []}
        elif linea == "END:VEVENT" and actual is not None:
            lista.append(actual)
            actual = None
        elif linea.startswith("BEGIN:"):
            dentro = linea[6:]
        elif linea.startswith("END:"):
            dentro = ""
        elif actual is not None and dentro in ("", "VCALENDAR", "STANDARD", "DAYLIGHT") and ":" in linea:
            cabeza, valor = linea.split(":", 1)
            clave = cabeza.split(";")[0].upper()
            if clave == "EXDATE":
                actual["exdate"] += [(v, cabeza) for v in valor.split(",")]
            elif clave in ("SUMMARY", "DTSTART", "DTEND", "RRULE", "UID", "RECURRENCE-ID", "STATUS"):
                actual[clave] = (valor, cabeza)
    movidos = set()
    for e in lista:
        if "RECURRENCE-ID" in e:
            try:
                movidos.add((e.get("UID", ("",))[0], _momento(*e["RECURRENCE-ID"])[0]))
            except ValueError:
                continue
    salida = []
    for e in lista:
        try:
            if "DTSTART" not in e or e.get("STATUS", ("",))[0] == "CANCELLED":
                continue
            inicio, hora = _momento(*e["DTSTART"])
            regla = e["RRULE"][0] if "RRULE" in e else ""
            cae = _ocurre(inicio, regla, dia)
            if not cae and not regla and hora is None and "DTEND" in e:
                cae = inicio <= dia < _momento(*e["DTEND"])[0]  # varios días seguidos
            if cae and "RECURRENCE-ID" not in e and (
                    (e.get("UID", ("",))[0], dia) in movidos or dia in [_momento(*x)[0] for x in e["exdate"]]):
                cae = False
        except (ValueError, KeyError):
            continue
        if cae:
            titulo = re.sub(r"\\([,;\\])", r"\1", e.get("SUMMARY", ("Sin título",))[0]).replace("\\n", " ")
            salida.append({"hora": hora or "", "titulo": hablable(titulo, 80) or "Sin título"})
    return salida


def agenda(calendarios, dia):
    r = en_paralelo({c["id"]: (lambda c=c: eventos(_recordado(
        ("ical", c["id"]), 120, lambda: descargar(descifrar(c["url"]), 8_000_000)), dia)) for c in calendarios})
    bien = [x for x in r.values() if not isinstance(x, ErrorConexion)]
    if not bien:
        raise next(iter(r.values()))
    return sorted((e for x in bien for e in x), key=lambda e: e["hora"])
