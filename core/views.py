"""
Vues Django :
  - pages HTML (front-end)  : rendues par des templates, puis le JavaScript appelle l'API
  - API JSON (back-end)     : /api/... -> exécutent les requêtes SPARQL sur Fuseki
"""
import json
import time

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from . import services, sparql_client
from .nlp.traducteur import TraducteurSPARQL

_traducteur = None


def traducteur(recharger=False):
    """Le module NLP est chargé une seule fois ; son dictionnaire d'entités vient de Fuseki."""
    global _traducteur
    if _traducteur is None:
        _traducteur = TraducteurSPARQL(services.catalogue_entites())
    elif recharger:
        _traducteur.charger_catalogue(services.catalogue_entites())
    return _traducteur


def _corps(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return {}


def api(fonction):
    """Décorateur : renvoie toujours du JSON, avec gestion d'erreur."""
    def wrapper(request, *args, **kwargs):
        try:
            return JsonResponse(fonction(request, *args, **kwargs), json_dumps_params={"ensure_ascii": False})
        except ValueError as e:
            return JsonResponse({"erreur": str(e)}, status=400)
        except Exception as e:  # noqa
            return JsonResponse({"erreur": f"{type(e).__name__} : {e}"}, status=500)
    wrapper.__name__ = fonction.__name__
    return wrapper


# =========================================================== PAGES (front-end)
def page(nom):
    def vue(request):
        return render(request, f"core/{nom}.html", {"page": nom})
    vue.__name__ = "page_" + nom
    return vue


# =========================================================== API (back-end)
@api
def api_statut(request):
    from django.conf import settings
    return {"source": sparql_client.mode(), "endpoint": settings.FUSEKI_QUERY_URL}


@api
def api_stats(request):
    return services.statistiques()


@api
def api_options(request):
    return services.options()


@require_http_methods(["GET", "POST"])
@api
def api_cours(request):
    if request.method == "POST":                                             # CREATE
        ident, requetes = services.creer_cours(_corps(request))
        traducteur(recharger=True)
        return {"id": ident, "message": "Cours créé", "sparql": requetes}
    g = request.GET                                                          # READ + filtres
    lignes, q = services.lister_cours(g.get("q", ""), g.get("niveau", ""), g.get("type", ""),
                                      g.get("duree_max", ""), g.get("enseignant", ""), g.get("competence", ""))
    return {"resultats": lignes, "sparql": [q]}


@require_http_methods(["GET", "PUT", "DELETE"])
@api
def api_cours_detail(request, ident):
    if request.method == "PUT":                                              # UPDATE
        requetes = services.modifier_cours(ident, _corps(request))
        traducteur(recharger=True)
        return {"message": "Cours modifié", "sparql": requetes}
    if request.method == "DELETE":                                           # DELETE
        requetes = services.supprimer_individu(ident)
        traducteur(recharger=True)
        return {"message": "Cours supprimé", "sparql": requetes}
    fiche, requetes = services.detail_cours(ident)
    return {"cours": fiche, "sparql": requetes}


@require_http_methods(["GET", "POST"])
@api
def api_apprenants(request):
    if request.method == "POST":
        ident, requetes = services.creer_personne(_corps(request), "Apprenant")
        traducteur(recharger=True)
        return {"id": ident, "message": "Apprenant créé", "sparql": requetes}
    lignes, q = services.lister_apprenants(request.GET.get("q", ""), request.GET.get("formation", ""))
    return {"resultats": lignes, "sparql": [q]}


@require_http_methods(["PUT", "DELETE"])
@api
def api_apprenant_detail(request, ident):
    if request.method == "PUT":
        requetes = services.modifier_apprenant(ident, _corps(request))
        message = "Apprenant modifié"
    else:
        requetes = services.supprimer_individu(ident)
        message = "Apprenant supprimé"
    traducteur(recharger=True)
    return {"message": message, "sparql": requetes}


@require_http_methods(["GET", "POST"])
@api
def api_enseignants(request):
    if request.method == "POST":
        ident, requetes = services.creer_personne(_corps(request), "Enseignant")
        traducteur(recharger=True)
        return {"id": ident, "message": "Enseignant créé", "sparql": requetes}
    lignes, q = services.lister_enseignants()
    return {"resultats": lignes, "sparql": [q]}


@require_http_methods(["DELETE"])
@api
def api_enseignant_detail(request, ident):
    requetes = services.supprimer_individu(ident)
    traducteur(recharger=True)
    return {"message": "Enseignant supprimé", "sparql": requetes}


@require_http_methods(["POST"])
@api
def api_question(request):
    """Module NLP : question en langage naturel -> SPARQL -> résultats (lecture ou CRUD)."""
    question = (_corps(request).get("question") or "").strip()
    if not question:
        raise ValueError("Posez une question.")
    t0 = time.time()
    traduction = traducteur().traduire(question)
    colonnes, lignes, message, avertissement = [], [], "", ""
    sparql = traduction.get("sparql")
    action = traduction.get("action")
    if action:
        if action["type"] == "erreur":
            raise ValueError(action["message"])
        ident, requetes, message, avertissement, sparql = _executer_action(action)
        colonnes, lignes = sparql_client.select(sparql) if sparql and ident else ([], [])
        lignes = [{k: (services.court(v) if isinstance(v, str) and v.startswith(services.EDU) else v)
                   for k, v in l.items()} for l in lignes]
        return {"question": question, "analyse": traduction["analyse"], "sparql": requetes[0] if requetes else sparql,
                "colonnes": colonnes, "resultats": lignes, "message": message, "avertissement": avertissement,
                "duree_ms": int((time.time() - t0) * 1000)}
    if sparql:
        colonnes, lignes = sparql_client.select(sparql)
        lignes = [{k: (services.court(v) if isinstance(v, str) and v.startswith(services.EDU) else v)
                   for k, v in l.items()} for l in lignes]
    return {"question": question, "analyse": traduction["analyse"],
            "sparql": sparql, "colonnes": colonnes, "resultats": lignes,
            "duree_ms": int((time.time() - t0) * 1000)}


def _executer_action(action):
    from .nlp.traducteur import PREFIXES
    t = action["type"]
    avertissement = action.get("avertissement") or ""
    if t == "creer_apprenant":
        ident, requetes = services.creer_personne(action["donnees"], "Apprenant")
        traducteur(recharger=True)
        lecture = PREFIXES + (
            f"SELECT ?apprenant ?nom ?email ?formation WHERE {{\n"
            f"  BIND(edu:{ident} AS ?apprenant)\n"
            f"  ?apprenant edu:nom ?nom .\n"
            f"  OPTIONAL {{ ?apprenant edu:email ?email }}\n"
            f"  OPTIONAL {{ ?apprenant edu:suitFormation ?formation }}\n}}")
        return ident, requetes, f"Apprenant « {action['donnees']['nom']} » ajouté.", avertissement, lecture
    if t == "creer_enseignant":
        ident, requetes = services.creer_personne(action["donnees"], "Enseignant")
        traducteur(recharger=True)
        lecture = PREFIXES + (
            f"SELECT ?enseignant ?nom ?email WHERE {{\n"
            f"  BIND(edu:{ident} AS ?enseignant) ?enseignant edu:nom ?nom .\n"
            f"  OPTIONAL {{ ?enseignant edu:email ?email }}\n}}")
        return ident, requetes, f"Enseignant « {action['donnees']['nom']} » ajouté.", avertissement, lecture
    if t == "creer_cours":
        ident, requetes = services.creer_cours(action["donnees"])
        traducteur(recharger=True)
        lecture = PREFIXES + (
            f"SELECT ?cours ?titre ?niveau ?duree WHERE {{\n"
            f"  BIND(edu:{ident} AS ?cours) ?cours edu:titre ?titre ; edu:niveau ?niveau ; edu:duree ?duree .\n}}")
        return ident, requetes, f"Cours « {action['donnees']['titre']} » ajouté.", avertissement, lecture
    if t == "supprimer":
        requetes = services.supprimer_individu(action["ident"])
        traducteur(recharger=True)
        return action["ident"], requetes, f"{action['classe']} « {action.get('label') or action['ident']} » supprimé.", "", None
    raise ValueError("Action non reconnue.")


@api
def api_recommandation(request):
    res, requetes = services.recommandation(request.GET.get("apprenant", ""), request.GET.get("cours", ""))
    return {**res, "sparql": requetes}


@api
def api_graphe(request):
    g, q = services.graphe()
    return {**g, "sparql": [q]}


@api
def api_graphe_individu(request, ident):
    g, q = services.graphe_individu(ident)
    return {**g, "sparql": [q]}


@require_http_methods(["POST"])
@api
def api_console(request):
    colonnes, lignes = services.console(_corps(request).get("requete", ""))
    lignes = [{k: (services.court(v) if isinstance(v, str) and v.startswith(services.EDU) else v)
               for k, v in l.items()} for l in lignes]
    return {"colonnes": colonnes, "resultats": lignes}


@require_http_methods(["POST"])
@api
def api_regles(request):
    return {"message": "Règles d'inférence appliquées", "sparql": services.appliquer_regles()}
