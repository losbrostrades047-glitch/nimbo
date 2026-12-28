"""Pruebas automáticas de Nimbo Usan una carpeta temporal: no tocan tus datos, ni abren nada, ni cambian el volumen.

    .venv/Scripts/python -X utf8 pruebas.py
"""
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["NIMBO_DATOS"] = tempfile.mkdtemp()
import server as s  # noqa: E402

hechos, fallos, total = [], [], 0
s.lanzar_programa = lambda orden: hechos.append(("abrir", orden))
s.abrir_acceso = lambda archivo: hechos.append(("acceso", archivo))
for nombre, valor in {"poner_volumen": lambda n: hechos.append(("volumen", n)) or max(0, min(100, n)), "leer_volumen": lambda: 40,
                      "silenciar": lambda x: hechos.append(("mudo", x)), "tecla": lambda n: hechos.append(("tecla", n)),
                      "poner_brillo": lambda n: hechos.append(("brillo", n)) or n, "leer_brillo": lambda: 50, "ventana": lambda x: hechos.append(("mini", x)),
                      "captura": lambda c: hechos.append(("captura",)), "mas_pesados": lambda: [("chrome", 30, 900)]}.items():
    setattr(s.equipo, nombre, valor)
T, A, L = "spotify:track:0000000000", "spotify:artist:0000000000", "spotify:playlist:0000000000"


def spotify_falso(*a, espera=0):
    """Imita a spotify_cli.exe: nunca abre ni reproduce nada."""
    if a[0] in ("open", "play", "queue", "shuffle"):
        hechos.append(("spotify", *a))
        return ""
    if a[0] == "search":
        q, tipo = a[1], a[a.index("--type") + 1] if "--type" in a else ""
        todo = {"tracks": [{"uri": T, "name": "Bohemian Rhapsody", "artists": ["Queen"]}] if "zzz" not in q else [],
                "artists": [{"uri": A, "name": "Estopa"}, {"uri": A, "name": "Bad Bunny"}], "playlists": [{"uri": L, "name": "Concentración"}],
                "albums": [{"uri": "spotify:album:0000000000", "name": "Estopa", "artists": ["Estopa"]}]}
        return json.dumps({k: v for k, v in todo.items() if not tipo or k == tipo + "s"})
    return json.dumps({"status": {"running": True, "logged_in": True}, "library": {"items": [{"uri": L, "name": "Gta"}]},
                       "now-playing": {"currently_playing": {"description": "Paseo — Estopa", "is_playing": True}}}[a[0]])


s.musica._cli = spotify_falso
s.threading = type("SinRelojes", (), {**{k: getattr(s.threading, k) for k in dir(s.threading) if not k.startswith("__")},
                                      "Timer": lambda *a: type("T", (), {"start": lambda _: hechos.append(("bloquear",))})()})


def comprobar(que, bien, detalle=""):
    global total
    total += 1
    if not bien:
        fallos.append(f"{que}: {detalle}")


def dice(frase, patron, hecho=None):
    hechos.clear()
    try:
        r = s.respuesta_inmediata(frase, [])
    except Exception as e:
        r = f"EXCEPCIÓN {type(e).__name__}: {e}"
    comprobar(frase, r is not None and re.search(patron, str(r), re.I) and (hecho is None or hecho in hechos), f"{r!r} {hechos}")
    return r


for frase, *espera in [
    ("Nimbo, pon un temporizador de diez minutos", "10 minutos en marcha"), ("¿Cuánto queda del temporizador?", "quedan"),
    ("recuérdame llamar a Sergio mañana a las nueve", "mañana a las 9 de la mañana"), ("pon una alarma a las siete y media de la mañana", "7 y media"),
    ("despiértame de lunes a viernes a las 7", "de lunes a viernes"), ("¿qué alarmas tengo?", "Tiene 2"), ("cancela todas las alarmas", "Cancelados los 2"),
    ("pon una alarma", "A qué hora"), ("a las ocho de la mañana", "Alarma puesta"), ("deshaz", "Deshecho"),
    ("añade leche, pan y huevos a la lista de la compra", "3 cosas"), ("quita el pan de la lista de la compra", "2 cosas"), ("¿qué tengo que comprar?", "leche, huevos"),
    ("añade la tarea estudiar mates", "Añadido"), ("vacía la lista de la compra", "vacía"),
    ("sube el volumen", "52", ("volumen", 52)), ("pon el volumen al 20", "20", ("volumen", 20)), ("silencia el pc", "Silenciado", ("mudo", True)),
    ("siguiente canción", "Siguiente", ("tecla", "siguiente")), ("pausa la música", "Hecho", ("tecla", "pausa")), ("pon el brillo al 30", "30", ("brillo", 30)),
    ("bloquea el ordenador", "Bloqueado", ("bloquear",)), ("haz una captura de pantalla", "Captura", ("captura",)),
    ("¿qué programa está ralentizando el ordenador?", "chrome"), ("modo estudio", "25 minutos"), ("modo juego", "juego"), ("vuelve a avisarme", "avisarle"),
    ("no me molestes durante una hora", "No le avisaré"), ("buenas noches", "Buenas noches"), ("a dormir", "Hasta luego"), ("despierta", "Aquí estoy"),
    ("hazte un corazón", "cariño"), ("vuelve a ser una esfera", "Hecho"), ("¿qué sabes hacer?", "pantalla"),
    ("alerta roja", "Alerta roja"), ("pon el tema dorado", "Hecho"), ("ponte en la esquina", "Aquí", ("mini", True)), ("hazte grande", "vuelta", ("mini", False)),
    ("cuánto es quince por ocho", "120"), ("el veinte por ciento de 150", "30"), ("raíz cuadrada de 81", "^9"), ("cuántos metros son 3 kilómetros", "3000"),
    ("cuánto falta para Navidad", "Falta|Es "), ("he gastado 20 euros en comida", "20 euros"), ("¿cuánto he gastado este mes?", "20 euros"),
    ("he bebido dos vasos de agua", "2 vasos"), ("el cumpleaños de Ana es el 3 de mayo", "Guardado"), ("cuándo es el cumpleaños de Ana", "3 de mayo"),
    ("apunta en mi diario que ha sido un gran día", "diario"), ("lee mi diario", "gran día"), ("tira un dado", "[1-6]"), ("cuéntame un chiste", "Ahí va"),
    ("inicia el cronómetro", "en marcha"), ("para el cronómetro", "."), ("jugar al trivial", r"\?$"), ("no lo sé", "Otra"), ("no", "acertado"),
    ("quita el modo estudio", "avisarle"), ("recuerda que mañana tengo dentista a las 5", "mañana a las 5 de la tarde"), ("necesito comprar jabón", "Añadido a compra"),
    ("ya he comprado el jabón", "Tachado"), ("¿qué tareas tengo?", "estudiar mates"), ("he terminado la tarea de mates", "Tachado"), ("¿qué tengo programado?", "Tiene|quedan"),
    ("sube la música", "52", ("volumen", 52)), ("cambia el color a verde", "Hecho"),
    ("recuerda que mi color favorito es el rojo", "Lo recordaré"), ("¿qué sabes de mí?", "favorito es el rojo"), ("olvida eso", "Olvidado"),
    ("busca el archivo decisiones", "decisiones"), ("¿qué hora es?", "las|la una"), ("abre el bloc de notas", "Abierto"),
    ("crea un evento, dentista, el jueves a las cinco de la tarde", "5 de la tarde"), ("gracias", "servicio"),
]:
    dice(frase, *espera)
