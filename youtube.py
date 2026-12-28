"""El canal de YouTube del usuario, en solo lectura.

La autorización sigue el método de Google para programas de escritorio (OAuth con PKCE): el usuario
inicia sesión en la web de Google y aquí solo llega un permiso, que se guarda cifrado y se puede
retirar. Las estadísticas no se envían al modelo de lenguaje.
"""
import base64
import hashlib
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from conexiones import ErrorConexion, _cliente, _recordado, cifrar, descifrar, en_paralelo

ENTRADA = "https://accounts.google.com/o/oauth2/v2/auth"
PERMISO = "https://oauth2.googleapis.com/token"
RETIRAR = "https://oauth2.googleapis.com/revoke"
DATOS = "https://www.googleapis.com/youtube/v3/"
INFORMES = "https://youtubeanalytics.googleapis.com/v2/reports"
ALCANCES = ("https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/yt-analytics.readonly")
RETRASO = 3     # días que tarda YouTube en cerrar las estadísticas

FUENTES = {"ADVERTISING": "anuncios", "ANNOTATION": "anotaciones", "CAMPAIGN_CARD": "tarjetas", "END_SCREEN": "pantallas finales",
           "EXT_URL": "webs externas", "HASHTAGS": "hashtags", "NOTIFICATION": "notificaciones", "NO_LINK_EMBEDDED": "vídeos incrustados",
           "NO_LINK_OTHER": "origen directo o desconocido", "PLAYLIST": "listas", "RELATED_VIDEO": "vídeos sugeridos",
           "SHORTS": "Shorts", "SOUND_PAGE": "páginas de sonidos", "SUBSCRIBER": "inicio y suscripciones",
           "YT_CHANNEL": "páginas de canal", "YT_OTHER_PAGE": "otras páginas de YouTube", "YT_PLAYLIST_PAGE": "páginas de listas",
           "YT_SEARCH": "búsquedas en YouTube", "VIDEO_REMIXES": "remezclas", "LIVE_REDIRECT": "redirecciones de directos"}
PAISES = {"ES": "España", "MX": "México", "AR": "Argentina", "CO": "Colombia", "CL": "Chile", "PE": "Perú", "VE": "Venezuela",
          "EC": "Ecuador", "GT": "Guatemala", "CU": "Cuba", "BO": "Bolivia", "DO": "República Dominicana", "HN": "Honduras",
          "PY": "Paraguay", "SV": "El Salvador", "NI": "Nicaragua", "CR": "Costa Rica", "PA": "Panamá", "UY": "Uruguay",
          "PR": "Puerto Rico", "US": "Estados Unidos", "BR": "Brasil", "PT": "Portugal", "FR": "Francia", "IT": "Italia",
          "DE": "Alemania", "GB": "Reino Unido", "IN": "India", "PH": "Filipinas", "ID": "Indonesia", "MA": "Marruecos",
          "RU": "Rusia", "TR": "Turquía", "PL": "Polonia", "NL": "Países Bajos", "BE": "Bélgica", "CA": "Canadá", "JP": "Japón"}


def _pedir(url, datos=None, token=""):
    cabeceras = {"User-Agent": "asistente-local/1.0", "Accept": "application/json"}
    if token:
        cabeceras["Authorization"] = "Bearer " + token
    try:
        peticion = urllib.request.Request(url, data=urlencode(datos).encode() if datos else None, headers=cabeceras)
        with _cliente.open(peticion, timeout=10) as r:
            return json.loads(r.read(4_000_000) or b"{}")
    except urllib.error.HTTPError as e:
        raise _explicar(e) from None
    except (OSError, ValueError):
        raise ErrorConexion("No hay conexión con YouTube ahora mismo.") from None


def _explicar(e):
    try:
        texto = e.read(20_000).decode("utf-8", "replace")
    except OSError:
        texto = ""
    if "invalid_grant" in texto or e.code == 401 and "invalid_client" not in texto:
        return ErrorConexion("El permiso de YouTube ha caducado. Vuelva a conectarlo en ajustes.")
    if "invalid_client" in texto or "unauthorized_client" in texto:
        return ErrorConexion("Google no reconoce ese archivo. Descargue de nuevo el JSON.")
    if "accessNotConfigured" in texto or "SERVICE_DISABLED" in texto:
        api = "YouTube Analytics API" if "youtubeanalytics" in texto.lower() else "YouTube Data API"
        return ErrorConexion(f"Falta activar {api} en su proyecto de Google Cloud. Tras activarla, espere unos minutos.")
    if "quotaExceeded" in texto or e.code == 429:
        return ErrorConexion("Se ha agotado el cupo gratuito de YouTube por hoy.")
    return ErrorConexion("YouTube no ha dado permiso para ver eso." if e.code == 403 else "YouTube ha rechazado la consulta.")


