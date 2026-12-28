"""Cómo se abre Nimbo: palmadas, voz, canción y pantalla. Lo usan los ajustes, la voz y clap_launcher.py."""
import json
import re

from conexiones import ErrorConexion
from tareas import plano

NORMAL = {"palmadas": True, "voz": True, "cancion": "", "uri": "",
          "completa": True, "bajar": True}
DIRECCION = re.compile(r"spotify:(?:track|artist|album|playlist):[A-Za-z0-9]{10,40}")


def completar(guardado):
    d = {k: v for k, v in (guardado.items() if isinstance(guardado, dict) else ()) if k in NORMAL and type(v) is type(NORMAL[k])}
    d = {**NORMAL, **d}
    return d if DIRECCION.fullmatch(d["uri"]) else {**d, "cancion": "", "uri": ""}


def leer(carpeta):
    try:
        return completar(json.loads((carpeta / ".ajustes.json").read_text(encoding="utf-8")).get("apertura"))
    except (OSError, ValueError, AttributeError):
        return dict(NORMAL)


def aplicar(ajustes, musica, peticion):
    antes = completar(ajustes.datos.get("apertura"))
    d = {**antes, **{k: peticion[k] == "si" for k in ("palmadas", "voz", "completa", "bajar") if peticion.get(k) in ("si", "no")}}
    if "cancion" in peticion:
        que = re.sub(r"\s+", " ", str(peticion["cancion"] or "")).strip()[:100]
        if not que:
            d.update(cancion="", uri="")
        elif que != antes["cancion"]:
            musica.preparar()
            x = musica.elegir(que, "" if DIRECCION.fullmatch(que) else "track")
            if not x:
                raise ErrorConexion("No encuentro esa canción en Spotify.")
            d.update(uri=x[0], cancion=x[1])
    ajustes._guardar(apertura=d)
    if "cancion" in peticion and d["cancion"] != antes["cancion"]:
        return f"Con dos palmadas sonará {d['cancion']}." if d["cancion"] else "Con dos palmadas ya no sonará nada."
    return "Guardado."


CON = r"(?:(?:de|con|al dar|cuando de|a) (?:las |dos )*palmadas|de (?:inicio|apertura|entrada|bienvenida)|al abrir(?:te|se)?(?: nimbo)?)"


def dicho(mensaje):
    """Lo que se pide de viva voz, como petición para aplicar(), o None."""
    p = re.sub(r"[¿?¡!.,]+", "", plano(mensaje)).strip()
    p = re.sub(r"^(?:oye |hola )?(?:nimbo )?|(?: por favor| nimbo)+$", "", p)
    if re.fullmatch(rf"(?:quita|elimina|no pongas)(?: la| ninguna)? (?:cancion|musica) {CON}", p):
        return {"cancion": ""}
    if m := re.fullmatch(rf"(?:cambia|pon|ponme|usa)(?: la| de| como)* (?:cancion|musica) {CON} (?:a|por|que sea|pon|la de)? ?(.{{2,80}})", p):
        return {"cancion": m[1]}
    if m := re.fullmatch(r"cuando (?:yo )?(?:de|aplauda|haga)(?: las| dos)*(?: palmadas| veces)? (?:pon|ponme|que suene|quiero que suene) (.{2,80})", p):
        return {"cancion": re.sub(r"^la cancion (?:de )?", "", m[1])}
    if re.fullmatch(r"(?:no (?:te )?abras|deja de abrirte|no te despiertes) (?:con|por)(?: las| dos)* palmadas|(?:desactiva|apaga|quita) las palmadas", p):
        return {"palmadas": "no"}
    if re.fullmatch(r"(?:vuelve a abrirte|abrete|despiertate) con(?: las| dos)* palmadas|activa las palmadas", p):
        return {"palmadas": "si"}
    if re.fullmatch(r"(?:no bajes|deja de bajar) la musica(?: (?:cuando|mientras) (?:me )?hab\w+)?", p):
        return {"bajar": "no"}
    if re.fullmatch(r"baja la musica (?:cuando|mientras) (?:me )?hab\w+", p):
        return {"bajar": "si"}
    return None
