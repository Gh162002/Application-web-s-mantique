# EduPath — Scénario de démonstration (validation finale)

Durée conseillée : **8 à 10 minutes**. Lancer Fuseki **puis** Django avant d'entrer dans la salle
(voir README §3) et vérifier la pastille 🟢 *Connecté à Fuseki*.

## Le fil rouge
> « Ghada est étudiante en Génie Informatique. Elle veut se spécialiser en Deep Learning.
> Que lui manque-t-il, et que doit-elle suivre ? EduPath répond grâce à l'ontologie. »

| # | Étape | Ce qu'on montre | Critère |
|---|---|---|---|
| 1 | **Protégé** : ouvrir `EduPath_final.owl` | Classes, ObjectProperty / DataProperty, axiomes (disjonctions, Equivalent To, inverse, transitive). Lancer **HermiT** → Sami classé *Apprenant*, ML classé *CoursAvance*. | Ontologie / Individus |
| 2 | **Fuseki** http://localhost:3030 | Dataset `/edupath`, une requête rapide dans l'onglet *query*. | Communication |
| 3 | **Tableau de bord** | Compteurs (requêtes `COUNT … GROUP BY`), schéma de l'architecture. | Interfaces |
| 4 | **Assistant** : « Quelles compétences possède Ghada ? » | Résultat + les 5 étapes du NLP (tokens, lemmes, entités, intention, SPARQL). | API IA |
| 5 | **Assistant** : « Que manque-t-il à Ghada pour suivre le deep learning ? » | Réponse : compétence ML manquante + cours conseillé. | API IA |
| 6 | **Assistant** : « Qui enseigne pyhton ? » (faute volontaire) | Correction automatique « pyhton → python ». | API IA / valeur ajoutée |
| 7 | **Recommandation** : Ghada → Deep Learning | Compétences acquises, manquantes, parcours ordonné *Statistiques → Machine Learning → Deep Learning* (propriété transitive `precede`). | Valeur ajoutée |
| 8 | **Cours** : filtres | Niveau = Avancé, puis recherche « learning », puis durée max 35 h. Ouvrir « Voir la requête SPARQL ». | SPARQL (R + filtres) |
| 9 | **Cours** : + Nouveau cours | « Introduction à React », Pratique, Avancé, 32 h, enseignant Karim Trabelsi, prérequis Développement Web → montrer `INSERT DATA` + règles d'inférence. | SPARQL (C) |
| 10 | **Assistant** : « Qui enseigne React ? » | Le NLP reconnaît immédiatement le nouveau cours. | NLP dynamique |
| 11 | **Cours** : Modifier React (niveau Intermédiaire) puis Supprimer | Montrer `DELETE {…} INSERT {…} WHERE` puis `DELETE WHERE`. | SPARQL (U, D) |
| 12 | **Graphe** | Visualisation interactive des individus et des relations. | Interfaces / valeur ajoutée |
| 13 | **Console SPARQL** | Exemple « Transitivité de precede » ou « ASK : Ghada est-elle une Personne ? ». | SPARQL |

## Questions à tester dans l'assistant (toutes vérifiées)
- Qui enseigne le machine learning ?
- Quels cours enseigne Karim Trabelsi ?
- Quels sont les prérequis du deep learning ?
- Quels cours sont avancés ? · Les cours pratiques de niveau débutant
- Les cours de moins de 35 heures · Quels cours durent plus de 40 heures ?
- Qui suit la formation data analyst ? · Quelle formation suit Yasmine ?
- Quelles compétences possède Ghada ? · Qui maîtrise le SQL ? · Quels apprenants connaissent Python ?
- Quels cours contient le parcours IA ? · Quels cours dans la formation génie informatique ?
- Quelles ressources utilise le cours Python ? · Comment est l'examen de machine learning ?
- Quels cours faut-il suivre avant le NLP ? · Que suivre après Python ?
- Que manque-t-il à Ghada pour suivre le deep learning ? · Quels cours recommander à Rami ?
- Combien de cours ? · Combien de cours avancés ? · Combien d'apprenants ?
- Quelles formations sont certifiantes ? · Liste des enseignants · Parle-moi de Django

## Répartition proposée (la note est individuelle : chacun présente SA partie)
| Membre | Partie | Fichiers | Doit savoir expliquer |
|---|---|---|---|
| 1 | Ontologie & individus | `ontologie/*`, Protégé | classes, propriétés, axiomes, HermiT, `enrichir_ontologie.py` (Owlready2) |
| 2 | Requêtes SPARQL (CRUD) | `core/services.py` | INSERT DATA, DELETE/INSERT WHERE, DELETE WHERE, FILTER, OPTIONAL, GROUP_CONCAT, FILTER NOT EXISTS |
| 3 | Module NLP | `core/nlp/traducteur.py` | spaCy (lemmes, POS, PhraseMatcher), difflib, intentions, gabarits SPARQL |
| 4 | Back-end & communication | `views.py`, `urls.py`, `sparql_client.py`, `charger_fuseki` | API JSON, SPARQLWrapper, endpoints Fuseki /query et /update, mode local |
| 5 | Front-end & valeur ajoutée | `templates/`, `static/`, page Recommandation | fetch/JSON, CSRF, recommandation de parcours, graphe vis-network |

## Questions probables du jury (réponses courtes)
- **Pourquoi pas OpenAI/Gemini ?** Interdit par la consigne : la conversion repose sur spaCy (lemmatisation, POS,
  PhraseMatcher) + règles d'intention + gabarits SPARQL. Rien n'est envoyé à un LLM.
- **D'où viennent les entités reconnues ?** D'une requête SPARQL sur Fuseki au démarrage (titres, noms) : si on
  ajoute un cours, il est reconnu tout de suite.
- **Comment Fuseki connaît les déductions de HermiT ?** `enrichir_ontologie.py` lance HermiT avec Owlready2 et exporte
  les faits déduits dans `edupath_infere.ttl`. Pour les nouvelles données, des règles SPARQL `INSERT … WHERE`
  reproduisent les principales déductions (classes définies, inverse, transitivité).
- **Comment le front communique avec le back ?** `fetch()` en JSON vers `/api/...` (avec jeton CSRF) ; Django exécute
  le SPARQL avec SPARQLWrapper sur `http://localhost:3030/edupath/query` ou `/update` et renvoie du JSON.
- **Protection contre l'injection SPARQL ?** Les valeurs saisies passent par `rdflib.Literal(...).n3()` (échappement)
  et les identifiants sont validés par une expression régulière.