class Canal:
    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.cerrojo = threading.Lock()
        self.tramite = None         # autorización a medias
        self.acceso = ("", 0.0)     # permiso temporal, solo en memoria

    @property
    def conectado(self):
        return bool(self.ajustes.datos["youtube"].get("token"))

    # ----- Autorización -----

    def empezar(self, archivo, puerto):
        """Guarda el cliente del archivo JSON y devuelve la dirección de Google donde dar el permiso."""
        if archivo:
            try:
                contenido = json.loads(archivo)
                cliente = contenido.get("installed")
                if not cliente and contenido.get("web"):
                    raise ErrorConexion("Ese cliente es de tipo «web». Cree uno de tipo «Aplicación de escritorio».")
                ident, secreto = cliente["client_id"], cliente["client_secret"]
                if not re.fullmatch(r"[\w.-]+\.apps\.googleusercontent\.com", ident) or not re.fullmatch(r"[\w-]{10,100}", secreto):
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                raise ErrorConexion("Ese archivo no es el de Google. Debe ser el JSON del cliente de OAuth.") from None
            cifrado = cifrar(json.dumps([ident, secreto]))
        else:
            cifrado = self.ajustes.datos["youtube"].get("cliente")
            if not cifrado:
                raise ErrorConexion("Elija primero el archivo JSON de Google.")
            ident = json.loads(descifrar(cifrado))[0]
        prueba, estado = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
        vuelta = f"http://127.0.0.1:{puerto}"
        self.tramite = {"estado": estado, "prueba": prueba, "vuelta": vuelta, "cliente": cifrado, "limite": time.monotonic() + 900}
        reto = base64.urlsafe_b64encode(hashlib.sha256(prueba.encode()).digest()).rstrip(b"=").decode()
        return ENTRADA + "?" + urlencode({
            "client_id": ident, "redirect_uri": vuelta, "response_type": "code", "scope": " ".join(ALCANCES), "state": estado,
            "code_challenge": reto, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})

    def terminar(self, parametros):
        """Vuelta desde Google. Devuelve el nombre del canal conectado."""
        t = self.tramite
        if not t or time.monotonic() > t["limite"] or not secrets.compare_digest(
                parametros.get("state", "").encode(), t["estado"].encode()):
            raise ErrorConexion("Esta autorización ya no vale. Empiece de nuevo desde los ajustes de Nimbo.")
        self.tramite = None         # de un solo uso
        if "code" not in parametros:
            raise ErrorConexion("No se ha dado el permiso, así que no he conectado nada.")
        ident, secreto = json.loads(descifrar(t["cliente"]))
        r = _pedir(PERMISO, {"client_id": ident, "client_secret": secreto, "code": parametros["code"],
                             "code_verifier": t["prueba"], "grant_type": "authorization_code", "redirect_uri": t["vuelta"]})
        if not set(ALCANCES) <= set(r.get("scope", "").split()):
            raise ErrorConexion("Faltan permisos. Repítalo y marque todas las casillas que muestra Google.")
        if not r.get("refresh_token"):
            raise ErrorConexion("Google no ha dado un permiso duradero. Inténtelo de nuevo.")
        nombre = self._canal(r["access_token"])["nombre"]   # solo se guarda si funciona
        with self.cerrojo:
            self.ajustes._guardar(youtube={"cliente": t["cliente"], "token": cifrar(r["refresh_token"]), "canal": nombre})
            self.acceso = (r["access_token"], time.monotonic() + int(r.get("expires_in", 3600)) - 120)
        return nombre

    def desconectar(self):
        """Olvida el permiso y el archivo, y pide a Google que lo anule."""
        guardado = self.ajustes.datos["youtube"].get("token")
        with self.cerrojo:
            self.ajustes._guardar(youtube={})
            self.acceso, self.tramite = ("", 0.0), None
        try:
            _pedir(RETIRAR, {"token": descifrar(guardado)})
        except ErrorConexion:
            return "Quitado de Nimbo. Google no ha confirmado la anulación: puede revisarla en myaccount.google.com/permissions."
        return "Quitado."

    def _token(self):
        with self.cerrojo:
            if time.monotonic() < self.acceso[1]:
                return self.acceso[0]
            guardado = self.ajustes.datos["youtube"]
            ident, secreto = json.loads(descifrar(guardado["cliente"]))
            r = _pedir(PERMISO, {"client_id": ident, "client_secret": secreto, "grant_type": "refresh_token",
                                 "refresh_token": descifrar(guardado["token"])})
            self.acceso = (r["access_token"], time.monotonic() + int(r.get("expires_in", 3600)) - 120)
            return self.acceso[0]

    # ----- Datos -----

    def _leer(self, recurso, segundos=120, **parametros):
        url = (INFORMES if recurso == "informe" else DATOS + recurso) + "?" + urlencode(parametros)
        token = self._token()
        return _recordado(("youtube", self.ajustes.datos["youtube"]["token"][-24:], url), segundos, lambda: _pedir(url, token=token))

    def _canal(self, token=""):
        url = {"part": "snippet,statistics,contentDetails", "mine": "true"}
        r = _pedir(DATOS + "channels?" + urlencode(url), token=token) if token else self._leer("channels", **url)
        if not r.get("items"):
            raise ErrorConexion("Esa cuenta de Google no tiene canal de YouTube. Pruebe con la cuenta del canal.")
        c = r["items"][0]
        n = c["statistics"]
        return {"nombre": c["snippet"]["title"], "suscriptores": int(n.get("subscriberCount", 0)), "visitas": int(n.get("viewCount", 0)),
                "videos": int(n.get("videoCount", 0)), "subidas": c["contentDetails"]["relatedPlaylists"]["uploads"]}

    def _fichas(self, ids):
        if not ids:
            return []
        r = self._leer("videos", part="snippet,statistics,status", id=",".join(ids[:50]))
        return [{"id": v["id"], "titulo": v["snippet"]["title"], "fecha": v["snippet"]["publishedAt"][:10],
                 "visitas": int(v["statistics"].get("viewCount", 0)), "gustos": int(v["statistics"].get("likeCount", 0)),
                 "comentarios": int(v["statistics"].get("commentCount", 0)), "publico": v["status"]["privacyStatus"] == "public"}
                for v in r.get("items", [])]

    def _tabla(self, metricas, desde, hasta, **mas):
        r = self._leer("informe", 1800, ids="channel==MINE", startDate=desde.isoformat(), endDate=hasta.isoformat(),
                       metrics=metricas, **mas)
        nombres = [c["name"] for c in r.get("columnHeaders", [])]
        return [dict(zip(nombres, fila)) for fila in r.get("rows") or []]

    @staticmethod
    def _fechas(dias):
        hasta = datetime.now(timezone.utc).date() - timedelta(days=RETRASO)
        return hasta - timedelta(days=dias - 1), hasta

    def videos(self):
        """Los últimos vídeos públicos, del más nuevo al más antiguo."""
        try:
            r = self._leer("playlistItems", part="contentDetails", playlistId=self._canal()["subidas"], maxResults=50)
        except ErrorConexion:
            if self._canal()["videos"]:
                raise
            return []
        v = self._fichas([x["contentDetails"]["videoId"] for x in r.get("items", [])])
        return sorted((x for x in v if x["publico"]), key=lambda x: x["fecha"], reverse=True)

    def resumen(self, dias):
        desde, hasta = self._fechas(dias)
        metricas = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost"
        antes = desde - timedelta(days=1)
        r = en_paralelo({
            "canal": self._canal, "ahora": lambda: self._tabla(metricas, desde, hasta),
            "antes": lambda: self._tabla(metricas, antes - timedelta(days=dias - 1), antes)})
        for v in (r["canal"], r["ahora"]):
            if isinstance(v, ErrorConexion):
                raise v
        nada = dict.fromkeys(metricas.split(","), 0)
        return {**r["canal"], "ahora": (r["ahora"] or [nada])[0],
                "antes": None if isinstance(r["antes"], ErrorConexion) else (r["antes"] or [nada])[0]}

    def detalle(self, video):
        """Estadísticas de un vídeo desde que se publicó; None si YouTube aún no las tiene."""
        filas = self._tabla("views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                            datetime.fromisoformat(video["fecha"]).date(), datetime.now(timezone.utc).date(), filters="video==" + video["id"])
        return filas[0] if filas and filas[0]["views"] else None

    def mejores(self, dias):
        filas = self._tabla("views,averageViewPercentage", *self._fechas(dias), dimensions="video", sort="-views", maxResults=5)
        titulos = {v["id"]: v["titulo"] for v in self._fichas([f["video"] for f in filas])}
        return [{**f, "titulo": titulos[f["video"]]} for f in filas if f["video"] in titulos]

    def reparto(self, que, dias):
        """De dónde llegan las visitas («fuentes») o desde qué país («paises»), en porcentaje."""
        dimension, nombres = {"fuentes": ("insightTrafficSourceType", FUENTES), "paises": ("country", PAISES)}[que]
        filas = self._tabla("views", *self._fechas(dias), dimensions=dimension, sort="-views", maxResults=25)
        total = sum(f["views"] for f in filas)
        return [(nombres.get(f[dimension], "otros" if que == "fuentes" else "otros países"), round(100 * f["views"] / total), f["views"])
                for f in filas] if total else []

    def por_dia(self, dias=90):
        """Media de visitas de cada día de la semana, de lunes (0) a domingo (6)."""
        cubos = [[] for _ in range(7)]
        for f in self._tabla("views", *self._fechas(dias), dimensions="day", sort="day"):
            cubos[datetime.fromisoformat(f["day"]).weekday()].append(f["views"])
        return [sum(c) / len(c) if c else 0 for c in cubos]

    def publico(self, dias):
        filas = self._tabla("viewerPercentage", *self._fechas(dias), dimensions="ageGroup,gender")
        edades, sexos = {}, {}
        for f in filas:
            edades[f["ageGroup"][3:]] = edades.get(f["ageGroup"][3:], 0) + f["viewerPercentage"]
            sexos[f["gender"]] = sexos.get(f["gender"], 0) + f["viewerPercentage"]
        return sorted(edades.items(), key=lambda x: -x[1]), sexos
