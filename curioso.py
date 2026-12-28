"""Curiosidades y comprobaciones sueltas: disco, tal día como hoy, sol y luna, contraseñas, internet, historial."""
import json
import os
import re
import secrets
import socket
import statistics
import string
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import conexiones
from conexiones import MADRID, ErrorConexion, _recordado, descargar, hablable
from tareas import decir_hora, plano
from utiles import decir_numero

# Países que la gente nombra por el país: se mira la hora de su capital
PAISES = {"japon": "Tokio", "china": "Pekín", "inglaterra": "Londres", "reino unido": "Londres", "francia": "París", "italia": "Roma",
          "alemania": "Berlín", "portugal": "Lisboa", "mexico": "Ciudad de México", "argentina": "Buenos Aires", "colombia": "Bogotá",
          "chile": "Santiago de Chile", "peru": "Lima", "venezuela": "Caracas", "corea": "Seúl", "corea del sur": "Seúl", "india": "Nueva Delhi",
          "rusia": "Moscú", "marruecos": "Rabat", "canarias": "Las Palmas de Gran Canaria", "nueva york": "New York"}


def medir_carpetas(raices, limite=90, minimo=300_000_000):
    """Lo que más ocupa: [(ruta, bytes)]. Solo mira tamaños; no abre ni cambia nada."""
    fin, tamaños, hijos, archivos = time.monotonic() + limite, {}, {}, []

    def pesar(ruta, hondo):
        total = 0
        if time.monotonic() > fin:
            return 0
        try:
            with os.scandir(ruta) as entradas:
                for e in entradas:
                    try:
                        s = e.stat(follow_symlinks=False)
                        if s.st_file_attributes & 0x400:     # enlaces y archivos que solo están en la nube
                            continue
                        if e.is_dir(follow_symlinks=False):
                            n = pesar(e.path, hondo + 1)
                            if hondo < 6 and n >= minimo:
                                hijos.setdefault(ruta, []).append(e.path)
                        else:
                            n = s.st_size
                            if n >= minimo:
                                archivos.append((e.path, n))
                        total += n
                    except OSError:
                        continue
        except OSError:
            return total
        if total >= minimo:
            tamaños[ruta] = total
        return total

    for r in raices:
        pesar(str(r), 0)
    # De cada rama, la carpeta más concreta: si una hija se lleva casi todo, se nombra a la hija
    salida = []

    def bajar(ruta):
        h = sorted((x for x in hijos.get(ruta, []) if x in tamaños), key=lambda x: -tamaños[x])
        if h and sum(tamaños[x] for x in h) > 0.6 * tamaños[ruta]:
            for x in h:
                bajar(x)
        else:
            salida.append((ruta, tamaños[ruta]))
    for r in map(str, raices):
        if r in tamaños:
            bajar(r)
    dentro = lambda a: any(a.startswith(c + os.sep) and n < 1.5 * t for c, t in salida for n in [dict(archivos)[a]] if t)
    salida += [(a, n) for a, n in archivos if not dentro(a)]
    return sorted(salida, key=lambda x: -x[1]), time.monotonic() > fin


def nombre_claro(ruta):
    """«frames» o «1.40.2» no dicen nada: se añade la carpeta que las contiene."""
    p = Path(ruta)
    generica = re.fullmatch(r"[\d.]+|.{1,5}|frames|cache|package cache|data|files|site-packages|resources|versions?-?\w*|application|local|bin|lib|build", p.name, re.I)
    if not generica or len(p.parts) < 3:
        return p.name
    padre = next((x for x in p.parts[-2:1:-1] if not re.fullmatch(r"[\d.]+|resources|application|versions|lib|local|appdata|roaming|cache", x, re.I)), "")
    return f"{p.name} de {padre}" if padre else p.name