s.vida.ultimo = ("A su servicio.", False)
dice("repítelo", "servicio")
comprobar("evento bien escrito", any("text=Dentista" in str(h) for h in [s.respuesta_inmediata("crea un evento dentista el jueves a las cinco de la tarde", []) and hechos]), hechos)

# Conversación normal: nada de esto debe activar una función por error
for frase in """por qué el cielo es azul|cuéntame algo sobre Roma|qué opinas de los videojuegos|cómo se hace una tortilla|qué película me recomiendas|dame ideas para un vídeo
quién fue Napoleón|cuánto mide la torre Eiffel|cómo puedo dormir mejor|estoy cansado|qué me recomiendas para cenar|escribe un guion corto sobre un robot
para qué sirve la memoria RAM en un juego|cuál es la canción más escuchada de la historia|cómo se dice perro en inglés|me ayudas con los deberes
qué es una alarma sísmica|cuántos habitantes tiene Madrid|qué significa procrastinar|explícame las fracciones|quién ganó el mundial de 1998
cómo va la descarga|cómo ha quedado la tortilla|he visto una película|he hecho los deberes|pon un ejemplo de metáfora|qué color combina con el verde
por qué se apagan las estrellas|cuál es la lista de reyes godos|dime una curiosidad|háblame del volumen de una esfera|cuánto tarda la luz del sol en llegar
dime cómo se juega al ajedrez|qué diferencia hay entre un euro y un dólar|cómo funciona un temporizador de cocina|cuándo se inventó el reloj
qué hago si se me olvida la contraseña|cómo es el tiempo en Marte|mi hermano duerme mucho|abre los ojos y mira esto|para ya de hacer eso tan raro""".replace("\n", "|").split("|"):
    hechos.clear()
    try:
        r = s.respuesta_inmediata(frase, [])
    except Exception as e:
        r = f"EXCEPCIÓN {type(e).__name__}"
    comprobar("no debía responder: " + frase, r is None and not hechos, repr(r))

# Seguridad
for objetivo in ("cmd", "powershell", "C:/Windows/System32/cmd.exe", "file:///C:/", "http://ejemplo.com", "https://127.0.0.1/", "..\\..\\algo.exe", "chrome --flag", "calc & del x"):
    hechos.clear()
    r = json.loads(s.ejecutar({"function": {"name": "abrir_app_o_web", "arguments": json.dumps({"objetivo": objetivo})}}, [], False))
    comprobar("no debía abrir " + objetivo, not r["ok"] or not any("cmd" in str(h) or "powershell" in str(h) or "file:" in str(h) for h in hechos), str(hechos))
for ruta in (".env", "../.env", "memoria/../.env", "C:/Windows/win.ini", ".ajustes.json", "..\\server.py", "memoria/tareas.json:x", "copias/../.env"):
    r = json.loads(s.ejecutar({"function": {"name": "leer_nota", "arguments": json.dumps({"ruta": ruta})}}, [], False))
    comprobar("no debía leer " + ruta, not r["ok"], str(r)[:60])
for url in ("https://127.0.0.1/", "https://localhost/", "https://192.168.1.1/", "http://example.com/", "https://user@example.com/", "https://example.com:8443/"):
    try:
        s.fuera.leer_pagina(url)
        comprobar("no debía leer la página " + url, False)
    except s.ErrorConexion:
        comprobar(url, True)
instalados = s.mundo.instalados()
comprobar("sin consolas entre los programas", not [n for n in instalados if re.search(r"powershell|cmd|terminal|registr|símbolo", n, re.I)], str(list(instalados)))
comprobar("ninguna función de borrar o de consola", not re.search(r"borrar_|eliminar_|ejecutar_comando|shell", " ".join(s.HERRAMIENTAS)))
comprobar("los ajustes públicos no llevan secretos", not re.search(r"clave|token|cifrad", json.dumps(s.ajustes.publicos())))

# Reloj de los avisos, con la hora simulada
base = datetime(2026, 3, 28, 23, 0, tzinfo=s.conexiones.MADRID)
reloj = [base]
t = s.Tareas(tempfile.mkdtemp(), lambda: reloj[0])
t.responder("despiértame todos los días a las 8")
t.responder("recuérdame beber agua cada hora")
reloj[0] = base + timedelta(hours=1, seconds=1)
comprobar("suena el que toca", [a["texto"] for a in t.vencidos()] == ["beber agua"], str(t.datos["avisos"]))
comprobar("no suena dos veces", not t.vencidos())
reloj[0] = datetime(2026, 3, 29, 8, 0, 1, tzinfo=s.conexiones.MADRID)     # esa noche cambia la hora
comprobar("alarma tras el cambio de hora", "alarma" in [a["tipo"] for a in t.vencidos()], str(t.datos["avisos"]))
comprobar("la alarma diaria sigue mañana", any(a["cuando"].startswith("2026-03-30T08:00") for a in t.datos["avisos"]), str(t.datos["avisos"]))
otra = s.Tareas(t.archivo.parent)
comprobar("los avisos sobreviven a un reinicio", len(otra.datos["avisos"]) == 2)
t.archivo.write_text("{roto", encoding="utf-8")
comprobar("un archivo dañado no impide arrancar", s.Tareas(t.archivo.parent).datos["avisos"] == [] and list(t.archivo.parent.glob("*dañado*")))

