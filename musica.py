"""Spotify de escritorio, con la herramienta oficial que trae instalada (spotify_cli.exe).

Lo que se dicta solo viaja como texto de búsqueda. Lo que se reproduce es siempre una dirección devuelta por Spotify.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from conexiones import ErrorConexion
from tareas import plano

CARPETA = Path(os.environ.get("APPDATA", "")) / "Spotify"
ACCIONES = {"open", "status", "search", "play", "now-playing", "queue", "shuffle", "library"}
DIRECCION = re.compile(r"spotify:(?:track|artist|album|playlist):[A-Za-z0-9]{10,40}")
FAVORITAS = "spotify:user:me:collection"
ESTILOS = set("""rock pop rap trap reggaeton regueton flamenco flamenquito jazz blues metal techno house electronica clasica salsa bachata
    cumbia merengue indie punk soul funk disco country reggae lofi lo-fi phonk hip-hop hiphop kpop k-pop dance relajante tranquila
    animada triste alegre motivadora ambiental instrumental navidena navideña navidad villancicos fiesta entrenar gimnasio estudiar dormir
    concentrarme relajarme correr verano ochentera noventera""".split())
VERBO = (r"(?:(?:quiero|me apetece|quisiera|me gustaria) (?:escuchar|oir|que (?:me )?pongas)|(?:pon|ponme|poner|ponnos|reproduce|reproduceme|escuchar)"
         r"|(?:puedes|podrias) (?:poner|ponerme|reproducir))")
EN = r"(?: (?:en|con|por|desde) (?:el |la |mi )?(?:app de |aplicacion de )?spotify)"
# «pon la música más alta», «pon la siguiente canción»… son órdenes para el volumen y las teclas de música
NO_ES = re.compile(r"\b(?:volumen|mas (?:alt|baj|fuerte|flojo)\w*|a tope|al \d+|siguiente|anterior|proxima|otra cancion|compra|tareas?|alarma|temporizador|youtube|brillo)\b")


def _cli(*argumentos, espera=12):
    """Llama a una acción de la lista. Sin consola de por medio: nada de lo dictado se interpreta como orden."""
    exe = CARPETA / "spotify_cli.exe"
    if argumentos[0] not in ACCIONES:
        raise ErrorConexion("Eso no puedo hacerlo en Spotify.")
    if not exe.is_file():
        raise ErrorConexion("No encuentro Spotify en este equipo, o hace falta actualizarlo.")
    try:
        r = subprocess.run([str(exe), *argumentos], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=espera, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        raise ErrorConexion("Spotify no ha contestado a tiempo.") from None
    if r.returncode:
        raise ErrorConexion("Spotify no ha podido hacerlo.")
    return r.stdout


def _datos(*argumentos, espera=12):
    try:
        d = json.loads(_cli(*argumentos, "--format", "json", espera=espera))
    except ValueError:
        d = None
    return d if isinstance(d, dict) else {}


def _estado(espera=12):
    try:
        return _datos("status", espera=espera)
    except ErrorConexion:
        return {}


def abrir():
    _cli("open")


def preparar(margen=20):
    """Deja Spotify abierto y con la sesión lista."""
    e = _estado(2)      # a veces se cuelga; abrirlo estando ya abierto no hace daño
    if e.get("running") and e.get("logged_in"):
        return
    if not e.get("running"):
        abrir()
    fin = time.monotonic() + margen
    while time.monotonic() < fin:
        time.sleep(0.4)
        e = _estado()
        if e.get("running") and e.get("logged_in"):
            return
    raise ErrorConexion("Spotify está abierto, pero no ha iniciado sesión." if e.get("running") else "Spotify tarda demasiado en abrirse.")


def _buscar(que, tipo=""):
    que = re.sub(r"\s+", " ", que).strip(" -")[:100]
    if not que:
        return {}
    d = _datos("search", que, *(["--type", tipo] if tipo else []), "--limit", "5")
    return {k: [x for x in d.get(k) or [] if DIRECCION.fullmatch(str(x.get("uri", "")))] for k in ("tracks", "artists", "albums", "playlists")}


def _junto(x):
    return re.sub(r"[^a-z0-9ñ]", "", plano(x))


def _parecido(que, x):
    """¿Están en el título o en los artistas casi todas las palabras pedidas?"""
    suyas = set(re.findall(r"[a-z0-9ñ]+", plano(" ".join([x["name"], *x.get("artists", [])]))))
    mias = [p for p in re.findall(r"[a-z0-9ñ]+", plano(que)) if p not in ("de", "del", "la", "el", "los", "las", "un", "una", "y", "a")]
    return bool(mias) and sum(p in suyas for p in mias) / len(mias) >= 0.75


def _corto(nombre):
    """Los nombres de lista largos y con adornos no se pueden decir en voz alta."""
    limpio = re.sub(r"\s+", " ", re.split(r"[|•☯(\[]| - ", re.sub(r"[^\w\s,.'&|•☯(\[-]", "", nombre))[0]).strip(" ,-") or "elegida"
    return limpio if len(limpio) <= 45 else re.sub(r"[ ,]+(?:y|e|de|para|con|and)?$", "", limpio[:45].rsplit(" ", 1)[0])


def _estilo(dicho):
    """Pone una lista de un estilo o para un momento («rock», «estudiar»)."""
    preparar()
    if r := _buscar("musica " + dicho, "playlist").get("playlists"):
        _cli("play", r[0]["uri"])
        return {"texto": f"Suena la lista {_corto(r[0]['name'])}."}
    return None


def _mi_lista(nombre):
    listas = [x for x in _datos("library", "list", "--type", "playlist", "--limit", "200").get("items") or []
              if DIRECCION.fullmatch(str(x.get("uri", "")))]
    busco = _junto(nombre)
    return next((x for x in listas if _junto(x["name"]) == busco), None) \
        or next((x for x in listas if len(busco) > 3 and busco in _junto(x["name"])), None)


def elegir(que, tipo="", seguro=False):
    """(dirección, cómo se dice) de lo que mejor encaja. Con «seguro», solo si el parecido es claro."""
    if tipo == "playlist":
        if x := _mi_lista(que):
            return x["uri"], f"su lista {x['name']}"
        r = _buscar(que, "playlist").get("playlists")
        return (r[0]["uri"], f"la lista {_corto(r[0]['name'])}") if r else None
    r = _buscar(que, tipo)
    if tipo in ("", "artist"):
        for x in r.get("artists") or []:
            if _junto(x["name"]) == _junto(que) or (tipo and _parecido(que, x)):
                return x["uri"], x["name"]
        if tipo:
            r = _buscar(que)
    if tipo == "album" and r.get("albums"):
        x = r["albums"][0]
        return x["uri"], f"el disco {x['name']}" + (f", de {x['artists'][0]}" if x.get("artists") else "")
    canciones = r.get("tracks") or []
    x = next((c for c in canciones if _parecido(que, c)), None) or (canciones[0] if canciones and not seguro else None)
    return (x["uri"], x["name"] + (f", de {x['artists'][0]}" if x.get("artists") else "")) if x else None


def poner(que, tipo="", seguro=False, cola=False, margen=20):
    preparar(margen)
    x = elegir(que, tipo, seguro)
    if not x:
        return None
    _cli(*(("queue", "add") if cola else ("play",)), x[0])
    return x[1]


def sonando():
    e = _estado(3)
    x = _datos("now-playing").get("currently_playing") if e.get("running") else None
    return x if isinstance(x, dict) and x.get("description") else None


def _limpio(mensaje):
    return re.sub(r"^\W*(?:(?:oye|hola|nimbo|por favor|venga|vale)\b[\s,]*)+|[\s,.!?]*(?:\b(?:por favor|nimbo|gracias)\b[\s.!?]*)*$|^[¿¡\s]+", "",
                  plano(mensaje)).strip(" .,!?¿¡")


def _resultado(nombre, que, cola=False):
    if not nombre:
        return {"texto": f"No encuentro {que} en Spotify."}
    return {"texto": f"Después sonará {nombre}." if cola else f"Suena {nombre}."}


def responder(mensaje):
    """Peticiones inequívocas de música. Devuelve {"texto"} o None."""
    t = _limpio(mensaje)
    if len(t) > 140:
        return None
    if re.fullmatch(r"(?:abre|abreme|lanza|inicia|ejecuta|puedes abrir)(?: el| la)?(?: app de| aplicacion de| programa)? spotify", t):
        abrir()
        return {"texto": "Abierto."}
    if re.fullmatch(r"(?:que|cual|como)(?: es| se llama)?(?: la| esta)? ?(?:cancion|musica|tema)?(?: es)? ?(?:que )?(?:esta |estoy )?(?:suena|sonando|escuchando|esta|esta cancion)(?: ahora)?(?: en spotify)?|de quien es esta cancion", t) \
            and re.search(r"suena|sonando|escuchando|cancion", t):
        x = sonando()
        return {"texto": f"{'Suena' if x.get('is_playing') else 'Está en pausa'} {x['description'].replace(' — ', ', de ')}." if x else "No hay nada puesto en Spotify."}
    if m := re.fullmatch(r"(pon|activa|quita|desactiva) (?:el )?(?:modo )?aleatorio(?: en spotify)?", t):
        preparar()
        _cli("shuffle", "on" if m[1] in ("pon", "activa") else "off")
        return {"texto": "Hecho."}
    if m := re.fullmatch(r"(?:pon|añade|mete|agrega) (?:la cancion |a )?(.{2,90}?) (?:en|a) la cola(?: de spotify)?", t):
        return _resultado(poner(m[1], cola=True), m[1], True)
    if m := re.fullmatch(r"(?:busca|buscame) (.{2,90}?) en spotify", t):
        preparar()
        # El texto queda reducido a letras, números y espacios antes de formar la dirección
        _cli("open", "spotify:search:" + re.sub(r"[^a-z0-9ñ]+", "%20", m[1]).replace("ñ", "%C3%B1").strip("%20 "))
        return {"texto": f"Buscando {m[1]} en Spotify."}
    m = re.fullmatch(rf"{VERBO} (.{{2,100}}?)({EN})?", t)
    if not m or NO_ES.search(m[1]):
        return None
    que, spotify = m[1], bool(m[2])
    if re.fullmatch(r"(?:algo de |un poco de |alguna )?(?:musica|cancion|canciones)", que) or (spotify and que == "algo") or que == "spotify":
        preparar()
        x = sonando()
        if not (x and x.get("is_playing")):     # si ya suena, Spotify rechaza la orden
            _cli("play", *([] if x else [FAVORITAS]))
        return {"texto": f"Suena {x['description'].replace(' — ', ', de ')}." if x else "Suenan sus canciones favoritas."}
    if re.fullmatch(r"(?:mis?|las?|mi lista de)? ?(?:canciones|musica|lista)?(?: que me gustan?| favoritas?| de favoritos| de me gusta)|mi musica|mis canciones|mis me gusta", que):
        preparar()
        _cli("play", FAVORITAS)
        return {"texto": "Suenan sus canciones favoritas."}
    for patron, tipo in (
            (r"(?:mi |la |una |mis )?(?:playlist|play list|lista de reproduccion|lista de spotify)(?: de| llamada)? (.+)|mi lista (?!de )(.+)", "playlist"),
            (r"(?:el |un |su |ultimo )?(?:disco|album) (?:de )?(.+)", "album"),
            (r"(?:la |una |esa )?cancion (?:de |que se llama |llamada )?(.+)", "track"),
            (r"(?:(?:algo|un poco) de )?(?:la )?musica (?:de |del |para )?(.+)|canciones (?:de |del |para )(.+)|algo (?:de|para) (.+)", "artist")):
        if x := re.fullmatch(patron, que):
            dicho = next(g for g in x.groups() if g)
            if tipo == "track" and re.match(r"(?:la |una )?cancion de ", que) and " " not in dicho:
                tipo = "artist"
            if tipo == "artist" and (set(re.findall(r"[\wñ-]+", dicho)) & ESTILOS or re.search(r"\bpara\b", que)):
                if d := _estilo(dicho):
                    return d
            if tipo == "artist" and re.match(r"algo (?:de|para)", que) and not spotify:
                return _resultado(n, dicho) if (n := poner(dicho, tipo, True)) else None
            return _resultado(poner(dicho, tipo), dicho)
    if spotify or re.match(r"(?:quiero|me apetece|quisiera|me gustaria) (?:escuchar|oir)|reproduce", t):
        que = re.sub(r"^a (?=\w)", "", que)
        return _resultado(poner(que), que)
    return None


def ultimo_recurso(mensaje):
    """«pon X» cuando nada más lo ha entendido: solo suena si Spotify tiene algo que se llame así."""
    t = _limpio(mensaje)
    m = re.fullmatch(r"(?:pon|ponme|ponnos) (?:a |al )?(.{2,80})", t)
    if not m or NO_ES.search(t) or not (CARPETA / "spotify_cli.exe").is_file() \
            or re.search(r"\b(?:modo|fondo|figura|tema|color|voz|pantalla|recordatorio|cronometro|lista|nota|avisos?|lavadora|mesa)\b", t):
        return None
    try:
        if plano(m[1]) in ESTILOS and (d := _estilo(m[1])):
            return d
        nombre = poner(m[1], seguro=True)
    except ErrorConexion as e:
        return {"texto": str(e)}
    return _resultado(nombre, m[1]) if nombre else None