def luna(ahora):
    """(nombre de la fase, porcentaje iluminado, días hasta la llena)."""
    import math
    ciclo = 29.530588
    edad = (ahora - datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)).total_seconds() / 86400 % ciclo
    fases = ("nueva", "creciente", "en cuarto creciente", "creciente, casi llena", "llena", "menguante, aún casi llena", "en cuarto menguante", "menguante")
    return fases[int(edad / ciclo * 8 + 0.5) % 8], round(50 * (1 - math.cos(2 * math.pi * edad / ciclo))), round((ciclo / 2 - edad) % ciclo)


class Curioso:
    def __init__(self, servidor):
        self.s, self.mirando = servidor, False

    def responder(self, mensaje):
        t = re.sub(r"[¿?¡!.,]", "", plano(mensaje))
        t = re.sub(r"^(?:(?:oye|hola|nimbo|por favor|dime|sabes)\b\s*)+|\s*\b(?:por favor|nimbo)$", "", t).strip()
        ahora = datetime.now(MADRID)
        if len(t) > 90:
            return None
        if re.fullmatch(r"(?:que|quien|donde|por que) .*(?:ocupa|llena|llenando|gasta|lleno|espacio).*\b(?:disco|espacio|memoria del pc|almacenamiento)\b.*|(?:libera|haz|necesito) (?:mas )?espacio(?: en (?:el )?(?:disco|pc))?|(?:limpia|analiza|revisa) (?:el )?disco(?: duro)?|que (?:es lo que )?(?:mas )?ocupa(?: mas)?(?: en (?:el|mi) (?:pc|ordenador|disco))?", t):
            return self._disco()
        if re.fullmatch(r"(?:que (?:paso|ocurrio)|cuentame (?:algo|que paso)) (?:un |en un )?(?:tal )?dia como hoy|tal dia como hoy|efemerides(?: de hoy)?|que paso hoy en la historia", t):
            return self._tal_dia(ahora)
        if hora := self._hora_en(t, ahora):
            return hora
        if m := re.fullmatch(r"(?:a |sobre )?(?:que hora|cuando) (?:hoy )?(?:(amanece|sale el sol|se hace de dia)|(anochece|se pone el sol|se hace de noche|se va el sol|atardece))(?: (hoy|mañana))?", t):
            return self._sol(bool(m[1]), ahora, m[3] == "mañana")
        if re.fullmatch(r"(?:que|como|en que) (?:fase |luna )?(?:esta |hay |de )?(?:la )?luna(?: (?:hay|esta|hoy|esta noche))*|(?:fase|estado) (?:lunar|de la luna)|cuando (?:hay|es la proxima|sera la) luna llena|que luna hay(?: hoy| esta noche)?", t):
            fase, luz, faltan = luna(ahora)
            return {"texto": f"La luna está {fase}, iluminada al {luz} por ciento. " + ("Hoy hay luna llena." if faltan in (0, 30) else f"Faltan {faltan} días para la llena." if faltan > 1 else "Mañana es la llena.")}
        if m := re.fullmatch(r"(?:genera|generame|crea|creame|dame|inventa|inventate|hazme)(?: una)? (?:contraseña|clave)(?: (?:segura|nueva|fuerte|aleatoria))*(?: de (\d+) (?:caracteres|letras|cifras))?", t):
            n = min(40, max(10, int(m[1] or 18)))
            letras = "".join(c for c in string.ascii_letters + string.digits if c not in "O0lI1")
            while True:
                clave = "".join(secrets.choice(letras + "!@#%&*+-?") for _ in range(n))
                if all(any(c in g for c in clave) for g in (string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#%&*+-?")):
                    break
            return {"texto": "Aquí la tiene. No la guardo: cópiela en su gestor de contraseñas.", "privado": True,
                    "panel": {"titulo": "Contraseña nueva", "filas": [{"titulo": clave, "detalle": f"{n} caracteres al azar, creada en este equipo"}]}}
        if re.fullmatch(r"(?:como (?:va|esta|anda)|tengo|hay|funciona|comprueba|prueba) (?:el |la |mi )?(?:conexion(?: a internet)?|internet|wifi|red)(?: hoy| ahora| bien)?|(?:que|cuanto) (?:ping|latencia)(?: tengo| hay)?|va lento internet", t):
            return self._internet()
        if re.fullmatch(r"(?:de )?que (?:hemos|habiamos) (?:hablado|dicho)(?: hoy| antes)?|(?:enseñame|muestrame|abre|pon|ver?) (?:el historial|la conversacion|lo que hemos hablado)|historial(?: de (?:la )?conversacion)?", t):
            with self.s.memoria.cerrojo:
                turnos = list(self.s.memoria.turnos)
            if not turnos:
                return {"texto": "Aún no hemos hablado de nada."}
            return {"texto": "Estos son los últimos mensajes.", "privado": True,
                    "panel": {"titulo": "Conversación", "filas": [{"titulo": x["usuario"][:150], "detalle": x["nimbo"][:190]} for x in turnos[::-1]]}}
        if re.fullmatch(r"(?:ayudame a |quiero |necesito )?(?:relajar(?:me|se)|respirar|calmarme|tranquilizarme)|(?:ejercicio|ejercicios|haz(?:me)? un ejercicio) (?:de )?(?:respiracion|relajacion)|respiracion guiada|estoy (?:muy )?(?:nervioso|nerviosa|estresado|estresada|agobiado|agobiada)", t):
            return {"texto": "Siga el ritmo de la esfera. " + "Inspire. Mantenga. Suelte el aire. " * 4 + "Muy bien. Despacio.", "orden": "respira:si", "sin_nombre": True}
        return None

    # ----- Disco -----

    def _hora_en(self, t, ahora):
        m = re.fullmatch(r"(?:que hora (?:es|son)(?: ahora)?|dime la hora|que hora tienen) en (?!punto)([a-zñ .]{3,40})", t)
        if not m:
            return None
        lugar = re.sub(r"^(?:el |la |los )", "", m[1])
        lugar = PAISES.get(lugar, lugar)
        c = conexiones.buscar_ciudad(lugar)
        f = ahora.astimezone(ZoneInfo(c["zona"]))
        dia = (f.date() - ahora.date()).days
        horas = (f.utcoffset() - ahora.utcoffset()).total_seconds() / 3600
        dif = "la misma hora que aquí" if not horas else f"{decir_numero(abs(horas))} hora{'' if abs(horas) == 1 else 's'} {'más' if horas > 0 else 'menos'} que aquí"
        hora = re.sub(r"^a ", "", decir_hora(f))
        return {"texto": f"En {c['nombre']} {'es' if hora.startswith('la una') else 'son'} {hora}{' de mañana' if dia > 0 else ' de ayer' if dia < 0 else ''}, {dif}.", "orden": f"escribe:{f:%H}ː{f:%M}", "seguir": "que hora es {}"}

    def _disco(self):
        if self.mirando:
            return {"texto": "Sigo mirándolo. Se lo digo en cuanto termine."}
        self.mirando = True
        threading.Thread(target=self._mirar_disco, daemon=True).start()
        libres = self.s.estado_equipo()["disco_libre_gb"]
        return {"texto": f"Quedan {str(round(libres, 1)).replace('.', ' coma ')} gigas libres. Miro qué es lo que más ocupa y se lo digo en uno o dos minutos."}

    def _mirar_disco(self):
        try:
            raices = [r for r in (Path.home(), Path(os.environ.get("ProgramFiles", "C:/Program Files")),
                                  Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")), Path(os.environ.get("ProgramData", "C:/ProgramData"))) if r.is_dir()]
            r, cortado = medir_carpetas(raices)
            if not r:
                return self.s.vida.anunciar("aviso", "No he visto nada que ocupe demasiado.", urgente=True)
            gigas = lambda n: f"{n / 1e9:.1f}".replace(".", ",")
            casa = str(Path.home())
            filas = [{"titulo": f"{gigas(n)} GB · {nombre_claro(a)}", "detalle": ("Tu carpeta" + a[len(casa):]) if a.startswith(casa) else a, "peso": n} for a, n in r[:16]]
            nombres = [f"{hablable(re.sub(r"[_-]+", " ", nombre_claro(a)), 60)}, con {gigas(n).replace(',', ' coma ')} gigas" for a, n in r[:3]]
            self.s.vida.anunciar("aviso", f"Lo que más ocupa: {'; '.join(nombres)}. Tiene la lista en pantalla. Yo no borro nada."
                                 + (" No me ha dado tiempo a mirarlo todo." if cortado else ""), {"titulo": "Lo que más ocupa", "filas": filas}, urgente=True)
        except Exception as e:
            print(f"Disco: {type(e).__name__}", flush=True)
            self.s.vida.anunciar("aviso", "No he podido mirar el disco.", urgente=True)
        finally:
            self.mirando = False

    # ----- Internet -----

    @staticmethod
    def _tal_dia(ahora):
        d = _recordado(("dia", ahora.month, ahora.day), 86400, lambda: json.loads(descargar(
            f"https://es.wikipedia.org/api/rest_v1/feed/onthisday/all/{ahora:%m/%d}", 9_000_000)))
        buenos = [e for e in d.get("selected") or [] if e.get("year")] + sorted(
            (e for e in d.get("events") or [] if e.get("year")), key=lambda e: -sum(len(p.get("extract", "")) for p in e.get("pages", [])))
        vistos, filas = set(), []
        for e in buenos:
            if e["text"] not in vistos and 25 < len(e["text"]) < 260:
                vistos.add(e["text"])
                filas.append(e)
        if not filas:
            raise ErrorConexion("Hoy no encuentro ninguna efeméride.")
        voz = " ".join(f"En {e['year'] if e['year'] > 0 else f'el {-e['year']} antes de Cristo'}: {hablable(e['text'], 170).rstrip('.')}." for e in filas[:2])
        return {"texto": f"Tal día como hoy. {voz}", "panel": {"titulo": "Tal día como hoy", "filas": [
            {"titulo": str(e["year"]), "detalle": e["text"][:200]} for e in sorted(filas[:14], key=lambda e: e["year"])]}}

    def _sol(self, sale, ahora, mañana=False):
        c = self.s.ajustes.datos["ciudad"]
        if not c:
            return {"texto": "Dígame antes su ciudad en ajustes.", "orden": "abrir_ajustes"}
        d = _recordado(("sol", c["lat"], c["lon"], ahora.date()), 86400, lambda: json.loads(descargar("https://api.open-meteo.com/v1/forecast?" + urlencode(
            {"latitude": c["lat"], "longitude": c["lon"], "timezone": "auto", "forecast_days": 2, "daily": "sunrise,sunset"}))))["daily"]
        h = datetime.fromisoformat(d["sunrise" if sale else "sunset"][mañana]).replace(tzinfo=MADRID)
        return {"texto": f"El sol {'saldrá' if sale and mañana else 'sale' if sale else 'se pondrá' if mañana else 'se pone'}{' mañana' if mañana else ''} a {decir_hora(h)}."}

    @staticmethod
    def _internet():
        tiempos = []
        for ip in ("1.1.1.1", "8.8.8.8", "1.1.1.1", "8.8.8.8"):
            t = time.perf_counter()
            try:
                socket.create_connection((ip, 443), 2).close()
                tiempos.append((time.perf_counter() - t) * 1000)
            except OSError:
                pass
        if not tiempos:
            return {"texto": "No hay conexión a internet ahora mismo."}
        ms = round(statistics.median(tiempos))
        como = "muy bien" if ms < 40 else "bien" if ms < 90 else "algo lenta" if ms < 200 else "lenta"
        return {"texto": f"La conexión responde {como}: {ms} milisegundos." + (" Pero se pierde algún paquete." if len(tiempos) < 4 else "")}
