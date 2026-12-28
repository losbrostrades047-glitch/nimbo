"""Alarmas, temporizadores, recordatorios y listas de Nimbo

Todo se entiende sin modelo de lenguaje y se guarda en la carpeta memoria.
"""
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from conexiones import DIAS, MADRID, MESES, nombre_dia, rescatar

SIN_TILDES = str.maketrans("áéíóúüÁÉÍÓÚÜ", "aeiouuAEIOUU")
_UNIDADES = dict(zip("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete "
                     "dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete "
                     "veintiocho veintinueve".split(), range(30))) | {"un": 1, "una": 1, "veintiun": 21, "veintiuna": 21}
_DECENAS = dict(zip("treinta cuarenta cincuenta sesenta setenta ochenta noventa".split(), range(30, 100, 10)))
_CIENTOS = {"cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300, "trescientas": 300, "cuatrocientos": 400,
            "quinientos": 500, "quinientas": 500, "seiscientos": 600, "setecientos": 700, "ochocientos": 800, "novecientos": 900}
_NUMERO = "|".join(sorted([*_UNIDADES, *_DECENAS, *_CIENTOS, "mil"], key=len, reverse=True))


def plano(texto):
    """Minúsculas y sin tildes, con la misma longitud que el original."""
    return texto.lower().translate(SIN_TILDES)


def a_cifras(texto, sueltos=False):
    """«treinta y cinco minutos» → «35 minutos». «un» y «una» solo cambian delante de una medida."""
    def valor(m):
        if plano(texto[:m.start()]).endswith("por ") and plano(m[0]) in ("cien", "ciento"):
            return m[0]     # «por ciento»
        palabras = [x for x in plano(m[0]).split() if x != "y"]
        if palabras in (["un"], ["una"], ["uno"]) and not sueltos:
            if not re.match(r"\s+(?:horas?|minutos?|segundos?|dias?|semanas?)\b", plano(texto[m.end():])) \
                    and not re.search(r"\b(?:a|de|sobre) la $", plano(texto[:m.start()])):
                return m[0]
        total = parte = 0
        for x in palabras:
            if x == "mil":
                total, parte = total + (parte or 1) * 1000, 0
            else:
                parte += _UNIDADES.get(x, _DECENAS.get(x, _CIENTOS.get(x, 0)))
        return str(total + parte)
    # Las tildes de «dieciséis» o «veintidós» no cambian la longitud, así que se busca en la copia plana
    fuera, fin = [], 0
    for m in re.finditer(rf"\b(?:(?:{'|'.join(_CIENTOS)}|mil)(?: (?:{_NUMERO}))*(?: y (?:{_NUMERO}))?|(?:{'|'.join(_DECENAS)}) y (?:{_NUMERO})|(?:{_NUMERO})(?: mil(?: (?:{_NUMERO}))*)?)\b",
                         plano(texto)):
        fuera += [texto[fin:m.start()], valor(m)]
        fin = m.end()
    return "".join(fuera) + texto[fin:]


_MEDIDA = {"seg": 1, "min": 60, "hor": 3600, "dia": 86400, "sem": 604800}
_DURACION = re.compile(r"\b(\d+) (hora|minuto|segundo|dia|semana)s?(?: y (?:(media|cuarto)\b|(\d+)(?: (minuto|segundo)s?)?))?")
_HORA = re.compile(r"\b(?:a|para|de|sobre) las? (\d{1,2})(?:(?::| y | )(\d{2}|\d|media|cuarto)\b| (menos) (cuarto|\d{1,2}))?(?: horas?| en punto)?"
                   r"(?: (?:de|por) la (mañana|tarde|noche|madrugada))?\b")
_DIA = "|".join(d.translate(SIN_TILDES) for d in DIAS)


def duracion(t):
    """Segundos y tramo de texto de la primera duración, o None."""
    t = re.sub(r"\bmedia hora\b", "30 minutos", t)
    m = _DURACION.search(t)
    if not m:
        return None
    s = int(m[1]) * _MEDIDA[m[2][:3]]
    if m[3]:
        s += _MEDIDA[m[2][:3]] // (2 if m[3] == "media" else 4)
    elif m[4]:
        s += int(m[4]) * (_MEDIDA[m[5][:3]] if m[5] else 60 if m[2] == "hora" else 1)
    return s, m.span()


def _preparar(texto):
    texto = re.sub(r"\s+", " ", texto).strip(" .,;!¡¿?")
    for de, a in ((r"\b(?:un )?cuarto de hora\b", "15 minutos"), (r"\btres cuartos de hora\b", "45 minutos"), (r"\bmedia hora\b", "30 minutos"),
                  (r"\b(?:al|a) mediod[ií]a\b", "a las 12 de la mañana"), (r"\ba medianoche\b", "a las 0"), (r"(\d)[.h](\d\d)\b", r"\1:\2"),
                  (r"\bpasado ma[nñ]ana\b", "pasado mañana")):
        texto = re.sub(de, a, texto, flags=re.I)
    return a_cifras(texto)


