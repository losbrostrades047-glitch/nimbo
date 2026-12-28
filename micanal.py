"""Preguntas a fondo sobre el canal de YouTube del usuario. Solo consulta: nunca cambia nada del canal.

YouTube cierra sus estadísticas con unos días de retraso. Para saber qué ha cambiado hoy se lleva aquí
una cuenta propia (memoria/canal.json) con los totales, que sí llegan al momento.
"""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta

from conexiones import DIAS, MADRID, ErrorConexion, en_paralelo
from tareas import plano

MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
APARATOS = {"MOBILE": "móvil", "DESKTOP": "ordenador", "TV": "televisión", "TABLET": "tableta", "GAME_CONSOLE": "consola", "UNKNOWN_PLATFORM": "otros"}
AJENO = re.compile(r"\b(?:canal de (?!youtube\b)\w|(?:suscriptores|visitas|videos) (?:tiene|de) (?!mi\b|youtube\b|hoy|ayer|es[ta]|la |el |los |las |ultim|canal\b)\w)")
OTRA_COSA = re.compile(r"^(?:abre|abreme|busca|buscame|pon|ponme|reproduce|entra|borra|elimina|publica|edita)\b"
                       r"|\b(?:ideas?|titulos?|guion|consejos?|mejorar|como (?:puedo|hago|consigo)|para (?:ganar|conseguir|crecer)|faltan?|quedan?|llegar|recuerdame|apunta)\b")
CANAL = r"\b(?:canal|youtube|videos?|shorts?|visitas|suscriptores|me (?:ven|buscan|encuentran)|audiencia|publico)\b"

# El primero que encaje manda: (tema, lo que debe aparecer, lo que además debe aparecer)
TEMAS = [(t, re.compile(a), re.compile(b)) for t, a, b in (
    ("no_se", r"\b(?:impresiones|ctr|porcentaje de clics|ingresos|rpm|cpm)\b|\b(?:dinero|euros|cuanto)\b.*\b(?:gano|ganado|genera|da)\b.*\b(?:youtube|canal|videos?)\b", r""),
    ("comentarios", r"\b(?:que|quien) .*\b(?:comentan|comentado|dicen|comentarios)\b|\blee\w* .*\bcomentarios?\b|\bcomentarios? nuevos?\b|\bnuevos comentarios\b", CANAL + r"|coment"),
    ("trae", r"\bque videos? .*\bsuscriptores\b|\bvideos? .*\b(?:trae|traen|traido|da|dan|dado|consigue)\b.*\bsuscriptores\b", r""),
    ("fieles", r"\b(?:me ven|ven mis|visitas)\b.*\b(?:mis suscriptores|suscritos)\b|\bmis suscriptores (?:me )?(?:ven|miran)\b", r""),
    ("quien", r"\bquien(?:es)?\b.*\b(?:suscrit\w+|suscriptor(?:es)?|suscribe\w*)\b|\bultimos? suscriptor(?:es)?\b|\bnombres? de .*suscriptores\b", r""),
    ("nuevos", r"\bsuscriptor(?:es)?\b.*\b(?:nuev\w+|subi\w*|sube\w*|gan\w+|mas|hoy|ayer|perd\w+|pierd\w+|baj\w+|crec\w+|aument\w+|cambi\w+|semana|mes|llegado|entrado)\b"
               r"|\b(?:nuev\w+|subi\w*|sube\w*|gan\w+|mas|hoy|ayer|perd\w+|pierd\w+|baj\w+|crec\w+|aument\w+|cambi\w+|semana|mes|llegado|entrado)\b.*\bsuscriptor(?:es)?\b"
               r"|\bse ha(?:n)? suscrito\b|\bha crecido (?:mi |el )?canal\b|\bcrece (?:mi |el )?canal\b", r""),
    ("busquedas", r"\b(?:que|como) (?:me )?(?:buscan?|encuentran?)\b|\b(?:busquedas|palabras? clave|terminos)\b", CANAL),
    ("aparatos", r"\b(?:movil|dispositivos?|aparatos?|ordenador|tele|television|tablet)\b", r"\b(?:me ven|ven mis|canal|mis videos|visitas|audiencia)\b"),
    ("horas", r"\b(?:horas|tiempo) (?:vistas|visto|de (?:visualizacion|reproduccion))\b|\bhoras\b.*\b(?:canal|videos|youtube)\b|\bmonetiz\w+\b", r""),
    ("gustos", r"\b(?:likes?|me gusta|no me gusta|dislikes?|compartid\w+|compartido)\b", r"\b(?:canal|total|mis videos|semana|mes|tengo en youtube)\b"),
    ("evolucion", r"\b(?:por dia|cada dia|dia a dia|ultimos dias|evolucion|grafica|diarias?)\b", CANAL),
    ("hoy", r"\b(?:visitas|vistas|visualizaciones|visto|visitado)\b.*\b(?:hoy|ayer)\b|\b(?:hoy|ayer)\b.*\b(?:visitas|vistas|visualizaciones|visto)\b", CANAL + r"|vistas|visualizaciones|\bme han visto\b"),
    ("hoy", r"\b(?:hoy|ayer)\b", r"\b(?:mi|el) canal\b|\bmis videos\b"),
    ("subidos", r"\b(?:cuando|hace cuanto|cuanto hace)\b.*\b(?:subi|subido|publique|publicado|subo)\b.*\bvideos?\b|\bcuantos videos\b.*\b(?:tengo|he|llevo|hay)\b|\bcada cuanto (?:subo|publico)\b|\bvideos? (?:he subido|subi)\b", r""),
    ("lista", r"\btodos (?:mis|los) videos\b|\blista de (?:mis |los )?videos\b|\bmis videos uno (?:a|por) uno\b", r""),
    ("peor", r"\b(?:peor(?:es)?|menos vist\w+|menos visitas)\b", r"\b(?:videos?|canal)\b"),
    ("todo", r"\btodo\b.*\b(?:mi canal|mi youtube|el canal)\b|\b(?:informe|resumen|analisis|analiza|analizame|estadisticas|datos)\b.*\b(?:canal|youtube)\b", r""),
)]