# Copias y vuelta atrás
s.tareas.datos["listas"] = {"compra": ["ayer"]}
s.tareas._guardar()
s.ajustes._guardar(trato="Alex")
s.mundo.copiar(f"diaria-{datetime.now().date() - timedelta(1)}")
s.tareas._cambiar(listas={"compra": ["hoy"]})
mensaje = s.mundo.restaurar()
comprobar("volver a ayer", s.tareas.datos["listas"] == {"compra": ["ayer"]}, mensaje)
dice("añade sal a la compra", "Añadido")
s.tareas.anotar(suscriptores=7)
dice("deshaz", "Deshecho")
comprobar("deshaz solo deshace lo tuyo", s.tareas.datos["listas"] == {"compra": ["ayer"]} and s.tareas.datos["suscriptores"] == 7, s.tareas.datos)
dice("pon la voz de siempre", "Así sueno")
comprobar("cambia de voz", s.ajustes.datos["voz"] == "local", s.ajustes.datos["voz"])
dice("vuelve a la voz de siempre", "Así sueno")
comprobar("vuelve a la voz de siempre", s.ajustes.datos["voz"] == "local", s.ajustes.datos["voz"])
dice("prueba las voces", "voz de cine")
dice("pon la voz de cine", "Así sueno")
comprobar("voz de cine", s.ajustes.datos["voz"] == "cine", s.ajustes.datos["voz"])
import numpy as np  # noqa: E402
import entonar  # noqa: E402
onda = np.sin(2 * np.pi * np.cumsum(150 + 30 * np.sin(np.arange(44100) / 5000)) / 22050)
onda = ((onda + np.sin(2 * np.pi * np.cumsum(300 + 60 * np.sin(np.arange(44100) / 5000)) / 22050) / 2) * 12000).astype(np.int16)
nueva = entonar.entonar(onda, 22050, 112, 0.62)
f = entonar.tono(nueva / 32768, 22050)
comprobar("la voz de cine baja el tono sin alargar", len(nueva) == len(onda) and 104 < np.median(f[f > 0]) < 120, str(np.median(f[f > 0])))
comprobar("entonar el silencio no falla", len(entonar.entonar(np.zeros(3000, np.int16), 22050, 112, 0.62)) == 3000)
s.fuera.bajar_publica = lambda url: '<script type="application/ld+json">{"@type":"Product","name":"Teclado","offers":{"price":"49,90","priceCurrency":"EUR"}}</script>'
s.fuera.portapapeles = lambda: "https://tienda.example/teclado"
dice("cuánto cuesta lo que he copiado", "49 euros con 90")
dice("vigila el precio de lo que he copiado", "Le avisaré si baja")
dice("qué precios vigilas", "Vigilo 1 precio")
s.fuera.bajar_publica = lambda url: '<title>Teclado</title><meta property="og:price:amount" content="39.90">'
bajadas = []
s.mundo.vigilar_precios(lambda clave, texto: bajadas.append(texto))
comprobar("avisa si baja el precio", any("39 euros" in b for b in bajadas), bajadas)
dice("deja de vigilar el teclado", "Dejo de")
s.fuera.portapapeles = lambda: "no es un enlace"
dice("vigila el precio de lo que he copiado", "Copie primero")
s.preguntar_modelo = lambda sistema, texto: "1. ¿Quién pintó Las meninas? | Diego Velázquez | Velázquez\n¿En qué año llegó Colón a América? | 1492 | 1492\nesto no vale"
dice("hazme un examen de historia de españa", "Quién pintó|qué año")
buena = s.mundo.juego["resp"][0]
dice(f"creo que fue {buena}", "Correcto")
dice("sí", "Quién pintó|qué año")
dice("ni idea", "^Era")
dice("sí", ".")
dice("para", "1 de 2|\\d de \\d")
s.mundo.juego = {"tipo": "apuntes", "resp": ["mil doscientos doce"], "bien": 0, "total": 0, "hechas": (0,), "t": time.monotonic(), "abierta": True}
dice("en 1212", "Correcto")
dice("para", "1 de 1")
dice("pregúntame de mis apuntes de química cuántica", "No encuentro apuntes")
dice("escribe mi nombre", "Aquí lo tiene")
dice("escribe Real Madrid con las partículas", "Aquí lo tiene")
dice("modo reloj", "^(Son|Es) la")
for frase, quiere in [("genera una contraseña de 20 caracteres", "No la guardo"), ("qué luna hay hoy", "iluminada al"), ("¿de qué hemos hablado?", "hablado|mensajes"),
                      ("ejercicio de respiración", "Inspire. Mantenga"), ("estoy muy nervioso", "Inspire")]:
    dice(frase, quiere)
fase = s.curioso.__class__.__module__ and __import__("curioso").luna
from datetime import datetime, timezone  # noqa: E402
comprobar("luna llena conocida (3/1/2026)", fase(datetime(2026, 1, 3, 10, tzinfo=timezone.utc))[0] == "llena", fase(datetime(2026, 1, 3, 10, tzinfo=timezone.utc)))
dice("para", "^De acuerdo")
comprobar("«examen de mates» no empieza un examen", not s.mundo.responder("examen de matemáticas el jueves"), "")
for texto, dato in [("Son las cinco y 27, Alex.", s.ahora_madrid().strftime("%H:%M")), ("108, Alex.", "108"), ("46 coma 75 euros, según el Banco", "46€"), ("En Oslo hay 3 grados bajo cero, con", "-3°"),
                    ("El último acabó Athletic Club 2, Real Betis 1, el día 21", "2-1"), ("ELDEN RING: 38 euros con 9, rebajado", "38,09€"), ("Faltan 3 días", "3 DÍAS"),
                    ("La batería está al 80 por ciento", "80%"), ("Hecho.", ""), ("Añadido a compra: 3 panes", ""), ("16 coma 09 kilómetros", "16,09"), ("50 céntimos.", "0,50€"), ("3 minutos y 5 segundos.", ""), ("3, 5. Suman 8.", "")]:
    comprobar(f"destaca {dato or 'nada'} en «{texto}»", s.destacar(texto) == dato or texto.startswith("46") and s.destacar(texto) == "46,75€", s.destacar(texto))
original, s.vida.responder = s.vida.responder, lambda *a: {}["x"]
comprobar("un fallo interno no deja mudo a Nimbo", s.respuesta_inmediata("dime una cosa rara", []) is None, "")
s.vida.responder = original
s.vida.cola, s.vida.visto = [], -999.0
s.vida.anunciar("aviso", "Tiene un correo de Ana.")
s.vida.anunciar("alarma", "Despierte.", urgente=True)
comprobar("cerrado, los avisos salen como notificación y las alarmas no", s.vida.globos() == ["Tiene un correo de Ana."] and len(s.vida.cola) == 1, s.vida.cola)
s.vida.anunciar("aviso", "Otro.")
s.vida.visto = time.monotonic()
comprobar("con la página abierta no hay notificación", s.vida.globos() == [], "")
s.vida.cola = []
comprobar("barras de la tarjeta", [f.get("barra") for f in s._panel("x", [{"titulo": "a", "peso": 10}, {"titulo": "b", "peso": 5}, {"titulo": "c"}])["filas"]] == [1.0, 0.5, None], "")
comprobar("sin peso no hay barras", "barra" not in s._panel("x", [{"titulo": "a"}])["filas"][0], "")
ayer = s.CARPETA / "copias" / "diaria-2020-01-01" / "memoria"
ayer.mkdir(parents=True)
(ayer / "tareas.json").write_text('{"listas": {"compra": ["leche de ayer"]}}', encoding="utf-8")
guardado = s.tareas.archivo.read_text(encoding="utf-8")
for d in (s.CARPETA / "copias").glob("diaria-*"):
    if d.name != "diaria-2020-01-01":
        d.rename(d.with_name("apartada-" + d.name))