def cuando(texto, ahora):
    """Busca el momento en una frase. Devuelve (fecha, repetición, resto) o (None, None, resto)."""
    texto = _preparar(texto)
    t = plano(texto).replace("ñ", "ñ")
    quitar = []

    def busca(patron):
        m = re.search(patron, t)
        if m:
            quitar.append(m.span())
        return m

    repetir = None
    if m := busca(r"\bcada (?:(\d+) )?(hora|minuto|dia|semana)s?\b"):
        n, que = int(m[1] or 1), m[2]
        repetir = {"dias": list(range(7))} if que == "dia" and n == 1 else {"cada": n * _MEDIDA[que[:3]]}
    elif busca(r"\btod(?:os los dias|as las (?:mañanas|tardes|noches))\b|\ba diario\b"):
        repetir = {"dias": list(range(7))}
    elif busca(r"\b(?:de lunes a viernes|entre semana)\b"):
        repetir = {"dias": [0, 1, 2, 3, 4]}
    elif busca(r"\b(?:todos |cada )?los fines de semana\b|\bcada fin de semana\b"):
        repetir = {"dias": [5, 6]}
    elif m := busca(rf"\b(?:todos los|cada|los) ((?:{_DIA})s?(?:(?:,| y) (?:los )?(?:{_DIA})s?)*)\b"):
        repetir = {"dias": sorted({i for i, d in enumerate(DIAS) if re.search(rf"\b{d.translate(SIN_TILDES)}", m[1])})}

    hora = busca(_HORA.pattern)
    franja = hora and hora[5]
    if hora and hora[5] == "mañana" and not re.search(r"(?:de|por) la mañana$", hora[0]):
        franja = None
    dia = None
    hoy = ahora.date()
    limpio = re.sub(r"\b(?:de|por) la mañana\b", lambda m: "_" * len(m[0]), t)
    if m := re.search(r"\bpasado mañana\b|\bmañana\b", limpio):
        quitar.append(m.span())
        dia = hoy + timedelta(2 if m[0].startswith("pasado") else 1)
    elif m := busca(rf"\b(?:el |este |para el )?(?:proximo )?({_DIA})(?: que viene| proximo)?\b") if not repetir else None:
        dia = hoy + timedelta((next(i for i, d in enumerate(DIAS) if d.translate(SIN_TILDES) == m[1]) - hoy.weekday() - 1) % 7 + 1)
    elif m := busca(rf"\b(?:el )?(?:dia )?(\d{{1,2}}) de ({'|'.join(MESES)})(?: (?:de|del) (\d{{4}}))?\b"):
        try:
            dia = datetime(int(m[3] or hoy.year), MESES.index(m[2]) + 1, int(m[1])).date()
            if dia < hoy and not m[3]:
                dia = dia.replace(year=hoy.year + 1)
        except ValueError:
            dia = None
    elif busca(r"\bhoy\b"):
        dia = hoy
    if m := busca(r"\b(?:esta|por la|a la) (mañana|tarde|noche)\b"):
        franja = franja or m[1]
        dia = dia or hoy

    momento = None
    if hora:
        h, minutos = int(hora[1]), {"media": 30, "cuarto": 15}.get(hora[2], int(hora[2]) if hora[2] and hora[2].isdigit() else 0)
        if hora[3]:
            minutos = -({"cuarto": 15}.get(hora[4]) or int(hora[4]))
        if h <= 24 and -60 < minutos < 60:
            fijo = h > 12 or h == 0 or bool(franja)
            if franja in ("tarde", "noche") and h < 12:
                h += 12
            elif franja in ("noche", "madrugada") and h == 12:
                h = 0
                if franja == "noche":
                    dia = (dia or hoy) + timedelta(1)
            base = datetime.combine(dia or hoy, datetime.min.time(), ahora.tzinfo) + timedelta(hours=h, minutes=minutos)
            if not fijo:
                if repetir or (dia and dia != hoy):
                    base += timedelta(hours=12) if h < 6 else timedelta()
                elif base <= ahora and base + timedelta(hours=12) > ahora and h <= 12:
                    base += timedelta(hours=12)
            if base <= ahora:
                base += timedelta(7 if dia and dia.weekday() == hoy.weekday() and re.search(rf"\b(?:{_DIA})\b", t) else 1)
            momento = base
    elif repetir and "cada" in repetir:
        momento = ahora + timedelta(seconds=repetir["cada"])
    elif d := duracion(t):
        antes = re.search(r"\b(?:en|dentro de|de|a|durante|para dentro de)\s*$", t[:d[1][0]])
        quitar.append((antes.start() if antes else d[1][0], d[1][1]))
        momento = ahora + timedelta(seconds=d[0])
    elif dia or repetir:
        h = {"tarde": 17, "noche": 21}.get(franja, 9)
        momento = datetime.combine(dia or hoy, datetime.min.time(), ahora.tzinfo) + timedelta(hours=h)
        if momento <= ahora:
            momento = ahora + timedelta(hours=1) if dia == hoy else momento + timedelta(1)
    if momento and repetir and "dias" in repetir:
        while momento.weekday() not in repetir["dias"] or momento <= ahora:
            momento += timedelta(1)

    resto, fin = "", 0
    for a, b in sorted(quitar):
        if a >= fin:
            resto += texto[fin:a] + " "
        fin = max(fin, b)
    return momento, repetir, re.sub(r"\s+", " ", resto + texto[fin:]).strip(" ,.;")