def normal(p):
    """Lo que el reconocimiento de voz entiende por «subs»."""
    p = re.sub(r"\b(?:subscriptor|suscritor|subscritor)(es)?\b", r"suscriptor\1", p)
    p = re.sub(r"\b(?:sups|subs|suscripciones|subscripciones|seguidores)\b", "suscriptores", p)
    return re.sub(r"\b(nuevos|mas|cuantos|algun) (?:sus|sub|subes|sups|sup)\b", r"\1 suscriptores", p)


def tema_de(p):
    p = normal(p)
    if OTRA_COSA.search(p) or AJENO.search(p):
        return None
    return next((t for t, a, b in TEMAS if a.search(p) and b.search(p)), None)


def hace(cuando, hoy):
    d = (hoy - cuando).days
    return "hoy" if d <= 0 else "ayer" if d == 1 else f"hace {d} días" if d < 60 else f"hace {round(d / 30)} meses"


def en_fecha(d):
    return f"{d.day} de {MESES[d.month - 1]}"


class MiCanal:
    def __init__(self, servidor):
        self.s = servidor
        self.archivo = servidor.CARPETA / "memoria" / "canal.json"
        self.cerrojo = threading.Lock()
        self.mirado = None

    # ----- Cuenta propia -----

    def _historial(self):
        try:
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def anotar(self, canal=None):
        """Guarda los totales de ahora. De cada día quedan la primera y la última medida."""
        c = canal or self.s.canal._canal()
        ahora = datetime.now(MADRID)
        medida = {"hora": ahora.strftime("%H:%M"), "suscriptores": c["suscriptores"], "visitas": c["visitas"]}
        with self.cerrojo:
            h = self._historial()
            if h.get("canal") not in (None, c["subidas"]):
                h = {}      # se ha conectado otro canal
            dias = h.setdefault("dias", {})
            h["canal"] = c["subidas"]
            hoy = dias.setdefault(ahora.date().isoformat(), {"primera": medida})
            hoy["ultima"] = medida
            h["dias"] = dict(sorted(dias.items())[-400:])
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            temporal = self.archivo.with_suffix(".tmp")
            temporal.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
            temporal.replace(self.archivo)
        return c

    def vigilar(self):
        """Desde la ronda de avisos: una medida cada diez minutos, aunque no se pregunte nada."""
        if self.s.canal.conectado and (self.mirado is None or time.monotonic() - self.mirado > 600):
            self.mirado = time.monotonic()
            self.anotar()

    def _desde(self, dia):
        """(medida, fecha) con la que empezó ese día: la última anterior, o la primera de ese día o posterior."""
        dias = self._historial().get("dias", {})
        clave = dia.isoformat()
        previas = [d for d in dias if d < clave]
        if previas and (dia - date.fromisoformat(max(previas))).days <= 3:
            return dias[max(previas)]["ultima"], date.fromisoformat(max(previas)), True
        siguientes = [d for d in dias if d >= clave]
        return (dias[min(siguientes)]["primera"], date.fromisoformat(min(siguientes)), False) if siguientes else (None, None, False)

    def cambio(self, que, dia, ahora):
        """(diferencia, «desde cuándo») de los totales, o None."""
        m, fecha, entero = self._desde(dia)
        if not m:
            return None
        hoy = datetime.now(MADRID).date()
        if entero and (dia - fecha).days == 1 and dia == hoy:
            desde = "hoy"
        elif fecha == hoy:
            desde = f"desde las {m['hora']}"
        else:
            desde = f"desde {hace(fecha, hoy) if (hoy - fecha).days < 2 else 'el ' + en_fecha(fecha)}"
        return ahora - m[que], desde

    # ----- Datos -----

    def recientes(self):
        """Últimos suscriptores que tienen pública su suscripción: [(nombre, fecha)]."""
        r = self.s.canal._leer("subscriptions", part="snippet,subscriberSnippet", myRecentSubscribers="true", maxResults=50)
        salida = []
        for x in r.get("items", []):
            try:
                salida.append((x["subscriberSnippet"]["title"], datetime.fromisoformat(x["snippet"]["publishedAt"].replace("Z", "+00:00")).astimezone(MADRID).date()))
            except (KeyError, ValueError):
                continue
        return sorted(salida, key=lambda x: x[1], reverse=True)

    def por_dias(self, dias):
        hoy = datetime.now(MADRID).date()
        return self.s.canal._tabla("views,subscribersGained,subscribersLost,estimatedMinutesWatched", hoy - timedelta(days=dias + 2), hoy, dimensions="day", sort="day")

    # ----- Respuestas -----

    def responder(self, p, avisar):
        tema = tema_de(p)
        if not tema:
            return None
        if not self.s.canal.conectado:
            return self.s.respuesta(self.s.SIN_CUENTA.format("ningún canal de YouTube"), orden="abrir_ajustes")
        avisar("youtube")
        d = getattr(self, "_" + tema)(normal(p))
        return d if isinstance(d, str) else self.s.respuesta(d[0], panel=self.s._panel(d[1], d[2]), privado=True)

    def _nuevos(self, p):
        r = en_paralelo({"canal": self.s.canal._canal, "dias": lambda: self.por_dias(28), "quien": self.recientes})
        if isinstance(r["canal"], ErrorConexion):
            raise r["canal"]
        c, hoy = r["canal"], datetime.now(MADRID).date()
        self.anotar(c)
        n = c["suscriptores"]
        filas_dia = [] if isinstance(r["dias"], ErrorConexion) else r["dias"]
        quien = [] if isinstance(r["quien"], ErrorConexion) else r["quien"]
        plazo = 0 if re.search(r"\bhoy\b", p) else 1 if re.search(r"\bayer\b", p) else 30 if re.search(r"\bmes\b", p) else 7
        nombre = {0: "hoy", 1: "desde ayer", 7: "en la última semana", 30: "en el último mes"}[plazo]
        inicio = hoy - timedelta(days=plazo)
        vistos = [x for x in quien if x[1] >= inicio]
        propio = self.cambio("suscriptores", inicio, n)
        # YouTube llega hasta hace unos días; lo posterior sale de la cuenta propia y de las suscripciones públicas
        cerrados = [f for f in filas_dia if date.fromisoformat(f["day"]) >= inicio]
        ganados, perdidos = sum(f["subscribersGained"] for f in cerrados), sum(f["subscribersLost"] for f in cerrados)
        ultimo = max((date.fromisoformat(f["day"]) for f in filas_dia), default=None)
        voz, cuenta = [], self.s._cuantos
        if propio and propio[0] > 0:
            voz.append(f"Sí: {cuenta(propio[0], 'suscriptor nuevo', 'suscriptores nuevos')} {propio[1]}.")
        elif propio and propio[0] < 0:
            voz.append(f"Ha bajado en {self.s._cifra(-propio[0])} {propio[1]}.")
        if ganados and plazo >= 7:
            voz.append(f"{'Además, según' if voz else 'Sí. Según'} YouTube, {nombre} ganó {self.s._cifra(ganados)}" + (f" y perdió {self.s._cifra(perdidos)}" if perdidos else "")
                       + f", contando hasta el {en_fecha(ultimo)}.")
        elif vistos and not (propio and propio[0] > 0):
            voz.append(f"Sí: {nombre} se {'ha' if len(vistos) == 1 else 'han'} suscrito al menos {self.s._cifra(len(vistos)) if len(vistos) > 1 else 'uno'}.")
        elif not voz:
            voz.append(f"No me consta ninguno nuevo {propio[1] if propio and plazo < 7 else nombre}.")
        voz.append(f"Tiene {cuenta(n, 'suscriptor', 'suscriptores')} en total.")
        if quien:
            voz.append(f"El último que se ve es {self.s.hablable(quien[0][0], 40)}, {hace(quien[0][1], hoy)}.")
        filas = [{"titulo": f"{self.s._miles(n)} suscriptores ahora", "detalle": f"{propio[0]:+d} {propio[1]}" if propio else "Empiezo a contar hoy"}]
        if ganados or perdidos:
            filas.append({"titulo": f"+{ganados} · -{perdidos}", "detalle": f"{nombre}, hasta el {en_fecha(ultimo)}"})
        filas += [{"titulo": t, "detalle": f"Suscrito {hace(f, hoy)}"} for t, f in quien[:12]]
        return " ".join(voz), "Suscriptores nuevos", filas

    def _quien(self, p):
        r, hoy = self.recientes(), datetime.now(MADRID).date()
        if not r:
            return "Ninguno de sus suscriptores tiene pública su suscripción, así que YouTube no me dice quiénes son."
        voz = "; ".join(f"{self.s.hablable(t, 40)}, {hace(f, hoy)}" for t, f in r[:3])
        return f"Los últimos que se ven son: {voz}. Quien tiene la suscripción privada no aparece.", "Últimos suscriptores", \
            [{"titulo": t, "detalle": f"Suscrito {hace(f, hoy)}"} for t, f in r]

    def _hoy(self, p):
        c = self.anotar(self.s.canal._canal())
        dia = datetime.now(MADRID).date() - timedelta(days=1 if "ayer" in p else 0)
        v, n = self.cambio("visitas", dia, c["visitas"]), self.cambio("suscriptores", dia, c["suscriptores"])
        ultimos = self.por_dias(7)
        cerrado = ultimos[-1] if ultimos else None
        if v and v[0] > 0:
            voz = f"{v[1].capitalize()} suma al menos {self.s._visitas(v[0])}"
        else:
            voz = f"{v[1].capitalize() if v else 'Hoy'} YouTube aún no ha sumado visitas nuevas a su contador"
        voz += f" y {self.s._cuantos(n[0], 'suscriptor', 'suscriptores')} más." if n and n[0] > 0 else "."
        if cerrado:
            f = date.fromisoformat(cerrado["day"])
            voz += f" El último día completo es el {en_fecha(f)}, con {self.s._visitas(cerrado['views'])}."
        return voz, "Su canal hoy", [
            {"titulo": f"{self.s._miles(c['visitas'])} visitas en total", "detalle": f"{v[0]:+d} {v[1]}" if v else ""},
            {"titulo": f"{self.s._miles(c['suscriptores'])} suscriptores", "detalle": f"{n[0]:+d} {n[1]}" if n else ""},
            *self._filas_dia(ultimos)]

    def _filas_dia(self, dias):
        return [{"titulo": f"{DIAS[(f := date.fromisoformat(x['day'])).weekday()].capitalize()} {f.day} · {self.s._miles(x['views'])} visitas",
                 "detalle": f"+{x['subscribersGained']} suscriptores", "peso": x["views"]} for x in reversed(dias)]

    def _evolucion(self, p):
        d = self.por_dias(30 if "mes" in p else 14)
        if not any(x["views"] for x in d):
            return "YouTube no tiene visitas registradas en los últimos días."
        mejor, media = max(d, key=lambda x: x["views"]), sum(x["views"] for x in d) / len(d)
        return (f"En los últimos {len(d)} días con datos, hace {self.s._visitas(round(media))} al día de media. "
                f"El mejor fue el {en_fecha(date.fromisoformat(mejor['day']))}, con {self.s._cifra(mejor['views'])}."), "Visitas día a día", self._filas_dia(d)

    def _busquedas(self, p):
        d, h = self.s.canal._fechas(365)
        r = self.s.canal._tabla("views", d, h, dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH", sort="-views", maxResults=15)
        if not r:
            return "Aún no hay búsquedas suficientes para que YouTube las enseñe."
        voz = "; ".join(self.s.hablable(x["insightTrafficSourceDetail"], 50) for x in r[:3])
        return f"En el último año le encuentran sobre todo buscando: {voz}.", "Cómo le buscan", \
            [{"titulo": x["insightTrafficSourceDetail"], "detalle": self.s._miles(x["views"]) + " visitas", "peso": x["views"]} for x in r]

    def _aparatos(self, p):
        r = self.s.canal._tabla("views", *self.s.canal._fechas(90), dimensions="deviceType", sort="-views")
        total = sum(x["views"] for x in r)
        if not total:
            return "YouTube no tiene datos suficientes de los últimos tres meses."
        partes = [(APARATOS.get(x["deviceType"], "otros"), round(100 * x["views"] / total), x["views"]) for x in r]
        return ("Le ven sobre todo desde: " + "; ".join(f"{a}, el {pc} por ciento" for a, pc, _ in partes[:3]) + "."), "Desde dónde le ven", \
            [{"titulo": f"{a[0].upper() + a[1:]} · {pc} %", "detalle": self.s._miles(v) + " visitas", "peso": v} for a, pc, v in partes]

    def _horas(self, p):
        d, h = self.s.canal._fechas(365)
        r = en_paralelo({"canal": self.s.canal._canal, "tipos": lambda: self.s.canal._tabla("views,estimatedMinutesWatched", d, h, dimensions="creatorContentType")})
        for x in r.values():
            if isinstance(x, ErrorConexion):
                raise x
        horas = lambda corto: sum(x["estimatedMinutesWatched"] for x in r["tipos"] if ("short" in x["creatorContentType"].lower()) == corto) / 60  # noqa: E731
        largos, cortos, n = round(horas(False)), round(horas(True)), r["canal"]["suscriptores"]
        voz = f"En el último año se han visto {self.s._cifra(largos + cortos)} horas" + (", todas en Shorts" if cortos and not largos else f", {self.s._cifra(cortos)} de ellas en Shorts" if cortos else "") + "."
        if "monetiz" in p:
            voz += (" Ya cumple lo necesario para los anuncios." if n >= 1000 and largos >= 4000 else
                    f" Para cobrar por anuncios hacen falta mil suscriptores y, además, 4000 horas en vídeos largos o 10 millones de visitas en Shorts en 90 días. Tiene {self.s._cifra(n)} suscriptores y {self.s._cifra(largos)} horas en largos.")
        return voz, "Horas vistas", [{"titulo": f"{self.s._miles(largos)} horas en vídeos", "detalle": "Último año; para anuncios, 4.000"},
                                     {"titulo": f"{self.s._miles(cortos)} horas en Shorts", "detalle": "No cuentan para las 4.000"},
                                     {"titulo": f"{self.s._miles(n)} suscriptores", "detalle": "Para anuncios, 1.000"}]

    def _gustos(self, p):
        dias, cuando = self.s._periodo(p)
        v = self.s.canal.videos()
        r = (self.s.canal._tabla("likes,dislikes,comments,shares", *self.s.canal._fechas(dias)) or [dict.fromkeys(("likes", "dislikes", "comments", "shares"), 0)])[0]
        total = sum(x["gustos"] for x in v)
        return (f"Sus vídeos suman {self.s._cifra(total)} me gusta. {cuando.capitalize()} ha tenido {self.s._cifra(r['likes'])}, "
                + (f"y le han compartido {'una vez' if r['shares'] == 1 else self.s._cifra(r['shares']) + ' veces'}." if r["shares"] else "y nadie lo ha compartido.")), "Me gusta y compartidos", [
            {"titulo": f"{r['likes']} me gusta · {r['dislikes']} no me gusta", "detalle": cuando}, {"titulo": f"{r['shares']} veces compartido", "detalle": cuando},
            {"titulo": f"{r['comments']} comentarios", "detalle": cuando},
            *[{"titulo": x["titulo"], "detalle": f"{self.s._miles(x['gustos'])} me gusta", "peso": x["gustos"]} for x in sorted(v, key=lambda x: -x["gustos"])]]

    def _trae(self, p):
        d, h = self.s.canal._fechas(365)
        r = [x for x in self.s.canal._tabla("subscribersGained,views", d, h, dimensions="video", sort="-subscribersGained", maxResults=10) if x["subscribersGained"]]
        titulos = {v["id"]: v["titulo"] for v in self.s.canal._fichas([x["video"] for x in r])}
        r = [x for x in r if x["video"] in titulos]
        if not r:
            return "YouTube aún no relaciona suscriptores con ningún vídeo concreto."
        return (f"El que más suscriptores le ha traído en el último año es {self.s.hablable(titulos[r[0]['video']], 90)}, con {self.s._cifra(r[0]['subscribersGained'])}."), \
            "Vídeos que traen suscriptores", [{"titulo": titulos[x["video"]], "detalle": f"+{x['subscribersGained']} suscriptores · {self.s._miles(x['views'])} visitas",
                                                "peso": x["subscribersGained"], "url": "https://www.youtube.com/watch?v=" + x["video"]} for x in r]

    def _fieles(self, p):
        r = {x["subscribedStatus"]: x["views"] for x in self.s.canal._tabla("views", *self.s.canal._fechas(90), dimensions="subscribedStatus")}
        total = sum(r.values())
        if not total:
            return "YouTube no tiene datos suficientes de los últimos tres meses."
        pc = round(100 * r.get("SUBSCRIBED", 0) / total)
        if pc < 1:
            return "En los últimos tres meses, casi todas sus visitas son de gente que aún no está suscrita.", "Quién le ve", \
                [{"titulo": f"Suscriptores · {self.s._miles(r.get('SUBSCRIBED', 0))} visitas"}, {"titulo": f"No suscritos · {self.s._miles(total - r.get('SUBSCRIBED', 0))} visitas"}]
        return f"En los últimos tres meses, el {pc} por ciento de sus visitas son de suscriptores y el {100 - pc} por ciento, de gente que no lo es.", "Quién le ve", \
            [{"titulo": f"Suscriptores · {pc} %", "peso": pc}, {"titulo": f"No suscritos · {100 - pc} %", "peso": 100 - pc}]

    def _subidos(self, p):
        v, hoy = self.s.canal.videos(), datetime.now(MADRID).date()
        if not v:
            return "No encuentro vídeos públicos en su canal."
        f = [date.fromisoformat(x["fecha"]) for x in v]
        voz = f"Tiene {self.s._cuantos(len(v), 'vídeo público', 'vídeos públicos')}. El último lo subió {hace(f[0], hoy)}: {self.s.hablable(v[0]['titulo'], 90)}."
        if len(f) > 2 and (f[0] - f[-1]).days:
            voz += f" De media sube uno cada {max(1, round((f[0] - f[-1]).days / (len(f) - 1)))} días."
        return voz.replace("cada 1 días", "al día"), "Vídeos subidos", [{**self.s._ficha_video(x), "detalle": f"{en_fecha(d)} · {self.s._visitas(x['visitas'])}"} for x, d in zip(v, f)]

    def _lista(self, p):
        v = self.s.canal.videos()
        if not v:
            return "No encuentro vídeos públicos en su canal."
        mejor = max(v, key=lambda x: x["visitas"])
        return (f"Se los pongo en pantalla. Son {self.s._cifra(len(v))}, con {self.s._visitas(sum(x['visitas'] for x in v))} entre todos. "
                f"El más visto es {self.s.hablable(mejor['titulo'], 90)}."), "Todos sus vídeos", [{**self.s._ficha_video(x), "peso": x["visitas"]} for x in v]

    def _peor(self, p):
        v = sorted(self.s.canal.videos(), key=lambda x: x["visitas"])
        if not v:
            return "No encuentro vídeos públicos en su canal."
        return f"El menos visto es {self.s.hablable(v[0]['titulo'], 90)}, con {self.s._visitas(v[0]['visitas'])}.", "De menos a más vistos", \
            [{**self.s._ficha_video(x), "peso": x["visitas"]} for x in v]

    def _comentarios(self, p):
        v = self.s.canal.videos()
        filas = [{**self.s._ficha_video(x), "detalle": f"{x['comentarios']} comentarios"} for x in v if x["comentarios"]]
        return (f"Sus vídeos tienen {self.s._cuantos(sum(x['comentarios'] for x in v), 'comentario', 'comentarios')}. "
                "Leerlos no puedo: Google lo une al permiso de publicar y borrar, y no se lo pido."), "Comentarios por vídeo", filas or [{"titulo": "Sin comentarios"}]

    def _no_se(self, p):
        return "Eso YouTube no me lo da: las impresiones, los clics y los ingresos solo se ven en YouTube Studio. Diga «abre YouTube Studio»."

    def _todo(self, p):
        dias, cuando = self.s._periodo(p)
        r = en_paralelo({"resumen": lambda: self.s.canal.resumen(dias), "videos": self.s.canal.videos, "quien": self.recientes,
                         "fuentes": lambda: self.s.canal.reparto("fuentes", dias), "paises": lambda: self.s.canal.reparto("paises", dias)})
        if isinstance(r["resumen"], ErrorConexion):
            raise r["resumen"]
        x = {k: [] if isinstance(v, ErrorConexion) else v for k, v in r.items()}
        c, a, v, hoy = x["resumen"], x["resumen"]["ahora"], x["videos"], datetime.now(MADRID).date()
        self.anotar(c)
        n = a["subscribersGained"] - a["subscribersLost"]
        voz = [f"Su canal tiene {self.s._cuantos(c['suscriptores'], 'suscriptor', 'suscriptores')} y {self.s._visitas(c['visitas'])} en total.",
               f"{cuando.capitalize()}: {self.s._visitas(a['views'])}, {self.s._cifra(round(a['estimatedMinutesWatched'] / 60))} horas vistas y {n:+d} suscriptores.".replace("+", "más ").replace("-", "menos ")]
        filas = [{"titulo": f"{self.s._miles(c['suscriptores'])} suscriptores", "detalle": f"{n:+d} {cuando}"},
                 {"titulo": f"{self.s._miles(a['views'])} visitas", "detalle": f"{self.s._miles(c['visitas'])} en total"},
                 {"titulo": f"{self.s._duracion(a['averageViewDuration'])} de media por visita", "detalle": f"{round(a['estimatedMinutesWatched'] / 60)} horas vistas"}]
        if v:
            m = max(v, key=lambda y: y["visitas"])
            voz.append(f"Su vídeo más visto es {self.s.hablable(m['titulo'], 90)}, con {self.s._cifra(m['visitas'])}.")
            filas += [{**self.s._ficha_video(m), "detalle": f"El más visto · {self.s._visitas(m['visitas'])}"}, {**self.s._ficha_video(v[0]), "detalle": f"El último · {self.s._visitas(v[0]['visitas'])}"}]
        for clave, rotulo in (("fuentes", "Llegan por"), ("paises", "Le ven en")):
            if x[clave]:
                filas.append({"titulo": f"{rotulo}: " + ", ".join(f"{q} {pc} %" for q, pc, _ in x[clave][:3])})
        if x["quien"]:
            filas.append({"titulo": x["quien"][0][0], "detalle": f"Último suscriptor visible, {hace(x['quien'][0][1], hoy)}"})
        return " ".join(voz), f"{c['nombre']} · {dias} días", filas