s.mundo.restaurar()
comprobar("volver a ayer deja solo lo de ayer", s.tareas.datos["listas"] == {"compra": ["leche de ayer"]} and not s.tareas.datos.get("gastos"), s.tareas.datos)
s.tareas.archivo.write_text(guardado, encoding="utf-8")
s.tareas.datos = s.Tareas(s.tareas.archivo.parent).datos
# Dinero, clase y dibujos
hoy = s.ahora_madrid().date()
mes_pasado = (hoy.replace(day=1) - timedelta(1)).isoformat()
s.tareas._cambiar(gastos=[{"dia": hoy.isoformat(), "euros": 12, "en": "la compra"}, {"dia": hoy.isoformat(), "euros": 5, "en": "electricidad"}, {"dia": mes_pasado, "euros": 40, "en": "ropa"}])
for frase, espera in [("cuánto he gastado en la compra", "12 euros en compra"), ("cuánto he gastado en electricidad este mes", "5 euros en electricidad"), ("cuánto gasté el mes pasado", "mes pasado ha gastado 40"),
                      ("cuánto he gastado este mes en ropa", "No tengo gastos apuntados en ropa"), ("cuánto he gastado", "17 euros"), ("mi presupuesto es de 100 euros", "quedan 83"), ("cuánto puedo gastar este mes", "quedan 83"),
                      ("he gastado 90 euros en unas zapatillas", "pasado 7 euros"), ("quita el presupuesto", "quitado"), ("tengo un examen de historia el 14 de enero", "14 de enero.*víspera"),
                      ("apunta que tengo que entregar un trabajo de lengua mañana", "mañana"), ("qué exámenes tengo", "Trabajo de lengua.*Examen de historia"), ("cuándo es el examen de historia", "14 de enero"),
                      ("cuántos días faltan para el examen de historia", "faltan"), ("cuándo es el examen de física", "No lo tengo"), ("ya he entregado el trabajo de lengua", "Quitado"), ("cómo ha ido mi semana", "Su semana.*Examen de historia"),
                      ("tengo un examen de mates", "Qué día"), ("dibuja un gato", "."), ("dibuja un ornitorrinco", "no sé"), ("he aprobado el examen", "Enhorabuena"), ("fuegos artificiales", "Allá van")]:
    dice(frase, espera)
comprobar("céntimos claros", [s.fuera.decir_euros(x) for x in (0, 50, 101, 3805, 3899)] == ["gratis", "50 céntimos", "1 euro con 1 céntimo", "38 euros con 5 céntimos", "38 euros con 99"], "")
comprobar("29 de febrero", "Faltan" in s.utiles._faltan(2, 29, datetime(2027, 1, 1)) and s.utiles._faltan(2, 30, datetime(2027, 1, 1)) == "Esa fecha no existe.", "")
# Fichas de estudio
dice("repasar fichas", "Aún no tiene fichas")
dice("crea una ficha de geografía: ¿cuál es la capital de Francia? París", "Guardada. Tiene 1 ficha")
dice("Nimbo, crea una ficha, año de la Constitución española, respuesta, 1978", "Guardada. Tiene 2 fichas")
dice("crea una ficha, año de la constitución española, respuesta, 1978", "ya la tenía")
dice("crea una ficha sin nada", "Dígamelo así")
dice("cuántas fichas tengo", "Tiene 2 fichas. Hoy tocan 2")
dice("qué tengo hoy", "2 fichas por repasar")
dice("repasar fichas de geografía", "1 ficha. ¿Cuál es la capital de Francia?")
dice("es París", "Correcto. Repaso terminado: 1 de 1")
dice("vamos a repasar mis fichas", "1 ficha. Año de la Constitución")
dice("no lo sé", "Era 1978. Repaso terminado: 0 de 1. Las falladas")
f = {x["r"]: x for x in s.tareas.datos["fichas"]}
comprobar("las fichas se alejan al acertar", f["París"]["toca"] == (datetime.now(s.conexiones.MADRID).date() + timedelta(1)).isoformat() and f["1978"]["nivel"] == 0, f)
original, s.preguntar_modelo = s.preguntar_modelo, lambda *a, **k: "¿Qué orgánulo produce energía? | la mitocondria\n¿Qué guarda el ADN? | el núcleo"
dice("hazme fichas de la célula", "2 fichas nuevas")
s.preguntar_modelo = original
dice("quita la ficha de la célula", "Hay 2 de eso")
dice("quita las fichas de la célula", "Quitadas 2")
s.tareas._cambiar(fichas=[])
for frase, orden in (("modo matrix", "matrix"), ("pon el fondo de estrellas", "estrellas"), ("fondo de nieve", "nieve"), ("quita el fondo", "rejilla")):
    comprobar(frase, getattr(s.respuesta_inmediata(frase, []), "orden", "") == "fondo:" + orden, "")
comprobar("la nieve del tiempo no cambia el fondo", "fondo" not in str(getattr(s.respuesta_inmediata("qué es la nieve", []), "orden", "")), "")
# Horario y notas
real, s.ahora_madrid = s.ahora_madrid, lambda: real().replace(year=2027, month=1, day=11, hour=9, minute=20)
dice("los lunes tengo mates a las 8, lengua a las 9 y física a las 10 y cuarto", "Matemáticas a las 8, Lengua a las 9, Física a las 10 y cuarto")
dice("los martes y jueves a las 8 y cuarto inglés, a las 9 y cuarto historia", "Inglés a las 8 y cuarto, Historia")
dice("qué clase tengo ahora", "Ahora le toca Lengua. Lo siguiente es Física")
dice("mi horario", "Aquí tiene")
dice("quita la física de los lunes", "Quitado")
dice("siguiente clase", "Hoy ya no hay más. Mañana, lo primero es Inglés")
s.ahora_madrid = real
dice("he sacado un siete en mates", "primera nota de matemáticas")
dice("he sacado un seis con cinco en el examen de matemáticas", "media en matemáticas es 6 coma 8")
dice("saqué un 4 en lengua que cuenta el 40 por ciento", "primera nota de lengua")
dice("he sacado un 6 en lengua, vale un 30%", "4 coma 9")
dice("qué nota necesito en lengua para aprobar", "un 5 coma 4 en el 30 por ciento")
dice("qué nota necesito en el próximo examen de mates para sacar un 8", "no llega")
dice("qué media tengo", "La mejor, matemáticas")
dice("borra la última nota de lengua", "Quitado el 6")
for frase in ("los lunes tengo mucho sueño", "tengo un 5 en la mano", "he tenido 2 en total", "cuál es la media de edad en España", "los sábados tengo tiempo libre", "la media de 4 y 8"):
    comprobar("no es de clase: " + frase, s.clase.responder(frase) is None, s.clase.responder(frase))