def decir_hora(f):
    h, m = f.hour, f.minute
    franja = "de la madrugada" if h < 6 else "de la mañana" if h < 13 else "de la tarde" if h < 21 else "de la noche"
    h12 = h % 12 or 12
    resto = "" if not m else " y media" if m == 30 else " y cuarto" if m == 15 else f" y {m}"
    return f"{'la una' if h12 == 1 else f'las {h12}'}{resto} {franja}"


def decir_duracion(s):
    s = max(0, round(s))
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    if h >= 48:
        return f"{h // 24} días"
    partes = [f"{'una' if h == 1 else h} hora{'' if h == 1 else 's'}"] if h else []
    if m:
        partes.append(f"{'un' if m == 1 else m} minuto{'' if m == 1 else 's'}")
    if s and not h and m < 5:
        partes.append(f"{'un' if s == 1 else s} segundo{'' if s == 1 else 's'}")
    return " y ".join(partes) or "nada"


def decir_repeticion(r):
    if "cada" in r:
        return "cada " + re.sub(r"^(?:una?) ", "", decir_duracion(r["cada"]))
    d = r["dias"]
    if len(d) == 7:
        return "todos los días"
    if d == [0, 1, 2, 3, 4]:
        return "de lunes a viernes"
    if d == [5, 6]:
        return "los fines de semana"
    n = [DIAS[i] + ("s" if i > 4 else "") for i in d]
    return "todos los " + (n[0] if len(n) == 1 else ", ".join(n[:-1]) + " y " + n[-1])


