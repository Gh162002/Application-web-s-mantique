"""
Client SPARQL : communication entre le back-end Django et le serveur Fuseki.

- Requêtes de lecture (SELECT / ASK)  -> endpoint  http://localhost:3030/edupath/query
- Requêtes de mise à jour (INSERT / DELETE / UPDATE) -> endpoint http://localhost:3030/edupath/update
- Les résultats sont demandés au format JSON (SPARQL Results JSON) puis simplifiés.

Si Fuseki n'est pas joignable, on bascule automatiquement sur un graphe rdflib local
(chargé depuis ontologie/edupath_infere.ttl) pour que l'application reste utilisable.
"""
import threading

from django.conf import settings
from SPARQLWrapper import SPARQLWrapper, JSON, POST

_lock = threading.Lock()
_graphe_local = None
_mode = None          # "fuseki" ou "local"


def _local():
    global _graphe_local
    if _graphe_local is None:
        from rdflib import Graph
        _graphe_local = Graph()
        _graphe_local.parse(settings.EDUPATH_TTL, format="turtle")
    return _graphe_local


def mode():
    """Détecte (une fois) si Fuseki répond, sinon passe en mode local."""
    global _mode
    if _mode is None:
        if settings.SPARQL_BACKEND == "local":
            _mode = "local"
        else:
            try:
                sw = SPARQLWrapper(settings.FUSEKI_QUERY_URL)
                sw.setQuery("ASK { ?s ?p ?o }")
                sw.setReturnFormat(JSON)
                sw.setTimeout(3)
                sw.query().convert()
                _mode = "fuseki"
            except Exception:
                _mode = "local"
    return _mode


def reinitialiser_mode():
    global _mode
    _mode = None


def _valeur(cellule):
    """Convertit une cellule SPARQL JSON en valeur Python simple."""
    v = cellule["value"]
    dt = cellule.get("datatype", "")
    if dt.endswith(("#integer", "#int", "#long", "#decimal")):
        try:
            return int(v)
        except ValueError:
            return v
    return v


def select(requete):
    """Exécute un SELECT et renvoie (colonnes, lignes) ; chaque ligne est un dict."""
    if mode() == "fuseki":
        sw = SPARQLWrapper(settings.FUSEKI_QUERY_URL)
        sw.setQuery(requete)
        sw.setReturnFormat(JSON)
        data = sw.query().convert()
        colonnes = data["head"]["vars"]
        lignes = [{k: _valeur(c) for k, c in b.items()} for b in data["results"]["bindings"]]
        return colonnes, lignes
    with _lock:
        res = _local().query(requete)
        colonnes = [str(v) for v in res.vars]
        lignes = []
        for r in res:
            ligne = {}
            for c in colonnes:
                x = r[c]
                if x is None:
                    continue
                py = x.toPython() if hasattr(x, "toPython") else x
                ligne[c] = py if isinstance(py, int) and not isinstance(py, bool) else str(x)
            lignes.append(ligne)
        return colonnes, lignes


def ask(requete):
    if mode() == "fuseki":
        sw = SPARQLWrapper(settings.FUSEKI_QUERY_URL)
        sw.setQuery(requete)
        sw.setReturnFormat(JSON)
        return bool(sw.query().convert()["boolean"])
    with _lock:
        return bool(_local().query(requete).askAnswer)


def update(requete):
    """Exécute une requête SPARQL Update (INSERT DATA, DELETE WHERE, DELETE/INSERT...)."""
    if mode() == "fuseki":
        sw = SPARQLWrapper(settings.FUSEKI_UPDATE_URL)
        sw.setMethod(POST)
        sw.setQuery(requete)
        if settings.FUSEKI_USER:
            sw.setCredentials(settings.FUSEKI_USER, settings.FUSEKI_PASSWORD)
        sw.query()
        return
    with _lock:
        _local().update(requete)