s.tareas._cambiar(horario=[], notas=[])
# Fechas concretas, la semana y el tiempo por días y horas
f = s.conexiones.fecha_de
comprobar("fecha con día y mes", (f("que tengo el 14 de enero").day, f("que tengo el 14 de enero").month) == (14, 1) and f("el 14 de enero") >= hoy, "")
comprobar("día del mes", f("que tengo el dia 28") >= hoy and f("que tengo el dia 28").day == 28, "")
comprobar("un día lejano se dice con fecha", s.conexiones.nombre_dia(hoy + timedelta(20)).count(" de ") == 1, "")
s.utiles._apuntar_valor("examenes", [{"que": "Examen de física", "dia": (hoy + timedelta(2)).isoformat()}])
dice("qué tengo pasado mañana", "Examen de física")
dice("qué tengo esta semana", "Mañana, llamar a Sergio y dentista.*Examen de física")
dice("qué tengo mañana", "llamar a Sergio.*dentista")
dice("qué tengo el 3 de noviembre", "nada apuntado")
medianoche = datetime.combine(hoy, datetime.min.time())
original, s.conexiones._prevision = s.conexiones._prevision, lambda c: ({"nombre": "Cádiz"}, {"daily": {
    "time": [(hoy + timedelta(i)).isoformat() for i in range(8)], "weather_code": [0] * 8, "temperature_2m_max": [15.0 + i for i in range(8)], "temperature_2m_min": [5.0] * 8,
    "precipitation_probability_max": [0, 0, 80, 0, 0, 0, 0, 0]},
    "hourly": {"time": [(medianoche + timedelta(hours=i)).isoformat() for i in range(192)], "precipitation_probability": [80 if 53 <= i < 56 else 0 for i in range(192)]}})
dice("qué tiempo hará esta semana en Cádiz", "Cádiz, máximas entre 15 y 21 grados. Lluvia probable pasado mañana")
dice("va a llover el fin de semana en Cádiz", "fin de semana en Cádiz")
dice("cuándo va a llover en Cádiz", "pasado mañana hacia las 5 de la madrugada.*80")
dice("cuándo dejará de llover en Cádiz", "no se espera lluvia")
s.conexiones._prevision = original
original, s.conexiones.descargar = s.conexiones.descargar, lambda *a, **k: json.dumps({"results": [
    {"name": "País", "latitude": 1, "longitude": 1, "population": 9**9, "feature_code": "PCLI", "country_code": "RO"},
    {"name": "Lejos", "latitude": 2, "longitude": 2, "population": 2000000, "feature_code": "PPLA", "country_code": "VE"},
    {"name": "Cerca", "latitude": 3, "longitude": 3, "population": 800000, "feature_code": "PPLA", "country_code": "ES"}]})
comprobar("la Valencia de aquí, no la de Venezuela", s.conexiones.buscar_ciudad("ciudad de prueba")["nombre"] == "Cerca", "")
s.conexiones.descargar = original
# Datos dañados: se recuperan de la copia
d = Path(tempfile.mkdtemp())
(d / "copias/diaria-2026-01-01/memoria").mkdir(parents=True)
(d / "memoria").mkdir()
(d / "copias/diaria-2026-01-01/.ajustes.json").write_text('{"trato": "Copia"}', encoding="utf-8")
(d / "copias/diaria-2026-01-01/memoria/tareas.json").write_text('{"listas": {"compra": ["pan"]}}', encoding="utf-8")
for x in (".ajustes.json", "memoria/tareas.json"):
    (d / x).write_text('{"a": [cortado', encoding="utf-8")
comprobar("ajustes dañados se recuperan", s.conexiones.Ajustes(d / ".ajustes.json", "X").datos["trato"] == "Copia" and len(list(d.glob(".ajustes.dañado-*"))) == 1, list(d.iterdir()))
comprobar("tareas dañadas se recuperan", s.Tareas(d / "memoria").datos["listas"] == {"compra": ["pan"]}, "")
hechos.clear()
s.equipo.leer_volumen = lambda: 5
s.vida._que_se_oiga()
comprobar("la alarma se oye aunque el volumen esté bajo", ("volumen", 45) in hechos, hechos)
dice("hazme una demostración", "a su servicio")
dice("haz una cuenta atrás desde diez", "^10. 9.*Ya")
comprobar("la copia no lleva .env", not list((s.CARPETA / "copias").rglob(".env")))
antes = [c.read_text(encoding="utf-8") for c in sorted((s.CARPETA / "copias").glob("antes-de-*/memoria/tareas.json"))]
comprobar("lo de hoy queda guardado en cada vuelta atrás", len(antes) == 2 and "hoy" in antes[0], len(antes))

# ----- Otras formas de decirlo, figuras y horas del mundo -----
s.equipo.leer_volumen = lambda: 40
for frase, *espera in [
    ("apúntame comprar pilas", "Añadido a compra"), ("divide 125 entre 5", "^\\D*25"), ("suma 5 y 7", "12"), ("resta 3 a 10", "7"),
    ("he corrido 30 minutos", "30 minutos de deporte"), ("¿cuánto deporte he hecho hoy?", "30 minutos"), ("apunta que he bebido dos vasos de agua", "vasos de agua"),
    ("¿cuándo es semana santa?", "Domingo de Ramos es el \\d+ de (marzo|abril)"), ("apaga el ordenador", "prefiero que lo haga usted"),
    ("¿cómo te llamas?", "Nimbo"), ("estoy aburrido", "Ideas"), ("te quiero", "."), ("voy a estudiar", "25 minutos"), ("baja el volumen a la mitad", "20", ("volumen", 20)),
    ("pon el volumen a la mitad", "50", ("volumen", 50)), ("habla más alto", "52", ("volumen", 52)), ("continúa la música", "Hecho", ("tecla", "pausa")),
    ("apunta que mañana tengo dentista a las cinco", "mañana a las 5 de la tarde"), ("cancela todos los recordatorios", "Cancelad|nada que"),
    ("recuerda que el lunes es el cumpleaños de Ana", ".")]:
    dice(frase, *espera)
for frase, forma in (("hazte saturno", "saturno"), ("hazte un reactor", "reactor"), ("hazte un átomo", "atomo"), ("hazte un tornado", "tornado"),
                     ("hazte una pirámide", "piramide"), ("hazte el símbolo de infinito", "infinito"), ("modo escaparate", "escaparate")):
    r = dice(frase, ".")
    comprobar(frase + " · orden", getattr(r, "orden", None) == "forma:" + forma, getattr(r, "orden", None))
    comprobar(forma + " existe en la página", f"'{forma}'" in (s.CODIGO / "nimbo-hud.html").read_text("utf8"))
for frase, orden in (("habla más despacio", "ritmo:menos"), ("más rápido", "ritmo:mas"), ("habla a velocidad normal", "ritmo:normal"), ("modo navidad", "festejo:navidad")):
    r = dice(frase, ".")
    comprobar(frase + " · orden", getattr(r, "orden", None) == orden, getattr(r, "orden", None))
import formas  # noqa: E402
import utiles  # noqa: E402
for igual in ("apunta que me gusta el azul", "pon música de Queen", "cómo voy con el coche", "qué hora es en punto", "divide la clase en grupos", "en casa he sacado la basura"):
    comprobar("no cambia: " + igual, formas.otra_forma(igual) == igual, formas.otra_forma(igual))
