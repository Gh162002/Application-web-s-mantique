from django.urls import path
from . import views as v

urlpatterns = [
    # ---------------- pages (front-end)
    path("", v.page("accueil"), name="accueil"),
    path("cours/", v.page("cours"), name="cours"),
    path("personnes/", v.page("personnes"), name="personnes"),
    path("assistant/", v.page("assistant"), name="assistant"),
    path("parcours/", v.page("parcours"), name="parcours"),
    path("graphe/", v.page("graphe"), name="graphe"),
    path("sparql/", v.page("sparql"), name="sparql"),
    # ---------------- API JSON (back-end)
    path("api/statut", v.api_statut),
    path("api/stats", v.api_stats),
    path("api/options", v.api_options),
    path("api/cours", v.api_cours),
    path("api/cours/<str:ident>", v.api_cours_detail),
    path("api/apprenants", v.api_apprenants),
    path("api/apprenants/<str:ident>", v.api_apprenant_detail),
    path("api/enseignants", v.api_enseignants),
    path("api/enseignants/<str:ident>", v.api_enseignant_detail),
    path("api/question", v.api_question),
    path("api/recommandation", v.api_recommandation),
    path("api/graphe", v.api_graphe),
    path("api/graphe/<str:ident>", v.api_graphe_individu),
    path("api/console", v.api_console),
    path("api/regles", v.api_regles),
]
