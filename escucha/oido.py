"""Red neuronal que reconoce sonidos (YAMNet, 521 clases), para distinguir palmadas de otros golpes.

Modelo de Google exportado a ONNX por Qualcomm, en oido/. Todo se calcula en este equipo.
"""
from pathlib import Path

import numpy as np

MODELO = Path(__file__).resolve().parent.parent / "oido" / "yamnet.onnx"
HZ, MARCO, SALTO = 16000, 400, 160
MUESTRAS = MARCO + SALTO * 95       # 0,96 s: lo que mira la red de una vez


def _filtros(bandas=64, bajo=125.0, alto=7500.0, puntos=257):
    mel = lambda f: 1127.0 * np.log1p(np.asarray(f) / 700.0)  # noqa: E731
    f = mel(np.linspace(0, HZ / 2, puntos))
    b = np.linspace(mel(bajo), mel(alto), bandas + 2)
    sube = (f[:, None] - b[:-2]) / (b[1:-1] - b[:-2])
    baja = (b[2:] - f[:, None]) / (b[2:] - b[1:-1])
    m = np.maximum(0, np.minimum(sube, baja))
    m[0] = 0
    return m.astype(np.float32)


class Oido:
    def __init__(self, modelo=MODELO):
        import onnxruntime
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = 1
        self.red = onnxruntime.InferenceSession(str(modelo), o, providers=["CPUExecutionProvider"])
        self.nombres = (modelo.parent / "etiquetas.txt").read_text(encoding="utf-8").splitlines()
        self.filtros, self.ventana = _filtros(), np.hanning(MARCO + 1)[:-1].astype(np.float32)

    def puntuar(self, x):
        """521 puntuaciones de 0 a 1 para 0,96 s de audio (float, -1 a 1, 16 kHz)."""
        x = np.pad(np.asarray(x, np.float32)[:MUESTRAS], (0, max(0, MUESTRAS - len(x))))
        marcos = np.lib.stride_tricks.sliding_window_view(x, MARCO)[::SALTO][:96] * self.ventana
        mel = np.log(np.abs(np.fft.rfft(marcos, 512)).astype(np.float32) @ self.filtros + 0.001)
        s = self.red.run(None, {"audio": mel[None, None].astype(np.float32)})[0][0]
        return 1 / (1 + np.exp(-np.clip(s, -30, 30)))

    PALMADA = {"Clapping", "Hands", "Applause", "Slap, smack", "Finger snapping"}
    OTRA_COSA = {"Speech", "Music", "Singing", "Laughter", "Cough", "Typing", "Computer keyboard", "Knock", "Door", "Dog", "Bark",
                 "Telephone", "Alarm", "Dishes, pots, and pans", "Mouse", "Television"}

    def juzgar(self, x):
        """(palmada, lo más parecido que no lo es, cuánto). El volumen se iguala: importa el timbre."""
        s = self.puntuar(np.asarray(x) * (0.7 / max(0.02, float(np.abs(x).max()))))
        otra = max((float(s[i]), n) for i, n in enumerate(self.nombres) if n in self.OTRA_COSA)
        return max(float(s[i]) for i, n in enumerate(self.nombres) if n in self.PALMADA), otra[1], otra[0]

    def mejores(self, x, n=4):
        s = self.puntuar(x)
        return [(self.nombres[i], round(float(s[i]), 2)) for i in s.argsort()[::-1][:n]]