for año, dia in ((2025, "2025-04-13"), (2026, "2026-03-29"), (2027, "2027-03-21"), (2028, "2028-04-09")):
    comprobar(f"Ramos {año}", utiles._ramos(año).isoformat() == dia, utiles._ramos(año))
_ciudad = s.conexiones.buscar_ciudad
s.conexiones.buscar_ciudad = lambda n: {"nombre": n, "lat": 0, "lon": 0, "zona": "Asia/Tokyo"}
dice("¿qué hora es en Japón?", "En Tokio (son|es) .*(7|8) horas más")
s.conexiones.buscar_ciudad = _ciudad

# ----- Frases encadenadas -----
s.tareas._cambiar(avisos=[], listas={"compra": ["leche", "pan"]})
for frase, *espera in [
    ("ponme una alarma a las siete de la tarde", "7 de la tarde"), ("cámbiala a las ocho", "Cambiado.*8 de la tarde"), ("quita la alarma de las siete", "A esa hora no hay nada"),
    ("cambia la alarma a las 9 de la mañana", "9 de la mañana"), ("quita la alarma de las nueve", "Cancelado"), ("cambia la alarma a las 5", "nada que cambiar"),
    ("pon un temporizador de cinco minutos para la pasta", "5 minutos"), ("añade dos minutos al temporizador", "quedan 7 minutos"), ("quítale un minuto", "quedan 6 minutos"),
    ("quítale una hora", "ya habría terminado"), ("pon otro de una hora", "una hora"), ("qué temporizadores hay", "Tiene 2.*queda una hora"), ("quítalos todos", "Cancelados los 2"),
    ("despiértame en veinte minutos", "Alarma puesta"), ("cancélala", "Cancelado"), ("borra la leche", "Tachado de compra. Hay una cosa"),
    ("cuánto es 15 por 12", "^180"), ("y entre 4", "^45"), ("súmale 10", "^55"), ("y entre 0", "no sale"), ("resta 5", "^50"), ("cambia el fondo a estrellas", "hiperespacio"), ("qué día fue ayer", "[A-Z].* de "), ("qué mes es", "."),
    ("cuántos días tiene febrero de 2028", "29 días"), ("cuántos días tiene abril", "30 días"), ("cuántos días tiene agosto", "31 días"), ("cuántos días tiene diciembre", "31 días"),
    ("cuánto queda para el fin de semana", "."), ("piedra, papel o tijera", "Ya he elegido"), ("piedra", "Yo, "), ("cuenta hasta tres", "1. 2. 3."),
    ("feliz navidad", "fiestas"), ("tengo hambre", ".")]:
    dice(frase, *espera)
comprobar("«elimina el cuarto» no toca listas", s.tareas.responder("elimina el cuarto") is None)
s.tareas.hablado = ("", (), 0.0)
comprobar("«quítalos» sin haber hablado de avisos", s.tareas.responder("quítalos todos") is None)

for frase, *espera in [
    ("abre Spotify", "Abierto", ("spotify", "open")), ("Nimbo, abre el Spotify por favor", "Abierto", ("spotify", "open")),
    ("pon Bohemian Rhapsody de Queen", "Suena Bohemian", ("spotify", "play", T)), ("pon Bohemian Rhapsody en Spotify", "Suena Bohemian", ("spotify", "play", T)),
    ("pon música de Estopa", "Suena Estopa", ("spotify", "play", A)), ("ponme a Bad Bunny", "Suena Bad Bunny", ("spotify", "play", A)),
    ("quiero escuchar Estopa", "Suena Estopa", ("spotify", "play", A)), ("pon música para estudiar", "lista Concentración", ("spotify", "play", L)),
    ("pon música", "Suena Paseo, de Estopa"), ("pon rock", "lista Concentración", ("spotify", "play", L)), ("pon mis canciones favoritas", "favoritas", ("spotify", "play", s.musica.FAVORITAS)),
    ("pon mi lista Gta", "su lista Gta", ("spotify", "play", L)), ("pon el disco de Estopa", "el disco Estopa", ("spotify", "play", "spotify:album:0000000000")),
    ("pon Bohemian Rhapsody en la cola", "Después sonará", ("spotify", "queue", "add", T)), ("¿qué canción está sonando?", "Suena Paseo, de Estopa"),
    ("pon la canción zzz", "No encuentro"), ("busca Estopa en Spotify", "Buscando", ("spotify", "open", "spotify:search:estopa")),
    ("pon la siguiente canción", "Siguiente", ("tecla", "siguiente")), ("pon el volumen al 20", "20", ("volumen", 20)),
]:
    dice(frase, *espera)
for frase in ("pon una alarma a las ocho", "pon el tema azul", "pon leche en la lista de la compra", "pon la mesa", "pon el modo estudio", "sube la música", "pon un gato"):
    hechos.clear()
    s.respuesta_inmediata(frase, [])
    comprobar(f"«{frase}» no va a Spotify", not [h for h in hechos if h[0] == "spotify"], str(hechos))
hechos.clear()
r = json.loads(s.ejecutar({"function": {"name": "poner_musica", "arguments": '{"busqueda": "estopa", "tipo": "artist"}'}}, [], True))
comprobar("sin música tras leer un texto ajeno", not r["ok"] and not hechos, str(r))

for frase, tema in (("si subí nuevos subs", "nuevos"), ("han subido los subs", "nuevos"), ("tengo suscriptores nuevos", "nuevos"), ("quién se ha suscrito", "quien"),
                    ("cuántas visitas llevo hoy", "hoy"), ("cómo me buscan en youtube", "busquedas"), ("puedo monetizar", "horas"), ("dímelo todo de mi canal", "todo"),
                    ("cuántos suscriptores tiene MrBeast", None), ("dame ideas para ganar subs", None), ("sube el volumen", None), ("he subido una montaña", None),
                    ("he ganado 20 euros", None), ("qué tiempo hace hoy", None)):
    comprobar(f"tema de «{frase}»", s.micanal.tema_de(s.micanal.plano(frase)) == tema, str(s.micanal.tema_de(s.micanal.plano(frase))))


class CanalFalso:
    conectado, subs = True, 73

    def _canal(self):
        return {"nombre": "X", "suscriptores": self.subs, "visitas": 500, "videos": 1, "subidas": "UU"}

    def _tabla(self, *a, **k):
        return [{"day": (datetime.now().date() - timedelta(days=4)).isoformat(), "views": 9, "subscribersGained": 5, "subscribersLost": 1, "estimatedMinutesWatched": 3}]

    def _leer(self, *a, **k):
        return {"items": [{"subscriberSnippet": {"title": "Ana"}, "snippet": {"publishedAt": datetime.now().strftime("%Y-%m-%dT00:30:00Z")}}]}


