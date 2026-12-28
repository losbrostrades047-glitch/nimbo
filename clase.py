"""Clase: el horario semanal y las notas, con sus medias. Todo se guarda junto a las tareas."""
import re
from datetime import timedelta

from conexiones import DIAS
from tareas import a_cifras, decir_hora, plano
from utiles import decir_numero

DIA = "|".join(plano(d) for d in DIAS)
HORA = r"a las? (\d{1,2})(?:[:.](\d{2})| y (media|cuarto|\d{1,2})| (menos cuarto))?(?: de la (mañana|tarde|noche))?"
MATERIAS = {"mates": "matemáticas", "mate": "matemáticas", "matematicas": "matemáticas", "lengua castellana": "lengua", "educacion fisica": "educación física",
            "gimnasia": "educación física", "fisica y quimica": "física y química", "ingles": "inglés", "frances": "francés", "biologia": "biología", "tecnologia": "tecnología",
            "musica": "música", "filosofia": "filosofía", "economia": "economía", "fisica": "física", "quimica": "química", "informatica": "informática", "religion": "religión", "geografia": "geografía", "biologia y geologia": "biología y geología", "futbol": "fútbol", "plastica": "plástica"}
NOTA = r"(\d{1,2})(?:(?:[.,]| con | coma )(\d{1,2}))?"


def materia(texto):
    x = re.sub(r"^(?:clase|asignatura|examen|control|parcial|trabajo) (?:de(?:l)? )", "", re.sub(r"^(?:el |la |los |las |mi |un |una )+", "", texto.strip(" .,;:")))
    x = re.sub(r"^(?:el |la )", "", x)
    return MATERIAS.get(plano(x), x)


def _hora(m):
    """Las horas de clase no dicen si son de la tarde: de 1 a 7 lo son."""
    h, minutos = int(m[1]), int(m[2] or {"media": 30, "cuarto": 15}.get(m[3]) or (m[3] if (m[3] or "").isdigit() else 0))
    if m[4]:
        h, minutos = h - 1, 45
    if h < 12 and (m[5] in ("tarde", "noche") or not m[5] and h < 8):
        h += 12
    return f"{h:02}:{minutos:02}" if h < 24 and minutos < 60 else ""