class Tareas:
    def __init__(self, carpeta, ahora=lambda: datetime.now(MADRID)):
        self.archivo = Path(carpeta) / "tareas.json"
        self.ahora = ahora
        self.cerrojo = threading.RLock()
        self.datos = {"avisos": [], "listas": {}}
        self.anterior = None        # para «deshaz»
        self.falta = ("", 0.0)      # petición a la que le falta la hora
        self.ultimo = None          # último aviso que ha sonado, para aplazarlo
        self.hablado = ("", (), 0.0)    # aviso y tipos de los que se acaba de hablar: «cámbiala», «quítalos»
        try:
            self.datos.update(json.loads(self.archivo.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except (ValueError, TypeError):     # no se pierde: se aparta
            self.datos.update(rescatar(self.archivo, "memoria/tareas.json"))
        except OSError as e:
            print(f"No se han podido leer las tareas ({type(e).__name__}).", flush=True)

    def _guardar(self):
        self.archivo.parent.mkdir(exist_ok=True)
        temporal = self.archivo.with_suffix(".tmp")
        temporal.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporal, self.archivo)

    def anotar(self, **cambios):
        """Cambios que hace Nimbo por su cuenta: no cuentan para «deshaz»."""
        with self.cerrojo:
            self.datos.update(cambios)
            self._guardar()

    def _cambiar(self, **cambios):
        with self.cerrojo:
            # Solo lo que cambia: «deshaz» no toca nada más
            self.anterior = json.dumps({k: self.datos.get(k) for k in cambios})
            self.datos.update(cambios)
            self._guardar()

    # ----- Avisos -----

    def poner(self, tipo, momento, texto="", repetir=None):
        aviso = {"id": uuid.uuid4().hex[:8], "tipo": tipo, "cuando": momento.isoformat(), "texto": texto[:200], "repetir": repetir,
                 "creado": self.ahora().isoformat()}
        self._cambiar(avisos=sorted(self.datos["avisos"] + [aviso], key=lambda a: datetime.fromisoformat(a["cuando"])))
        self.hablado = (aviso["id"], (tipo,), time.monotonic())
        return aviso

    def _sobre_el_ultimo(self, mensaje, t):
        """«Cámbiala a las ocho», «añade dos minutos al temporizador», «pon otro de una hora», «quítalos todos»."""
        t = plano(_preparar(mensaje))
        previo, tipos, cuando_fue = self.hablado
        reciente = time.monotonic() - cuando_fue < 120
        avisos = self.datos["avisos"]
        if reciente and re.fullmatch(r"(?:quita|cancela|borra|elimina|para)l[oa]s?(?: todos| todas)?", t):
            fuera = [a for a in avisos if a["tipo"] in tipos and ("los" in t.split()[0] or "las" in t.split()[0] or a["id"] == previo)]
            if fuera:
                self._cambiar(avisos=[a for a in avisos if a not in fuera])
                return {"texto": "Cancelado." if len(fuera) == 1 else f"Cancelados los {len(fuera)}."}
        m = re.fullmatch(r"(?:cambia|mueve|pasa|retrasa|adelanta)(?:(l[oa])|(?:me)? (?:la|el|mi) (alarma|recordatorio|aviso)(?: de (.+?))?) ((?:a|para|hasta) .+)", t)
        n = re.fullmatch(r"(?:añade|suma|pon|da|quita|resta)(le)? (.+?)( mas| menos)?(?: (?:al|a el|a la) (temporizador|alarma|aviso|recordatorio)(?: de .+)?)?", t)
        if n and (not (n[1] and reciente or n[4]) or not (d := duracion(n[2])) or d[1] != (0, len(n[2]))):
            n = None
        if not m and not n:
            return None
        tipo = (m[2] if m else n[4]) or ""
        tipo = "recordatorio" if tipo == "aviso" else tipo
        posibles = [a for a in avisos if a["tipo"] == tipo] if tipo else [a for a in avisos if a["id"] == previo and reciente]
        if len(posibles) > 1:
            posibles = [a for a in posibles if a["id"] == previo and reciente] or posibles
        if not posibles:
            return {"texto": "No hay nada que cambiar."} if tipo else None
        if len(posibles) > 1:
            return {"texto": "¿Cuál de ellos? " + " ".join(self._nombre(x).capitalize() + "." for x in posibles[:4])}
        a = posibles[0]
        antes = datetime.fromisoformat(a["cuando"])
        if n:
            nuevo = antes + timedelta(seconds=d[0] * (-1 if t.startswith(("quita", "resta")) else 1))
            if nuevo <= self.ahora():
                return {"texto": "Con eso ya habría terminado. Si quiere, lo cancelo."}
        else:
            nuevo, _, _ = cuando(m[4], self.ahora())
            hora = _HORA.search(_preparar(m[4]))
            if not nuevo:
                return {"texto": "¿A qué hora?"}
            if hora and not re.search(rf"\b(?:hoy|mañana|dia|{_DIA})\b", re.sub(r"\b(?:de|por) la mañana\b", "", m[4])):
                h = nuevo.hour      # mismo día, y mañana o tarde como estaba si no lo aclara
                if not hora[5] and int(hora[1]) <= 12:
                    h = h % 12 + (12 if antes.hour >= 12 else 0)
                nuevo = antes.replace(hour=h, minute=nuevo.minute, second=0)
                nuevo += timedelta(nuevo <= self.ahora())
        self._cambiar(avisos=sorted([{**x, "cuando": nuevo.isoformat()} if x["id"] == a["id"] else x for x in avisos], key=lambda x: datetime.fromisoformat(x["cuando"])))
        self.hablado = (a["id"], (a["tipo"],), time.monotonic())
        return {"texto": f"Cambiado. {self._nombre({**a, 'cuando': nuevo.isoformat()}).capitalize()}."}

    def vencidos(self):
        """Avisos que tocan ahora. Los que se repiten se programan para la próxima vez."""
        ahora, tocan = self.ahora(), []
        with self.cerrojo:
            if not any(datetime.fromisoformat(a["cuando"]) <= ahora for a in self.datos["avisos"]):
                return []
            quedan = []
            for a in self.datos["avisos"]:
                f = datetime.fromisoformat(a["cuando"])
                if f > ahora:
                    quedan.append(a)
                    continue
                tocan.append({**a, "tarde": (ahora - f).total_seconds()})
                if r := a["repetir"]:
                    if "cada" in r:
                        f += timedelta(seconds=r["cada"] * (int((ahora - f).total_seconds() // r["cada"]) + 1))
                    else:
                        f += timedelta(1)
                        while f.weekday() not in r["dias"] or f <= ahora:
                            f += timedelta(1)
                    quedan.append({**a, "cuando": f.isoformat()})
            self.datos["avisos"] = sorted(quedan, key=lambda a: datetime.fromisoformat(a["cuando"]))
            self.ultimo = tocan[-1]
            self._guardar()
        return tocan

    @staticmethod
    def anuncio(a):
        tarde = f" Era para hace {decir_duracion(a['tarde'])}." if a["tarde"] > 120 else ""
        if a["tipo"] == "temporizador":
            return f"Tiempo cumplido{': ' + a['texto'] if a['texto'] else ''}.{tarde}"
        if a["tipo"] == "alarma":
            return f"Son {decir_hora(datetime.fromisoformat(a['cuando']))}. {a['texto'] or 'Es la hora de su alarma'}.{tarde}"
        return f"Le recuerdo: {a['texto'] or 'lo que me pidió'}.{tarde}"

    def _nombre(self, a):
        f, hoy = datetime.fromisoformat(a["cuando"]), self.ahora()
        if a["tipo"] == "temporizador":
            falta = decir_duracion((f - hoy).total_seconds())
            return f"temporizador{' de ' + a['texto'] if a['texto'] else ''}, queda{'' if falta.startswith('un') else 'n'} {falta}"
        dia = decir_repeticion(a["repetir"]) if a["repetir"] else self._dia(f)
        return f"{a['texto'] or 'alarma'}, {dia}{'' if a['repetir'] and 'cada' in a['repetir'] else ' a ' + decir_hora(f)}"

    def _dia(self, f):
        faltan = (f.date() - self.ahora().date()).days
        return nombre_dia(f.date()) if faltan < 7 else f"el {f.day} de {MESES[f.month - 1]}"

    # ----- Lo que se dice -----

    def responder(self, mensaje):
        """Devuelve {"texto", "panel"?} si la frase va de avisos o listas; si no, None."""
        mensaje = re.sub(r"^\W*(?:(?:oye|hola|nimbo|por favor|venga|puedes|podrias)\b[\s,]*)+", "", mensaje, flags=re.I).strip()
        mensaje = re.sub(r"[\s,]*\b(?:por favor|nimbo|gracias)\b[\s.!?]*$", "", mensaje, flags=re.I).strip(" .!?¿¡")
        t = plano(mensaje)
        previa, limite = self.falta
        self.falta = ("", 0.0)
        if previa and time.monotonic() < limite and len(t) < 60 and cuando(mensaje, self.ahora())[0] \
                and not re.match(r"(?:pon|crea|recuerda|avisa|despierta|apunta|añade|que|cuando|cuanto)", t):
            mensaje = f"{previa} {mensaje}"
            t = plano(mensaje)
        return self._avisos(mensaje, t) or self._listas(mensaje, t)

    def _avisos(self, mensaje, t):
        if r := self._sobre_el_ultimo(mensaje, t):
            return r
        if (m := re.match(r"(?:pon|ponme|quiero) otr[oa] (?=(?:de|para|a|en) )", t)) and time.monotonic() - self.hablado[2] < 120 and self.hablado[1]:
            mensaje = f"pon {self.hablado[1][0]} {mensaje[m.end():]}"
            t = plano(mensaje)
        cosas = r"(?:alarmas?|temporizador(?:es)?|recordatorios?|avisos?|cuentas? atras|cronometros?)"
        if self.ultimo and re.match(r"(?:aplaza|aplazal[ao]|posponl[ao]|pospon|repitemelo|recuerdamelo|avisame otra vez|5 minutos mas|cinco minutos mas)\b", t):
            momento, _, _ = cuando(mensaje, self.ahora())
            momento = momento or self.ahora() + timedelta(minutes=10 if "minutos" not in t else 5)
            a = self.ultimo
            self.poner(a["tipo"], momento, a["texto"])
            return {"texto": f"Aplazado. Se lo repito en {decir_duracion((momento - self.ahora()).total_seconds())}."}
        if m := re.match(r"cuanto (?:le )?(?:queda|falta) (?:a|para|de|al) ?(?:el |la |los |las )?(.+)$", t):
            suyo = [a for a in self.datos["avisos"] if a["tipo"] == "temporizador" and a["texto"] and plano(a["texto"]).split()[-1] in m[1].split()]
            if suyo:
                falta = decir_duracion((datetime.fromisoformat(suyo[0]["cuando"]) - self.ahora()).total_seconds())
                return {"texto": f"Le quedan {falta}." if not falta.startswith("un") else f"Le queda {falta}."}
        if re.fullmatch(r"(?:que|dime (?:que|lo que)) (?:tengo|hay) (?:programado|puesto)", t):
            return self._contar("")
        if re.match(rf"(?:cancela|quita|borra|elimina|anula|para|apaga|desactiva)\w* .*\b{cosas}\b", t):
            return self._cancelar(t, cosas)
        if re.search(rf"\b(?:tengo|mis|hay|quedan?|lleva|falta|dime (?:las|los))\b.*\b{cosas}\b|\b{cosas}\b.*\b(?:tengo|hay|puest[oa]s?|quedan?)\b", t) and not re.match(r"(?:pon|crea|recuerdame|avisame)", t) \
                or re.match(r"cuanto (?:tiempo )?(?:queda|falta)(?: (?:para|del?) (?:el |la )?(?:temporizador|alarma|pizza|aviso).*)?$", t):
            return self._contar(t)
        m = re.match(r"(?:pon|ponme|crea|activa|inicia|empieza|programa|haz|quiero|necesito)(?:me)? (?:un |una |el |la |otro |otra )?(?:nuev[oa] )?"
                     r"(temporizador|cuenta atras|alarma|recordatorio|aviso)\b", t) \
            or re.match(r"(temporizador|alarma|cuenta atras|recordatorio)\b(?= )", t)
        orden = m or re.match(r"(despiertame|avisame|recuerdame|recuerda(?= (?:mañana|el |a las|en \w+ (?:minuto|hora))))\b", t)
        if not orden and (orden := re.match(r"(recuerda|apunta(?:me)?|anota(?:me)?) que\b", t)):
            # «Recuerda que mañana tengo dentista a las 5» es un aviso; sin fecha concreta, un dato para la memoria
            fecha, cada, _ = cuando(mensaje[orden.end():], self.ahora())
            if not fecha or cada or re.search(r"\b(?:diario|gastado|bebido|dormido|cumpleaños|cumple|clase|examen|parcial|control)\b|\bentregar?\b.*\b(?:trabajo|practica|deberes)\b|\b(?:trabajo|practica|deberes) (?:de|sobre)\b", t) or duracion(plano(_preparar(mensaje))):
                return None
        if not orden:
            return None
        tipo = {"alarma": "alarma", "despiertame": "alarma", "temporizador": "temporizador", "cuenta atras": "temporizador"}.get(orden[1], "recordatorio")
        momento, repetir, resto = cuando(mensaje[orden.end():], self.ahora())
        h = _HORA.search(plano(_preparar(mensaje[orden.end():])))
        if momento and not repetir and orden[1] == "despiertame" and h and int(h[1]) < 12 and not h[5] and momento.hour >= 12 and not re.search(r"\b(?:tarde|noche)\b", t):
            momento += timedelta(hours=12)      # despertar es por la mañana
        resto = re.sub(r"^(?:(?:de|para|que|a|con|sobre|en|y|dentro|cuando pasen)\b\s*)+", "", resto, flags=re.I)
        resto = re.sub(r"(?:\s+(?:que|para|de|en|a|y|el|la))+$", "", resto, flags=re.I).strip(" ,.:")
        if not momento:
            self.falta = (mensaje, time.monotonic() + 40)
            return {"texto": {"temporizador": "¿De cuánto tiempo?", "alarma": "¿A qué hora?"}.get(tipo, "¿Para cuándo se lo recuerdo?")}
        if len(self.datos["avisos"]) >= 200:
            return {"texto": "Ya hay demasiados avisos. Cancele alguno primero."}
        corto = (momento - self.ahora()).total_seconds()
        if tipo == "recordatorio" and not resto and not repetir:
            tipo = "temporizador"
        self.poner(tipo, momento, resto, repetir)
        if tipo == "temporizador":
            return {"texto": f"Temporizador de {decir_duracion(corto)} en marcha."}
        fecha = decir_repeticion(repetir) if repetir else self._dia(momento)
        hora = "" if repetir and "cada" in repetir else f" a {decir_hora(momento)}"
        if tipo == "alarma":
            return {"texto": f"Alarma puesta para {fecha}{hora}."}
        if duracion(plano(_preparar(mensaje))) and corto < 6 * 3600 and not repetir and not _HORA.search(plano(_preparar(mensaje))):
            return {"texto": f"Se lo recordaré en {decir_duracion(corto)}."}
        return {"texto": f"Se lo recordaré {fecha}{hora}."}

    def _tipos(self, t):
        return [tipo for tipo, p in (("alarma", "alarma"), ("temporizador", "temporizador|cuentas? atras"), ("recordatorio", "recordatorio"))
                if re.search(p, t)] or ["alarma", "temporizador", "recordatorio"]

    def _contar(self, t):
        tipos = self._tipos(t)
        a = [x for x in self.datos["avisos"] if x["tipo"] in tipos]
        if not a:
            return {"texto": "No tiene nada programado." if len(tipos) > 1 else
                    {"alarma": "No tiene ninguna alarma.", "temporizador": "No hay ningún temporizador en marcha.",
                     "recordatorio": "No tiene recordatorios."}[tipos[0]]}
        self.hablado = (a[0]["id"], tuple(tipos), time.monotonic())
        nombres = [self._nombre(x) for x in a]
        voz = f"Tiene {len(a)}. " if len(a) > 1 else ""
        return {"texto": voz + " ".join(n[0].upper() + n[1:] + "." for n in nombres[:4]),
                "panel": {"titulo": "Programado", "filas": [{"titulo": n.split(", ")[0].capitalize(), "detalle": ", ".join(n.split(", ")[1:])} for n in nombres]}}

    def _cancelar(self, t, cosas):
        tipos = self._tipos(t)
        a = [x for x in self.datos["avisos"] if x["tipo"] in tipos]
        if not a:
            return {"texto": "No hay nada que cancelar."}
        clave = re.sub(rf"^.*?\b{cosas}\b", "", t)
        if len(a) == 1 and (h := _HORA.search(_preparar(clave))) and (int(h[1]) % 12 != datetime.fromisoformat(a[0]["cuando"]).hour % 12) and not h[3]:
            return {"texto": f"A esa hora no hay nada. Solo tiene esto: {self._nombre(a[0])}."}
        if not re.search(r"\b(todos|todas|todo)\b", t) and len(a) > 1:
            momento, _, texto = cuando(clave, self.ahora())
            palabras = {x for x in plano(texto).split() if len(x) > 3}
            elegidos = [x for x in a if palabras & set(plano(x["texto"]).split())]
            if not elegidos and momento:
                elegidos = [x for x in a if (f := datetime.fromisoformat(x["cuando"])).minute == momento.minute and f.hour % 12 == momento.hour % 12]
            if not elegidos and not clave.strip():
                if len({x["tipo"] for x in a}) == 1 and a[0]["tipo"] == "temporizador":
                    elegidos = a[:1]
            if not elegidos:
                return {"texto": "¿Cuál de ellos? " + " ".join(self._nombre(x).capitalize() + "." for x in a[:4])}
            a = elegidos
        fuera = {x["id"] for x in a}
        self._cambiar(avisos=[x for x in self.datos["avisos"] if x["id"] not in fuera])
        return {"texto": "Cancelado." if len(a) == 1 else f"Cancelados los {len(a)}."}

    # ----- Listas -----

    def _listas(self, mensaje, t):
        # Otras formas de decirlo, pasadas a la principal sin cambiar lo que se apunta
        for patron, forma in ((r"(?:añade|apunta|agrega|mete|pon|anota)(?:me)? (?:a|en) la lista de la compra:? (.+)", "añade {} a la compra"),
                              (r"(?:necesito|tengo que|hay que) comprar (.+)", "añade {} a la compra"),
                              (r"(?:he terminado|ya he hecho|he hecho|borra|quita|tacha) la tarea(?: de)? (.+)", "quita {} de tareas")):
            if m := re.fullmatch(patron, t):
                mensaje = forma.format(mensaje[m.start(1):m.end(1)])
                t = plano(mensaje)
                break
        if (m := re.fullmatch(r"(?:ya )?he comprado (?:ya )?(.+)", t)) and any(x in plano(" ".join(self.datos["listas"].get("compra", []))).split() for x in m[1].split() if len(x) > 2):
            mensaje = t = f"quita {m[1]} de la compra"
        if re.fullmatch(r"(?:deshaz|deshazlo|deshacer)(?: (?:eso|lo ultimo|el ultimo cambio))?", t) and self.anterior:
            with self.cerrojo:
                previo, self.anterior = json.loads(self.anterior), None
                if "avisos" in previo:  # lo que ya sonó no vuelve
                    previo["avisos"] = [a for a in previo["avisos"] if datetime.fromisoformat(a["cuando"]) > self.ahora()]
                for k, v in previo.items():
                    if v is None:
                        self.datos.pop(k, None)
                    else:
                        self.datos[k] = v
                self._guardar()
            return {"texto": "Deshecho."}
        lista = r"(?:(?:la|mi|una|el|mis) )?(?:lista(?: de)?(?: la| las| los| mis?)? ?(?P<cual>[a-zñ]+(?: [a-zñ]+)?)?|(?P<compra>compra)|(?P<tareas>tareas(?: pendientes)?)|(?P<ideas>ideas))"

        def nombre(m):
            n = m["cual"] or ("compra" if m["compra"] else "tareas" if m["tareas"] else "ideas" if m["ideas"] else "compra")
            return {"tarea": "tareas", "idea": "ideas", "ideas para videos": "ideas", "pendientes": "tareas"}.get(n, n)

        m = re.match(rf"(?:añade|añademe|apunta|apuntame|agrega|mete|pon|anota|suma)(?:le)? (?P<que>.+?) (?:a|en) {lista}$", t)
        if not m and (m2 := re.match(r"(?:añade|apunta|agrega|anota|nueva|crea)(?:me)? ?(?:una |la )?(?:nueva )?(tarea|idea)(?: de| para)?:? (?P<que>.+)$", t)):
            return self._anadir({"tarea": "tareas", "idea": "ideas"}[m2[1]], [mensaje[m2.start("que"):m2.end("que")]])
        if m:
            que = mensaje[m.start("que"):m.end("que")]
            n = nombre(m)
            return self._anadir(n, [que] if n != "compra" else re.split(r"\s*,\s*(?:y )?|\s+y\s+", que))
        m = re.match(rf"(?:quita|tacha|borra|elimina|marca|he (?:comprado|hecho|terminado)|ya he (?:comprado|hecho))(?:me)? (?P<que>.+?) (?:de|en) {lista}$", t)
        if m:
            n, que = nombre(m), {x for x in re.split(r"\W+", m["que"]) if len(x) > 2 and x not in ("las", "los", "una", "como", "hecha", "hecho")}
            cosas = self.datos["listas"].get(n, [])
            quedan = [c for c in cosas if not que & set(re.split(r"\W+", plano(c)))]
            if len(quedan) == len(cosas):
                return {"texto": f"No veo eso en la lista de {n}."}
            self._cambiar(listas={**self.datos["listas"], n: quedan})
            return {"texto": f"Tachado. {self._quedan(quedan)}"}
        m = re.match(rf"(?:vacia|borra|limpia|vaciame) (?:toda )?{lista}$", t)
        if m:
            n = nombre(m)
            if not self.datos["listas"].get(n):
                return {"texto": "Ya estaba vacía."}
            self._cambiar(listas={**self.datos["listas"], n: []})
            return {"texto": "Lista vacía. Si se arrepiente, diga «deshaz»."}
        m = re.match(rf"(?:(?:que (?:hay|tengo|falta|me falta|queda)|dime|lee|leeme|enseñame|muestrame|muestra|cual(?:es)? (?:es|son)|ver?)(?: que hay| apuntado| pendiente)?(?: en| de| por comprar en)? ?)?{lista}$", t if "lista" in t or " " in t else "") \
            or re.fullmatch(r"(?P<cual>)(?P<ideas>)(?:que (?:tengo que|hay que|me falta por) comprar(?P<compra>)|que (?:tareas )?(?:tengo pendientes?|tengo que hacer)(?P<tareas>))", t) \
            or re.fullmatch(r"que (?P<cual>)(?:(?P<compra>compras)|(?P<tareas>tareas)|(?P<ideas>ideas)) (?:tengo|hay)(?: pendientes?| apuntadas)?", t)
        if m:
            n = nombre(m) if m["cual"] else "compra" if m["compra"] is not None else "tareas" if m["tareas"] is not None else "ideas" if m["ideas"] else "compra"
            cosas = self.datos["listas"].get(n, [])
            if not cosas and n not in ("compra", "tareas", "ideas") and n not in self.datos["listas"]:
                return None
            if not cosas:
                return {"texto": f"La lista de {n} está vacía."}
            self.hablado = ("", (), 0.0)
            return {"texto": f"En la lista de {n} hay {len(cosas)}: {', '.join(cosas[:8])}{' y más' if len(cosas) > 8 else ''}.",
                    "panel": {"titulo": "Lista · " + n, "filas": [{"titulo": c} for c in cosas]}}
        if m := re.fullmatch(r"(?:quita|borra|tacha|elimina) (?:el |la |los |las )?(.{3,40})", t):
            for n in ("compra", "tareas"):      # «borra la leche», si está tal cual en una lista
                cosas = self.datos["listas"].get(n, [])
                quedan = [c for c in cosas if plano(c) != m[1]]
                if len(quedan) < len(cosas):
                    self._cambiar(listas={**self.datos["listas"], n: quedan})
                    return {"texto": f"Tachado de {n}. {self._quedan(quedan)}"}
        return None

    def _anadir(self, nombre, cosas):
        actuales = self.datos["listas"].get(nombre, [])
        if len(actuales) > 200 or len(self.datos["listas"]) > 40:
            return {"texto": "Esa lista ya está llena."}
        cosas = [re.sub(r"^(?:el|la|los|las|unos|unas) (?=\w)", "", c.strip(" .,"), flags=re.I)[:150] for c in cosas if c.strip(" .,")]
        nuevas = [c for c in cosas if plano(c) not in {plano(x) for x in actuales}]
        if not nuevas:
            return {"texto": "Eso ya estaba en la lista."}
        self._cambiar(listas={**self.datos["listas"], nombre: actuales + nuevas})
        return {"texto": f"Añadido a {nombre}. {self._quedan(actuales + nuevas)}"}

    @staticmethod
    def _quedan(cosas):
        return "No queda nada." if not cosas else "Hay una cosa." if len(cosas) == 1 else f"Hay {len(cosas)} cosas."
