"""Puerta para el móvil: cifrada, solo para teléfonos emparejados y con lo justo.

Los permisos salen de aquí: sin móviles ni emparejamiento en marcha no se escucha en la red.
El código de emparejar no viaja nunca; demuestra a cada lado que el otro lo conoce y que ve el mismo certificado.
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

from conexiones import MADRID, ErrorConexion, cifrar, descifrar
from tareas import cuando, plano

LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"     # sin las que se confunden
DURA, INTENTOS, VUELTAS = 300, 5, 100_000
FUERA = ipaddress.ip_network("100.64.0.0/10")  # direcciones de Tailscale
RUTAS = ("/api/chat", "/api/correo", "/movil/pc", "/movil/lista")
TECLAS = ("pausa", "siguiente", "anterior")


def direcciones():
    """Las de este equipo por las que puede llegar el móvil: primero la de casa, luego Tailscale."""
    try:
        todas = {x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        todas = set()
    casa = [d for d in todas if ipaddress.ip_address(d).is_private and not d.startswith(("127.", "169.254."))]
    return sorted(casa, key=lambda d: (not d.startswith("192.168."), d)) + [d for d in todas if ipaddress.ip_address(d) in FUERA]


def normal(codigo):
    return re.sub(r"[^A-Z0-9]", "", str(codigo).upper())


def prueba(codigo, nonce, huella, quien):
    clave = hashlib.pbkdf2_hmac("sha256", normal(codigo).encode(), nonce.encode(), VUELTAS)
    return hmac.new(clave, f"{quien}|{nonce}|{huella}".encode(), "sha256").hexdigest()


def motivo(texto):
    return "Hola. Le llamo, como me pidió" + (f": {texto}." if texto and texto != "la llamada que me pidió" else ".")


SIN_MOVIL = "Su móvil no está conectado. Abra la app y active «Avisos en este móvil» en sus ajustes."

_APARATO = r"(?:a|al|en|por)(?: el| mi)? (?:m[oó]vil|tel[eé]fono)"
_LLAMADA = re.compile(rf"(?:(?:oye|hola|venga|vale|por favor|me|puedes|podr[ií]as|quiero que|necesito que) )*"
                      rf"(?:(?:ll[aá]mame|llamarme|llames|llamas|h[aá]zme una llamada|haces una llamada|hacerme una llamada|me (?:puedes|podr[ií]as|vas a) llamar)(?: t[uú])?(?: {_APARATO})?"
                      rf"|(?:llama|llamar|haz una llamada) {_APARATO})(?: (.+))?", re.I)


def pide_llamada(mensaje):
    """Lo que sigue a «llámame» («en 10 minutos para…»), o None si no pide que le llame."""
    t = re.sub(r"\s+", " ", re.sub(r"\bnimbo+\b|[¿?¡!,;]", " ", mensaje, flags=re.I)).strip(" .")
    if m := re.fullmatch(r"(.+?)(?: \1)+", t, re.I):       # el oído a veces repite la frase
        t = m[1]
    m = _LLAMADA.fullmatch(re.sub(r" por favor$", "", t, flags=re.I))
    return (m[1] or "").strip() if m else None


class Movil:
    def __init__(self, servidor):
        self.s = servidor
        self.carpeta = servidor.CARPETA / ".movil"
        self.archivo = self.carpeta / "moviles.json"
        self.cerrojo = threading.RLock()
        self.codigo, self.caduca, self.quedan = None, 0.0, 0
        self.puerto, self.web, self.huella, self.faro = None, None, "", None
        self.nuevo = 0.0
        try:
            self.moviles = json.loads(self.archivo.read_text(encoding="utf-8"))
            assert isinstance(self.moviles, list)
        except (OSError, ValueError, AssertionError):
            self.moviles = []

    # ----- Lo que se pide de viva voz -----

    def responder(self, mensaje):
        """«Llámame a las ocho», «haz sonar mi móvil», «manda al móvil…»."""
        s, p = self.s, plano(mensaje)
        p = re.sub(r"[¿?¡!.,]+", "", re.sub(r"^\W*(?:oye |hola )?(?:nimbo\W+)?|\W+(?:por favor|nimbo)\W*$", "", p)).strip()
        if not self.moviles:
            return None
        if re.fullmatch(r"(?:(?:donde (?:esta|he dejado|he puesto)|encuentra|encuentrame|busca|buscame|no encuentro|he perdido|haz sonar|haz que suene|que suene)) (?:mi|el) (?:movil|telefono)", p):
            if not s.vida.movil_atento():
                return SIN_MOVIL
            s.vida.al_movil("buscar", "Aquí estoy. Me estaba buscando.", urgente=True)
            return "Lo estoy haciendo sonar."
        if m := re.match(r"\W*(?:nimbo\W+)?(?:manda|m[aá]ndame|env[ií]a|env[ií]ame|pasa|p[aá]same)(?:me)? (?:esto )?al? (?:mi |el )?(?:m[oó]vil|tel[eé]fono)\W+(.{2,900})", mensaje, re.I | re.S):
            if not s.vida.movil_atento():
                return SIN_MOVIL
            s.vida.al_movil("nota", m[1].strip())
            return "Enviado a su móvil."
        if (resto := pide_llamada(mensaje)) is not None:
            if plano(resto) in ("", "ahora", "ya", "ahora mismo"):
                s.vida.al_movil("llamada", "Aquí me tiene. ¿En qué puedo ayudarle?", llamar=True, urgente=True)
                return "Le llamo ahora mismo." if s.vida.movil_atento() else SIN_MOVIL + " Si se conecta en dos minutos, le llamo."
            ahora = s.tareas.ahora()
            momento, repetir, sobra = cuando(resto, ahora)
            if not momento:
                return None
            texto = re.sub(r"^(?:para |y |que )+|[\s.,!?]+$", "", sobra.strip(), flags=re.I)
            aviso = s.tareas.poner("recordatorio", momento, texto or "la llamada que me pidió", repetir)
            with s.tareas.cerrojo:
                for a in s.tareas.datos["avisos"]:
                    if a["id"] == aviso["id"]:
                        a["llamar"] = True
                s.tareas._guardar()
            dia = "" if momento.date() == ahora.date() else " de mañana" if (momento.date() - ahora.date()).days == 1 else f" del día {momento.day}"
            return f"Le llamaré a las {momento:%H:%M}{dia}." + ("" if s.vida.movil_atento() else " " + SIN_MOVIL)
        return None

    # ----- Teléfonos -----

    def _guardar(self):
        self.carpeta.mkdir(exist_ok=True)
        t = self.archivo.with_suffix(".tmp")
        t.write_text(json.dumps(self.moviles, ensure_ascii=False), encoding="utf-8")
        os.replace(t, self.archivo)

    def publicos(self):
        return [{"id": m["id"], "nombre": m["nombre"], "detalle": f"Desde el {m['alta']}"} for m in self.moviles]

    def nuevo_codigo(self):
        with self.cerrojo:
            self.abrir()
            self.codigo = "".join(secrets.choice(LETRAS) for _ in range(10))
            self.caduca, self.quedan = time.monotonic() + DURA, INTENTOS
            reloj = threading.Timer(DURA + 5, self._caducar)
            reloj.daemon = True
            reloj.start()
            return f"{self.codigo[:5]}-{self.codigo[5:]}"

    def _caducar(self):
        """Si nadie ha usado el código, se deja de escuchar en la red."""
        with self.cerrojo:
            if self.codigo and time.monotonic() > self.caduca:
                self.codigo = None
            if not self.codigo and not self.moviles:
                self.cerrar()

    def emparejar(self, datos):
        """Devuelve la respuesta para el móvil, o None si el código no vale."""
        nonce, dada, nombre = (str(datos.get(k) or "") for k in ("nonce", "prueba", "nombre"))
        if not re.fullmatch(r"[0-9a-f]{32}", nonce):
            return None
        with self.cerrojo:
            if not self.codigo or time.monotonic() > self.caduca or self.quedan <= 0:
                self.codigo = None
                return None
            self.quedan -= 1
            codigo = self.codigo
            if not hmac.compare_digest(prueba(codigo, nonce, self.huella, "movil").encode(), dada.encode()):
                return None
            self.codigo = None      # de un solo uso
            llave = secrets.token_hex(32)
            self.moviles.append({"id": uuid.uuid4().hex[:12], "nombre": re.sub(r"[^\w .()-]", "", nombre).strip()[:40] or "Móvil",
                                 "hash": hashlib.sha256(llave.encode()).hexdigest(), "alta": datetime.now(MADRID).strftime("%d/%m/%Y")})
            self._guardar()
            self.nuevo = time.monotonic()
        return {"prueba": prueba(codigo, nonce, self.huella, "pc"), "llave": llave, "direcciones": ",".join(direcciones())}

    def conocido(self, cabecera):
        llave = (cabecera or "").removeprefix("Bearer ")
        h = hashlib.sha256(llave.encode()).hexdigest()
        return next((m for m in list(self.moviles) if hmac.compare_digest(m["hash"], h)), None)

    def quitar(self, cual):
        with self.cerrojo:
            self.moviles = [m for m in self.moviles if m["id"] != cual]
            self._guardar()
            if not self.moviles and not self.codigo:
                self.cerrar()

    # ----- Servidor -----

    def empezar(self, puerto):
        self.puerto = puerto
        if self.moviles:
            try:
                self.abrir()
            except (ErrorConexion, OSError) as e:
                print(f"Móvil: {e}", flush=True)

    def _certificado(self):
        cert, llave, clave = (self.carpeta / x for x in ("pc.crt", "pc.key", "clave"))
        if not all(x.is_file() for x in (cert, llave, clave)):
            exe = next((x for x in (shutil.which("openssl"), r"C:\Program Files\Git\usr\bin\openssl.exe") if x and Path(x).is_file()), None)
            if not exe:
                raise ErrorConexion("Falta el certificado para el móvil y no encuentro con qué crearlo.")
            self.carpeta.mkdir(exist_ok=True)
            secreto = secrets.token_hex(24)
            r = subprocess.run([exe, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-days", "7300", "-subj", "/CN=Nimbo",
                                "-keyout", str(llave), "-out", str(cert), "-passout", "env:NIMBO_PASO"], capture_output=True, stdin=subprocess.DEVNULL,
                               env={**os.environ, "NIMBO_PASO": secreto, "MSYS2_ARG_CONV_EXCL": "/CN"}, timeout=30,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode:
                raise ErrorConexion("No he podido crear el certificado para el móvil.")
            clave.write_text(cifrar(secreto), encoding="utf-8")
        self.huella = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.minimum_version = ssl.TLSVersion.TLSv1_2
        c.load_cert_chain(cert, llave, descifrar(clave.read_text(encoding="utf-8")))
        return c

    def abrir(self):
        with self.cerrojo:
            if self.web:
                return
            if not self.puerto:
                raise ErrorConexion("La conexión con el móvil aún no está lista.")
            contexto = self._certificado()
            try:
                self.web = _Servidor(("0.0.0.0", self.puerto), _manejador(self), contexto)
            except OSError:
                raise ErrorConexion(f"El puerto {self.puerto} está ocupado.") from None
            threading.Thread(target=self.web.serve_forever, daemon=True).start()
            self.faro = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.faro.bind(("0.0.0.0", self.puerto))
            threading.Thread(target=self._faro, args=(self.faro,), daemon=True).start()
            print("Móvil: puerta abierta", flush=True)

    def cerrar(self):
        with self.cerrojo:
            web, faro, self.web, self.faro = self.web, self.faro, None, None
        if faro:
            faro.close()
        if web:
            threading.Thread(target=lambda: (web.shutdown(), web.server_close()), daemon=True).start()

    def _faro(self, s):
        """Contesta al móvil que busca a Nimbo en la red de casa."""
        while self.faro is s:
            try:
                dato, origen = s.recvfrom(64)
                if dato == b"NIMBO?":
                    s.sendto(b"NIMBO!", origen)
            except ConnectionError:
                continue
            except OSError:
                return

    # ----- Lo que puede hacer además de hablar -----

    def mandar(self, datos):
        accion = datos.get("accion")
        if accion in TECLAS:
            self.s.equipo.tecla(accion)
        elif accion == "volumen" and type(datos.get("valor")) in (int, float):
            self.s.equipo.poner_volumen(datos["valor"])
        elif accion == "abrir":
            self._abrir_ventana()
        else:
            raise ErrorConexion("Eso no puedo hacerlo desde el móvil.")
        return self.estado()

    def _abrir_ventana(self):
        subprocess.Popen([str(self.s.CODIGO / ".venv" / "Scripts" / "pythonw.exe"), str(self.s.CODIGO / "escucha" / "clap_launcher.py"), "--abrir"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x8 | 0x200)

    def hoy(self):
        """Lo del día: tiempo, citas, avisos, listas y canal."""
        s, t = self.s, self.s.tareas.datos
        panel = s.vida.panel()
        salida = {"tiempo": panel.get("tiempo"), "citas": panel.get("citas", []), "suscriptores": panel.get("suscriptores"),
                  "avisos": [{k: a.get(k) for k in ("id", "tipo", "texto", "cuando", "llamar")} for a in sorted(t["avisos"], key=lambda a: a["cuando"])[:12]],
                  "listas": {k: v[:100] for k, v in t["listas"].items() if v}}
        if s.canal.conectado:
            try:
                salida["visitas"] = [{"dia": x["day"], "n": x["views"]} for x in s.mi_canal.por_dias(14)]
            except ErrorConexion:
                pass
        return salida

    def lista(self, datos):
        accion, nombre, texto = (str(datos.get(k) or "") for k in ("accion", "lista", "texto"))
        t = self.s.tareas
        with t.cerrojo:
            if accion == "quitar_aviso":
                t._cambiar(avisos=[a for a in t.datos["avisos"] if a["id"] != texto])
                return self.hoy()
            cosas = t.datos["listas"].get(nombre, [])
            if accion == "quitar" and texto in cosas:
                cosas = list(cosas)
                cosas.remove(texto)
                t._cambiar(listas={**t.datos["listas"], nombre: cosas})
            elif accion == "anadir" and texto.strip() and re.fullmatch(r"[a-zñ ]{2,30}", nombre):
                t._anadir(nombre, [re.sub(r"\s+", " ", texto)[:150]])
            else:
                raise ErrorConexion("Eso ya no está en la lista.")
        return self.hoy()

    def voz(self, cual):
        """Lo que dice Nimbo al descolgar: solo avisos ya enviados, nunca un texto que mande el móvil."""
        a = next((a for a in self.s.vida.historia if a["id"] == cual), None)
        if not a:
            raise ErrorConexion("Ya no tengo ese aviso.")
        texto = self.s.con_nombre(a["texto"], [])
        try:
            audio, tipo = self.s.hablar(texto, privado=True)
        except self.s.ErrorServicio:
            return {"text": texto}
        return {"text": texto, "audio": base64.b64encode(audio).decode("ascii"), "audio_type": tipo}

    def pantalla(self):
        if not self.s.ajustes.datos.get("movil_pantalla"):
            raise ErrorConexion("Actívalo antes en el PC: Ajustes, Móvil, «Ver la pantalla desde el móvil».")
        return {"png": base64.b64encode(self.s.equipo.pantalla()).decode("ascii")}

    def suena(self):
        try:
            x = self.s.musica.sonando()
        except ErrorConexion:
            x = None
        return {"suena": x["description"][:120] if x else "", "sonando": bool(x and x.get("is_playing"))}

    def estado(self):
        try:
            volumen = self.s.equipo.leer_volumen()
        except (ErrorConexion, OSError):
            volumen = None
        return {"panel": self.s.vida.panel(), "volumen": volumen, "direcciones": ",".join(direcciones()), "trato": self.s.ajustes.datos["trato"],
                "programas": [x["nombre"] for x in self.s.ajustes.datos["programas"]][:12], "version": self.version()}

    def version(self):
        try:
            return int((self.s.CODIGO / "movil" / "version.txt").read_text())
        except (OSError, ValueError):
            return 0


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, donde, manejador, contexto):
        self.contexto, self.sitio = contexto, threading.BoundedSemaphore(24)
        super().__init__(donde, manejador)

    def get_request(self):
        s, origen = super().get_request()
        s.settimeout(8)     # el saludo TLS se hace en su propio hilo
        return self.contexto.wrap_socket(s, server_side=True, do_handshake_on_connect=False), origen

    def verify_request(self, request, client_address):
        ip = ipaddress.ip_address(client_address[0])
        return ip.is_loopback or ip.is_private or ip in FUERA    # nunca desde internet

    def process_request(self, request, client_address):
        if not self.sitio.acquire(blocking=False):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.sitio.release()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):      # cortes y saludos fallidos son normales
            print(f"Móvil: {sys.exc_info()[0].__name__}", flush=True)


def _manejador(movil):
    class Manejador(movil.s.Manejador):
        def setup(self):
            self.request.do_handshake()
            super().setup()

        def es_local(self):
            return movil.conocido(self.headers.get("Authorization")) is not None

        def do_GET(self):
            if not self.es_local():
                return self.json(401, {"error": "Este móvil no está emparejado."})
            if self.path == "/movil/estado":
                return self.json(200, movil.estado())
            if self.path == "/movil/hoy":
                return self.json(200, movil.hoy())
            if self.path == "/movil/suena":
                return self.json(200, movil.suena())
            if m := re.fullmatch(r"/movil/avisos/(\d{1,15})", self.path):
                return self.json(200, movil.s.vida.para_movil(int(m[1])))
            if self.path == "/movil/pantalla" or self.path.startswith("/movil/voz/"):
                try:
                    return self.json(200, movil.pantalla() if self.path == "/movil/pantalla" else movil.voz(int(self.path[11:26])))
                except (ErrorConexion, OSError, ValueError) as e:
                    return self.json(400, {"error": str(e) if isinstance(e, ErrorConexion) else "No he podido hacerlo."})
            if self.path == "/movil/app":
                try:
                    return self.responder(200, (movil.s.CODIGO / "Nimbo.apk").read_bytes(), "application/vnd.android.package-archive")
                except OSError:
                    pass
            if self.path == "/api/ejemplos":
                return super().do_GET()
            self.json(404, {"error": "No encontrado."})

        def do_POST(self):
            if self.path == "/movil/emparejar":
                d = self._cuerpo()
                r = movil.emparejar(d) if d is not None else None
                return self.json(200, r) if r else self.json(403, {"error": "Ese código no vale o ha caducado."})
            if not self.es_local():
                return self.json(401, {"error": "Este móvil no está emparejado."})
            if self.path not in RUTAS:
                return self.json(404, {"error": "No encontrado."})
            if self.path.startswith("/api/"):
                return super().do_POST()
            try:
                self.json(200, (movil.lista if self.path == "/movil/lista" else movil.mandar)(self._cuerpo() or {}))
            except (ErrorConexion, OSError) as e:
                self.json(400, {"error": str(e) if isinstance(e, ErrorConexion) else "No he podido hacerlo."})

        def _cuerpo(self):
            try:
                largo = int(self.headers.get("Content-Length", ""))
                d = json.loads(self.rfile.read(largo)) if 0 < largo <= 2000 else None
                return d if isinstance(d, dict) else None
            except ValueError:
                return None
    return Manejador
