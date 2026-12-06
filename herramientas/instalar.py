"""Instalador de "Galería de referencias" para Krita.

Copia el plugin a la carpeta de plugins de Python de Krita y lo activa. No descarga nada ni toca
tus imágenes. El estilo de maniquí para Krita AI Diffusion lo añade el propio plugin al abrir Krita.

Uso:  python instalar.py [--desinstalar] [--probar] [--krita-datos RUTA] [--kritarc RUTA]
"""

import argparse
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # carpeta del paquete
APPDATA = Path(os.environ.get("APPDATA", ""))
LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", ""))
NOMBRE = "galeria_referencias"
CLAVE = f"enable_{NOMBRE}"
ESTILO = "galeria-maniqui.json"

sys.dont_write_bytecode = True   # no dejar __pycache__ en el paquete


def _windows_en_espanol():
    try:
        return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A
    except Exception:
        return True


ES = _windows_en_espanol()


def say(es="", en=None):
    """Escribe el mensaje en español, o en inglés si Windows no está en español."""
    print(es if ES or en is None else en, flush=True)


def krita_abierto():
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq krita.exe"], capture_output=True, text=True).stdout
        return "krita.exe" in out.lower()
    except Exception:
        return False


def leer_json(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def activar(kritarc: Path, valor: bool, probar: bool):
    """Pone enable_galeria_referencias=true/false en la sección [python] de kritarc."""
    linea = f"{CLAVE}={'true' if valor else 'false'}"
    if not kritarc.exists():
        say(f"AVISO: no encuentro {kritarc} (¿Krita no se ha abierto nunca?).",
            f"WARNING: {kritarc} not found (has Krita never been opened?).")
        say("Actívalo a mano: Preferencias > Configurar Krita > Gestor de complementos de Python > Galería de referencias.",
            "Enable it by hand: Settings > Configure Krita > Python Plugin Manager > Reference Gallery.")
        return
    texto = kritarc.read_text(encoding="utf-8", errors="surrogateescape")
    if re.search(rf"^{CLAVE}=", texto, flags=re.M):
        nuevo = re.sub(rf"^{CLAVE}=.*$", linea, texto, flags=re.M)
    elif re.search(r"^\[python\]\s*$", texto, flags=re.M):
        nuevo = re.sub(r"^(\[python\]\s*)$", rf"\1\n{linea}", texto, count=1, flags=re.M)
    else:
        nuevo = texto.rstrip("\n") + f"\n\n[python]\n{linea}\n"
    if nuevo == texto:
        say(f"Krita: el complemento ya estaba {'activado' if valor else 'desactivado'}.",
            f"Krita: the plugin was already {'enabled' if valor else 'disabled'}.")
        return
    if probar:
        say(f"Krita: se {'activaría' if valor else 'desactivaría'} el complemento en {kritarc}",
            f"Krita: the plugin would be {'enabled' if valor else 'disabled'} in {kritarc}")
        return
    copia = kritarc.with_name(kritarc.name + f".antes_{NOMBRE}")
    shutil.copy2(kritarc, copia)
    kritarc.write_text(nuevo, encoding="utf-8", errors="surrogateescape", newline="")
    say(f"Krita: complemento {'activado' if valor else 'desactivado'} (copia de la configuración: {copia.name}).",
        f"Krita: plugin {'enabled' if valor else 'disabled'} (settings backup: {copia.name}).")


def informe(datos: Path, destino: Path):
    """Dice cómo está todo. No cambia nada."""
    say("")
    instalado = (destino / "galeria.py").exists()
    say("Plugin: " + ("instalado" if instalado else "no instalado"),
        "Plugin: " + ("installed" if instalado else "not installed"))
    if instalado:
        propios = sorted(p.name for p in (destino / "idiomas").glob("*.json")
                         if not (HERE / "plugin" / NOMBRE / "idiomas" / p.name).exists())
        if propios:
            say("  Idiomas añadidos por ti (se conservan al actualizar): " + ", ".join(propios),
                "  Languages you added (kept when updating): " + ", ".join(propios))

    ajustes = leer_json(datos / "galeria_referencias.json")
    carpeta = ajustes.get("carpeta") or ""
    por_defecto = Path.home() / "Pictures" / "Referencias"   # la que usa el plugin si no se ha elegido otra
    if not carpeta and por_defecto.is_dir():
        say(f"Carpeta de la galería: {por_defecto} (la de por defecto)",
            f"Gallery folder: {por_defecto} (the default one)")
    elif carpeta:
        estado = "existe" if os.path.isdir(carpeta) else "NO EXISTE"
        say(f"Carpeta de la galería: {carpeta} ({estado})",
            f"Gallery folder: {carpeta} ({'exists' if os.path.isdir(carpeta) else 'DOES NOT EXIST'})")
    else:
        say("Carpeta de la galería: sin elegir (se elige en el panel con «Carpeta…»).",
            "Gallery folder: not chosen yet (choose it in the panel with “Folder…”).")

    if not (datos / "pykrita" / "ai_diffusion" / "__init__.py").exists():
        say("Krita AI Diffusion: no instalado. La galería funciona igual; solo hace falta para crear poses con IA",
            "Krita AI Diffusion: not installed. The gallery works anyway; it is only needed to create poses with AI")
        say("  (https://github.com/Acly/krita-ai-diffusion).")
        return
    say("Krita AI Diffusion: instalado.", "Krita AI Diffusion: installed.")
    estilo = datos / "ai_diffusion" / "styles" / ESTILO
    if estilo.exists():
        nombre = leer_json(estilo).get("name", ESTILO)
        say(f"  Estilo «{nombre}»: añadido.", f"  Style “{nombre}”: added.")
    else:
        say("  Estilo de maniquí: se añadirá solo la próxima vez que abras Krita.",
            "  Mannequin style: it will be added the next time you open Krita.")


def instalar(datos: Path, destino: Path, escritorio: Path, probar: bool):
    origen = HERE / "plugin" / NOMBRE
    if probar:
        say(("Plugin: ya instalado, se actualizaría" if destino.exists() else "Plugin: se instalaría") + f" en {destino}",
            ("Plugin: already installed, it would be updated" if destino.exists() else "Plugin: it would be installed")
            + f" in {destino}")
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    copia = None
    if destino.exists():
        sello = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        copia = datos / "copias_plugin" / f"{NOMBRE}_antes_{sello}"
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(destino, copia, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(destino)
        say(f"Copia de la versión anterior: {copia}", f"Backup of the previous version: {copia}")
    shutil.copytree(origen, destino, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(HERE / "plugin" / f"{NOMBRE}.desktop", escritorio)
    # Los idiomas que hayas añadido tú (fr.json…) no vienen en el paquete: se recuperan de la copia.
    if copia is not None:
        for viejo in (copia / "idiomas").glob("*.json"):
            nuevo = destino / "idiomas" / viejo.name
            if not nuevo.exists():
                shutil.copy2(viejo, nuevo)
                say(f"Idioma conservado: {viejo.name}", f"Language kept: {viejo.name}")
    say(f"Plugin instalado en {destino}", f"Plugin installed in {destino}")


def desinstalar(destino: Path, escritorio: Path, probar: bool):
    if probar:
        say("Se borraría: " + (str(destino) if destino.exists() else "(nada, no está instalado)"),
            "It would delete: " + (str(destino) if destino.exists() else "(nothing, not installed)"))
        return
    if destino.exists():
        shutil.rmtree(destino)
    if escritorio.exists():
        escritorio.unlink()
    say(f"Plugin eliminado de {destino.parent}", f"Plugin removed from {destino.parent}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desinstalar", action="store_true")
    ap.add_argument("--probar", action="store_true", help="solo comprobar, sin cambiar nada")
    ap.add_argument("--krita-datos", default=str(APPDATA / "krita"), help="carpeta de recursos de Krita")
    ap.add_argument("--kritarc", default=str(LOCALAPPDATA / "kritarc"))
    ap.add_argument("--sin-comprobar-krita", action="store_true")
    args = ap.parse_args()
    if args.probar:
        say("=== Comprobar 'Galería de referencias' para Krita ===", "=== Check 'Reference Gallery' for Krita ===")
    elif args.desinstalar:
        say("=== Desinstalar 'Galería de referencias' de Krita ===", "=== Uninstall 'Reference Gallery' from Krita ===")
    else:
        say("=== Instalar 'Galería de referencias' para Krita ===", "=== Install 'Reference Gallery' for Krita ===")

    datos = Path(args.krita_datos)
    pykrita = datos / "pykrita"
    if not datos.exists():
        say(f"ERROR: no encuentro la carpeta de Krita en {datos}", f"ERROR: Krita folder not found at {datos}")
        say('Abre Krita una vez o indica la ruta con --krita-datos "RUTA\\krita".',
            'Open Krita once, or give the path with --krita-datos "PATH\\krita".')
        return 1
    say(f"Carpeta de plugins de Krita: {pykrita}", f"Krita plugin folder: {pykrita}")

    if not args.probar and not args.sin_comprobar_krita and krita_abierto():
        say("ERROR: Krita está abierto. Ciérralo del todo y vuelve a ejecutar esto.",
            "ERROR: Krita is open. Close it completely and run this again.")
        return 1

    destino = pykrita / NOMBRE
    escritorio = pykrita / f"{NOMBRE}.desktop"
    kritarc = Path(args.kritarc)

    if args.desinstalar:
        desinstalar(destino, escritorio, args.probar)
        activar(kritarc, False, args.probar)
        say("")
        say("No se borran tus imágenes, los ajustes de la galería (galeria_referencias.json) ni el estilo",
            "Your images, the gallery settings (galeria_referencias.json) and the mannequin style")
        say("de maniquí de AI Diffusion: si ya no lo quieres, bórralo desde su lista de estilos.",
            "in AI Diffusion are not deleted: if you no longer want the style, delete it from its style list.")
        return 0

    instalar(datos, destino, escritorio, args.probar)
    if args.probar:
        activar(kritarc, True, True)
        informe(datos, destino)
        return 0
    activar(kritarc, True, False)
    informe(datos, destino)
    say("")
    say("Listo. Abre Krita: el panel 'Galería de referencias' sale a la derecha",
        "Done. Open Krita: the 'Reference Gallery' panel appears on the right")
    say("(si no, Preferencias > Paneles > Galería de referencias). El botón «?» del panel explica todo.",
        "(if not, Settings > Dockers > Reference Gallery). The “?” button in the panel explains everything.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
