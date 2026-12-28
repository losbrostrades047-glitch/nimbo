"""Idiomas: entiende las órdenes en inglés y traduce lo que el programa responde. Los textos están en idiomas.tsv y ordenes.tsv."""
import re
import threading
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NOMBRES = {"es": "español", "en": "English", "fr": "français", "pt": "português", "de": "Deutsch", "it": "italiano"}
OTROS = ("en", "fr", "pt", "de", "it")
EN_INGLES = {"en": "British English", "fr": "French", "pt": "European Portuguese", "de": "German", "it": "Italian"}
# Edición de Google Noticias: idioma, país
PRENSA = {"es": ("es", "ES"), "en": ("en-GB", "GB"), "fr": ("fr", "FR"), "pt": ("pt-PT", "PT"), "de": ("de", "DE"), "it": ("it", "IT")}
_hilo = threading.local()
base = "es"         # el elegido en los ajustes


def actual():
    """Idioma de la petición en curso o, si no hay, el de los ajustes."""
    return getattr(_hilo, "idioma", None) or base


def poner_base(idioma):
    global base
    base = idioma if idioma in NOMBRES else "es"


def usar(idioma):
    _hilo.idioma = idioma if idioma in NOMBRES else None


def _filas(nombre):
    for linea in (AQUI / nombre).read_text(encoding="utf-8").splitlines():
        if linea and not linea.startswith("#"):
            yield linea.split("\t")


def _plantillas():
    exactos, moldes = {i: {} for i in OTROS}, []
    for es, *resto in _filas("idiomas.tsv"):
        salidas = dict(zip(OTROS, resto))
        if "{}" in es:
            patron = "(.+?)".join(re.escape(x) for x in es.split("{}"))
            moldes.append((99 if es == "{} y {}" else len(es.replace("{}", "")), re.compile(patron, re.S), salidas, es == "{} y {}"))
        else:
            for i, t in salidas.items():
                exactos[i][es] = t
    return exactos, sorted(moldes, key=lambda m: -m[0])


EXACTOS, MOLDES = _plantillas()

DIAS = {"en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday", "fr": "lundi mardi mercredi jeudi vendredi samedi dimanche",
        "pt": "segunda-feira terça-feira quarta-feira quinta-feira sexta-feira sábado domingo",
        "de": "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag", "it": "lunedì martedì mercoledì giovedì venerdì sabato domenica"}
MESES = {"en": "January February March April May June July August September October November December",
         "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
         "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
         "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
         "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre"}
DIA_ES = "lunes martes miércoles jueves viernes sábado domingo".split()
MES_ES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
SUELTAS = {"hoy": ("today", "aujourd'hui", "hoje", "heute", "oggi"), "mañana": ("tomorrow", "demain", "amanhã", "morgen", "domani"),
           "pasado mañana": ("the day after tomorrow", "après-demain", "depois de amanhã", "übermorgen", "dopodomani"),
           "todos los días": ("every day", "tous les jours", "todos os dias", "jeden Tag", "ogni giorno")}
A_LAS = dict(zip(OTROS, ("at", "à", "às", "um", "alle")))
DENTRO = dict(zip(OTROS, ("in", "dans", "daqui a", "in", "tra")))
UNIDADES = {"segundo": ("second seconds", "seconde secondes", "segundo segundos", "Sekunde Sekunden", "secondo secondi"),
            "minuto": ("minute minutes", "minute minutes", "minuto minutos", "Minute Minuten", "minuto minuti"),
            "hora": ("hour hours", "heure heures", "hora horas", "Stunde Stunden", "ora ore"),
            "día": ("day days", "jour jours", "dia dias", "Tag Tage", "giorno giorni")}
MEDIA = dict(zip(OTROS, ("a half", "demie", "meia", "eine halbe", "mezza")))
NUMEROS = "cero una dos tres cuatro cinco seis siete ocho nueve diez once doce".split()
_HORA = re.compile(r"(a las |a la |las |la )?(\d{1,2}|" + "|".join(NUMEROS) + r")(?::(\d\d))?(?: (y|menos) (media|cuarto|\d{1,2}))?( en punto)?"
                   r"(?: de la (mañana|tarde|noche|madrugada))?")
_DURA = re.compile(r"(\d+|una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez) (segundo|minuto|hora|día)s?(?: y (?:(media)|(\d+|una?) (segundo|minuto)s?))?")


def _n(x):
    return 1 if x in ("un", "una") else NUMEROS.index(x) if x in NUMEROS else int(x)