de_verdad, s.canal = s.canal, CanalFalso()
ayer = (datetime.now(s.conexiones.MADRID).date() - timedelta(days=1)).isoformat()
s.mi_canal.archivo.write_text(json.dumps({"canal": "UU", "dias": {ayer: {k: {"hora": "20:00", "suscriptores": 70, "visitas": 400} for k in ("primera", "ultima")}}}), "utf-8")
dice("si subí nuevos subs hoy", "3 suscriptores nuevos hoy.*73 suscriptores en total.*Ana")
dice("cuántas visitas llevo hoy", "Hoy suma al menos 100 visitas y 3 suscriptores más")
s.canal.subs = 69
dice("he perdido suscriptores hoy", "Ha bajado en 1 hoy")
s.canal = de_verdad

# Apertura: palmadas, canción y música que baja al hablar
elegir_antes, preparar_antes = s.musica.elegir, s.musica.preparar
s.musica.preparar = lambda *a: None
s.musica.elegir = lambda q, *a, **k: ("spotify:track:57bgtoPSgt236HzfBOd8kj", "Thunderstruck, de AC/DC") if "thunder" in q.lower() else None
dice("cambia la canción de las palmadas a Thunderstruck", "Con dos palmadas sonará Thunderstruck")
comprobar("la canción queda guardada", s.apertura.leer(s.ajustes.archivo.parent)["uri"].endswith("Od8kj"))
dice("desactiva las palmadas", "Guardado")
comprobar("palmadas apagadas y canción intacta", (lambda a: not a["palmadas"] and a["voz"] and a["cancion"])(s.apertura.leer(s.ajustes.archivo.parent)))
dice("activa las palmadas", "Guardado")
dice("quita la canción de las palmadas", "ya no sonará nada")
comprobar("sin canción", s.apertura.leer(s.ajustes.archivo.parent)["uri"] == "")
try:
    s.apertura.aplicar(s.ajustes, s.musica, {"cancion": "zzz"})
    comprobar("canción inexistente", False)
except s.ErrorConexion:
    comprobar("canción inexistente", s.apertura.leer(s.ajustes.archivo.parent)["uri"] == "")
comprobar("una dirección falsa no pasa al lanzador", s.apertura.completar({"uri": "C:/x.exe", "cancion": "x"})["uri"] == "")
comprobar("un ajuste estropeado vuelve al normal", s.apertura.completar({"palmadas": "a", "otro": 1}) == s.apertura.NORMAL)
comprobar("el menú no enseña secretos", not re.search(r"clave|token|cifrad", json.dumps(s.ajustes_visibles())))
s.ajustes.datos["ia"] = {"proveedor": "Groq", "url": "https://ejemplo.com", "clave": "SECRETO-DE-PRUEBA"}
comprobar("ni la clave de IA", "SECRETO-DE-PRUEBA" not in json.dumps(s.ajustes_visibles()))
s.ajustes.datos["ia"] = {}
s.musica.elegir, s.musica.preparar = elegir_antes, preparar_antes
r = s.respuesta_inmediata("abre los ajustes de voz", [])
comprobar("ajustes de una sección", getattr(r, "orden", "") == "abrir_ajustes:voz", str(r))

nivel, de_verdad = [0.8], s.equipo.volumen_spotify


def falso(calcular):
    antes, nuevo = nivel[0], calcular(nivel[0])
    nivel[0] = antes if nuevo is None else nuevo
    return [antes]


s.equipo.volumen_spotify = falso
at = s.equipo.Atenuador(s.ajustes.archivo.parent / ".prueba-volumen")
at.bajar(); at.bajar()
comprobar("la música baja una sola vez", abs(nivel[0] - 0.8 * at.PARTE) < 0.01, str(nivel))
s.equipo.Atenuador(at.archivo).subir()
comprobar("vuelve a su volumen aunque se corte el servidor", abs(nivel[0] - 0.8) < 0.01 and not at.archivo.exists(), str(nivel))
at.subir()
at.bajar(); nivel[0] = 0.5; at.subir()
comprobar("respeta el volumen que ponga el usuario", nivel[0] == 0.5, str(nivel))
s.equipo.volumen_spotify = de_verdad

# Móvil: emparejar, permisos y puerta cerrada para lo demás
import http.client  # noqa: E402
import socket as enchufe  # noqa: E402
import ssl  # noqa: E402

m = s.telefono
with enchufe.socket() as hueco:
    hueco.bind(("127.0.0.1", 0))
    m.empezar(hueco.getsockname()[1])
comprobar("sin móviles no se escucha en la red", m.web is None)
codigo = m.nuevo_codigo()
sin_verificar = ssl._create_unverified_context()


def movil(metodo, ruta, cuerpo=None, llave=""):
    c = http.client.HTTPSConnection("127.0.0.1", m.puerto, context=sin_verificar, timeout=10)
    c.request(metodo, ruta, json.dumps(cuerpo) if cuerpo is not None else None, {"Content-Type": "application/json", "Authorization": "Bearer " + llave})
    r = c.getresponse()
    d = r.read().decode("utf-8")
    c.close()
    return r.status, d


def pareja(con, huella=None):
    n = "ab" * 16
    return movil("POST", "/movil/emparejar", {"nonce": n, "nombre": "Mi <b>móvil", "prueba": s.movil.prueba(con, n, huella or m.huella, "movil")})


comprobar("sin llave no se entra", movil("GET", "/movil/estado")[0] == 401 and movil("POST", "/api/chat", {"message": "hola"})[0] == 401)
comprobar("código falso", pareja("AAAAA-AAAAA")[0] == 403)
comprobar("otro certificado (alguien en medio)", pareja(codigo, "0" * 64)[0] == 403)
estado_, texto_ = pareja(codigo.lower())
comprobar("empareja con el código", estado_ == 200, texto_[:80])
llave_ = json.loads(texto_)["llave"]
comprobar("el PC también demuestra el código", json.loads(texto_)["prueba"] == s.movil.prueba(codigo, "ab" * 16, m.huella, "pc"))
comprobar("el código es de un solo uso", pareja(codigo)[0] == 403)
comprobar("la llave no se guarda a la vista", llave_ not in m.archivo.read_text("utf-8") and "<" not in m.moviles[0]["nombre"])
comprobar("con llave da el estado", (lambda r: r[0] == 200 and "panel" in json.loads(r[1]))(movil("GET", "/movil/estado", llave=llave_)))
comprobar("los ajustes y archivos no salen al móvil", all(movil(*x, llave=llave_)[0] == 404 for x in (
    ("GET", "/api/ajustes"), ("POST", "/api/ajustes", {"accion": "movil"}), ("GET", "/.env"), ("GET", "/"), ("GET", "/api/avisos"))))
