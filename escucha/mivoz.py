"""Reconoce «Nimbo, despierta» comparándolo con cómo lo dice el usuario. Guarda medidas del timbre, nunca el sonido."""
import json

import numpy as np

HZ, SALTO, LARGO = 16000, 160, 400
_mel = lambda f: 2595 * np.log10(1 + f / 700)  # noqa: E731


def _filtros(n=26):
    puntos = 700 * (10 ** (np.linspace(_mel(80), _mel(7600), n + 2) / 2595) - 1)
    f = np.fft.rfftfreq(512, 1 / HZ)
    return np.array([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None) for a, b, c in zip(puntos, puntos[1:], puntos[2:])])


FILTROS = _filtros()
COSENOS = np.cos(np.pi / 26 * (np.arange(26) + 0.5)[None] * np.arange(1, 13)[:, None])


def medir(muestras):
    """Timbre cada 20 ms, sin los silencios de los extremos ni las pausas largas. None si no hay voz suficiente."""
    x = np.asarray(muestras, np.float32) / 32768
    if len(x) < HZ // 3:
        return None
    x = np.append(x[0], x[1:] - 0.97 * x[:-1])
    marcos = np.lib.stride_tricks.sliding_window_view(x, LARGO)[::SALTO] * np.hanning(LARGO)
    P = np.abs(np.fft.rfft(marcos, 512)) ** 2
    nivel = 10 * np.log10(P.sum(1) + 1e-9)
    voz = nivel > np.percentile(nivel, 95) - 32
    # Una pausa cuenta como mucho 60 ms: da igual decirlo seguido o con una parada en medio
    queda, callado = [], 99
    for i, v in enumerate(voz):
        callado = 0 if v else callado + 1
        if callado <= 6:
            queda.append(i)
    if len(queda) < 35:
        return None
    C = np.log(P[queda] @ FILTROS.T + 1e-7) @ COSENOS.T
    C = np.column_stack([C, np.gradient(C, axis=0) * 2])[::2]
    return ((C - C.mean(0)) / (C.std(0) + 1e-3)).astype(np.float32)


def distancia(modelo, frase):
    """Alineamiento elástico (DTW), de 0 (igual) hacia arriba."""
    n, m = len(modelo), len(frase)
    if not 0.55 < m / n < 1.8:
        return 9.0
    coste = np.sqrt(((modelo[:, None] - frase[None]) ** 2).mean(2))
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    for i in range(1, n + 1):
        fila, previa, c = D[i], D[i - 1], coste[i - 1]
        base = np.minimum(previa[1:] + c, previa[:-1] + 1.5 * c).tolist()
        c, izquierda = c.tolist(), np.inf
        for j in range(m):
            izquierda = min(base[j], izquierda + c[j])
            fila[j + 1] = izquierda
    return float(D[n, m] / (n + m) * 2)


def parecido(modelos, frase):
    d = sorted(distancia(m, frase) for m in modelos)
    return sum(d[:2]) / len(d[:2])


def aprender(modelos):
    """Límite según lo que varía el propio usuario de una vez a otra."""
    suyas = [parecido(modelos[:i] + modelos[i + 1:], m) for i, m in enumerate(modelos)]
    return suyas, float(np.clip(np.mean(suyas) * 1.09, 1.36, 1.48))


def guardar(archivo, modelos, limite):
    archivo.write_text(json.dumps({"limite": limite, "modelos": [np.round(m, 3).tolist() for m in modelos]}), encoding="utf-8")


def leer(archivo):
    try:
        d = json.loads(archivo.read_text(encoding="utf-8"))
        return [np.array(m, np.float32) for m in d["modelos"]], float(d["limite"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