class Clase:
    def __init__(self, servidor):
        self.s = servidor

    def _lista(self, nombre):
        return self.s.tareas.datos.get(nombre) or []

    # ----- Horario -----

    def clases_de(self, dia):
        return sorted((c for c in self._lista("horario") if c["dia"] == dia.weekday()), key=lambda c: c["hora"])

    def _horario(self, t, ahora):
        todas = self._lista("horario")
        if m := re.fullmatch(rf"(?:(?:en (?:mi|el) horario|apunta(?: en el horario)?(?: que)?|añade(?: al horario)?(?: que)?)[ ,]+)?(?:(?:que )?tengo (?:clase de )?(.+?) )?(?:todos )?los ((?:{DIA})(?:(?:,? y (?:los )?|, ?(?:los )?| )(?:{DIA}))*)[ ,]*(.*)", t):
            resto = f"{m[1] or ''} {m[3]}".strip()
            if not (m[1] or len(re.findall(HORA, resto)) > 1 or re.match(r"(?:a las? [\d:. a-z]*?)?tengo\b", m[3])) or re.search(r"\b(?:que|alarma|temporizador|recuerda\w*|euros|dinero|mucho|muchos|poco|tiempo|sueño|libres?|ganas)\b", resto):
                return None
            horas = list(re.finditer(HORA, resto))
            nuevas = []
            if horas:       # «mates a las 8, lengua a las 9» o «a las 8 mates, a las 9 lengua»
                trozos = [x for x in re.split(HORA, resto)[::6]]
                delante = bool(re.sub(r"\b(?:tengo|clase|de|y)\b|\W", "", trozos[0]))
                for i, h in enumerate(horas):
                    nuevas.append((_hora(h), trozos[i if delante else i + 1]))
            else:
                nuevas = [("", x) for x in re.split(r",| y ", resto)]
            limpia = lambda x: materia(re.sub(r"^\W*(?:y |tengo |clase |de |luego |despues )+|\W+$|\s+y$", "", x.strip(" ,.")).strip(" ,."))
            dias = [i for i, d in enumerate(DIAS) if re.search(rf"\b{plano(d)}\b", m[2])]
            nuevas = [{"dia": d, "hora": h, "que": q[:1].upper() + q[1:]} for d in dias for h, x in nuevas if 1 < len(q := limpia(x)) < 40]
            if not nuevas:
                return None
            nuevas = [c for c in nuevas if c not in todas]
            if len(todas) + len(nuevas) > 120:
                return {"texto": "El horario está lleno. Quite algo antes."}
            # A la misma hora, lo nuevo sustituye a lo anterior
            quedan = [c for c in todas if not (c["hora"] and any((c["dia"], c["hora"]) == (n["dia"], n["hora"]) for n in nuevas))]
            self.s.tareas._cambiar(horario=quedan + nuevas)
            return {"texto": "Apuntado en su horario: " + self._decir([c for c in nuevas if c["dia"] == nuevas[0]["dia"]]) if nuevas else "Ya lo tenía en el horario."}
        if re.fullmatch(r"(?:(?:enseñame|dime|muestrame|pon|ver|cual es) )?(?:mi|el) horario(?: (?:de clases?|semanal|del instituto|del colegio))?", t):
            if not todas:
                return {"texto": "Aún no tiene horario. Diga, por ejemplo: los lunes tengo matemáticas a las 8 y lengua a las 9."}
            filas = [{"titulo": c["que"], "detalle": f"{DIAS[c['dia']].capitalize()} {c['hora']}".strip()} for c in sorted(todas, key=lambda c: (c["dia"], c["hora"]))]
            return {"texto": "Aquí tiene su horario.", "panel": {"titulo": "Horario", "filas": filas[:20]}}
        if m := re.fullmatch(rf"(?:quita|borra|elimina) (.+?) (?:del horario|de los ({DIA}))(?: del horario)?", t):
            q = plano(materia(m[1]))
            quedan = [c for c in todas if not (plano(c["que"]) == q and (not m[2] or plano(DIAS[c["dia"]]) == m[2]))]
            if len(quedan) == len(todas):
                return {"texto": "No lo encuentro en su horario."} if todas and "horario" in t else None
            self.s.tareas._cambiar(horario=quedan)
            return {"texto": "Quitado del horario."}
        if re.fullmatch(r"(?:quita|borra|elimina|vacia) (?:todo )?(?:el|mi) horario", t):
            self.s.tareas._cambiar(horario=[])
            return {"texto": "Horario vacío. Si se arrepiente, diga «deshaz»."}
        if not todas:
            if re.fullmatch(r"(?:que|cual es (?:la|mi)) (?:siguiente |proxima )?clases? (?:tengo|hay|me toca).*|(?:cual es (?:la|mi) )?(?:siguiente|proxima) clase", t):
                return {"texto": "Aún no sé su horario. Diga, por ejemplo: los lunes tengo matemáticas a las 8 y lengua a las 9."}
            return None
        if re.fullmatch(r"(?:que|cual es (?:la|mi)) clases? (?:tengo|hay|me toca) (?:ahora|despues|luego|la siguiente)|(?:cual es (?:la|mi) |que )?(?:siguiente|proxima) clase(?: tengo)?|que (?:clase )?(?:tengo|me toca) (?:ahora|despues|luego)", t):
            ya = f"{ahora:%H:%M}"
            hoy = [c for c in self.clases_de(ahora.date()) if c["hora"]]
            antes = [c for c in hoy if c["hora"] <= ya]
            luego = [c for c in hoy if c["hora"] > ya]
            voz = f"Ahora le toca {antes[-1]['que']}. " if antes and "ahora" in t and (luego or ya < self._mas(antes[-1]["hora"], 60)) else ""
            if luego:
                return {"texto": f"{voz}Lo siguiente es {luego[0]['que']}, a {self._voz(luego[0]['hora'])}."}
            if voz:
                return {"texto": voz + "Es la última de hoy."}
            for n in range(1, 8):
                if c := self.clases_de(ahora.date() + timedelta(n)):
                    return {"texto": f"Hoy ya no hay más. {'Mañana' if n == 1 else 'El ' + DIAS[c[0]['dia']]}, lo primero es {c[0]['que']}" + (f", a {self._voz(c[0]['hora'])}." if c[0]["hora"] else ".")}
        if m := re.fullmatch(rf"(?:que clases? (?:tengo|hay|me tocan?)|que me toca|que asignaturas (?:tengo|me tocan))(?: (?:para )?(hoy|mañana|pasado mañana|el (?:{DIA})))?|(?:a que hora|cuando) (entro|salgo|empiezo)(?: (?:a |de )?clases?)?(?: (hoy|mañana|pasado mañana|el (?:{DIA})))?", t):
            from conexiones import fecha_de, nombre_dia
            dia = fecha_de(m[1] or m[3] or "hoy")
            c, cuando = self.clases_de(dia), nombre_dia(dia)
            if not c:
                return {"texto": f"No tiene clase {cuando}."}
            if m[2]:
                con = [x for x in c if x["hora"]]
                if not con:
                    return {"texto": "No me ha dicho a qué hora."}
                x = con[-1 if m[2] == "salgo" else 0]
                return {"texto": f"{cuando.capitalize()}, {'la última empieza' if m[2] == 'salgo' else 'la primera es'} a {self._voz(x['hora'])}: {x['que']}."}
            return {"texto": f"{cuando.capitalize()}: {self._decir(c)}",
                    "panel": {"titulo": f"Clases · {DIAS[dia.weekday()]}", "filas": [{"titulo": x["que"], "detalle": x["hora"]} for x in c]}}
        return None

    @staticmethod
    def _mas(hora, minutos):
        n = int(hora[:2]) * 60 + int(hora[3:]) + minutos
        return f"{n // 60:02}:{n % 60:02}"

    def _voz(self, hora):
        f = self.s.ahora_madrid().replace(hour=int(hora[:2]), minute=int(hora[3:]))
        return re.sub(r" de la (?:madrugada|mañana|tarde|noche)$", "", decir_hora(f))

    def _decir(self, clases):
        return ", ".join(c["que"] + (f" a {self._voz(c['hora'])}" if c["hora"] else "") for c in clases) + "."

    # ----- Notas -----

    @staticmethod
    def media(notas):
        """Con porcentajes cuenta cada uno lo suyo; sin ellos, todas igual."""
        pesos = [n.get("peso") or 0 for n in notas]
        if not all(pesos):
            pesos = [1] * len(notas)
        return sum(n["nota"] * p for n, p in zip(notas, pesos)) / sum(pesos)

    def _conocida(self, que):
        return plano(que) in {*map(plano, MATERIAS.values()), "lengua", "historia", "dibujo", "latin", "griego", "etica", "plastica", "ciencias", "sociales", "naturales",
                              *(plano(x["que"]) for x in self._lista("notas") + self._lista("horario"))}

    def _notas(self, t, ahora):
        todas = self._lista("notas")
        valor = lambda a, b: float(f"{a}.{b or 0}")
        de = lambda que: [n for n in todas if plano(n["que"]) == plano(que)]
        if m := re.fullmatch(rf"(?:apunta(?: que)? )?(?:he sacado|saque|me han puesto|he tenido|tengo) (?:un |una nota de )?{NOTA} (?:en|de) (.+?)(?:,? (?:que )?(?:vale|cuenta|es)(?: (?:un|el))? (\d{{1,3}}) ?(?:%|por ciento)(?: .*)?)?", t):
            nota, que = valor(m[1], m[2]), materia(m[3])
            examen = re.match(r"(?:el |un )?(?:examen|control|parcial|trabajo)\b", m[3])
            if re.match(r"(?:apunta(?: que)? )?(?:tengo|he tenido)\b", t) and not examen and not self._conocida(que):
                return None
            if nota > 10 or len(que) > 30 or re.search(r"\b(?:dados?|juego|partida|trivial|total|casa|descuento|edad|bateria|euros|altura|ram)\b", que) or t.startswith("tengo") and " en " not in t:
                return None
            peso = int(m[4]) if m[4] and 0 < int(m[4]) <= 100 else 0
            nuevas = todas + [{"que": que, "nota": nota, "peso": peso, "dia": ahora.date().isoformat()}]
            self.s.tareas._cambiar(notas=nuevas[-1000:])
            suyas = [n for n in nuevas if plano(n["que"]) == plano(que)]
            voz = "¡Enhorabuena! " if nota >= 9 else "Bien hecho. " if nota >= 7 else "Apuntado. " if nota >= 5 else "Apuntado; a la próxima se remonta. "
            return {"texto": voz + (f"Su media en {que} es {self._n(self.media(suyas))}." if len(suyas) > 1 else f"Es su primera nota de {que}."), **({"orden": "fiesta:si"} if nota >= 9 else {})}
        if m := re.fullmatch(rf"(?:que|cuanto)(?: nota)? (?:necesito|tengo que sacar|me hace falta|me falta)(?: sacar)?(?: en (?:el (?:proximo |siguiente )?(?:examen|control) (?:de )?)?(.+?))? para (?:aprobar|(?:sacar|tener|llegar a|que me quede)(?: (?:un|una media de|de media un))? {NOTA})(?: en (.+))?", t):
            que = materia(m[1] or m[4] or "")
            meta = valor(m[2], m[3]) if m[2] else 5
            if not que or not (suyas := de(que)):
                return {"texto": f"No tengo notas de {que}." if que else "¿De qué asignatura? Dígalo todo junto: qué nota necesito en matemáticas para sacar un 7."} if todas or que else None
            hecho = sum(n.get("peso") or 0 for n in suyas)
            if all(n.get("peso") for n in suyas) and hecho < 100:
                falta = (meta * 100 - sum(n["nota"] * n["peso"] for n in suyas)) / (100 - hecho)
                en = f"en el {100 - hecho} por ciento que queda"
            else:
                falta, en = meta * (len(suyas) + 1) - sum(n["nota"] for n in suyas), "en la próxima, si todas cuentan igual"
            if falta <= 0:
                return {"texto": f"Ya lo tiene: le basta con presentarse. Su media en {que} es {self._n(self.media(suyas))}."}
            if falta > 10:
                return {"texto": f"Con una sola nota no llega: necesitaría un {self._n(falta)} {en}."}
            return {"texto": f"Necesita un {self._n(-(-falta * 10 // 1) / 10)} {en}."}
        if m := re.fullmatch(r"(?:(?:cual es|que|dime|cuanto es|como (?:va|voy de|esta)|calcula) )?(?:mi |la |de )?(?:nota )?(?:media|promedio)(?: (?:tengo|llevo))?(?: (?:en|de(?: la)?) (.+))?|(?:que notas (?:tengo|llevo)|(?:dime |enseñame |cuales son )?mis notas|como (?:voy|van mis notas))(?: (?:en|de) (.+))?", t):
            que = materia(m[1] or m[2] or "")
            if t == "como voy":
                return None
            if not todas:
                return {"texto": "Aún no tengo notas suyas. Dígame, por ejemplo: he sacado un 7 en matemáticas."} if re.search(r"\b(?:mis notas|nota media|notas tengo)\b", t) else None
            if que and que not in ("clase", "curso", "todo", "notas"):
                if not (suyas := de(que)):
                    return {"texto": f"No tengo notas de {que}."} if self._conocida(que) else None
                return {"texto": f"En {que} lleva una media de {self._n(self.media(suyas))}, con {len(suyas)} nota{'' if len(suyas) == 1 else 's'}.",
                        "panel": {"titulo": f"Notas · {que}", "filas": [{"titulo": self._n(n["nota"]).replace(" coma ", ","), "detalle": f"{n['dia'][8:]}/{n['dia'][5:7]}" + (f" · cuenta {n['peso']} %" if n.get("peso") else ""), "barra": n["nota"] / 10} for n in reversed(suyas[-20:])]}}
            medias = sorted(((self.media(de(q)), q) for q in {n["que"] for n in todas}), reverse=True)
            voz = f"Su media global es {self._n(sum(x for x, _ in medias) / len(medias))}."
            if len(medias) > 1:
                voz += f" La mejor, {medias[0][1]}, con {self._n(medias[0][0])}. La más floja, {medias[-1][1]}, con {self._n(medias[-1][0])}."
            return {"texto": voz, "panel": {"titulo": "Medias por asignatura", "filas": [{"titulo": f"{q[:1].upper() + q[1:]} · {self._n(x).replace(' coma ', ',')}", "barra": x / 10} for x, q in medias]}}
        if m := re.fullmatch(r"(?:quita|borra|elimina) (?:la |mi )?(?:ultima )?nota(?: de (.+))?", t):
            suyas = de(materia(m[1])) if m[1] else todas
            if not suyas:
                return {"texto": "No tengo notas suyas."} if not m[1] and "ultima" in t else None
            self.s.tareas._cambiar(notas=[n for n in todas if n is not suyas[-1]])
            return {"texto": f"Quitado el {self._n(suyas[-1]['nota'])} de {suyas[-1]['que']}."}
        return None

    @staticmethod
    def _n(x):
        return decir_numero(round(x, 1))

    def responder(self, mensaje):
        mensaje = re.sub(r"^\W*(?:(?:oye|hola|nimbo|por favor)\b[\s,]*)+", "", mensaje, flags=re.I)
        mensaje = re.sub(r"[\s,]*\b(?:por favor|nimbo)\b[\s.!?]*$", "", mensaje, flags=re.I).strip(" .!?¿¡")
        if len(mensaje) > 260:
            return None
        crudo = re.sub(r"[¿¡?!]", "", a_cifras(mensaje)).lower()
        # Se busca sin tildes, pero la asignatura se guarda con ellas
        t = plano(crudo)
        ahora = self.s.ahora_madrid()
        r = self._notas(t, ahora) or self._horario(t, ahora)
        return r
