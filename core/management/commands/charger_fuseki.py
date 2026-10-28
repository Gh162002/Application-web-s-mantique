"""
Charge l'ontologie EduPath (faits déclarés + faits déduits par HermiT) dans Fuseki.

    python manage.py charger_fuseki
    python manage.py charger_fuseki --fichier ontologie/edupath_infere.ttl

Utilise le protocole « Graph Store » de Fuseki : PUT  http://localhost:3030/edupath/data?default
(remplace le contenu du graphe par défaut).
"""
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core import sparql_client


class Command(BaseCommand):
    help = "Charge le fichier Turtle de l'ontologie EduPath dans le dataset Fuseki"

    def add_arguments(self, parser):
        parser.add_argument("--fichier", default=str(settings.EDUPATH_TTL))

    def handle(self, *args, **opts):
        url = f"{settings.FUSEKI_URL}/{settings.FUSEKI_DATASET}/data?default"
        with open(opts["fichier"], "rb") as f:
            donnees = f.read()
        auth = (settings.FUSEKI_USER, settings.FUSEKI_PASSWORD) if settings.FUSEKI_USER else None
        try:
            r = requests.put(url, data=donnees, headers={"Content-Type": "text/turtle; charset=utf-8"},
                             auth=auth, timeout=30)
        except requests.ConnectionError:
            raise CommandError(f"Fuseki ne répond pas sur {settings.FUSEKI_URL}. Lancez d'abord fuseki-server.")
        if r.status_code >= 300:
            raise CommandError(f"Erreur Fuseki {r.status_code} : {r.text[:300]}")
        sparql_client.reinitialiser_mode()
        _, lignes = sparql_client.select("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")
        self.stdout.write(self.style.SUCCESS(f"OK : {lignes[0]['n']} triplets chargés dans {url}"))
