"""Respuestas al instante sin modelo: cálculos, medidas, monedas, cuentas atrás, azar y registros personales."""
import ast
import json
import math
import operator
import random
import re
import time
from datetime import datetime, timedelta

from conexiones import MADRID, ErrorConexion, _recordado, descargar
from tareas import MESES, a_cifras, cuando, decir_duracion, plano

_OPERACIONES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}


def calcular(expresion):
    """Evalúa solo números y operaciones: nunca ejecuta código."""
    def valor(n):
        if isinstance(n, ast.Expression):
            return valor(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            a, b = valor(n.left), valor(n.right)
            if abs(b) > 100 or abs(a) > 1e6:
                raise OverflowError
            return a ** b
        if isinstance(n, ast.BinOp) and type(n.op) in _OPERACIONES:
            return _OPERACIONES[type(n.op)](valor(n.left), valor(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPERACIONES:
            return _OPERACIONES[type(n.op)](valor(n.operand))
        raise ValueError
    if len(expresion) > 120:
        raise ValueError
    return valor(ast.parse(expresion, mode="eval"))


def decir_numero(x):
    if isinstance(x, complex) or not math.isfinite(x):
        raise ValueError
    if abs(x) >= 1e15:
        return "un número enorme, de " + str(len(str(int(abs(x))))) + " cifras"
    x = round(x, 2 if abs(x) >= 1 else 4)
    return (str(int(x)) if x == int(x) else f"{x:f}".rstrip("0").replace(".", " coma ")).replace("-", "menos ")


def _cuenta(t):
    t = re.sub(r"^(?:(?:dime|calcula|calculame|cuanto (?:es|son|da|hace|seria)|cuantas? son|resultado de|cual es el resultado de|haz la cuenta de)\b\s*)+", "", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", re.sub(r"(\d) coma (\d)", r"\1.\2", t)).replace("€", "").strip()
    t = re.sub(r"\bel (?=\d)|\b(?:euros?|la|el)\b", " ", t)
    if m := re.fullmatch(r"\s*([\d.]+) ?(?:por ciento|%) de ([\d.]+)\s*", t):
        return float(m[1]) * float(m[2]) / 100
    if m := re.fullmatch(r"\s*raiz (cuadrada|cubica) de ([\d.]+)\s*", t):
        return float(m[2]) ** (0.5 if m[1] == "cuadrada" else 1 / 3)
    if m := re.fullmatch(r"\s*([\d.]+) (?:menos|mas) ([\d.]+) ?(?:por ciento|%)\s*", t):
        return float(m[1]) * (1 + (1 if " mas " in t else -1) * float(m[2]) / 100)
    if m := re.fullmatch(r"\s*(?:la )?mitad de ([\d.]+)\s*", t):
        return float(m[1]) / 2
    if m := re.fullmatch(r"\s*(doble|triple) de ([\d.]+)\s*", t):
        return float(m[2]) * (2 if m[1] == "doble" else 3)
    for de, a in ((r"\bal cuadrado\b", "**2"), (r"\bal cubo\b", "**3"), (r"\belevado a(?: la)?\b", "**"), (r"\b(?:multiplicado )?por\b|(?<=\d) ?x ?(?=\d)", "*"),
                  (r"\b(?:dividido|dividido por|dividido entre|entre)\b(?: \*)?", "/"), (r"\bmas\b", "+"), (r"\bmenos\b", "-")):
        t = re.sub(de, a, t)
    t = t.replace("/ /", "/").replace("/ *", "/")
    if not re.fullmatch(r"[\d.\s()+*/-]+", t) or not re.search(r"\d\s*(?:[+*/-]|\*\*)", t):
        return None
    return calcular(re.sub(r"\b0+(?=\d)", "", t.strip()))


# factor hasta la unidad base de cada familia
_MEDIDAS = {}
for familia, base in {
    "largo": {"kilometro km": 1000, "metro": 1, "centimetro cm": .01, "milimetro mm": .001, "milla": 1609.344, "pie pies": .3048, "pulgada": .0254, "yarda": .9144},
    "peso": {"kilo kilogramo kg": 1000, "gramo": 1, "libra": 453.592, "onza": 28.3495, "tonelada": 1e6},
    "volumen": {"litro": 1, "mililitro ml": .001, "galon galones": 3.78541, "taza": .24, "cucharada": .015, "cucharadita": .005},
    "tiempo": {"segundo": 1, "minuto": 60, "hora": 3600, "dia": 86400, "semana": 604800, "año": 31557600},
    "datos": {"mega megabyte mb": 1, "giga gigabyte gb": 1024, "tera terabyte tb": 1048576, "kilobyte kb": 1 / 1024},
}.items():
    for nombres, factor in base.items():
        for i, n in enumerate(nombres.split()):
            _MEDIDAS[n] = _MEDIDAS[n + "s"] = (familia, factor, nombres.split()[0])
_MONEDAS = {"euro": "EUR", "dolar": "USD", "libra esterlina": "GBP", "peso mexicano": "MXN", "yen": "JPY", "franco suizo": "CHF", "real brasileño": "BRL",
            "yuan": "CNY", "corona sueca": "SEK", "corona noruega": "NOK", "dolar canadiense": "CAD", "dolar australiano": "AUD", "zloty": "PLN", "lira turca": "TRY"}


def _moneda(t):
    t = t.strip()
    for n, c in _MONEDAS.items():
        if t in (n, n + "s", n + "es") or plano(t) == re.sub(r"(\w+) (\w+)", r"\1s \2s", n):
            return n, c
    return ("libra esterlina", "GBP") if t in ("libra", "libras") else None


def _convertir(t):
    m = re.search(r"(?:cuant[oa]s? (?P<a>[a-zñ ]+?) (?:son|hay en|tiene[n]?|equivalen a|es) )?(?P<n>\d+(?:[.,]\d+)?|un|una)? ?(?P<de>[a-zñ ]+?)(?: (?:en|a|son cuant[oa]s) (?P<b>[a-zñ ]+?)(?: son)?)?$", t)
    if not m or not (m["a"] or m["b"]) or not (m["n"] or m["a"]):
        return None
    n = 1.0 if m["n"] in (None, "un", "una") else float(m["n"].replace(",", "."))
    de, a = m["de"].strip(), (m["a"] or m["b"]).strip()
    if (g := (de.replace("grados ", ""), a.replace("grados ", ""))) and set(g) <= {"fahrenheit", "celsius", "centigrados"} and len(set(g)) == 2:
        r = (n - 32) * 5 / 9 if g[0] == "fahrenheit" else n * 9 / 5 + 32
        return f"{decir_numero(round(r, 1))} grados {'centígrados' if g[0] == 'fahrenheit' else 'Fahrenheit'}."
    if de in _MEDIDAS and a in _MEDIDAS and _MEDIDAS[de][0] == _MEDIDAS[a][0]:
        return f"{decir_numero(n * _MEDIDAS[de][1] / _MEDIDAS[a][1])} {re.sub(r'^(kil|cent|mil)(o|i)metr', lambda m: {'kil': 'kilómetr', 'cent': 'centímetr', 'mil': 'milímetr'}[m[1]], a)}."
    if (x := _moneda(de)) and (y := _moneda(a)) and x[1] != y[1] and ("libra" not in de or a not in _MEDIDAS):
        r = _recordado(("moneda", x[1], y[1]), 21600, lambda: json.loads(descargar(
            f"https://api.frankfurter.dev/v1/latest?base={x[1]}&symbols={y[1]}"))["rates"][y[1]])
        return f"{decir_numero(round(n * r, 2))} {a.replace('dolar', 'dólar')}, según el Banco Central Europeo."
    return None


FIESTAS = {"navidad": (12, 25), "nochebuena": (12, 24), "nochevieja": (12, 31), "año nuevo": (1, 1), "reyes": (1, 6), "san valentin": (2, 14),
           "halloween": (10, 31), "el verano": (6, 21), "verano": (6, 21), "fin de año": (12, 31), "el dia de la madre": None}
CHISTES = ("¿Qué le dice un bit al otro? Nos vemos en el bus.", "Hay diez tipos de personas: las que entienden binario y las que no.",
           "¿Por qué los programadores confunden Halloween con Navidad? Porque 31 octal es 25 decimal.",
           "He intentado contarle un chiste sobre UDP, pero no sé si le ha llegado.", "¿Cuál es el animal más antiguo? La cebra, porque está en blanco y negro.",
           "Le pedí un deseo a la Wi-Fi, y se perdió la conexión.", "¿Qué hace una abeja en el gimnasio? Zumba.",
           "Mi rutina de ejercicio consiste en mover partículas alrededor de una esfera. Agotador.",
           "¿Cómo se despiden los químicos? Ácido un placer.", "Tengo un chiste sobre recursión, pero primero debo contarle un chiste sobre recursión.")


def _ramos(año):
    """Domingo de Ramos: una semana antes de Pascua (algoritmo gregoriano anónimo)."""
    a, b, c = año % 19, año // 100, año % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    x = h + l - 7 * m + 114
    return datetime(año, x // 31, x % 31 + 1).date() - timedelta(7)


class Utiles:
    def __init__(self, tareas):
        self.tareas = tareas
        self.cronometro = None
        self.contados = []
        self.resultado = (0.0, -999.0)      # última cuenta, para «y entre 4»
        self.mano = [-999.0, 0, 0]          # piedra, papel o tijera: hasta cuándo se espera, y marcador

    # ----- Registros personales, guardados junto a las tareas -----

    def _registro(self, nombre):
        return self.tareas.datos.get(nombre) or ({} if nombre == "cumples" else [])

    def _apuntar(self, nombre, dato):
        actual = self._registro(nombre)
        self.tareas._cambiar(**{nombre: {**actual, **dato} if isinstance(actual, dict) else (actual + [dato])[-5000:]})

    def _apuntar_valor(self, nombre, valor):
        self.tareas._cambiar(**{nombre: valor})

    def cumples_de(self, dia):
        # Quien nació un 29 de febrero lo celebra el 28 los años normales
        bisiesto = (dia + timedelta(1)).month == 2
        return [n for n, (m, d) in self._registro("cumples").items()
                if (m, d) == (dia.month, dia.day) or (m, d) == (2, 29) and (dia.month, dia.day) == (2, 28) and not bisiesto]

    def _presupuesto(self, ahora):
        tope = self.tareas.datos.get("presupuesto") or 0
        if not tope:
            return ""
        queda = round(tope - sum(g["euros"] for g in self._registro("gastos") if g["dia"][:7] == ahora.date().isoformat()[:7]), 2)
        dias = ((ahora.date().replace(day=28) + timedelta(4)).replace(day=1) - ahora.date()).days
        if queda <= 0:
            return "Ha gastado justo su presupuesto." if not queda else f"Se ha pasado {decir_numero(-queda)} euros del presupuesto."
        return f"Le quedan {decir_numero(queda)} euros del presupuesto" + (f", unos {decir_numero(int(queda / dias))} al día." if dias > 1 and queda >= dias else ".")

    # ----- Exámenes y entregas -----

    def examenes(self, ahora):
        return sorted((x for x in self._registro("examenes") if x["dia"] >= ahora.date().isoformat()), key=lambda x: x["dia"])

    def _escuela(self, mensaje, t, ahora):
        cosa = r"(examen|control|parcial|entrega|trabajo|exposicion|deberes|practica)"
        dentro = lambda x: "es hoy" if not (n := (datetime.fromisoformat(x["dia"]).date() - ahora.date()).days) else "es mañana" if n == 1 else f"faltan {n} días"
        fecha = lambda x: (f := datetime.fromisoformat(x["dia"])) and f"el {('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')[f.weekday()]} {f.day} de {MESES[f.month - 1]}"
        proximos = self.examenes(ahora)
        if re.fullmatch(r"(?:que(?: tengo de)?|cuales|cuantos|dime (?:los|mis)|tengo|cuando (?:son|tengo)|mis|hay)(?: son)?(?: (?:los|mis|algun))? ?(?:proximos? )?(?:examen(?:es)?|entregas?|trabajos|controles)(?: (?:tengo|hay|pendientes|proximos?))*(?: (?:esta semana|este mes))?|cuando (?:es|tengo) (?:el|mi) proximo examen", t):
            if not proximos:
                return {"texto": "No tiene ningún examen ni entrega apuntados."}
            return {"texto": " ".join(f"{x['que']}, {fecha(x)}: {dentro(x)}." for x in proximos[:3]),
                    "panel": {"titulo": "Exámenes y entregas", "filas": [{"titulo": x["que"], "detalle": f"{fecha(x)} · {dentro(x)}"} for x in proximos]}, "seguir": "cuando es el examen de {}"}
        if m := re.fullmatch(rf"(?:cuando (?:es|tengo)|cuant[oa]s? (?:dias |tiempo )?(?:falta|faltan|queda|quedan) para|que dia (?:es|tengo)) (?:el |la |mi |los )?({cosa}(?: .+)?)", t):
            claves = {x for x in re.split(r"\W+", m[1]) if len(x) > 2}
            hallado = max(proximos, key=lambda x: len(claves & set(re.split(r"\W+", plano(x["que"])))), default=None)
            if not hallado or not (claves - {m[2]} or claves) & set(re.split(r"\W+", plano(hallado["que"]))):
                return {"texto": "No lo tengo apuntado."}
            return {"texto": f"{hallado['que']} es {fecha(hallado)}: {dentro(hallado)}.", "seguir": f"cuando es el {m[2]} de {{}}"}
        if m := re.fullmatch(rf"(?:quita|borra|cancela|elimina|ya he (?:hecho|entregado)|he (?:hecho|entregado)) (?:el |la |mi )?({cosa}(?: .+)?)", t):
            claves = {x for x in re.split(r"\W+", m[1]) if len(x) > 2} - {m[2]}
            fuera = [x for x in proximos if claves <= set(re.split(r"\W+", plano(x["que"]))) and m[2] in plano(x["que"])]
            if len(fuera) != 1:
                return None if not fuera else {"texto": "¿Cuál de ellos? " + " ".join(x["que"] + "." for x in fuera[:4])}
            self.tareas._cambiar(examenes=[x for x in self._registro("examenes") if x != fuera[0]])
            return {"texto": "Quitado."}
        if m := re.match(rf"(?:tengo|apunta(?:me)?|añade|recuerda(?:me)?|anota)(?: que)?(?: tengo)?(?: que (?:entregar|hacer))? (?:un |una |el |la |los |mi )?(?={cosa}\b)", t):
            f, _, resto = cuando(mensaje[m.end():], ahora)
            if m[1] in ("trabajo", "control", "practica", "deberes") and not re.search(r"\bentregar?\b|\b(?:trabajo|control|practica|deberes) (?:de|sobre)\b", t):
                return None     # «tengo trabajo el lunes» o «un control parental» no son de clase
            if not f and (len(t.split()) > 8 or m[1] == "trabajo"):
                return None
            if not f:
                return {"texto": "¿Qué día? Dígalo todo junto, por ejemplo: tengo un examen de historia el jueves."}
            que = re.sub(r"\s+(?:el|la|a|para|de|en|que|es)$", "", resto.strip(), flags=re.I)[:80]
            nuevo = {"que": que[:1].upper() + que[1:], "dia": f.date().isoformat()}
            if nuevo not in self._registro("examenes"):
                self._apuntar("examenes", nuevo)
            return {"texto": f"Apuntado para {fecha(nuevo)}: {dentro(nuevo)}. Se lo recordaré la víspera."}
        return None

    def _semana(self, t, ahora):
        if not re.fullmatch(r"(?:como (?:ha ido|va|fue)|resumen de|resume|hazme (?:un )?resumen de|cuentame)(?: toda)? (?:mi|la|esta) semana", t):
            return None
        desde, voz, filas = (ahora.date() - timedelta(6)).isoformat(), [], []
        if gasto := sum(x["euros"] for x in self._registro("gastos") if x["dia"] >= desde):
            voz.append(f"Ha gastado {decir_numero(round(gasto, 2))} euros.")
            filas.append({"titulo": f"{gasto:.2f} €".replace(".", ","), "detalle": "Gastos de los últimos siete días"})
        for que, unidad in (("agua", "vasos de agua"), ("deporte", "minutos de deporte"), ("sueño", "horas de sueño")):
            if n := sum(h["n"] for h in self._registro("habitos") if h["dia"] >= desde and h["que"] == que):
                filas.append({"titulo": f"{decir_numero(round(n, 1)).replace(' coma ', ',')} {unidad}", "detalle": "En siete días"})
                voz.append(f"{decir_numero(round(n, 1))} {unidad}.")
        if n := len(self.tareas.datos["listas"].get("tareas", [])):
            voz.append(f"Le {'queda una tarea' if n == 1 else f'quedan {n} tareas'}.")
        for x in self.examenes(ahora)[:3]:
            filas.append({"titulo": x["que"], "detalle": x["dia"]})
        if p := self.examenes(ahora):
            voz.append(f"Lo próximo es {p[0]['que']}, en {(datetime.fromisoformat(p[0]['dia']).date() - ahora.date()).days} días.")
        return {"texto": "Su semana. " + " ".join(voz) if voz else "Aún no tengo datos de su semana. Dígame sus gastos, el agua que bebe o el deporte que hace.",
                **({"panel": {"titulo": "Su semana", "filas": filas}} if filas else {})}

    def _gastos(self, t, ahora):
        m = re.fullmatch(r"(?:he gastado|me he gastado|gaste|apunta(?:me)?(?: un)?(?: gasto(?: de)?)?|gasto(?: de)?) (\d+(?:[.,]\d{1,2})?|\d+ con \d{1,2})(?: ?(?:€|euros?)|(?<= con \d\d))(?: con (\d{1,2}))?(?: (?:en|de|para|por) (.+))?", t)
        if m:
            importe = float(m[1].replace(",", ".").replace(" con ", ".")) + (int(m[2]) / 100 if m[2] else 0)
            self._apuntar("gastos", {"dia": ahora.date().isoformat(), "euros": round(importe, 2), "en": (m[3] or "otros")[:60]})
            total = sum(g["euros"] for g in self._registro("gastos") if g["dia"][:7] == ahora.date().isoformat()[:7])
            return {"texto": f"Apuntado. Este mes lleva {decir_numero(round(total, 2))} euros. {self._presupuesto(ahora)}".strip()}
        if m := re.fullmatch(r"(?:(?:pon(?:me)?|quiero|crea) (?:un )?|mi |tengo (?:un )?)?presupuesto (?:mensual )?(?:es )?(?:de )?(\d+) ?(?:€|euros?)(?: (?:al|para el|este|cada) mes)?", t):
            self._apuntar_valor("presupuesto", int(m[1]))
            return {"texto": f"De acuerdo, {m[1]} euros al mes. {self._presupuesto(ahora)}"}
        if re.fullmatch(r"(?:quita|borra|olvida)(?: el| mi)? presupuesto", t):
            self._apuntar_valor("presupuesto", 0)
            return {"texto": "Presupuesto quitado."}
        if re.fullmatch(r"(?:cuanto (?:me queda|dinero me queda|puedo gastar|queda)|como (?:voy|va))(?: todavia| aun)?(?: (?:de|del|con el|con mi|el|mi))?(?: (?:presupuesto|dinero))?(?: (?:para )?este mes)?", t) and ("presupuesto" in t or "gastar" in t or "dinero" in t):
            return {"texto": self._presupuesto(ahora) or "No me ha dicho su presupuesto. Diga, por ejemplo: mi presupuesto es de 100 euros."}
        if m := re.search(r"\bcuanto (?:he gastado|llevo gastado|gasto|gaste|me he gastado)\b(.*)$", t):
            hoy = ahora.date()
            mes, semana = hoy.replace(day=1), hoy - timedelta(hoy.weekday())
            pasado = re.search(r"\bpasad[oa]\b|\banterior\b", t)
            desde, hasta, cuando = (hoy, hoy, "hoy") if "hoy" in t else (hoy - timedelta(1), hoy - timedelta(1), "ayer") if re.search(r"\bayer\b", t) \
                else (semana - timedelta(7), semana - timedelta(1), "la semana pasada") if "semana" in t and pasado else (semana, hoy, "esta semana") if "semana" in t \
                else (hoy.replace(year=hoy.year - 1, month=1, day=1), hoy.replace(month=1, day=1) - timedelta(1), "el año pasado") if "año" in t and pasado \
                else (hoy.replace(month=1, day=1), hoy, "este año") if "año" in t \
                else ((mes - timedelta(1)).replace(day=1), mes - timedelta(1), "el mes pasado") if pasado else (mes, hoy, "este mes")
            resto = re.sub(r"\b(?:en (?:lo que va de )?)?(?:el |la |esta |este |todo el |toda la )?(?:semana|mes|año)(?: (?:pasad[oa]|anterior|actual))?\b|\b(?:hoy|ayer|en total|hasta ahora)\b", " ", m[1])
            que = re.sub(r"^(?:el|la|los|las|mi|mis) ", "", (re.search(r"\b(?:en|de|para) (.+)$", resto.strip()) or ("", ""))[1].strip())
            g = [x for x in self._registro("gastos") if desde.isoformat() <= x["dia"] <= hasta.isoformat() and (not que or que in plano(x["en"]))]
            if not g:
                return {"texto": f"No tengo gastos apuntados {'en ' + que + ' ' if que else ''}{cuando}."}
            por = {}
            for x in g:
                por[x["en"]] = por.get(x["en"], 0) + x["euros"]
            orden = sorted(por.items(), key=lambda x: -x[1])
            return {"texto": f"{cuando.capitalize()} ha gastado {decir_numero(round(sum(por.values()), 2))} euros"
                             + (f" en {que}." if que else f", sobre todo en {orden[0][0]}." if len(orden) > 1 else "."),
                    "panel": {"titulo": "Gastos · " + cuando, "filas": [{"titulo": f"{k[0].upper() + k[1:]} · {v:.2f} €".replace(".", ","), "peso": v} for k, v in orden]}}
        return None

    def _habitos(self, t, ahora):
        hoy = ahora.date().isoformat()
        casos = (("agua", r"(?:he bebido|me he bebido|he tomado|apunta)(?: (\d+|un|una))? (?:(?:vasos?|botellas?)(?: de agua)?|agua)", "vasos de agua"),
                 ("deporte", r"(?:he hecho|he entrenado|hice|apunta)(?: (\d+) (?:minutos?|horas?)(?: de)?)?(?: ?(?:deporte|ejercicio|gimnasio))?", "minutos de deporte"),
                 ("sueño", r"he dormido (\d+(?:[.,]\d)?)(?: horas?)?(?: y media)?", "horas de sueño"))
        for nombre, patron, unidad in casos:
            m = re.fullmatch(patron, t)
            if m and (nombre != "deporte" or re.search(r"deporte|ejercicio|gimnasio|entrenado", t)):
                n = float(m[1].replace(",", ".")) if m[1] and m[1][0].isdigit() else 1 if nombre == "agua" else 30
                n = n * 60 if nombre == "deporte" and "hora" in t else n + 0.5 if "y media" in t else n
                self._apuntar("habitos", {"dia": hoy, "que": nombre, "n": n})
                suma = sum(h["n"] for h in self._registro("habitos") if h["dia"] == hoy and h["que"] == nombre)
                return {"texto": f"Apuntado. Hoy lleva {'un vaso de agua' if suma == 1 and nombre == 'agua' else decir_numero(suma) + ' ' + unidad}." if nombre != "sueño" else "Apuntado."}
        if m := re.fullmatch(r"cuant[oa]s? (agua|vasos(?: de agua)?|deporte|ejercicio) (?:he (?:bebido|tomado|hecho)|llevo)(?: hoy)?", t):
            nombre, unidad = ("agua", "vasos de agua") if m[1][0] in "av" else ("deporte", "minutos de deporte")
            suma = sum(h["n"] for h in self._registro("habitos") if h["dia"] == hoy and h["que"] == nombre)
            return {"texto": f"Hoy lleva {'un vaso de agua' if suma == 1 and nombre == 'agua' else decir_numero(suma) + ' ' + unidad}." if suma else f"Hoy no me ha dicho nada de {nombre}."}
        if re.search(r"\b(?:como van|mis|dime|que tal) (?:mis )?habitos\b|\bcuant[oa] (?:agua|deporte|he dormido|he entrenado)\b", t):
            semana = (ahora.date() - timedelta(6)).isoformat()
            voz, filas = [], []
            for nombre, _, unidad in casos:
                r = [h for h in self._registro("habitos") if h["dia"] >= semana and h["que"] == nombre]
                if r:
                    dias = len({h["dia"] for h in r})
                    voz.append(f"{decir_numero(round(sum(h['n'] for h in r) / dias, 1))} {unidad} de media")
                    filas.append({"titulo": nombre.capitalize(), "detalle": f"{voz[-1]} · {dias} de 7 días"})
            return {"texto": "En los últimos siete días: " + "; ".join(voz) + "." if voz else "Aún no tengo hábitos apuntados. Diga, por ejemplo, «he bebido un vaso de agua».",
                    **({"panel": {"titulo": "Hábitos", "filas": filas}} if voz else {})}
        return None

    def _diario(self, mensaje, t, ahora):
        if m := re.match(r"(?:apunta|escribe|anota|añade)(?:me)? (?:en|a) (?:mi |el )?diario(?: que)?[:,]? (.+)$", t):
            self._apuntar("diario", {"dia": ahora.isoformat(timespec="minutes"), "texto": mensaje[len(mensaje) - len(m[1]):][:1000]})
            return {"texto": "Guardado en su diario.", "privado": True, "dictado": True}
        if re.fullmatch(r"(?:lee|leeme|abre|dime|que pone en|enseñame) (?:mi |el )?diario(?: de (?:hoy|ayer))?|que (?:escribi|puse|apunte)(?: hoy| ayer)? en (?:mi |el )?diario(?: hoy| ayer)?", t):
            dia = (ahora - timedelta(1 if "ayer" in t else 0)).date().isoformat() if re.search("hoy|ayer", t) else ""
            e = [x for x in self._registro("diario") if x["dia"].startswith(dia)][-5:]
            return {"texto": " ".join(x["texto"].rstrip(".") + "." for x in e[-2:]) or "No hay nada apuntado.", "privado": True,
                    **({"panel": {"titulo": "Diario", "filas": [{"titulo": x["texto"], "detalle": x["dia"].replace("T", " ")} for x in reversed(e)]}} if e else {})}
        return None

    def _fechas(self, mensaje, t, ahora):
        if re.fullmatch(r"(?:cuando (?:es|cae|empieza)|cuant[oa]s? (?:dias |tiempo )?(?:falta|faltan|queda|quedan) para|que dia (?:es|cae|empieza)) (?:las vacaciones de |la )?semana santa(?: este año)?", t):
            f = next(x for x in (_ramos(ahora.year), _ramos(ahora.year + 1)) if x >= ahora.date())
            n = (f - ahora.date()).days
            return {"texto": f"El Domingo de Ramos es el {f.day} de {MESES[f.month - 1]}" + (f": faltan {n} días." if n > 1 else ", mañana." if n else ", hoy.")}
        semana = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
        completa = lambda f: f"{semana[f.weekday()]}, {f.day} de {MESES[f.month - 1]}" + (f" de {f.year}" if f.year != ahora.year else "")
        if m := re.fullmatch(r"(?:dime )?(?:(?:en )?que (?:dia|fecha) (?:es|sera|fue|era|cae)|que (?:dia|fecha)) (pasado mañana|mañana|ayer|anteayer|antes de ayer)", t):
            n = {"mañana": 1, "pasado mañana": 2, "ayer": -1}.get(m[1], -2)
            return {"texto": f"{completa(ahora.date() + timedelta(n)).capitalize()}."}
        if m := re.fullmatch(r"(?:en )?que (?:dia|fecha) (?:es|sera|fue|era|cae|estaremos) (?:(?:dentro de|en) (\d{1,4}) (dia|semana)s?|hace (\d{1,4}) (dia|semana)s?)", t):
            n = int(m[1] or m[3]) * (7 if (m[2] or m[4]) == "semana" else 1) * (1 if m[1] else -1)
            return {"texto": f"{completa(ahora.date() + timedelta(n)).capitalize()}."}
        if re.fullmatch(r"(?:en )?que año (?:es|estamos)(?: ahora)?", t):
            return {"texto": f"{ahora.year}."}
        if re.fullmatch(r"(?:en )?que mes (?:es|estamos)(?: ahora)?", t):
            return {"texto": f"{MESES[ahora.month - 1].capitalize()}."}
        if re.fullmatch(r"(?:en )?que (?:numero de )?semana (?:es|estamos)(?: del año)?", t):
            return {"texto": f"En la semana {ahora.isocalendar()[1]} del año."}
        if re.fullmatch(r"(?:en )?que estacion (?:del año )?(?:es|estamos)|(?:estamos en|es) (?:verano|invierno|otoño|primavera)(?: ya)?", t):
            d = (ahora.month, ahora.day)
            es = "invierno" if d >= (12, 21) or d < (3, 20) else "primavera" if d < (6, 21) else "verano" if d < (9, 23) else "otoño"
            return {"texto": f"Estamos en {es}."}
        if re.fullmatch(r"cuant[oa]s? (?:dias )?(?:queda|quedan|falta|faltan) (?:de|del|para (?:que )?(?:acabar?|acabe|terminar?|termine)(?: el)?) año", t):
            n = (ahora.date().replace(month=12, day=31) - ahora.date()).days
            return {"texto": f"Quedan {n} días, sin contar hoy." if n > 1 else "Queda un día." if n else "Es el último día del año."}
        if m := re.fullmatch(r"cuant[oa]s? (?:dias )?(?:queda|quedan|falta|faltan) para (?:el )?(lunes|martes|miercoles|jueves|viernes|sabado|domingo|fin de semana|finde)", t):
            meta = {"fin de semana": 5, "finde": 5}.get(m[1]) or [plano(x) for x in semana].index(m[1])
            n = (meta - ahora.weekday()) % 7
            if m[1].startswith("fin") and ahora.weekday() > 4:
                return {"texto": "Ya es fin de semana. Disfrute."}
            return {"texto": "Es hoy." if not n else "Es mañana." if n == 1 else f"Faltan {n} días."}
        if m := re.fullmatch(rf"cuantos dias tiene ({'|'.join(MESES)}|este mes)(?: (?:de |del |en )?(\d{{4}}))?", t):
            mes, año = ahora.month if m[1] == "este mes" else MESES.index(m[1]) + 1, int(m[2] or ahora.year)
            n = 31 - ((mes - 1) % 7 % 2) if mes != 2 else 28 + (año % 4 == 0 and (año % 100 != 0 or año % 400 == 0))
            return {"texto": f"{n} días" + (f", este año. Los bisiestos, 29." if mes == 2 and n == 28 and not m[2] else ".")}
        fecha = rf"(?:el )?(?:dia )?(\d{{1,2}}) de ({'|'.join(MESES)})"
        if m := re.fullmatch(rf"(?:apunta que |recuerda que |guarda que )?(?:el )?cumpleaños de (?:mi )?(.+?) es {fecha}|(?:mi)()() ?cumpleaños es {fecha}|(.+?) cumple(?: años)? {fecha}", t):
            nombre, d, mes = next(((g[0] or "usted", g[1], g[2]) for g in ((m[1], m[2], m[3]), (None, m[6], m[7]), (m[8], m[9], m[10])) if g[1]), (None,) * 3)
            if nombre:
                try:
                    datetime(2024, MESES.index(mes) + 1, int(d))
                except ValueError:
                    return {"texto": "Esa fecha no existe."}
                i = t.find(nombre)
                self._apuntar("cumples", {(mensaje[i:i + len(nombre)] if i >= 0 else nombre): [MESES.index(mes) + 1, int(d)]})
                return {"texto": "Guardado. Le avisaré ese día."}
        if m := re.search(r"\bcuando (?:es el cumpleaños de|cumple(?: años)?) (?:mi )?(.+)$|\bcuando es mi (cumpleaños)$", t):
            quien = "usted" if m[2] else m[1]
            for n, (mes, d) in self._registro("cumples").items():
                if plano(n) == quien:
                    return {"texto": f"El {d} de {MESES[mes - 1]}. {self._faltan(mes, d, ahora)}"}
        if m := re.search(rf"\bcuant[oa]s? (?:dias |tiempo )?(?:falta|faltan|queda|quedan) para (?:que sea |que llegue |el |la |mi )?(?:({'|'.join(k for k, v in FIESTAS.items() if v)})|{fecha}|(cumpleaños)(?: de (.+))?)$", t):
            if m[1]:
                return {"texto": self._faltan(*FIESTAS[m[1]], ahora)}
            if m[2]:
                return {"texto": self._faltan(MESES.index(m[3]) + 1, int(m[2]), ahora)}
            for n, (mes, d) in self._registro("cumples").items():
                if plano(n) == (m[5] or "usted"):
                    return {"texto": self._faltan(mes, d, ahora)}
            return {"texto": "No tengo guardada esa fecha."}
        if m := re.fullmatch(r"que dia (?:de la semana )?(?:cae|es) (?:el |la )?(.+?)(?: este año)?", t):
            if f := FIESTAS.get(m[1]):
                t = f"que dia cae el {f[1]} de {MESES[f[0] - 1]} de {ahora.year + ((f[0], f[1]) < (ahora.month, ahora.day))}"
        if m := re.fullmatch(rf"que dia (?:de la semana )?(?:cae|es|sera|fue) (?:el )?{fecha}(?: (?:de|del) (\d{{4}}))?", t):
            try:
                f = datetime(int(m[3] or ahora.year), MESES.index(m[2]) + 1, int(m[1]))
            except ValueError:
                return {"texto": "Esa fecha no existe."}
            return {"texto": f"Cae en {('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')[f.weekday()]}."}
        return None

    @staticmethod
    def _faltan(mes, d, ahora):
        for año in range(ahora.year, ahora.year + 9):   # el 29 de febrero no llega todos los años
            try:
                f = datetime(año, mes, d).date()
            except ValueError:
                continue
            if f >= ahora.date():
                break
        else:
            return "Esa fecha no existe."
        n = (f - ahora.date()).days
        return "Es hoy." if not n else "Es mañana." if n == 1 else f"Faltan {n} días."

    def responder(self, mensaje):
        mensaje = re.sub(r"^\W*(?:(?:oye|hola|nimbo|por favor)\b[\s,]*)+", "", mensaje, flags=re.I).strip()
        if "diario" not in mensaje.lower():
            mensaje = re.sub(r"[\s,]*\b(?:por favor|nimbo)\b[\s.!?]*$", "", mensaje, flags=re.I)
        mensaje = mensaje.strip(" .!?¿¡")
        mensaje = a_cifras(mensaje)
        t = plano(mensaje).replace("¿", "")
        ahora = self.tareas.ahora()
        if len(t) > 400:
            return None
        if r := self._diario(mensaje, t, ahora):
            return r
        if len(t) > 110:
            return None
        if r := self._gastos(t, ahora) or self._habitos(t, ahora) or self._escuela(mensaje, t, ahora) or self._semana(t, ahora) or self._fechas(mensaje, t, ahora):
            return r
        if re.fullmatch(r"(?:inicia|pon|empieza|activa|arranca)(?: el| un)? cronometro", t):
            self.cronometro = time.monotonic()
            return {"texto": "Cronómetro en marcha."}
        if re.fullmatch(r"(?:para|deten|quita)(?: el)? cronometro|(?:cuanto lleva|como va)(?: el)? cronometro", t):
            if self.cronometro is None:
                return {"texto": "El cronómetro no está en marcha."}
            s = time.monotonic() - self.cronometro
            if not re.match("cuanto|como", t):
                self.cronometro = None
            return {"texto": f"{decir_duracion(s).capitalize()}."}
        if re.fullmatch(r"(?:tira|lanza|echa)(?:me)?(?: una| al aire una| la)? moneda(?: al aire)?|cara o cruz", t):
            return {"texto": random.choice(("Cara.", "Cruz."))}
        if m := re.fullmatch(r"(?:tira|lanza|echa)(?:me)?(?: (?:un|el|los|(\d)))? dados?(?: de (\d{1,3})(?: caras)?)?", t):
            v = [random.randint(1, max(2, int(m[2] or 6))) for _ in range(min(6, int(m[1] or 1)))]
            return {"texto": f"{v[0]}." if len(v) == 1 else f"{', '.join(map(str, v))}. Suman {sum(v)}."}
        if m := re.fullmatch(r"(?:dime |elige |dame )?(?:un )?numero(?: al azar)?(?: (?:entre|del) (?:el )?(\d+) (?:y|al)(?: el)? (\d+))?", t):
            a, b = sorted((int(m[1] or 1), int(m[2] or 100)))
            return {"texto": f"{random.randint(a, b)}."}
        if m := re.fullmatch(r"(?:elige|escoge|decide)(?: entre)?:? (.+?) (?:o|u|y) (.+)", t):
            return {"texto": f"{random.choice((m[1], m[2])).strip().capitalize()}."}
        if re.fullmatch(r"(?:cuentame|dime|sabes)(?: (?:un|otro|algun))? chistes?|otro chiste|hazme reir", t):
            quedan = [c for c in CHISTES if c not in self.contados] or list(CHISTES)
            chiste = random.choice(quedan)
            self.contados = (self.contados + [chiste])[-(len(CHISTES) - 1):]
            return {"texto": "Ahí va. " + chiste}
        if re.fullmatch(r"(?:(?:vamos a |quiero )?jug(?:ar|amos|uemos) a(?:l)? )?piedra,? papel,? (?:o |y )?tijeras?", t):
            self.mano = [time.monotonic() + 45, 0, 0]
            return {"texto": "Ya he elegido. Diga piedra, papel o tijera."}
        if (m := re.fullmatch(r"(piedra|papel|tijera)s?", t)) and time.monotonic() < self.mano[0]:
            mia = random.choice(("piedra", "papel", "tijera"))
            gana = {"piedra": "tijera", "papel": "piedra", "tijera": "papel"}
            suya = gana[m[1]] == mia
            self.mano = [time.monotonic() + 45, self.mano[1] + suya, self.mano[2] + (gana[mia] == m[1])]
            return {"texto": f"Yo, {mia}. " + ("Empate." if mia == m[1] else "Gana usted." if suya else "Gano yo.") + f" Va {self.mano[1]} a {self.mano[2]}. ¿Otra?"}
        if (m := re.fullmatch(r"cuenta (?:del (?:1|uno) al|hasta(?: el)?) (\d+)", t)) and 1 < int(m[1]) <= 30:
            return {"texto": " ".join(f"{x}." for x in range(1, int(m[1]) + 1)), "sin_nombre": True}
        if time.monotonic() - self.resultado[1] < 120 and (m := re.fullmatch(r"(?:y |y eso |eso |ahora )?(?:(entre|dividido entre|por|multiplicado por|mas|menos)|(sumale|añadele|restale|quitale|multiplicalo por|dividelo entre|dividelo por)) (\d+(?:[.,]\d+)?)", t)):
            op = {"en": "/", "di": "/", "po": "*", "mu": "*", "ma": "+", "su": "+", "añ": "+", "me": "-", "re": "-", "qu": "-"}[(m[1] or m[2])[:2]]
            t = f"({self.resultado[0]!r}) {op} {m[3].replace(',', '.')}"
            try:
                r = calcular(t)
            except (ArithmeticError, ValueError, SyntaxError):
                return {"texto": "Esa cuenta no sale."}
            self.resultado = (r, time.monotonic())
            return {"texto": f"{decir_numero(r).capitalize()}."}
        try:
            if medida := _convertir(re.sub(r"^(?:dime |convierte |pasa |cuanto (?:es|son|vale|valen) )", "", t)):
                m = re.search(r"(\d+(?:[.,]\d+)? .+?) en [a-zñ ]+$", t)
                return {"texto": medida[0].upper() + medida[1:], **({"seguir": m[1] + " {}"} if m else {})}
            r = _cuenta(t)
            if r is not None and not isinstance(r, complex):
                self.resultado = (r, time.monotonic())
            return None if r is None else {"texto": f"{decir_numero(r).capitalize()}."}
        except ZeroDivisionError:
            return {"texto": "No se puede dividir entre cero."}
        except OverflowError:
            return {"texto": "Ese número es demasiado grande."}
        except ErrorConexion:
            raise
        except (ValueError, SyntaxError, TypeError):
            return None
