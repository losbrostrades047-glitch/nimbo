"""Otras maneras de pedir lo mismo: se pasan a la frase que ya entiende el resto del programa."""
import re

from tareas import a_cifras, plano

_NUM = r"\d+(?:[.,]\d+)?"
_MONEDA = r"dolares|libras|yenes|francos|pesos mexicanos|pesos argentinos"
FORMAS = tuple((re.compile(p), f) for p, f in (
    (r"(?:apunta(?:me)?|anota(?:me)?|recuerdame) comprar (.+)", r"añade \1 a la compra"),
    (r"(?:apunta|añade|anota|pon|agrega)(?:me)? en (?:la lista de |mis |las )?tareas:? (.+)", r"añade la tarea \1"),
    (r"(?:cambia|pon)(?:me)? (?:el )?fondo (?:a|de|en|con) (?:las |la |modo )?(estrellas|nieve|matrix|codigo|rejilla|normal)", r"fondo de \1"),
    (r"que nota (?:tengo|llevo|media tengo) en ([a-zñ ]{4,30})", r"como voy en \1"),
    (rf"(resta|suma|quita) ({_NUM})", r"\1le \2"),
    (r"cuantas cosas (?:hay|tengo|quedan) en la lista(?: de la compra)?", "qué hay en la lista de la compra"),
    (r"que (?:pesa|ocupa) mas en (?:el|mi) (?:pc|ordenador)", "qué ocupa más en el disco"),
    (r"como (?:va|esta|anda) la (?:memoria|ram)(?: del pc| ram)?", "cuánta ram tengo"),
    (r"(?:que|dime que|cuanto) me (?:falta|queda) por hacer|que tengo pendiente|que me queda pendiente", "qué tareas tengo"),
    (r"(?:apunta(?:me)?|anota(?:me)?) que ((?:me )?he (?:bebido|tomado|dormido|gastado|entrenado|hecho \d+ minutos) .+)", r"\1"),
    (r"en (que dia (?:de la semana )?cae .+)", r"\1"),
    (r"(?:necesito|hace falta|hara falta|cojo|me llevo|llevo|tengo que (?:coger|llevar)|deberia (?:coger|llevar))(?: el| un)? paraguas(?: para)?(?: (hoy|mañana))?", r"va a llover \1"),
    (rf"divide ({_NUM}) (?:entre|por) ({_NUM})", r"cuánto es \1 entre \2"),
    (rf"multiplica ({_NUM}) por ({_NUM})", r"cuánto es \1 por \2"),
    (rf"suma ({_NUM}) (?:y|mas|con) ({_NUM})", r"cuánto es \1 más \2"),
    (rf"resta(?:le)? ({_NUM}) (?:a|de) ({_NUM})", r"cuánto es \2 menos \1"),
    (rf"(?:cuanto (?:son|es|valen)|a cuanto estan) ({_NUM}) ({_MONEDA})", r"\1 \2 en euros"),
    (rf"(?:cuanto (?:es|vale)|a cuanto esta) (?:un |una |el |la )(dolar|libra|yen|franco)", r"1 \1 en euros"),
    (r"(?:pon|ponme|dale a|reanuda|sigue con|continua)(?: con)?(?: la| algo de)? musica|dale al play", "continúa la música"),
    (r"repite (?:eso|lo ultimo|lo que has dicho|la respuesta)", "repite"),
    (r"(?:habla|hablame|ponte)(?: un poco)? mas (alto|fuerte)|sube la voz", "sube el volumen"),
    (r"(?:habla|hablame|ponte)(?: un poco)? mas (?:bajo|flojo|bajito)|baja la voz", "baja el volumen"),
    (r"que (?:me )?toca (hoy|mañana) en (?:clase|el insti(?:tuto)?|el cole(?:gio)?)", r"qué clases tengo \1"),
    (r"(hoy|mañana) (que (?:clases? |asignaturas? )?(?:tengo|hay|me toca))", r"\2 \1"),
    (r"(?:(mañana|hoy) )?que (?:clase )?(?:tengo|me toca) a primera(?: hora)?(?: (mañana|hoy))?", r"a que hora entro \1\2"),
    (r"en (.{3,30}) (?:he sacado|saque|me han puesto) ((?:un |una nota de )?\d.*)", r"he sacado \2 en \1"),
    (r"(?:que tal|como) (?:voy|llevo)(?: en| de| con)? (?!con|de|en|la|el|mi)([a-zñ ]{4,30})", r"como voy en \1"),
    (r"que nota (?:necesito|me hace falta) para (aprobar|sacar .+?) (?:en )?((?!un |una )[a-zñ][a-zñ ]{2,30})", r"que nota necesito en \2 para \1"),
    (r"he (?:corrido|nadado|andado|caminado|montado en bici|jugado al futbol)(?: durante)? (\d+ (?:minutos?|horas?))", r"he hecho \1 de deporte"),
    (r"(?:cuenta|di)(?:me)? un chiste (?:malo|bueno|corto|gracioso|mas)", "cuéntame un chiste"),
    (r"(?:cuentame|dime|sabes) (?:algo|alguna cosa) (?:curioso|interesante)", "qué pasó tal día como hoy"),
    (r"que hay de nuevo|que me he perdido|que novedades hay", "ponme al día"),
    (r"(?:pon|activa|empieza) (?:el |un )?(?:temporizador|rato) de estudio|(?:voy|vamos) a estudiar", "modo estudio"),
))


def otra_forma(mensaje):
    limpio = re.sub(r"^\W*(?:(?:oye|nimbo|por favor|vale|a ver)\b[\s,]*)+", "", mensaje, flags=re.I)
    limpio = a_cifras(re.sub(r"[\s,]*\b(?:por favor|nimbo)\b[\s.!?]*$", "", limpio, flags=re.I).strip(" .!?¿¡"))
    t = plano(limpio)
    if len(t) > 120:
        return mensaje
    for patron, forma in FORMAS:
        if m := patron.fullmatch(t):
            # Lo que se copia sale del original, con sus tildes: «plano» conserva las posiciones
            return re.sub(r"\\(\d)", lambda g: limpio[m.start(int(g[1])):m.end(int(g[1]))] if m[int(g[1])] else "", forma).strip()
    return mensaje
