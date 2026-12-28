"""Crea Nimbo-Setup-64bits.exe con todo dentro: Python, librerías y voces. No hace falta tener nada instalado para usarlo.

    .venv\\Scripts\\python -X utf8 -B instalador\\crear.py         64 bits
    .venv\\Scripts\\python -X utf8 -B instalador\\crear.py --32    32 bits, sin voz local: onnxruntime y Piper no existen ahí

Necesita, en .herramientas-instalador: python/ (el «embeddable package» de 64 bits de python.org, descomprimido)
e inno/ (Inno Setup 7). Las librerías salen de .venv y las voces de voces/.
Para 32 bits: python32/ (el paquete win32) y librerias32/ (numpy y tzdata, con pip install --platform win32 --target).
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
H = next(p for p in (RAIZ / ".herramientas-instalador", RAIZ.parent / ".herramientas-instalador") if p.is_dir())
OBRA = H / "obra"
CORTO = "--32" in sys.argv
FUERA = {"pruebas.py", "instalar.bat", "instalar.ps1", "requirements.txt", ".gitignore", ".gitattributes"}
VOCES = {"es_ES-davefx-medium.onnx": "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
         "en_GB-northern_english_male-medium.onnx": "41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb"}


def main():
    if OBRA.exists():
        shutil.rmtree(OBRA)
    # Solo lo que está en Git: así no se cuela ningún dato de quien lo fabrica
    for n in subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines():
        if n in FUERA or n.startswith(("instalador/", "docs/")) or n.startswith("movil/") and n != "movil/version.txt":
            continue
        if CORTO and n.startswith(("voces/", "oido/")):
            continue
        (OBRA / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RAIZ / n, OBRA / n)
    shutil.copyfile(RAIZ / "Nimbo.apk", OBRA / "Nimbo.apk")      # el PC se la ofrece al móvil
    for n, huella in ({} if CORTO else VOCES).items():
        f = next(p for p in (RAIZ / "voces" / n, RAIZ.parent / "voces" / n) if p.exists())
        if hashlib.sha256(f.read_bytes()).hexdigest() != huella:
            sys.exit(f"{n} no es la voz esperada")
        shutil.copyfile(f, OBRA / "voces" / n)
    # Python va donde Nimbo espera encontrarlo
    py = OBRA / ".venv" / "Scripts"
    shutil.copytree(H / ("python32" if CORTO else "python"), py)
    shutil.copytree(H / "librerias32" if CORTO else RAIZ / ".venv" / "Lib" / "site-packages", OBRA / ".venv" / "Lib" / "site-packages",
                    ignore=lambda d, n: {x for x in n if x == "pip" or x.startswith("pip-") or x == "__pycache__" or x == "tests" and "numpy" in d})
    pth = next(py.glob("python*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\n..\\Lib\\site-packages\n..\\..\n..\\..\\escucha\n", encoding="utf-8")
    subprocess.run([str(H / "inno" / "ISCC.exe"), "/Qp", *(["/DCorto"] if CORTO else []), f"/DObra={OBRA}", f"/O{RAIZ}", str(RAIZ / "instalador" / "nimbo.iss")], check=True)
    f = RAIZ / ("Nimbo-Setup-32bits.exe" if CORTO else "Nimbo-Setup-64bits.exe")
    print(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
