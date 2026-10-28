# EduPath — Application Web sémantique (Éducation et Formation)

Projet Web Sémantique — 5TWIN — ESPRIT 2026/2027
Équipe : Med Amine Chniti · Ghada Mahmoud · Ons Kouchtane · Marwa Laabidi · Sahar Boughanmi

**Technologies : Protégé · OWL · HermiT · Python / Django · Apache Jena Fuseki · SPARQL · spaCy (NLP)**

```
Front-end (templates Django + JS)  ⇄  Back-end Django (API JSON + module NLP spaCy)  ⇄  Fuseki (SPARQL)  ⇠  Ontologie EduPath (Protégé/OWL)
```

---

## 1. Contenu du projet

```
edupath_app/
├── ontologie/
│   ├── EduPath.owx              # ontologie Protégé (classes, propriétés, axiomes)
│   ├── enrichir_ontologie.py    # intégration de données (Owlready2) + raisonneur HermiT + export
│   ├── EduPath_final.owl        # ontologie complète (68 individus) -> à ouvrir dans Protégé
│   └── edupath_infere.ttl       # faits déclarés + faits déduits par HermiT -> à charger dans Fuseki
├── core/
│   ├── nlp/traducteur.py        # module NLP/TALN : question en français -> requête SPARQL (spaCy)
│   ├── sparql_client.py         # communication avec Fuseki (SPARQLWrapper, résultats JSON)
│   ├── services.py              # toutes les requêtes SPARQL (CRUD, filtres, recherche, recommandation)
│   ├── views.py / urls.py       # API JSON (back-end) + pages (front-end)
│   ├── templates/core/*.html    # interfaces graphiques
│   ├── static/core/             # CSS + JavaScript (appels fetch vers l'API)
│   └── management/commands/charger_fuseki.py
├── edupath_site/settings.py     # configuration (URL Fuseki, dataset...)
└── requirements.txt
```

---

## 2. Installation (une seule fois)

Prérequis : **Python 3.11, 3.12 ou 3.13** et **Java 17+** (pour Fuseki et HermiT).

```bash
cd edupath_app
python -m venv venv
venv\Scripts\activate            # Windows   (Linux/Mac : source venv/bin/activate)
pip install -r requirements.txt
python -m spacy download fr_core_news_sm
python manage.py migrate
```

### Installer Fuseki
1. Télécharger **Apache Jena Fuseki** : https://jena.apache.org/download/ → `apache-jena-fuseki-5.x.x.zip`
2. Dézipper (par exemple dans `C:\fuseki`).

---

## 3. Lancement (à chaque démo)

**Terminal 1 — Fuseki** (dataset `edupath` en mémoire, mises à jour autorisées, ontologie déjà chargée) :
```bash
cd C:\fuseki
fuseki-server.bat --update --file=CHEMIN\edupath_app\ontologie\edupath_infere.ttl /edupath
# Linux/Mac : ./fuseki-server --update --file=.../edupath_infere.ttl /edupath
```
Vérifier dans le navigateur : http://localhost:3030 → dataset `/edupath`.

> Variante : créer le dataset `edupath` depuis l'interface web de Fuseki (http://localhost:3030 → *new dataset*),
> puis charger les données avec : `python manage.py charger_fuseki`

**Terminal 2 — Django** :
```bash
cd edupath_app
venv\Scripts\activate
python manage.py runserver
```
Ouvrir **http://127.0.0.1:8000**. En bas du menu à gauche : 🟢 *Connecté à Fuseki*.

> Si Fuseki n'est pas lancé, l'application bascule automatiquement en **mode local** (graphe rdflib en mémoire,
> pastille orange) pour ne jamais bloquer la démo. Pour la validation, lancez bien Fuseki.

Paramètres modifiables par variables d'environnement : `FUSEKI_URL` (défaut `http://localhost:3030`),
`FUSEKI_DATASET` (défaut `edupath`), `FUSEKI_USER` / `FUSEKI_PASSWORD`, `SPARQL_BACKEND=local`.

---

## 4. Régénérer l'ontologie (si vous la modifiez dans Protégé)

```bash
cd ontologie
python enrichir_ontologie.py EduPath.owx
```
Le script : charge l'ontologie → ajoute les individus → sauvegarde `EduPath_final.owl` → lance **HermiT** →
exporte `edupath_infere.ttl` (types déduits, propriétés inverses, transitivité de `precede`...).