comprobar("orden desconocida", movil("POST", "/movil/pc", {"accion": "apagar"}, llave_)[0] == 400)
hablar_antes, s.hablar = s.hablar, lambda *a, **k: (b"RIFF", "audio/wav")
r = movil("POST", "/api/chat", {"message": "cuánto es 6 por 7", "escrito": True}, llave_)
s.hablar = hablar_antes
comprobar("conversa por el móvil", r[0] == 200 and "42" in r[1], r[1][:120])
for frase, resto in (("llámame al teléfono Nimbo llámame al teléfono", ""), ("Nimbo llama a mi móvil", ""), ("¿me puedes llamar al móvil?", ""), ("llámame a mi móvil", ""),
                     ("quiero que me llames al móvil en 5 minutos", "en 5 minutos"), ("hazme una llamada", ""), ("Nimbo me puedes llamar", ""), ("me puedes llamar en 5 minutos", "en 5 minutos"), ("puedes llamar a mamá", None), ("llámame por teléfono a las 8 para cenar", "a las 8 para cenar"),
                     ("llama a mamá", None), ("cómo se llama mi canal", None), ("llama al fontanero", None)):
    comprobar(f"entiende «{frase}»", s.telefono and __import__("movil").pide_llamada(frase) == resto, str(__import__("movil").pide_llamada(frase)))
comprobar("«llámame jefe» no es una llamada", s.telefono.responder("llámame jefe") is None)
for frase, espera in (("haz sonar mi móvil", "no está conectado"), ("llámame", "no está conectado")):
    s.vida.movil_visto = -1e9
    dice(frase, espera)
comprobar("si se conecta enseguida, le llama", [a["tipo"] for a in s.vida.para_movil(0)["avisos"]] == ["llamada"])
n_ = len(s.vida.cola)
dice("¿dónde está mi móvil?", "haciendo sonar")
comprobar("solo suena el móvil", s.vida.historia[-1]["tipo"] == "buscar" and len(s.vida.cola) == n_)
dice("Manda al móvil Comprar Pilas AAA", "Enviado a su móvil")
comprobar("la nota va tal cual", s.vida.historia[-1]["texto"] == "Comprar Pilas AAA", s.vida.historia[-1]["texto"])
dice("llámame en 10 minutos para sacar la pizza", r"Le llamaré a las \d\d:\d\d")
a_ = next((a for a in s.tareas.datos["avisos"] if a.get("llamar")), {})
comprobar("guarda la llamada y el motivo", a_.get("texto") == "sacar la pizza", str(a_))
r = json.loads(movil("POST", "/movil/lista", {"accion": "quitar_aviso", "texto": a_["id"]}, llave_)[1])
comprobar("se quita desde el móvil", not any(a["id"] == a_["id"] for a in r["avisos"]))
dice("llámame ahora", "Le llamo ahora mismo")
hablar_antes, s.hablar = s.hablar, lambda *a, **k: (b"RIFF", "audio/wav")
r = movil("GET", f"/movil/voz/{s.vida.historia[-1]['id']}", llave=llave_)
s.hablar = hablar_antes
comprobar("al descolgar, habla", r[0] == 200 and "audio" in r[1] and movil("GET", "/movil/voz/5", llave=llave_)[0] == 400, r[1][:80])
comprobar("la pantalla está cerrada de serie", movil("GET", "/movil/pantalla", llave=llave_)[0] == 400)
s.ajustes._guardar(movil_pantalla=True)
pantalla_antes, s.equipo.pantalla = s.equipo.pantalla, lambda: b"PNG"
comprobar("la pantalla se ve si se permite", movil("GET", "/movil/pantalla", llave=llave_)[0] == 200 and movil("GET", "/movil/pantalla")[0] == 401)
s.equipo.pantalla = pantalla_antes
s.ajustes._guardar(movil_pantalla=False)
comprobar("los avisos piden llave", movil("GET", "/movil/avisos/0")[0] == 401 and movil("GET", "/movil/app")[0] == 401)
desde_ = json.loads(movil("GET", "/movil/avisos/0", llave=llave_)[1])["hasta"]
s.vida.anunciar("recordatorio", "Le recuerdo: probar el móvil.", urgente=True)
s.vida.anunciar("aviso", "Otro.")
r = json.loads(movil("GET", f"/movil/avisos/{desde_}", llave=llave_)[1])
comprobar("los avisos llegan al móvil", [a["texto"] for a in r["avisos"]] == ["Le recuerdo: probar el móvil.", "Otro."], str(r))
comprobar("y no se repiten", s.vida.para_movil(r["hasta"], 0.1)["avisos"] == [])
comprobar("el PC también los tiene", len([a for a in s.vida.esperar(0.1) if a["texto"] == "Otro."]) == 1)
r = json.loads(movil("POST", "/movil/lista", {"accion": "anadir", "lista": "compra", "texto": "Pilas AAA"}, llave_)[1])
comprobar("apunta en la lista desde el móvil", "Pilas AAA" in r["listas"]["compra"], str(r["listas"]))
r = json.loads(movil("POST", "/movil/lista", {"accion": "quitar", "lista": "compra", "texto": "Pilas AAA"}, llave_)[1])
comprobar("y lo tacha", "Pilas AAA" not in r["listas"].get("compra", []))
comprobar("tachar lo que no está", movil("POST", "/movil/lista", {"accion": "quitar", "lista": "compra", "texto": "zzz"}, llave_)[0] == 400)
m.nuevo_codigo()
for _ in range(5):
    pareja("BBBBB-BBBBB")
comprobar("cinco fallos anulan el código", m.quedan == 0 and pareja(m.codigo or "X")[0] == 403)
m.quitar(m.moviles[0]["id"])
m.codigo = None
m.cerrar()
comprobar("un móvil quitado ya no entra", m.conocido("Bearer " + llave_) is None)

# Idiomas
import idiomas  # noqa: E402
filas_ = list(idiomas._filas("idiomas.tsv"))
comprobar("cada texto tiene sus seis idiomas", not [f[0] for f in filas_ if len(f) != 6 or not all(f)], str([f[0] for f in filas_ if len(f) != 6]))
comprobar("ningún texto repetido", len({f[0] for f in filas_}) == len(filas_))
comprobar("los huecos coinciden", not [x for f in filas_ for x in f[1:] if len(re.findall(r"\{\}|\{\{\d\}\}", x)) != f[0].count("{}")])
for ingles, espanol in (("set a timer for ten minutes", "temporizador"), ("add milk to the shopping list", "compra"), ("what's the weather tomorrow", "tiempo"), ("what time is it", "hora"),
                        ("remind me to call mum in 20 minutes", "recu"), ("turn the volume up", "volumen"), ("play queen on spotify", "queen")):
    comprobar(f"entiende «{ingles}»", espanol in (idiomas.a_espanol(ingles, "en") or "").lower(), str(idiomas.a_espanol(ingles, "en")))
comprobar("una charla no es una orden", not idiomas.a_espanol("tell me about the history of rome", "en"))
for idioma_ in idiomas.OTROS:
    comprobar(f"traduce al {idioma_}", idiomas.traducir("Todos los sistemas están en línea.", idioma_)[1])
comprobar("el español no se toca", idiomas.traducir("Todos los sistemas están en línea.", "es")[0] == "Todos los sistemas están en línea.")

print(f"{total - len(fallos)} de {total} pruebas bien.")
for f in fallos:
    print(" MAL", f)
sys.stdout.flush()
os._exit(bool(fallos))
