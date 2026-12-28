"""Lo que Nimbo hace por iniciativa propia: avisos a su hora, vigilancia discreta y rutinas.

Los avisos salen por la página abierta; si toca una alarma y no hay ninguna, se abre la ventana.
"""
import random
import re
import threading
import time
from datetime import datetime, timedelta

import conexiones
import idiomas
import equipo
from conexiones import ErrorConexion, hablable
from tareas import a_cifras, cuando, decir_duracion, decir_hora, duracion, plano

AYUDA = (
    ("Sin hablar", "Empieza a teclear y sale una casilla para escribirme · el tabulador copia el ejemplo que se ve · con las flechas vuelve lo último que me has escrito · Esc la cierra"),
    ("Avisos", "«Pon un temporizador de 10 minutos» · «Despiértame de lunes a viernes a las 7» · «Recuérdame llamar a Ana mañana a las 9»"),
    ("Listas", "«Añade leche y pan a la compra» · «¿Qué tareas tengo?» · «Apunta una idea: …» · «Deshaz» · «Cámbiala a las ocho» · «Añade dos minutos al temporizador» · «Quítalos todos»"),
    ("El PC", "«Sube el volumen» · «Siguiente canción» · «Baja el brillo» · «Haz una captura» · «Bloquea el PC» · «¿Qué ralentiza el PC?» · «¿Qué ocupa más en el disco?» · «¿Cómo va internet?»"),
    ("Música", "«Abre Spotify» · «Pon Bohemian Rhapsody de Queen» · «Pon música de Estopa» · «Pon música para estudiar» · «Pon mis canciones favoritas» · «Pon mi lista …» · «Pon … en la cola» · «¿Qué canción suena?»"),
    ("Modos", "«Modo estudio» · «Modo juego» · «Modo grabación» · «Modo cine» · «No me molestes hasta las 6» · «Buenas noches»"),
    ("Internet", "«¿Qué tiempo hace mañana?» · «¿Qué tiempo hará esta semana?» · «¿Cuándo va a llover?» · «Noticias de…» · «Busca una bici en Wallapop» · «Resume lo que he copiado»"),
    ("Tu móvil", "«Llámame en 10 minutos» · «Llámame a las 8 para sacar la pizza» · «Haz sonar mi móvil» · «Manda al móvil comprar pilas»"),
    ("Abrirme y ajustes", "«Abre los ajustes de voz» · «Cambia la canción de las palmadas a Thunderstruck» · «Quita la canción de las palmadas» · «Desactiva las palmadas» · «No bajes la música cuando hables»"),
    ("Tu canal", "«¿Tengo subs nuevos?» · «¿Quién se ha suscrito?» · «¿Cómo va mi canal?» · «Dímelo todo de mi canal» · «¿Cuántas visitas llevo hoy?» · «Visitas por día» · «¿Cómo me buscan en YouTube?» · «¿Qué vídeo me trae más suscriptores?» · «¿Cuántas horas se han visto?» · «Compara mis últimos vídeos» · «¿Cuánto me falta para mil suscriptores?» · «¿Qué ha subido…?»"),
    ("Deporte y precios", "«¿Cómo ha quedado el Betis?» · «¿Cuándo juega el Cádiz?» · «Clasificación de segunda» · «Avísame si baja Elden Ring en Steam» · «Vigila el precio de lo que he copiado»"),
    ("Tu día", "«Ponme al día» · «He gastado 5 euros en comida» · «He bebido un vaso de agua» · «Apunta en mi diario que…»"),
    ("Clase y dinero", "«Tengo un examen de historia el jueves» · «¿Qué exámenes tengo?» · «Mi presupuesto es de 100 euros» · «¿Cuánto he gastado en comida el mes pasado?» · «¿Cómo ha ido mi semana?»"),
    ("Horario y notas", "«Los lunes tengo matemáticas a las 8 y lengua a las 9» · «¿Qué clase tengo ahora?» · «¿A qué hora entro mañana?» · «He sacado un 7 en historia» · «¿Qué media tengo?» · «¿Qué nota necesito en historia para sacar un 8?»"),
    ("Fichas de estudio", "«Crea una ficha, ¿capital de Francia?, respuesta, París» · «Hazme fichas de la célula» · «Repasar fichas» · «¿Cuántas fichas tengo?»"),
    ("Curiosidades", "«¿Qué pasó tal día como hoy?» · «¿Qué hora es en Tokio?» · «¿Cuándo es Semana Santa?» · «Estoy aburrido» · «¿A qué hora anochece?» · «¿Qué luna hay?» · «Genera una contraseña» · «Ejercicio de respiración» · «¿De qué hemos hablado?»"),
    ("Correo y agenda", "«¿Tengo correo?» · «¿Qué tengo mañana?» · «¿Qué tengo esta semana?» · «Envía un correo a María diciendo…» · «Crea un evento, dentista, el jueves a las 5»"),
    ("Cálculos y juegos", "«El 15 por ciento de 80» · «50 dólares en euros» · «Jugar al trivial» · «Piedra, papel o tijera» · «Practicar inglés» · «Dime una adivinanza» · «Pregúntame sobre el sistema solar» · «Hazme un examen de mis apuntes de historia»"),
    ("Aspecto", "«Hazme una demostración» · «Prueba las voces» · «Dibuja un gato» · «Fuegos artificiales» · «Alerta roja» · «Tema dorado» · «Hazte un corazón» · «Hazte una galaxia» · «Hazte un reactor» · «Hazte un átomo» · «Hazte saturno» · «Hazte un tornado» · «Modo escaparate» · «Modo Navidad» · «Modo año nuevo» · «Habla más despacio» · «Escribe mi nombre» · «Modo matrix» · «Fondo de estrellas» · «Fondo de nieve» · «Quita el fondo» · «Modo reloj» · «Cuenta atrás desde diez» · «Ponte en la esquina» · «A dormir»"),
)
DIBUJOS = {k: v for ks, v in (
    ("estrella", "★"), ("sol", "☀"), ("luna", "☾"), ("nube", "☁"), ("paraguas", "☂"), ("muñeco de nieve", "⛄"), ("copo|copo de nieve", "❄"), ("rayo|relampago", "⚡"),
    ("nota|nota musical|musica", "♫"), ("corona|reina", "♛"), ("caballo|caballo de ajedrez", "♞"), ("torre", "♜"), ("trebol", "♣"), ("pica", "♠"), ("diamante|rombo", "♦"),
    ("avion", "✈"), ("tijera|tijeras", "✂"), ("lapiz", "✏"), ("sobre|carta", "✉"), ("telefono", "☎"), ("ancla", "⚓"), ("calavera", "☠"), ("cara feliz|cara sonriente|carita|sonrisa", "☺"),
    ("balon|balon de futbol|pelota", "⚽"), ("gato", "🐱"), ("perro", "🐶"), ("raton", "🐭"), ("oso", "🐻"), ("panda", "🐼"), ("mono", "🐵"), ("pez", "🐟"), ("pajaro", "🐦"), ("pinguino", "🐧"),
    ("serpiente", "🐍"), ("elefante", "🐘"), ("tortuga", "🐢"), ("pulpo", "🐙"), ("abeja", "🐝"), ("caracol", "🐌"), ("dinosaurio|dragon", "🐉"), ("fantasma", "👻"), ("alien|extraterrestre|marciano", "👽"),
    ("robot", "🤖"), ("cohete", "🚀"), ("coche", "🚗"), ("bici|bicicleta", "🚲"), ("tren", "🚂"), ("barco", "🚢"), ("casa", "🏠"), ("arbol", "🌲"), ("arbol de navidad", "🎄"), ("flor", "🌼"), ("cactus", "🌵"),
    ("manzana", "🍎"), ("platano", "🍌"), ("pizza", "🍕"), ("hamburguesa", "🍔"), ("helado", "🍦"), ("cafe", "☕"), ("tarta", "🎂"), ("regalo", "🎁"), ("globo", "🎈"), ("guitarra", "🎸"), ("mando|consola", "🎮"),
    ("trofeo|copa", "🏆"), ("camara", "📷"), ("ordenador", "💻"), ("bombilla", "💡"), ("llave", "🔑"), ("reloj de arena", "⌛"), ("mundo|planeta|tierra", "🌍"), ("ojo", "👁"), ("mano", "✋"), ("pulgar", "👍"),
) for k in ks.split("|")}
CHARLA = (
    (r"(?:yo )?te (?:quiero|adoro|amo)(?: mucho)?", ("El aprecio es mutuo.", "Lo anoto en mis mejores recuerdos.", "Y yo a usted, dentro de mis posibilidades.")),
    (r"(?:quien|como) te (?:ha creado|creo|hizo|ha hecho|programo|ha programado)(?: a ti)?|quien es tu creador", ("Me montó usted, con la ayuda de Claude. El buen gusto fue cosa suya.",)),
    (r"(?:eres|tu eres) mejor que (?:siri|alexa|cortana|google|chatgpt|bixby)|que (?:opinas|piensas) de (?:siri|alexa|cortana)", ("No me gusta comparar. Pero sí.", "Digamos que yo sé convertirme en una galaxia.")),
    (r"canta(?:me)?(?: algo| una cancion)?", ("Mejor no: tengo voz de mayordomo, no de tenor.", "Por el bien de los vecinos, prefiero ponerle música.")),
    (r"cuantos años tienes|que edad tienes|cuando naciste", ("Los programas no cumplimos años, solo versiones.",)),
    (r"(?:eres|que) (?:muy )?(?:tonto|inutil|malo|torpe)(?: eres)?", ("Lo lamento. Dígame qué he hecho mal y lo intento de nuevo.",)),
    (r"(?:eres (?:el mejor|un crack|un genio|genial|increible|muy listo)|(?:muy )?buen trabajo|bien hecho|que crack(?: eres)?)", ("Hago lo que puedo. Gracias.", "Muy amable. Procuro estar a la altura.")),
    (r"(?:estas|eres) (?:vivo|real|humano|una persona|un robot)", ("Soy un programa. Muy bien educado, eso sí.",)),
    (r"(?:que )?feliz(?:es)? (?:navidad|navidades|fiestas|pascua)(?: a ti(?: tambien)?)?", ("Felices fiestas. Que las disfrute con los suyos.",)),
    (r"feliz año(?: nuevo)?(?: a ti(?: tambien)?)?", ("Feliz año. Que venga lleno de cosas buenas.",)),
    (r"(?:perdona|perdon|lo siento|disculpa)(?: nimbo)?", ("No hay nada que perdonar.",)),
    (r"(?:muchas )?gracias por (?:todo|ayudarme|la ayuda|tu ayuda)", ("Un placer. Para eso estoy.",)),
    (r"tengo (?:mucha )?hambre|que (?:ceno|como|desayuno|meriendo)(?: hoy| esta noche)?|que puedo (?:cenar|comer)(?: hoy)?",
     ("¿Una tortilla francesa con tomate? Cinco minutos y listo.", "Pasta con atún y tomate: rápida y no falla.", "Un sándwich mixto con huevo le arregla el día.",
      "Unas tostadas con aguacate y huevo, por ejemplo.", "Arroz con verduras y pollo, si tiene un rato.")),
    (r"(?:buen provecho|que aproveche|voy a comer|me voy a comer)", ("Que aproveche.",)),
    (r"(?:ya )?(?:he llegado|estoy en casa|he vuelto|ya estoy aqui)(?: a casa)?", ("Bienvenido de nuevo. Si quiere, le pongo al día.",)),
)
CADA = 300              # segundos entre rondas de vigilancia
POMODORO = ("descanse cinco minutos. Buen trabajo", "se acabó el descanso. Diga «modo estudio» para otra ronda")
SIN_PAGINA = 7          # segundos sin página atenta para abrir la ventana