---

## 5. Fonctionnalités et correspondance avec la grille de validation

| Critère (points) | Où le montrer | Détail |
|---|---|---|
| **Requêtes SPARQL (4)** | Pages *Cours*, *Apprenants*, *Console SPARQL* | **C**reate `INSERT DATA` · **R**ead `SELECT` + `FILTER`, `CONTAINS`, `GROUP_CONCAT`, `COUNT`, `FILTER NOT EXISTS` · **U**pdate `DELETE {…} INSERT {…} WHERE {…}` · **D**elete `DELETE WHERE`. Chaque page affiche la requête exécutée. |
| **Individus (2)** | Tableau de bord, Protégé | 68 individus : 10 cours, 6 apprenants, 4 enseignants, 4 formations, 11 compétences, 3 parcours, 8 ressources, 6 évaluations, programmes, modules, certifications. |
| **Scénario (2)** | voir `DEMO.md` | Scénario de démonstration de bout en bout. |
| **API IA / NLP (4)** | Page *Assistant* | spaCy : tokenisation, lemmatisation, POS, PhraseMatcher (entités lues dans l'ontologie) + difflib (fautes de frappe) → intention → gabarit SPARQL. **Aucune API de LLM.** Les 5 étapes sont affichées à l'écran. |
| **Interfaces graphiques (3)** | Toutes les pages | Tableau de bord, CRUD, assistant, recommandation, graphe, console. |
| **Communication BE ↔ FE (3)** | Toutes les pages | Le JavaScript appelle l'API JSON Django (`fetch`), Django interroge Fuseki (`SPARQLWrapper`) et renvoie du JSON. |
| **Valeur ajoutée (2)** | *Recommandation*, *Graphe*, règles | Recommandation de parcours (compétences manquantes + ordre via `precede` transitive) · mini-raisonneur SPARQL (règles `INSERT … WHERE` qui reproduisent HermiT sur les nouvelles données) · graphe interactif · correction des fautes de frappe. |

### API JSON (back-end)
| Méthode | URL | Rôle |
|---|---|---|
| GET | `/api/cours?q=&niveau=&type=&enseignant=&competence=&duree_max=` | recherche + filtres |
| POST / PUT / DELETE | `/api/cours`, `/api/cours/<id>` | créer / modifier / supprimer |
| GET / POST | `/api/apprenants` · PUT / DELETE `/api/apprenants/<id>` | CRUD apprenants |
| GET / POST | `/api/enseignants` · DELETE `/api/enseignants/<id>` | enseignants |
| POST | `/api/question` `{"question": "..."}` | NLP → SPARQL → résultats |
| GET | `/api/recommandation?apprenant=Ghada&cours=DeepLearning` | recommandation |
| GET | `/api/graphe`, `/api/stats`, `/api/options` | visualisation, statistiques |
| POST | `/api/console`, `/api/regles` | console SPARQL, règles d'inférence |

---

## 6. Le module NLP en bref (à savoir expliquer)

`core/nlp/traducteur.py` — classe `TraducteurSPARQL`

1. **Analyse linguistique (spaCy `fr_core_news_sm`)** : la question est découpée en tokens, chaque mot est
   lemmatisé (« enseigne » → « enseigner ») et reçoit sa catégorie grammaticale (POS). Les nombres sont détectés.
2. **Reconnaissance des entités** : un `PhraseMatcher` spaCy est construit **à partir des données de Fuseki**
   (titres des cours, noms des personnes, formations, compétences, parcours) + des synonymes (« ML », « BD », « NLP »…).
   Les fautes de frappe sont corrigées avec `difflib` (« pyhton » → « python »).
3. **Détection de l'intention** : des règles combinent les lemmes (qui, enseigner, prérequis, avant, après,
   combien…) et les types d'entités trouvées (Cours, Apprenant, Enseignant…). 20+ intentions.
4. **Génération SPARQL** : chaque intention a un gabarit SPARQL ; on y insère les URIs des entités reconnues.
5. **Exécution** sur Fuseki puis affichage des résultats.

Quand on ajoute un cours ou une personne, le dictionnaire du NLP est rechargé : la nouvelle entité est
immédiatement reconnue dans les questions.