def _duracion(s, i):
    m = _DURA.fullmatch(s)
    if not m:
        return None
    k = OTROS.index(i)
    pon = lambda n, u: f"{n} {UNIDADES[u][k].split()[n != 1]}"
    y = {"en": "and", "fr": "et", "pt": "e", "de": "und", "it": "e"}[i]
    return pon(_n(m[1]), m[2]) + (f" {y} {MEDIA[i]}" if m[3] else f" {y} {pon(_n(m[4]), m[5])}" if m[4] else "")


def _dia(s, i):
    if s in SUELTAS:
        return SUELTAS[s][OTROS.index(i)]
    m = re.fullmatch(r"(?:el |los )?(" + "|".join(DIA_ES) + r")s?(?:,? (?:día )?(\d{1,2})(?: de (" + "|".join(MES_ES) + r")(?: de (\d{4}))?)?)?", s)
    if not m:
        return None
    dia = DIAS[i].split()[DIA_ES.index(m[1])]
    if not m[2]:
        return f"on {dia}" if i == "en" else dia
    mes, ano = MESES[i].split()[MES_ES.index(m[3])] if m[3] else "", m[4] or ""
    return {"en": f"{dia} {m[2]} {mes} {ano}", "fr": f"{dia} {m[2]} {mes} {ano}", "it": f"{dia} {m[2]} {mes} {ano}",
            "de": f"{dia}, {m[2]}. {mes} {ano}", "pt": f"{dia}, {m[2]}{' de ' + mes if mes else ''}{' de ' + ano if ano else ''}"}[i].strip()


def reloj(h, m, i, sabida=True):
    if i != "en" or not sabida:
        return f"{h}:{m:02d}"
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''} {'am' if h < 12 else 'pm'}"


def _momento(s, i):
    if s.startswith("en ") and (d := _duracion(s[3:], i)):
        return f"{DENTRO[i]} {d}"
    if d := _dia(s, i):
        return d
    dia, m = "", _HORA.fullmatch(s)
    if not m and (corte := re.search(r" (?=a las? )", s)) and (dia := _dia(s[:corte.start()], i)):
        m = _HORA.fullmatch(s[corte.end():])
    if not m or not any(m.group(1, 3, 4, 6, 7)):
        return None
    h, mi = _n(m[2]), int(m[3] or 0)
    if m[5]:
        mi = {"media": 30, "cuarto": 15}.get(m[5]) or int(m[5])
        if m[4] == "menos":
            h, mi = (h - 1) % 24, 60 - mi
    if m[7] in ("tarde", "noche") and h < 12:
        h += 12
    elif m[7] in ("madrugada", "noche") and h == 12:
        h = 0
    return " ".join(x for x in (dia, A_LAS[i] if (m[1] or "").startswith("a") else "", reloj(h, mi, i, bool(m[7]) or h > 12)) if x)


def _frase(s, i, dentro=0):
    if s in EXACTOS[i]:
        return EXACTOS[i][s]
    if t := _momento(s, i) or _duracion(s, i):
        return t
    if re.fullmatch(r"[\d.,:\s°%+-]*", s) or dentro > 3:
        return s
    for _, patron, salidas, enlace in MOLDES:
        if m := patron.fullmatch(s):
            trozos = [_frase(x, i, dentro + 1) for x in m.groups()]
            if enlace and (not dentro or any(a == b for a, b in zip(trozos, m.groups()))):
                continue    # «pan y vino» no es cosa nuestra
            return re.sub(r"\{\{(\d)\}\}", lambda g: trozos[int(g[1]) - 1], salidas[i]) if "{{" in salidas[i] else \
                "".join(a + b for a, b in zip(salidas[i].split("{}"), [*trozos, ""]))
    cosa, coma, cuando = s.rstrip(".").rpartition(", ")     # «Alarma, mañana a las 7.»
    if coma and (t := _momento(cuando, i)):
        return f"{_frase(cosa, i, dentro + 1)}, {t}{'.' if s.endswith('.') else ''}"
    return s


def traducir(texto, idioma=None):
    """(texto traducido, si se ha podido). Lo que no está en la lista se queda como estaba."""
    i = idioma or actual()
    s = " ".join(str(texto).split())
    if i == "es" or not s:
        return str(texto), True
    if s in EXACTOS[i]:
        return EXACTOS[i][s], True
    s = re.sub(r"(\d) coma (\d)", r"\1.\2" if i == "en" else r"\1,\2", s)
    partes = re.split(r"(?<=[.?!])\s+", s)
    hechas = [_frase(p, i) for p in partes]
    bien = hechas[0] != partes[0] or not re.search(r"[^\W\d_]{2}", partes[0])
    return " ".join(h if h == p else h[:1].upper() + h[1:] for h, p in zip(hechas, partes)).replace(" for on ", " for "), bien


