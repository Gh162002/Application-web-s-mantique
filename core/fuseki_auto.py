"""Démarre Apache Jena Fuseki automatiquement avec Django (runserver local)."""
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

FUSEKI_VERSION = "6.2.0"
FUSEKI_ZIP_URL = f"https://dlcdn.apache.org/jena/binaries/apache-jena-fuseki-{FUSEKI_VERSION}.zip"
FUSEKI_DIRNAME = f"apache-jena-fuseki-{FUSEKI_VERSION}"


def _home_fuseki():
    return Path.home() / ".edupath" / "fuseki"


def _exe_dans(dossier):
    dossier = Path(dossier)
    for nom in ("fuseki-server.bat", "fuseki-server"):
        p = dossier / nom
        if p.is_file():
            return p
    return None


def _chercher():
    env = os.environ.get("FUSEKI_HOME")
    racines = []
    if env:
        racines.append(Path(env))
    racines += [
        _home_fuseki() / FUSEKI_DIRNAME,
        Path(r"C:\fuseki"),
        Path(r"C:\apache-jena-fuseki"),
    ]
    from django.conf import settings
    racines.append(settings.BASE_DIR / "outils" / "fuseki" / FUSEKI_DIRNAME)
    for racine in racines:
        exe = _exe_dans(racine)
        if exe:
            return exe
        if racine.exists():
            for enfant in racine.glob("apache-jena-fuseki-*"):
                exe = _exe_dans(enfant)
                if exe:
                    return exe
    return None


def _installer():
    dest = _home_fuseki()
    dest.mkdir(parents=True, exist_ok=True)
    zip_path = dest / f"{FUSEKI_DIRNAME}.zip"
    if not zip_path.exists() or zip_path.stat().st_size < 1_000_000:
        print("Téléchargement d'Apache Jena Fuseki (une seule fois)…")
        urlretrieve(FUSEKI_ZIP_URL, zip_path)
    cible = dest / FUSEKI_DIRNAME
    if not _exe_dans(cible):
        print("Extraction de Fuseki…")
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(dest)
    exe = _exe_dans(cible)
    if not exe:
        raise FileNotFoundError(f"fuseki-server introuvable dans {cible}")
    return exe


def _en_ligne():
    from django.conf import settings
    from SPARQLWrapper import JSON, SPARQLWrapper
    try:
        sw = SPARQLWrapper(settings.FUSEKI_QUERY_URL)
        sw.setQuery("ASK { ?s ?p ?o }")
        sw.setReturnFormat(JSON)
        sw.setTimeout(2)
        sw.query().convert()
        return True
    except Exception:
        return False


def demarrer():
    """Lance Fuseki si on est en `runserver` local et qu'il n'écoute pas encore."""
    from django.conf import settings

    if getattr(settings, "SUR_RENDER", False):
        return
    if os.environ.get("SPARQL_BACKEND", "").lower() == "local":
        return
    if os.environ.get("RUN_MAIN") != "true":
        return
    if "runserver" not in sys.argv:
        return
    if _en_ligne():
        return

    exe = _chercher()
    if exe is None:
        try:
            exe = _installer()
        except Exception as err:
            print(f"Fuseki non lancé automatiquement ({err}). Mode local rdflib.")
            return

    ttl = Path(settings.EDUPATH_TTL)
    args = [str(exe), "--update", f"--file={ttl}", f"/{settings.FUSEKI_DATASET}"]
    kwargs = {
        "cwd": str(exe.parent),
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(args, **kwargs)

    for _ in range(40):
        time.sleep(0.5)
        if _en_ligne():
            from core.sparql_client import reinitialiser_mode
            reinitialiser_mode()
            print("Fuseki démarré automatiquement sur", settings.FUSEKI_URL)
            return
    print("Fuseki n'a pas répondu à temps. L'application passera en mode local.")
