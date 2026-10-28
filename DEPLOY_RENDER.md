# Déployer EduPath sur Render

EduPath = **Django + spaCy + SPARQL**. Fuseki est un serveur Java séparé : sur Render, le chemin simple et fiable est **1 service web Django** avec `SPARQL_BACKEND=local` (rdflib charge `ontologie/edupath_infere.ttl`). SPARQL, NLP et CRUD fonctionnent. Les données se rechargent depuis le TTL à chaque redémarrage du service.

---

## Étape 1 — Compte et GitHub

1. Créez un compte sur [https://render.com](https://render.com) (Login with GitHub).
2. Autorisez Render à voir le dépôt `Application-web-s-mantique`.
3. Sur votre PC, envoyez le code à GitHub :

```bash
git add -A
git status
git commit -m "Préparer le déploiement Render"
git push origin main
```

---

## Étape 2 — Nouveau Web Service

1. Dashboard Render → **New** → **Web Service**.
2. Connectez le repo **Application-web-s-mantique** (branche `main`).
3. Réglages :

| Champ | Valeur |
|---|---|
| Name | `edupath` |
| Region | Frankfurt (ou la plus proche) |
| Runtime | Python |
| Build Command | `bash build.sh` |
| Start Command | `gunicorn edupath_site.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --timeout 120` |
| Instance | **Starter** (recommandé : spaCy a besoin de RAM). Le plan Free peut planter (mémoire). |

---

## Étape 3 — Variables d’environnement

Dans **Environment** :

| Clé | Valeur |
|---|---|
| `SECRET_KEY` | Generate (bouton) ou une longue chaîne aléatoire |
| `DEBUG` | `False` |
| `SPARQL_BACKEND` | `local` |
| `PYTHON_VERSION` | `3.12.8` |
| `WEB_CONCURRENCY` | `1` |

`RENDER_EXTERNAL_HOSTNAME` est déjà fourni par Render (hosts + CSRF HTTPS).

---

## Étape 4 — Lancer le déploiement

1. **Create Web Service**.
2. Attendez le premier build (5–10 min) : installation spaCy + modèle `fr_core_news_sm`.
3. Logs : `Build successful` puis `Starting service`.
4. Ouvrez l’URL `https://edupath-xxxx.onrender.com`.

Pastille en bas : **Mode local (rdflib)** = normal avec `SPARQL_BACKEND=local`.

---

## Étape 5 — Vérifier

- Accueil / tableau de bord
- Assistant : « Donne les étudiants »
- Cours, graphe, SPARQL

Si le CSS ne charge pas : le build doit contenir `collectstatic`. Relancez un **Manual Deploy**.

---

## Option B — Fuseki en 2ᵉ service (avancé)

Un 2ᵉ **Web Service Docker** (image `stain/jena-fuseki`) + disque persistant, puis :

| Clé Django | Valeur |
|---|---|
| `SPARQL_BACKEND` | `fuseki` |
| `FUSEKI_URL` | `https://votre-fuseki.onrender.com` |
| `FUSEKI_DATASET` | `edupath` |
| `FUSEKI_USER` / `FUSEKI_PASSWORD` | identifiants Fuseki |

Ensuite chargez le TTL (`charger_fuseki`). Plus lourd, plus fragile (deux services qui s’endorment sur le plan Free). Pour une soutenance, **l’option A suffit**.

---

## Problèmes fréquents

- **Out of memory** → plan Starter, `WEB_CONCURRENCY=1`.
- **403 CSRF** sur POST → l’app utilise `RENDER_EXTERNAL_HOSTNAME` ; ne changez pas l’URL custom sans `CSRF_TRUSTED_ORIGINS`.
- **Service endormi (Free)** → le 1er clic met ~50 s à réveiller l’instance.
- **spaCy / build failed** → `PYTHON_VERSION=3.12.8`, pas 3.14.
- **CRUD perdu après redémarrage** → normal en mode local (TTL rechargé). Fuseki + disque pour persister.