def tr(texto, idioma=None):
    return traducir(texto, idioma)[0]


AYUDA = {
    "en": ("What you can say", ["“What's the weather in London?”", "“Set a timer for 10 minutes”", "“Wake me up tomorrow at 7 am”", "“Remind me to call mum at 6 pm”",
                                "“Add milk to the shopping list”", "“News about space”", "“Play jazz on Spotify”", "“Set the volume to 30”", "“Open YouTube”", "“What is 21% of 80?”",
                                "“Take a screenshot”", "“Do not disturb for an hour”"]),
    "fr": ("Ce que vous pouvez dire", ["« Quel temps fait-il à Lyon ? »", "« Minuteur de 10 minutes »", "« Rappelle-moi d'appeler maman à 18 h »", "« Ajoute du lait aux courses »", "« Mets du jazz »", "« Baisse le volume »"]),
    "pt": ("O que pode dizer", ["«Que tempo faz em Lisboa?»", "«Temporizador de 10 minutos»", "«Lembra-me de ligar à mãe às 18h»", "«Junta leite às compras»", "«Põe jazz»", "«Baixa o volume»"]),
    "de": ("Was du sagen kannst", ["„Wie ist das Wetter in Berlin?“", "„Timer für 10 Minuten“", "„Erinnere mich um 18 Uhr, Mama anzurufen“", "„Setz Milch auf die Einkaufsliste“", "„Spiel Jazz“", "„Leiser“"]),
    "it": ("Cosa puoi dire", ["«Che tempo fa a Roma?»", "«Timer di 10 minuti»", "«Ricordami di chiamare mamma alle 18»", "«Aggiungi il latte alla spesa»", "«Metti del jazz»", "«Abbassa il volume»"])}


def panel(p):
    """Los títulos de una tarjeta, traducidos."""
    if actual() == "es" or not isinstance(p, dict):
        return p
    return {k: tr(v) if k in ("titulo", "detalle", "pie") and isinstance(v, str) else [panel(x) if isinstance(x, dict) else x for x in v] if isinstance(v, list) else v for k, v in p.items()}


def panel_ayuda(idioma):
    titulo, frases = AYUDA[idioma]
    return {"titulo": titulo, "ejemplos": True, "filas": [{"titulo": "", "detalle": "«" + f.strip("«»“”„ \u00a0") + "»", "url": ""} for f in frases]}


# Lo que el modelo puede mandar hacer, con su forma exacta. Nada de correo, cuentas ni borrar cosas del usuario
PERMITIDAS = re.compile(r"(?:pon (?:un temporizador|una alarma|el volumen)|recuérdame|llámame|cancela (?:el temporizador|la alarma|todas las alarmas)|qué alarmas tengo|añade .+ a |quita .+ de |"
                        r"qué hay en la |sube el volumen|baja el volumen|silencia|quita el silencio|pausa|sigue con la música|siguiente canción|canción anterior|qué suena|"
                        r"cuánta (?:batería|ram) tengo|haz una captura|tira un dado|cara o cruz|no me molestes|cuánto es )", re.I)
FORMAS = ("pon un temporizador de 10 minutos; pon una alarma mañana a las 7:30 de la mañana; recuérdame <texto> en 20 minutos; recuérdame <texto> el lunes a las 17:00; "
          "cancela el temporizador; cancela la alarma; qué alarmas tengo; añade <cosa> a la compra; añade <cosa> a la lista de tareas; quita <cosa> de la compra; qué hay en la compra; "
          "qué hay en la lista de tareas; sube el volumen; baja el volumen; pon el volumen al 30; silencia; pausa; sigue con la música; siguiente canción; canción anterior; qué suena; "
          "cuánta batería tengo; haz una captura; tira un dado; cara o cruz; no me molestes durante 1 hora")