class Vida:
    def __init__(self, servidor):
        self.s = servidor
        self.cola, self.hay = [], threading.Condition()
        self.historia, self.movil_visto = [], -1e9     # lo anunciado, para los móviles
        self.atentas, self.visto = 0, 0.0
        self.abierta = 0.0
        self.callado_hasta = None       # «no me molestes»
        self.dichos = set()             # avisos ya dados
        self.correos = None             # correos ya vistos; None = aún no se ha mirado
        self.hilo = {"tema": "", "p": "", "t": 0.0}
        self.ultimo = ("", False)       # última respuesta y si era privada
        self.puerto = 0
        self.pedido, self.lento, self.saludado = 0.0, {}, ""
        self.precios, self.icono_visto = 0.0, -999.0

    def empezar(self, puerto):
        self.puerto = puerto
        self.panel()
        threading.Thread(target=self._reloj, daemon=True).start()
        threading.Thread(target=self._ronda, daemon=True).start()

    # ----- Entrega -----

    def al_movil(self, tipo, texto, llamar=False, urgente=False):
        """Lo apunta para los móviles (y despierta a quien espera), sin decirlo en el PC."""
        with self.hay:
            clave = max(time.time_ns() // 1_000_000, self.historia[-1]["id"] + 1 if self.historia else 0)
            self.historia = self.historia[-29:] + [{"id": clave, "tipo": tipo, "texto": texto, "urgente": urgente, "llamar": llamar}]
            self.hay.notify_all()

    def movil_atento(self):
        return time.monotonic() - self.movil_visto < 90

    def anunciar(self, tipo, texto, panel=None, urgente=False, llamar=False):
        self.al_movil(tipo, texto, llamar, urgente)
        texto = idiomas.tr(texto, idiomas.base)
        with self.hay:
            self.cola.append({"tipo": tipo, "texto": texto, "panel": panel, "urgente": urgente, "desde": time.monotonic()})
            self.cola = self.cola[-10:]
            self.hay.notify_all()

    def para_movil(self, desde, segundos=50):
        """Los avisos posteriores a «desde» (0: solo dice por dónde va). No se los quita al PC."""
        limite = time.monotonic() + segundos
        with self.hay:
            self.movil_visto = time.monotonic()
            ahora = time.time_ns() // 1_000_000
            if not desde:
                # Recién conectado: solo la llamada que acaba de pedir
                salen = [a for a in self.historia if a.get("llamar") and ahora - a["id"] < 120_000]
                return {"hasta": max([ahora - 1, *(a["id"] for a in salen)]), "avisos": salen}   # -1: otro aviso puede nacer en este mismo milisegundo
            desde = max(min(desde, ahora), ahora - 12 * 3600 * 1000)
            while not (salen := [a for a in self.historia if a["id"] > desde]) and time.monotonic() < limite:
                self.hay.wait(max(0.05, limite - time.monotonic()))
            self.movil_visto = time.monotonic()
        return {"hasta": salen[-1]["id"] if salen else desde, "avisos": salen}

    def esperar(self, segundos=20):
        """La página se queda aquí hasta que hay algo que decir."""
        limite = time.monotonic() + segundos
        with self.hay:
            self.atentas += 1
            try:
                while not self.cola and time.monotonic() < limite:
                    self.hay.wait(max(0.05, limite - time.monotonic()))
                salen, self.cola = self.cola, []
                return salen
            finally:
                self.atentas -= 1
                self.visto = time.monotonic()

    def globos(self):
        """Avisos sin urgencia que nadie va a oír porque Nimbo está cerrado: salen como notificación de Windows."""
        self.icono_visto = ahora = time.monotonic()
        with self.hay:
            if self.atentas or ahora - self.visto < SIN_PAGINA:
                return []
            salen = [a for a in self.cola if not a["urgente"]]
            self.cola = [a for a in self.cola if a["urgente"]]
        return [a["texto"][:240] for a in salen]

    def devolver(self, avisos):
        """La página se cerró antes de recibirlos."""
        with self.hay:
            self.cola = avisos + self.cola

    def _reloj(self):
        while True:
            try:
                for a in self.s.tareas.vencidos():
                    if a["tipo"] == "alarma":
                        self._que_se_oiga()
                    if a.get("llamar") and self.movil_atento():
                        self.al_movil("llamada", self.s.movil.motivo(a["texto"]), llamar=True, urgente=True)
                        continue
                    self.anunciar(a["tipo"], self.s.tareas.anuncio(a), urgente=True)
                ahora = time.monotonic()
                with self.hay:
                    self.cola = [a for a in self.cola if a["urgente"] or ahora - a["desde"] < 600]
                    solo = any(a["urgente"] and ahora - a["desde"] > SIN_PAGINA for a in self.cola) and not self.atentas
                if solo and ahora - self.visto > SIN_PAGINA and ahora - self.abierta > 45:
                    self.abierta = ahora
                    self.s.lanzar_programa([self.s.ruta_chrome(), "--autoplay-policy=no-user-gesture-required", "--window-size=1200,800",
                                            f"--app=http://127.0.0.1:{self.puerto}/?autostart=1"])
            except Exception as e:
                print(f"Avisos: {type(e).__name__}", flush=True)
            time.sleep(1)

    @staticmethod
    def _que_se_oiga():
        """Una alarma no sirve con el equipo en silencio o casi: sube el volumen a un mínimo razonable."""
        try:
            equipo.poner_volumen(max(45, equipo.leer_volumen()))
        except (ErrorConexion, OSError):
            pass    # sin altavoces no se puede hacer más

    # ----- Panel y saludo -----

    def panel(self):
        """Datos en vivo de la pantalla. Lo que viene de internet se prepara aparte: nunca hace esperar."""
        if time.monotonic() - self.pedido > 600 or not self.pedido:
            self.pedido = time.monotonic()
            threading.Thread(target=self._refrescar, daemon=True).start()
        t = self.s.tareas.datos
        avisos = [{"tipo": a["tipo"], "texto": a["texto"], "cuando": a["cuando"], "creado": a.get("creado")} for a in t["avisos"][:4]]
        return {"equipo": self.s.estado_equipo(), "avisos": avisos, "listas": {k: len(v) for k, v in t["listas"].items() if v}, **self.lento}

    def _refrescar(self):
        a, hoy = self.s.ajustes.datos, datetime.now(conexiones.MADRID)
        pedir = {}
        if a["ciudad"]:
            pedir["tiempo"] = lambda: conexiones.tiempo(a["ciudad"])
        if a["calendarios"] or self.s.lo_propio(hoy.date(), clases=False):
            pedir["citas"] = lambda: self.s.lo_de(hoy.date(), clases=False)
        if self.s.canal.conectado:
            pedir["suscriptores"] = lambda: self.s.canal._canal()["suscriptores"]
        try:
            r = {k: v for k, v in conexiones.en_paralelo(pedir).items() if not isinstance(v, Exception)}
            if "citas" in r:
                r["citas"] = [{"hora": c["hora"], "titulo": hablable(c["titulo"], 60)} for c in r["citas"]][:12]
            self.lento = r
        except Exception as e:
            print(f"Panel: {type(e).__name__}", flush=True)

    def saludo(self):
        """Al abrirse: una vez por la mañana, por la tarde y por la noche cuenta lo del día; si no, solo contesta."""
        if self.cola:
            return ""   # se ha abierto para sonar una alarma
        ahora = datetime.now(conexiones.MADRID)
        franja = "Buenas noches" if ahora.hour < 6 or ahora.hour >= 21 else "Buenos días" if ahora.hour < 14 else "Buenas tardes"
        clave = f"{ahora.date()} {franja}"
        if self.saludado == clave:
            return "Aquí estoy."
        self.saludado = clave
        voz, t, cosas = [franja + "."], self.s.tareas.datos, []
        if n := self.cumples_hoy(ahora):
            voz.append(n)
        citas = [c for c in self.lento.get("citas", []) if (c["hora"] or "99").zfill(5) > ahora.strftime("%H:%M")]
        if citas:
            cosas.append("una cita" if len(citas) == 1 else f"{len(citas)} citas")
        if n := len(t["listas"].get("tareas", [])):
            cosas.append("una tarea" if n == 1 else f"{n} tareas")
        if cosas:
            voz.append(f"Tiene {' y '.join(cosas)} pendiente{'' if cosas in (['una cita'], ['una tarea']) else 's'}.")
        if (c := self.lento.get("tiempo")) and franja == "Buenos días":
            voz.append(f"Fuera hay {c['ahora']} grados.")
        return " ".join(voz)

    def cumples_hoy(self, ahora):
        n = self.s.utiles.cumples_de(ahora)
        return "" if not n else "Feliz cumpleaños." if "usted" in n else f"Hoy cumple años {' y '.join(n)}."

    # ----- Vigilancia -----

    def callado(self, ahora=None):
        ahora = ahora or datetime.now(conexiones.MADRID)
        if self.callado_hasta and ahora < self.callado_hasta:
            return True
        a = self.s.ajustes.datos["avisos"]
        if not a["activos"]:
            return True
        hora = ahora.strftime("%H:%M")
        return a["desde"] <= hora or hora < a["hasta"] if a["desde"] > a["hasta"] else a["desde"] <= hora < a["hasta"]

    def _una_vez(self, clave, texto, panel=None):
        clave = f"{datetime.now(conexiones.MADRID).date()}|{clave}"
        if clave not in self.dichos:
            self.dichos.add(clave)
            self.anunciar("aviso", texto, panel)

    def _ronda(self):
        time.sleep(40)
        while True:
            try:
                self.s.mundo.copiar()
            except OSError as e:
                print(f"Copia diaria: {type(e).__name__}", flush=True)
            try:
                self.s.mi_canal.vigilar()
            except (ErrorConexion, OSError):
                pass    # la próxima medida será dentro de un rato
            con_icono = self.s.ajustes.datos["avisos"].get("globos", True) and time.monotonic() - self.icono_visto < 90
            con_movil = time.monotonic() - self.movil_visto < 400
            if (self.atentas or con_icono or con_movil) and not self.callado():
                for mirar in (self._citas, self._correo, self._tiempo, self._equipo, self._cumples, self._examenes, self._canal,
                              lambda: self.s.mundo.vigilar_canales(self._una_vez), self._precios):
                    try:
                        mirar()
                    except ErrorConexion:
                        pass    # ya se intentará en la siguiente
                    except Exception as e:
                        print(f"Vigilancia {getattr(mirar, '__name__', '')}: {type(e).__name__}", flush=True)
            time.sleep(CADA)

    def _citas(self):
        a, ahora = self.s.ajustes.datos, datetime.now(conexiones.MADRID)
        if not a["calendarios"]:
            return
        for c in conexiones.agenda(a["calendarios"], ahora.date()):
            if not re.fullmatch(r"\d{1,2}:\d\d", c["hora"] or ""):
                continue
            h, m = map(int, c["hora"].split(":"))
            faltan = (ahora.replace(hour=h, minute=m, second=0) - ahora).total_seconds()
            if 0 < faltan <= 20 * 60:
                self._una_vez(f"cita {c['hora']} {c['titulo']}", f"En {decir_duracion(faltan // 60 * 60 or 60)} tiene: {c['titulo']}.")

    def _correo(self):
        a = self.s.ajustes.datos
        if not a["correos"]:
            return
        c = conexiones.correo(a["correos"])
        nuevos = {(m["cuenta"], m["uid"]): m for m in c["correos"]}
        if self.correos is not None:
            conocidos = {x["direccion"]: x["nombre"] for x in a["contactos"]}
            for clave, m in nuevos.items():
                if clave not in self.correos and m["direccion"].lower() in conocidos:
                    self._una_vez(f"correo {clave}", f"Tiene un correo de {conocidos[m['direccion'].lower()]}: {m['asunto']}.")
        self.correos = (self.correos or set()) | set(nuevos)

    def _tiempo(self):
        ciudad, ahora = self.s.ajustes.datos["ciudad"], datetime.now(conexiones.MADRID)
        if ciudad and 7 <= ahora.hour < 20:
            t = conexiones.tiempo(ciudad)
            if t["lluvia"] >= 65:
                self._una_vez("lluvia", f"Hoy es probable que llueva en {t['ciudad']}. Llévese un paraguas si sale.")

    def _equipo(self):
        e = self.s.estado_equipo()
        if e.get("bateria_porcentaje", 100) <= 15 and not e.get("enchufado"):
            self._una_vez(f"bateria {datetime.now().hour}", f"Queda un {e['bateria_porcentaje']} por ciento de batería. Conviene enchufar el equipo.")
        if e["disco_libre_gb"] < 5:
            self._una_vez("disco", f"El disco está casi lleno: quedan {str(e['disco_libre_gb']).replace('.', ' coma ')} gigas.")

    def _cumples(self):
        if (hoy := datetime.now(conexiones.MADRID)) and (hoy.month, hoy.day) in ((1, 1), (12, 25)):
            self._una_vez("fiesta", "Feliz año nuevo. Diga «modo año nuevo» si quiere celebrarlo." if hoy.month == 1 else "Feliz Navidad.")
        for n in self.s.utiles.cumples_de(datetime.now(conexiones.MADRID)):
            self._una_vez(f"cumple {n}", "Hoy es su cumpleaños. Felicidades." if n == "usted" else f"Hoy es el cumpleaños de {n}.")

    def _examenes(self):
        ahora = datetime.now(conexiones.MADRID)
        for x in self.s.utiles.examenes(ahora)[:10]:
            faltan = (datetime.fromisoformat(x["dia"]).date() - ahora.date()).days
            if not faltan:
                self._una_vez(f"hoy {x['que']}", f"Hoy tiene: {x['que']}. Mucha suerte.")
            elif faltan == 1 and ahora.hour >= 16 or faltan == 3:
                self._una_vez(f"examen {x['que']}", f"{'Mañana tiene' if faltan == 1 else 'En tres días tiene'}: {x['que']}." + (" Si quiere, le hago preguntas." if "examen" in plano(x["que"]) else ""))

    def _precios(self):
        if time.monotonic() - self.precios > 6 * 3600 or not self.precios:
            self.precios = time.monotonic()
            self.s.mundo.vigilar_precios(self._una_vez)

    def _canal(self):
        if not self.s.canal.conectado:
            return
        hoy = datetime.now(conexiones.MADRID)
        semana = hoy.strftime("%G-%V")
        if hoy.weekday() == 0 and self.s.tareas.datos.get("semana_contada") != semana:
            texto = self.s.consulta_youtube("como va mi canal esta semana", lambda _: None)
            if texto:
                self.s.tareas.anotar(semana_contada=semana)
                self._una_vez("semana", "Resumen semanal. " + str(texto))
        n = self.s.canal._canal()["suscriptores"]
        previo = self.s.tareas.datos.get("suscriptores", 0)
        escalon = lambda x: next((m for m in (10**6, 500000, 250000, 10**5, 50000, 25000, 10000, 5000, 2500, 1000, 500, 250, 100, 50, 10) if x >= m), 0)
        if previo and escalon(n) > escalon(previo):
            self._una_vez(f"suscriptores {escalon(n)}", f"Enhorabuena: su canal ha llegado a {escalon(n)} suscriptores.")
        if n != previo:
            self.s.tareas.anotar(suscriptores=n)

    # ----- Rutinas, silencio, repetir y seguir el hilo -----

    def responder(self, mensaje, p, avisar):
        ahora = datetime.now(conexiones.MADRID)
        m = plano(mensaje)
        if re.fullmatch(r"(?:repite|repitelo|repitemelo|otra vez|que has dicho|como dices|no te he (?:oido|entendido|escuchado)|puedes repetir(?:lo)?)", p):
            return {"texto": self.ultimo[0], "privado": self.ultimo[1]} if self.ultimo[0] else {"texto": "Aún no he dicho nada."}
        if t := re.fullmatch(r"(?:(?:pon|activa|cambia a|cambia al|cambia el|cambia|usa|quiero) )?(?:el |la |en )?(?:tema |color |modo |alerta )(?:de color )?(?:a |al )?(azul|normal|roj[oa]|dorado|oro|verde|violeta|morado|blanco|hielo)", p) \
                or re.fullmatch(r"(?:ponte|vuelve(?:te)?)(?: de(?: color)?| en| a(?:l)?)? (azul|normal|rojo|dorado|verde|violeta|morado|blanco)", p):
            c = {"normal": "azul", "roja": "rojo", "oro": "dorado", "morado": "violeta", "hielo": "blanco"}.get(t[1], t[1])
            return {"texto": "Alerta roja." if "alerta" in p and c == "rojo" else "Hecho.", "orden": "tema:" + c}
        if t := re.fullmatch(r"(?:hazte|conviertete en|transformate en|haz|ponte (?:como|en forma de)|forma de|dibuja|cambia a|vuelve a ser)(?: de)? ?(?:un |una |el |la )?(esfera|bola|normal|anillo|donut|aro|cubo|corazon|adn|helice|galaxia|saturno|planeta saturno|tornado|torbellino|huracan|remolino|piramide|triangulo|reactor|infinito|simbolo (?:de(?:l)? )?infinito|atomo)(?: con las particulas)?", p):
            f = {"bola": "esfera", "normal": "esfera", "donut": "anillo", "aro": "anillo", "adn": "helice", "planeta saturno": "saturno", "torbellino": "tornado", "huracan": "tornado", "remolino": "tornado", "triangulo": "piramide"}.get(t[1], "infinito" if "infinito" in t[1] else t[1])
            return {"texto": {"corazon": "Con cariño.", "galaxia": "El universo a su alcance.", "helice": "Su código genético, más o menos.", "reactor": "En marcha.", "tornado": "Agárrese.", "atomo": "Todo empieza por aquí.", "infinito": "Sin fin."}.get(f, "Hecho."), "orden": "forma:" + f}
        if re.fullmatch(r"(?:modo reloj|(?:enseñame|ensename|muestra(?:me)?|pon(?:me)?|dibuja|escribe) (?:la hora|el reloj)(?: (?:en grande|en pantalla|con (?:las )?particulas|gigante))?|hazte un reloj|conviertete en(?: un)? reloj)", p):
            return {"texto": f"Son {re.sub('^a ', '', decir_hora(ahora))}." if ahora.hour % 12 != 1 else f"Es {re.sub('^a ', '', decir_hora(ahora))}.", "orden": "forma:reloj"}
        if t := re.fullmatch(r"(?:escribe|dibuja|pon|forma|deletrea)(?: la palabra| el texto| el nombre)? (.{1,24}?) (?:en (?:la )?(?:pantalla|esfera)|con (?:las |tus )?(?:particulas|luces)|en grande)|(?:escribe|dibuja|forma) (mi nombre|tu nombre|nimbo)", p):
            que = t[1] or t[2]
            que = self.s.ajustes.datos["trato"].split()[-1] if que == "mi nombre" and self.s.ajustes.datos["trato"] else "Nimbo" if que == "tu nombre" else \
                next((mensaje[i:i + len(que)] for i in range(len(mensaje)) if plano(mensaje[i:i + len(que)]) == que), que)
            return {"texto": "Aquí lo tiene.", "orden": "escribe:" + re.sub(r"[:\n]", " ", que).upper()}
        if t := re.fullmatch(r"(?:dibuja(?:me)?|pinta(?:me)?|hazte|conviertete en|transformate en|haz(?:me)?|enseñame)(?: el dibujo de)? (?:un |una |el |la )?(?:dibujo de (?:un |una )?)?([a-zñ ]{2,20}?)(?: con (?:las |tus )?particulas)?", p):
            if s := DIBUJOS.get(t[1]):
                return {"texto": random.choice(("Aquí lo tiene.", "Mi obra maestra.", "Espero que le guste.")), "orden": "dibuja:" + s}
            if p.startswith(("dibuja", "pinta")):
                return {"texto": "Eso no sé dibujarlo todavía. Puedo con un gato, una estrella, un cohete, una nota musical y muchos más."}
        if re.fullmatch(r"(?:lanza |tira |pon |haz |quiero |dame )?(?:unos )?(?:fuegos artificiales|fuegos|cohetes|confeti)|(?:vamos a )?celebra(?:r|lo|mos)?|(?:una )?fiesta|estalla|explota|he (?:aprobado|ganado)(?: (?:el |la |un |una |al )(?!kilo|peso).{1,40}| todo)?", p):
            return {"texto": "Enhorabuena, se lo merece." if p.startswith("he ") else "Allá van.", "orden": "fiesta:si"}
        if re.fullmatch(r"(?:hazme |haz |empieza |inicia )?(?:una |la )?(?:demo|demostracion|exhibicion)|modo (?:demo|demostracion|fiesta|discoteca)|sorprendeme|luce(?:te)?|haz tu magia", p):
            return {"texto": "Permítame presentarme. Soy Nimbo. Puedo ser una galaxia, un planeta, un corazón, un átomo, o lo que haga falta. "
                             "Escucho, pienso, vigilo su equipo y cuido de su agenda. Siempre a su servicio.", "orden": "demo:si"}
        if re.fullmatch(r"(?:prueba|enseñame|ensename|dejame (?:oir|escuchar)|quiero (?:oir|escuchar)|ponme|dime|que)(?: todas)?(?: las| tus)? voces(?: (?:tienes|hay))?|(?:cambia|cambiar)(?: de| la| tu)? voz", p):
            return {"texto": " ".join(self.s.MUESTRAS) + " Diga «pon la voz de cine» o «la de siempre».", "sin_nombre": True}
        if t := re.fullmatch(r"(?:pon(?:te|me)?|usa|cambia a|cambia por|quiero|habla con|vuelve a|cambia(?: la| tu)? voz a)(?: la| una| tu)?(?: voz)?(?: mas)?(?: de| del?)? ?(?:la )?"
                             r"(cine|pelicula|nimbo|mayordomo|siempre|antes|normal|clasica|britanica|inglesa|george|daniel)(?: voz)?", p):
            if "voz" in p or t[1] in ("siempre",) or t[1] in ("george", "daniel"):
                v = {"cine": "cine", "pelicula": "cine", "nimbo": "cine", "mayordomo": "cine", "siempre": "local", "antes": "local", "normal": "local", "clasica": "local",
                     "britanica": "daniel", "inglesa": "daniel", "daniel": "daniel", "george": "george"}.get(t[1], "local")
                self.s.ajustes.aplicar({"accion": "voz", "voz": v})
                return {"texto": "Así sueno ahora."}
        if t := re.fullmatch(r"(?:haz (?:una )?)?cuenta atras(?: (?:desde |de )?(\d+|cinco|diez|tres))?", p):
            n = {"tres": 3, "cinco": 5, "diez": 10, None: 10}.get(t[1]) or int(t[1])
            if 1 < n <= 20:
                return {"texto": " ".join(f"{x}." for x in range(n, 0, -1)) + " ¡Ya!", "sin_nombre": True, "orden": "cuenta:si"}
        if re.fullmatch(r"(?:que (?:sabes|puedes) hacer|que cosas (?:sabes|puedes) hacer|ayuda|ensename (?:lo )?que sabes hacer|que te puedo (?:pedir|preguntar|decir)|en que me puedes ayudar|lista de (?:ordenes|comandos))", p):
            return {"texto": "Se lo pongo en pantalla. Puede hablarme con naturalidad: no hace falta decirlo exactamente así.",
                    "panel": {"titulo": "Qué puede pedirme", "ejemplos": True, "filas": [{"titulo": a, "detalle": b} for a, b in AYUDA]}}
        if re.fullmatch(r"(?:quita|apaga|desactiva|cancela|fin de)(?: la)? alerta(?: roja)?", p):
            return {"texto": "Alerta cancelada.", "orden": "tema:azul"}
        if t := re.fullmatch(r"(?:(?:pon(?:me)?|activa|cambia(?: a)?|quiero|usa|haz que (?:haya|salga)) )?(?:(?:el |un |de )?(?:fondo|modo) (?:de |del )?|(?:una )?lluvia de (?=codigo))(matrix|codigo|letras verdes|estrellas|espacio|espacial|hiperespacio|nieve|nevando|normal|rejilla|cuadricula)", p):
            f = {"matrix": "matrix", "codigo": "matrix", "letras verdes": "matrix", "nieve": "nieve", "nevando": "nieve"}.get(t[1]) or ("rejilla" if t[1] in ("normal", "rejilla", "cuadricula") else "estrellas")
            return {"texto": {"matrix": "Siga al conejo blanco.", "nieve": "Que nieve.", "estrellas": "Salto al hiperespacio.", "rejilla": "Hecho."}[f], "orden": "fondo:" + f}
        if re.fullmatch(r"(?:quita|apaga|desactiva)(?: el)?(?: fondo| modo)(?: (?:de )?(?:matrix|codigo|estrellas|nieve|espacio|hiperespacio))?|quita la (?:nieve|lluvia de codigo)", p):
            return {"texto": "Hecho.", "orden": "fondo:rejilla"}
        if t := re.fullmatch(r"(?:pon |activa |quiero )?(?:(?:las )?animaciones|movimiento) (suaves?|lent[ao]s?|complet[ao]s?|normal(?:es)?|rapid[ao]s?)|(quita|apaga|reduce|activa|pon) las animaciones", p):
            suave = t[2] in ("quita", "apaga", "reduce") or (t[1] or "").startswith(("suave", "lent"))
            return {"texto": "Hecho.", "orden": "movimiento:" + ("suave" if suave else "completo")}
        if t := re.fullmatch(r"(quita|apaga|desactiva|pon|activa)(?: los)? (?:sonidos|efectos)(?: de sonido)?", p):
            return {"texto": "Hecho.", "orden": "sonidos:" + ("si" if t[1] in ("pon", "activa") else "no")}
        if t := re.fullmatch(r"(oculta|esconde|quita|muestra|enseña|ensename|pon|abre|cierra)(?:me)?(?: el)? panel(?: de datos)?", p):
            return {"texto": "Hecho.", "orden": "panel:" + ("no" if t[1] in ("oculta", "esconde", "quita", "cierra") else "si")}
        if re.fullmatch(r"(?:hazte|ponte|modo) (?:mas )?(?:pequeño|mini|chiquito|miniatura)|minimizate|(?:ponte|vete) (?:en|a)(?: la| una)? esquina", p):
            equipo.ventana(True)
            return {"texto": "Aquí estaré."}
        if re.fullmatch(r"(?:hazte|ponte) (?:mas )?(?:grande|normal)|modo grande|vuelve a tu (?:sitio|tamaño)|sal de la esquina", p):
            equipo.ventana(False)
            return {"texto": "De vuelta."}
        if re.fullmatch(r"(?:vete )?a dormir|duermete|duerme|apagate|cierrate|cierra(?:te)? (?:la )?ventana|cierra nimbo", p):
            return {"texto": "Hasta luego.", "orden": "cerrar_ventana"}
        if re.fullmatch(r"(?:para|parate|calla|callate|silencio|basta|stop|chsss*|ya (?:vale|basta|esta)|dejalo|cancela|no importa|da igual|nada|nada mas)(?: ya| por favor| gracias)?", p) and not self.s.mundo.juego:
            return {"texto": "De acuerdo."}
        if re.fullmatch(r"como (?:te llamas|es tu nombre)|cual es tu nombre|quien eres", p):
            return {"texto": "Soy Nimbo, su asistente."}
        if t := re.fullmatch(r"(?:habla(?:me)?|ve|di(?:lo|melo)?|ponte)?(?: un poco)? ?mas (despacio|lento|rapido|deprisa)|habla a (?:tu )?(?:velocidad|ritmo) normal", p):
            return {"texto": "Así, más despacio." if t[1] in ("despacio", "lento") else "Así, más rápido." if t[1] else "Como siempre, entonces.",
                    "orden": "ritmo:" + ("menos" if t[1] in ("despacio", "lento") else "mas" if t[1] else "normal")}
        if re.fullmatch(r"(?:pon |activa |ponte en )?(?:el )?modo (?:escaparate|exposicion|salvapantallas|relax|decoracion)|(?:ve|vete) cambiando de forma|cambia de forma (?:sol[oa]|todo el rato)", p):
            return {"texto": "Iré cambiando yo solo. Para volver, diga «hazte una esfera».", "orden": "forma:escaparate"}
        if re.fullmatch(r"(?:pon |activa |ponte en )?(?:el )?modo (?:navidad|navideño)|ponte navideño|felicitame la navidad|(?:pon|haz) (?:un )?ambiente navideño", p):
            return {"texto": "Feliz Navidad. Para quitar la nieve, diga «quita la nieve».", "orden": "festejo:navidad"}
        if re.fullmatch(r"(?:pon |activa |ponte en )?(?:el )?modo (?:año nuevo|fin de año|nochevieja)|(?:celebra|felicitame) (?:el )?año nuevo", p):
            return {"texto": f"Feliz {ahora.year + (ahora.month > 6)}. Que sea un gran año.", "orden": f"festejo:{ahora.year + (ahora.month > 6)}"}
        for patron, frases in CHARLA:
            if re.fullmatch(patron, p):
                return {"texto": random.choice(frases)}
        if re.fullmatch(r"(?:estoy|me) (?:muy |super )?(?:aburrido|aburrida|aburro)(?: mucho)?|que (?:hago|puedo hacer)|(?:dame|dime) (?:una idea|ideas)|no se que hacer", p) and not self.s.mundo.juego:
            ideas = random.sample((("Jugar al trivial", "Una ronda de preguntas"), ("Dime una adivinanza", "A ver si la saca"), ("Practicar inglés", "Unas frases rápidas"),
                                   ("¿Qué pasó tal día como hoy?", "Historia en un minuto"), ("Cuéntame un chiste", "Sin garantías"), ("Hazme una demostración", "Para presumir de mí"),
                                   ("Repasar fichas", "Cinco minutos de estudio"), ("Hazte un átomo", "Solo por verlo")), 4)
            return {"texto": f"Podemos hacer varias cosas. ¿Qué le parece «{ideas[0][0].lower().strip('¿?')}»? Le dejo más ideas en pantalla.",
                    "panel": {"titulo": "Ideas", "ejemplos": True, "filas": [{"titulo": b, "detalle": f"«{a}»"} for a, b in ideas]}}
        if re.fullmatch(r"como me llamo|(?:sabes )?quien soy|sabes (?:como me llamo|mi nombre)|cual es mi nombre", p):
            return {"texto": f"Usted es {self.s.ajustes.datos['trato'] or 'mi usuario favorito, aunque no me ha dicho su nombre'}.", "sin_nombre": True}
        if re.fullmatch(r"(?:apaga|reinicia|suspende|hiberna)(?:me)? (?:el |mi )?(?:pc|ordenador|equipo|portatil)(?: ya| ahora)?", p):
            return {"texto": "Eso prefiero que lo haga usted, por si queda algo sin guardar. Si quiere, puedo bloquearlo: diga «bloquea el PC»."}
        if re.fullmatch(r"(?:despierta|despiertate|estas despierto|sigues ahi)", p):
            return {"texto": "Aquí estoy."}
        if re.match(r"(?:no me molestes|no me avises|silencia los avisos|quita los avisos|callate (?:durante )?(?:una|un|media|\d+) |modo no molestar|no molestar)\b", p):
            d = duracion(plano(a_cifras(re.sub(r"\bmedia hora\b", "30 minutos", m))))
            hasta, _, _ = (ahora + timedelta(seconds=d[0]), 0, 0) if d else cuando(re.sub(r"\bhasta\b", "a", m), ahora)
            self.callado_hasta = hasta or ahora + timedelta(hours=3)
            return {"texto": f"De acuerdo. No le avisaré de nada hasta {decir_hora(self.callado_hasta)}. Las alarmas sí sonarán."}
        if re.fullmatch(r"(?:ya )?(?:puedes avisarme|vuelve a avisarme|activa los avisos|quita el (?:modo )?(?:no molestar|silencio de avisos)|modo normal|(?:quita|apaga|cancela|termina|sal)(?: el| del)? modo(?: (?!oscuro|avion)\w+)?|desactiva(?: el)? modo \w+)", p):
            self.callado_hasta = None
            descansos = [a for a in self.s.tareas.datos["avisos"] if a["texto"] in POMODORO]
            if descansos:
                self.s.tareas._cambiar(avisos=[a for a in self.s.tareas.datos["avisos"] if a not in descansos])
            return {"texto": "Vuelvo a avisarle."}
        if re.fullmatch(r"(?:(?:activa|pon|inicia|empieza|haz) )?(?:el |un )?(?:modo )?(?:estudio|estudiar|concentracion|pomodoro)", p):
            self.callado_hasta = ahora + timedelta(minutes=25)
            self.s.tareas.poner("recordatorio", ahora + timedelta(minutes=25), POMODORO[0])
            self.s.tareas.poner("recordatorio", ahora + timedelta(minutes=30), POMODORO[1])
            return {"texto": "Modo estudio: 25 minutos sin avisos y cinco de descanso. Adelante."}
        if re.fullmatch(r"(?:(?:activa|pon|inicia) )?(?:el )?modo (?:grabacion|grabar|directo|stream)", p):
            self.callado_hasta = ahora + timedelta(hours=2)
            return {"texto": "Modo grabación. No le interrumpiré en dos horas.", "orden": "dormir"}
        if re.fullmatch(r"(?:(?:activa|pon|inicia) )?(?:el )?modo (?:juego|jugar|gaming)", p):
            self.callado_hasta = ahora + timedelta(hours=3)
            return {"texto": "Modo juego. Que gane.", "orden": "dormir"}
        if re.fullmatch(r"(?:(?:activa|pon|inicia) )?(?:el )?modo (?:cine|pelicula)", p):
            self.callado_hasta = ahora + timedelta(hours=3)
            try:
                equipo.poner_brillo(40)
            except ErrorConexion:
                pass
            return {"texto": "Modo cine. Disfrute de la película.", "orden": "dormir"}
        if re.fullmatch(r"(?:buenas noches|me voy a (?:la cama|dormir)|hasta mañana)", p):
            return {"texto": self._buenas_noches(ahora), "orden": "dormir", "privado": True}
        return self._seguir(p, avisar)

    def _buenas_noches(self, ahora):
        voz, mañana = ["Buenas noches."], (ahora + timedelta(0 if ahora.hour < 6 else 1)).date()
        a = self.s.ajustes.datos
        alarma = next((x for x in self.s.tareas.datos["avisos"] if x["tipo"] == "alarma"
                       and datetime.fromisoformat(x["cuando"]) - ahora < timedelta(hours=20)), None)
        pedir = {}
        if a["calendarios"] or self.s.lo_propio(mañana):
            pedir["agenda"] = lambda: self.s.lo_de(mañana)
        if a["ciudad"]:
            pedir["tiempo"] = lambda: conexiones.tiempo(a["ciudad"], mañana)
        r = conexiones.en_paralelo(pedir)
        if isinstance(r.get("agenda"), list) and r["agenda"]:
            c = r["agenda"][0]
            voz.append(f"Lo primero que tiene es {hablable(c['titulo'], 60)}" + (f", a las {c['hora']}." if c["hora"] else "."))
        if isinstance(r.get("tiempo"), dict):
            voz.append(f"Se espera {r['tiempo']['cielo']}, con {r['tiempo']['max']} grados de máxima.")
        voz.append(f"Su alarma sonará a {decir_hora(datetime.fromisoformat(alarma['cuando']))}." if alarma else "No tiene ninguna alarma puesta.")
        return " ".join(voz)

    def recordar(self, tema, p):
        self.hilo = {"tema": tema, "p": p, "t": time.monotonic()}

    def _seguir(self, p, avisar):
        """«¿Y mañana?», «¿y en Madrid?», «¿y el anterior?»: completa la pregunta con lo último que se habló."""
        m = re.fullmatch(r"y (?:que tal |que hay |para |de |del )?((?:en |el |la |los |las |este |esta |mi |al )?.{2,40})", p)
        if not m or time.monotonic() - self.hilo["t"] > 120:
            return None
        resto, tema, antes = m[1], self.hilo["tema"], self.hilo["p"]
        dias = r"\b(?:hoy|mañana|pasado mañana|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
        lugar = re.search(r"\ben ([a-zñ ]+?)(?= (?:hoy|mañana|pasado|el|este)\b|$)", antes)
        dia = re.search(r"\b(?:el )?" + dias[2:], antes)
        nueva = None
        if tema == "seguir":
            # La pregunta anterior con un hueco: «cuándo juega {}», «qué hora es {}»
            if antes.startswith(("que hora", *"123456789")) and not resto.startswith("en "):
                return None
            otra = antes.format(re.sub(r"^(?:el )?(?:examen )?de ", "", resto) if "cuando es" in antes else resto)
            return self.s.funciones(otra, avisar, otra)
        if tema == "el_tiempo":
            if re.search(dias, resto):
                nueva = f"que tiempo hace {f'en {lugar[1]} ' if lugar else ''}{resto}"
            elif resto.startswith("en "):
                nueva = f"que tiempo hace {resto}{' ' + dia[0] if dia else ''}"
        elif tema == "agenda" and re.search(dias, resto):
            nueva = f"que tengo {resto}"
        elif tema == "youtube":
            if re.search(r"\b(?:anterior|penultimo|otro)\b", resto):
                return self.s.video_anterior()
            if re.search(r"\b(?:semana|mes|trimestre|año)\b", resto):
                nueva = re.sub(r" (?:de |en |del )?(?:esta |este |el |la |ultim[oa] )*(?:semana|mes|trimestre|año)\b", "", antes) + " " + resto
            elif re.search(r"\b(?:suscriptores|visitas|paises|audiencia)\b", resto):
                nueva = {"s": "cuantos suscriptores tengo", "v": "cuantas visitas tengo", "p": "de que paises me ven", "a": "que edad tiene mi audiencia"}[
                    re.search(r"\b(suscriptores|visitas|paises|audiencia)\b", resto)[1][0]]
        elif tema == "noticias" and len(resto) > 3:
            nueva = "noticias de " + re.sub(r"^(?:en|de|el|la|los|las) ", "", resto)
        return self.s.consulta_directa(nueva, avisar, nueva) if nueva else None
