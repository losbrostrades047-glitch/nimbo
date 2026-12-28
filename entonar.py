"""Entonación de la voz local: más grave y serena, sin cambiar el ritmo ni el timbre (TD-PSOLA)."""
import numpy as np

PASO = 0.01     # segundos entre medidas del tono


def tono(x, hz):
    """Hz de la voz cada 10 ms; 0 donde no hay voz."""
    n, salto = int(0.04 * hz), int(PASO * hz)
    if len(x) < n + salto:
        return np.zeros(1)
    marcos = np.lib.stride_tricks.sliding_window_view(np.pad(x, (n // 2, n)), n)[::salto] * np.hanning(n)
    energia = np.sqrt((marcos ** 2).mean(1))
    A = np.fft.irfft(np.abs(np.fft.rfft(marcos, 2 * n)) ** 2)[:, :n]
    ventana = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(n), 2 * n)) ** 2)[:n]
    A = A / (A[:, :1] + 1e-9) / np.maximum(ventana / ventana[0], 0.1)
    corto, largo = int(hz / 300), int(hz / 65)
    retardo = corto + A[:, corto:largo].argmax(1)
    fuerza = A[np.arange(len(A)), retardo]
    f = np.where((fuerza > 0.5) & (energia > 0.03 * np.abs(x).max()), hz / retardo, 0.0)
    if not (f > 0).any():
        return f
    centro = np.median(f[f > 0])        # los saltos de octava son errores de medida
    f[(f > 1.75 * centro) | (f < 0.57 * centro)] = 0
    g = np.pad(f, 2, mode="edge")
    suave = np.median(np.lib.stride_tricks.sliding_window_view(g, 5), 1)
    return np.where(f > 0, suave, 0.0)


def entonar(muestras, hz, centro, variacion):
    """Lleva el tono medio a «centro» Hz y encoge las subidas y bajadas a «variacion» (1: igual)."""
    x = np.asarray(muestras, np.float32) / 32768
    f = tono(x, hz)
    if (f > 0).sum() < 8:
        return np.asarray(muestras, np.int16)
    medio = float(np.exp(np.log(f[f > 0]).mean()))
    salto = PASO * hz
    en = lambda i: f[min(len(f) - 1, int(i / salto + 0.5))]  # noqa: E731

    # Una marca por cada vibración de las cuerdas vocales; sin voz, cada 5 ms
    marcas, periodos, i, fijo = [], [], 0, int(0.005 * hz)
    previa = False
    while i < len(x):
        v = en(i)
        T = int(hz / v) if v else fijo
        if v:
            margen = T // 2 if not previa else max(2, T // 6)
            a = max(0, i - margen)
            trozo = x[a:i + margen + 1]
            if len(trozo):
                m = a + int(trozo.argmax())
                i = m if not marcas or m > marcas[-1] + T // 2 else i
        previa = bool(v)
        marcas.append(i)
        periodos.append(T)
        i += T
    marcas, periodos = np.array(marcas), np.array(periodos)

    y = np.zeros(len(x) + hz // 10, np.float32)
    t, k = float(marcas[0]), 0
    while t < len(x):
        while k + 1 < len(marcas) and abs(marcas[k + 1] - t) <= abs(marcas[k] - t):
            k += 1
        v, m, T = en(t), marcas[k], periodos[k]
        paso = hz / (centro * (v / medio) ** variacion) if v else fijo
        a, b, c = max(0, m - T), min(len(x), m + T), int(t)
        desde = c - (m - a)
        if desde < 0:
            a, desde = a - desde, 0
        if b > a:
            y[desde:desde + b - a] += x[a:b] * np.hanning(2 * T + 1)[a - (m - T):b - (m - T)]
        t += paso
    y = y[:len(x)]
    y *= np.sqrt((x ** 2).mean() / max(1e-9, (y ** 2).mean()))
    return (np.clip(y / max(1.0, np.abs(y).max() / 0.98), -1, 1) * 32767).astype(np.int16)