# ---------- Órdenes en inglés ----------
CIFRAS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
CIFRAS.update(thirty="30", forty="40", fifty="50", sixty="60", ninety="90")
_NUMERO = r"\b(" + "|".join(CIFRAS) + r")\b(?= (?:second|minute|hour|day|am\b|pm\b|o ?clock|percent|plus|minus|times|divided|and a half)|$)|(?<=\bat )(" + "|".join(CIFRAS) + r")\b"
_D = r"(?:half an hour|(?:an?|\d+) (?:second|minute|hour)s?(?: and (?:a half|\d+ (?:second|minute)s?))?|an hour and a half)"
_CUANDO_DIA = r"every day|tomorrow|today|tonight|(?:on |next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_T = rf"(?:in {_D}|(?:(?:{_CUANDO_DIA}) )?(?:at|for|by) \d{{1,2}}(?::\d\d)?(?: ?[ap]m| o ?clock)?(?: in the (?:morning|afternoon|evening)| at night)?(?: (?:{_CUANDO_DIA}))?|(?:{_CUANDO_DIA}) \d{{1,2}}(?::\d\d)? ?[ap]m)"
ORDENES = [(re.compile(p.replace("{t}", f"(?P<t>{_T})").replace("{d}", f"(?P<d>{_D})")), s) for p, s in _filas("ordenes.tsv")]
DIA_EN = dict(zip("monday tuesday wednesday thursday friday saturday sunday".split(), DIA_ES))


def _dura_es(s):
    if s == "half an hour":
        return "media hora"
    m = re.fullmatch(r"(an?|\d+) (second|minute|hour)s?(?: and (?:(a half)|(\d+) (second|minute)s?))?", s)
    u = {"second": "segundo", "minute": "minuto", "hour": "hora"}
    pon = lambda n, x: f"{'una' if x == 'hour' else 'un'} {u[x]}" if n in ("a", "an", "1") else f"{n} {u[x]}s"
    return pon(m[1], m[2]) + (" y media" if m[3] else f" y {pon(m[4], m[5])}" if m[4] else "")


def _cuando_es(s):
    if s.startswith("in "):
        return "en " + _dura_es(s[3:])
    h, mi, ap = re.search(r"(\d{1,2})(?::(\d\d))?(?: ?([ap])m)?", s).groups()
    h = int(h)
    ap = ap or ("a" if "in the morning" in s else "p" if re.search(r"afternoon|evening|night", s) else "")
    if ap:
        h = h % 12 + (12 if ap == "p" else 0)
    dia = "todos los días " if "every day" in s else "mañana " if "tomorrow" in s else next((f"el {es} " for en, es in DIA_EN.items() if en in s), "")
    return f"{dia}a las {h}{':' + mi if mi else ''}{' de la mañana' if ap == 'a' and h < 12 else ''}"


def cuenta(s):
    """«12 times 8» -> «12 por 8», solo si no hay nada más que números y signos."""
    m = re.fullmatch(r"(?:(?:whats|what is|calculate|how much is) )?(.+)", s)
    t = m[1]
    for a, b in ((r"(\d+(?:\.\d+)?) ?(?:%|percent) of", r"\1 por ciento de"), ("multiplied by|times| x ", " por "), ("divided by|over", " entre "), ("plus", " mas "), ("minus", " menos "),
                 ("(?:the )?square root of", "raiz cuadrada de"), ("squared", " al cuadrado"), ("cubed", " al cubo"), ("to the power of", " elevado a ")):
        t = re.sub(a, b, t)
    t = " ".join(t.split())
    if re.search(r"\d", t) and re.search(r"[a-z+*/-]", t) and not re.sub(r"por ciento de|por|entre|mas|menos|raiz cuadrada de|al cuadrado|al cubo|elevado a|[\d.,+*/()\s-]", "", t):
        return "cuánto es " + re.sub(r"(\d)\.(\d)", r"\1,\2", t)
    return None


def a_espanol(frase, idioma=None):
    """La orden en español que equivale a la frase, o None si no es una orden conocida."""
    if (idioma or actual()) != "en":
        return None
    s = re.sub(r"['’]", "", frase.lower())
    s = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", s)
    s = re.sub(r"[?!,;\"“”]|\.(?!\d)", " ", s)
    s = " ".join(re.sub(r"\b(?:nimbo|please)\b", " ", s).split())
    s = re.sub(r"^(?:(?:hey|ok|okay|can you|could you|would you|will you|i want you to|i need you to|id like you to) )+(?=\w)", "", s)
    s = re.sub(r"\bwhat is\b", "whats", re.sub(r"\bhow is\b", "hows", s))
    s = re.sub(_NUMERO, lambda m: CIFRAS[m[1] or m[2]], s)
    for patron, salida in ORDENES:
        if m := patron.fullmatch(s):
            g = m.groupdict()
            libres = [x for k, x in enumerate(m.groups(), 1) if k not in patron.groupindex.values()]
            if g.get("t"):
                salida = salida.replace("{t}", _cuando_es(g["t"]))
            if g.get("d"):
                salida = salida.replace("{d}", _dura_es(g["d"]))
            return re.sub(r"\{(\d)\}", lambda x: libres[int(x[1]) - 1] or "", salida)
    return cuenta(s.replace("whats ", "", 1) if s.startswith("whats ") else s)
