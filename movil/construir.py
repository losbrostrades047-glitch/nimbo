"""Fabrica Nimbo.apk: .venv\\Scripts\\python movil\\construir.py (usa .herramientas-android, sin Gradle)."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(RAIZ))
from conexiones import cifrar, descifrar  # noqa: E402

VERSION = "1.0"
NUMERO = "1"      # súbelo en cada versión: así el móvil sabe que hay una nueva
H = next((p for p in (RAIZ / ".herramientas-android", RAIZ.parent / ".herramientas-android") if p.is_dir()), RAIZ / ".herramientas-android")
JDK = next((H / "jdk").glob("jdk-*")) / "bin"
SDK = next((H / "build").glob("android-*"))
ANDROID = next((H / "plataforma").glob("android-*")) / "android.jar"
OBRA = AQUI / "obra"
FIRMA, CLAVE = RAIZ / ".movil" / "firma.p12", RAIZ / ".movil" / "firma.clave"


def hacer(*orden, **entorno):
    r = subprocess.run([str(x) for x in orden], capture_output=True, text=True, errors="replace", env={**os.environ, **entorno})
    if r.returncode:
        sys.exit(f"{Path(str(orden[0])).name}:\n{(r.stdout + r.stderr)[-3000:]}")
    return r.stdout


def main():
    shutil.rmtree(OBRA, ignore_errors=True)
    (OBRA / "assets").mkdir(parents=True)
    (OBRA / "clases").mkdir()
    # La voz sale del mismo efecto que usa la página del PC
    hud = (RAIZ / "nimbo-hud.html").read_text(encoding="utf-8")
    voz = re.search(r"  const ESTILOS = \{.*?\n  function crearEfecto\(.*?\n  \}\n", hud, re.S)[0]
    pagina = (AQUI / "assets" / "plantilla.html").read_text(encoding="utf-8")
    assert pagina.count("/*VOZ*/") == 1
    filas = lambda n: [x.split("\t") for x in (AQUI.parent / n).read_text(encoding="utf-8").splitlines() if x and x[0] != "#"]  # noqa: E731
    textos = f"const TEXTOS = {json.dumps(filas('idiomas.tsv'), ensure_ascii=False)}, ORDENES = {json.dumps(filas('ordenes.tsv'), ensure_ascii=False)};\n"
    pagina = pagina.replace("/*IDIOMAS*/\n", (AQUI.parent / "idiomas.js").read_text(encoding="utf-8") + textos.replace("<", "\\u003c"))
    (OBRA / "assets" / "idiomas.tsv").write_text((AQUI.parent / "idiomas.tsv").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    (OBRA / "assets" / "index.html").write_text(pagina.replace("  /*VOZ*/\n", voz).replace("  /*SOLO*/\n", (AQUI / "assets" / "solo.js").read_text(encoding="utf-8")), encoding="utf-8")

    hacer(SDK / "aapt2.exe", "compile", "--dir", AQUI / "res", "-o", OBRA / "res.zip")
    hacer(SDK / "aapt2.exe", "link", "-I", ANDROID, "--manifest", AQUI / "AndroidManifest.xml", "-A", OBRA / "assets", "-o", OBRA / "base.apk", "--java", OBRA / "r",
          "--min-sdk-version", "26", "--target-sdk-version", "34", "--version-code", NUMERO, "--version-name", VERSION, OBRA / "res.zip")
    hacer(JDK / "javac.exe", "-encoding", "UTF-8", "-source", "11", "-target", "11", "-Xlint:-options", "-classpath", ANDROID, "-d", OBRA / "clases",
          *(AQUI / "src").rglob("*.java"), *(OBRA / "r").rglob("*.java"))
    hacer(JDK / "java.exe", "-cp", SDK / "lib" / "d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", "26", "--lib", ANDROID, "--output", OBRA,
          *(OBRA / "clases").rglob("*.class"))
    with zipfile.ZipFile(OBRA / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(OBRA / "classes.dex", "classes.dex")
    hacer(SDK / "zipalign.exe", "-f", "4", OBRA / "base.apk", OBRA / "alineado.apk")
    if not FIRMA.is_file():     # siempre la misma: sin ella no se podría actualizar la app
        FIRMA.parent.mkdir(exist_ok=True)
        clave = secrets.token_hex(20)
        hacer(JDK / "keytool.exe", "-genkeypair", "-keystore", FIRMA, "-storetype", "PKCS12", "-alias", "nimbo", "-keyalg", "RSA", "-keysize", "3072",
              "-validity", "10000", "-dname", "CN=Nimbo", "-storepass:env", "NIMBO_PASO", NIMBO_PASO=clave)
        CLAVE.write_text(cifrar(clave), encoding="utf-8")
    salida = RAIZ / "Nimbo.apk"
    hacer(JDK / "java.exe", "-jar", SDK / "lib" / "apksigner.jar", "sign", "--ks", FIRMA, "--ks-pass", "env:NIMBO_PASO", "--out", salida, OBRA / "alineado.apk",
          NIMBO_PASO=descifrar(CLAVE.read_text(encoding="utf-8")))
    (AQUI / "version.txt").write_text(NUMERO)
    print(hacer(JDK / "java.exe", "-jar", SDK / "lib" / "apksigner.jar", "verify", "--verbose", salida).splitlines()[0])
    print(hacer(SDK / "aapt2.exe", "dump", "badging", salida)[:400])
    print(f"{salida.name}: {salida.stat().st_size / 1024:.0f} KB")


main()
