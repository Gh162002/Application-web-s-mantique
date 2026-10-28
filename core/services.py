"""
Couche « métier » : toutes les requêtes SPARQL de l'application EduPath.
Chaque fonction renvoie les données ET la requête exécutée (pour l'afficher dans l'interface).

  READ   : lister_cours (recherche + filtres), detail_cours, lister_apprenants, statistiques...
  CREATE : creer_cours, creer_apprenant        -> INSERT DATA
  UPDATE : modifier_cours, modifier_apprenant  -> DELETE { } INSERT { } WHERE { }
  DELETE : supprimer_individu                  -> DELETE WHERE
"""
import re
import unicodedata

from rdflib import Literal
from rdflib.namespace import XSD

from . import sparql_client as db
from .nlp.traducteur import PREFIXES, EDU, decouper_camelcase

NIVEAUX = ["Débutant", "Intermédiaire", "Avancé"]
TYPES_COURS = {"CoursPratique": "Pratique", "CoursTheorique": "Théorique"}
TYPES_FORMATION = ["FormationUniversitaire", "FormationProfessionnelle"]


# ------------------------------------------------------------------ utilitaires
def lit(valeur, datatype=None):
    """Littéral SPARQL correctement échappé (protège contre l'injection SPARQL)."""
    return Literal(valeur, datatype=datatype).n3()


def ident_valide(i):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", i or ""):
        raise ValueError("Identifiant invalide : " + str(i))
    return i


def nouvel_identifiant(texte):
    """'Introduction à React' -> 'IntroductionAReact' (unique dans le graphe)."""
    t = unicodedata.normalize("NFD", texte)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    base = "".join(w.capitalize() for w in re.findall(r"[A-Za-z0-9]+", t)) or "Individu"
    if base[0].isdigit():
        base = "X" + base
    ident, n = base, 2
    while existe(ident):
        ident, n = f"{base}{n}", n + 1
    return ident


def existe(ident):
    return db.ask(PREFIXES + f"ASK {{ edu:{ident_valide(ident)} ?p ?o }}")


def court(uri):
    return str(uri).split("#")[-1]


def select(q):
    cols, lignes = db.select(PREFIXES + q)
    return lignes, q.strip()


# ------------------------------------------------------------------ catalogue (pour le NLP)
def catalogue_entites():
    lignes, _ = select("""
SELECT ?i ?type ?label WHERE {
  VALUES ?type { edu:Cours edu:Apprenant edu:Enseignant edu:Formation edu:ParcoursApprentissage edu:Competence }
  ?i a ?type .
  OPTIONAL { ?i edu:titre ?t } OPTIONAL { ?i edu:nom ?n }
  BIND(COALESCE(?t, ?n, "") AS ?label)
}""")
    return [{"id": court(l["i"]), "type": court(l["type"]),
             "label": l.get("label") or decouper_camelcase(court(l["i"]))} for l in lignes]


# ------------------------------------------------------------------ statistiques / tableau de bord
def statistiques():
    lignes, q = select("""
SELECT ?classe (COUNT(DISTINCT ?x) AS ?nombre) WHERE {
  VALUES ?classe { edu:Cours edu:Apprenant edu:Enseignant edu:Formation edu:Competence
                   edu:ParcoursApprentissage edu:RessourcePedagogique edu:Evaluation }
  ?x a ?classe .
} GROUP BY ?classe""")
    stats = {court(l["classe"]): int(l["nombre"]) for l in lignes}
    _, n = db.select("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")
    stats["Triplets"] = int(n[0]["n"]) if n else 0
    niv, q2 = select("""
SELECT ?niveau (COUNT(?c) AS ?nombre) WHERE { ?c a edu:Cours ; edu:niveau ?niveau . }
GROUP BY ?niveau""")
    types, q3 = select("""
SELECT ?type (COUNT(DISTINCT ?c) AS ?nombre) WHERE {
  ?c a edu:Cours ; a ?type .
  FILTER(?type IN (edu:CoursPratique, edu:CoursTheorique))
} GROUP BY ?type""")
    forms, q4 = select("""
SELECT ?label (COUNT(DISTINCT ?a) AS ?nombre) WHERE {
  ?a a edu:Apprenant .
  OPTIONAL { ?a edu:suitFormation ?f . OPTIONAL { ?f edu:titre ?t } }
  BIND(COALESCE(?t, "Sans formation") AS ?label)
} GROUP BY ?label""")
    for t in types:
        t["type"] = court(t.get("type", ""))
        t["nombre"] = int(t.get("nombre", 0))
    for nvl in niv:
        nvl["nombre"] = int(nvl.get("nombre", 0))
    for f in forms:
        f["nombre"] = int(f.get("nombre", 0))
    return {
        "compteurs": stats,
        "par_niveau": niv,
        "par_type": types,
        "par_formation": forms,
        "sparql": [q, q2, q3, q4],
    }


def options():
    """Listes pour les menus déroulants des formulaires."""
    def liste(classe, champ="titre"):
        l, _ = select(f"""SELECT ?i ?label WHERE {{ ?i a edu:{classe} .
            OPTIONAL {{ ?i edu:{champ} ?l }} BIND(COALESCE(?l, STRAFTER(STR(?i), "#")) AS ?label) }} ORDER BY ?label""")
        return [{"id": court(x["i"]), "label": x["label"]} for x in l]
    comps = liste("Competence", "descriptionCompetence")
    for c in comps:
        c["label"] = decouper_camelcase(c["id"]) + " — " + c["label"] if c["label"] != c["id"] else c["id"]
    return {
        "niveaux": NIVEAUX,
        "types_cours": [{"id": k, "label": v} for k, v in TYPES_COURS.items()],
        "enseignants": liste("Enseignant", "nom"),
        "apprenants": liste("Apprenant", "nom"),
        "formations": liste("Formation"),
        "competences": comps,
        "cours": liste("Cours"),
    }


# ------------------------------------------------------------------ COURS : READ (recherche + filtres)
def lister_cours(recherche="", niveau="", type_cours="", duree_max="", enseignant="", competence=""):
    filtres = []
    if recherche:
        filtres.append(f'FILTER(CONTAINS(LCASE(STR(?titre)), LCASE({lit(recherche)})) '
                       f'|| CONTAINS(LCASE(STR(?code)), LCASE({lit(recherche)})))')
    if niveau:
        filtres.append(f"FILTER(STR(?niveau) = {lit(niveau)})")
    if type_cours:
        filtres.append(f"?cours a edu:{ident_valide(type_cours)} .")
    if duree_max:
        filtres.append(f"FILTER(?duree <= {int(duree_max)})")
    if enseignant:
        filtres.append(f"edu:{ident_valide(enseignant)} edu:enseigne ?cours .")
    if competence:
        filtres.append(f"?cours edu:developpeCompetence edu:{ident_valide(competence)} .")
    lignes, q = select(f"""
SELECT ?cours ?titre ?code ?duree ?niveau ?type
       (GROUP_CONCAT(DISTINCT ?nomEns; separator=", ") AS ?enseignants) WHERE {{
  ?cours a edu:Cours ; edu:titre ?titre ; edu:niveau ?niveau .
  OPTIONAL {{ ?cours edu:codeCours ?code }}
  OPTIONAL {{ ?cours edu:duree ?duree }}
  OPTIONAL {{ ?cours a ?type . FILTER(?type IN (edu:CoursPratique, edu:CoursTheorique)) }}
  OPTIONAL {{ ?ens edu:enseigne ?cours ; edu:nom ?nomEns }}
  {chr(10).join('  ' + f for f in filtres)}
}} GROUP BY ?cours ?titre ?code ?duree ?niveau ?type ORDER BY ?titre""")
    for l in lignes:
        l["id"] = court(l.pop("cours"))
        l["type"] = TYPES_COURS.get(court(l.get("type", "")), "")
    return lignes, q


def detail_cours(ident):
    ident_valide(ident)
    lignes, q = select(f"""
SELECT ?p ?o ?label WHERE {{
  edu:{ident} ?p ?o .
  OPTIONAL {{ ?o edu:titre ?t }} OPTIONAL {{ ?o edu:nom ?n }} OPTIONAL {{ ?o edu:descriptionCompetence ?d }}
  BIND(COALESCE(?t, ?n, ?d) AS ?label)
}}""")
    fiche = {"id": ident, "types": []}
    for l in lignes:
        p, o = court(l["p"]), l["o"]
        if p == "type":
            if str(o).startswith(EDU):
                fiche["types"].append(court(o))
            continue
        val = {"id": court(o), "label": l.get("label") or court(o)} if str(o).startswith(EDU) else o
        fiche.setdefault(p, []).append(val)
    ens, q2 = select(f"""SELECT ?e ?nom WHERE {{ ?e edu:enseigne edu:{ident} ; edu:nom ?nom }}""")
    fiche["enseignants"] = [{"id": court(e["e"]), "label": e["nom"]} for e in ens]
    return fiche, [q, q2]


# ------------------------------------------------------------------ COURS : CREATE / UPDATE / DELETE
def _triplets_cours(ident, d):
    t = [f"edu:{ident} a edu:{ident_valide(d['type'])}, edu:Cours, owl:NamedIndividual ;",
         f"  edu:titre {lit(d['titre'])} ;",
         f"  edu:codeCours {lit(d.get('code') or ident[:6].upper())} ;",
         f"  edu:duree {lit(int(d.get('duree') or 0), XSD.integer)} ;",
         f"  edu:niveau {lit(d['niveau'])} ."]
    for c in d.get("competences", []) or []:
        t.append(f"edu:{ident} edu:developpeCompetence edu:{ident_valide(c)} .")
    for c in d.get("prerequis", []) or []:
        t.append(f"edu:{ident} edu:aPourPrerequis edu:{ident_valide(c)} .")
    if d.get("enseignant"):
        e = ident_valide(d["enseignant"])
        t.append(f"edu:{e} edu:enseigne edu:{ident} . edu:{ident} edu:estEnseignePar edu:{e} .")
    return "\n  ".join(t)


def creer_cours(d):
    if not d.get("titre") or d.get("niveau") not in NIVEAUX or d.get("type") not in TYPES_COURS:
        raise ValueError("Titre, niveau et type sont obligatoires.")
    ident = nouvel_identifiant(d["titre"])
    q = f"""PREFIX owl: <http://www.w3.org/2002/07/owl#>
INSERT DATA {{
  {_triplets_cours(ident, d)}
}}"""
    db.update(PREFIXES + q)
    regles = appliquer_regles()
    return ident, [q.strip()] + regles


def modifier_cours(ident, d):
    ident_valide(ident)
    if d.get("niveau") not in NIVEAUX or d.get("type") not in TYPES_COURS or not d.get("titre"):
        raise ValueError("Titre, niveau et type sont obligatoires.")
    q = f"""PREFIX owl: <http://www.w3.org/2002/07/owl#>
DELETE {{
  edu:{ident} edu:titre ?t ; edu:codeCours ?c ; edu:duree ?d ; edu:niveau ?n ;
             edu:developpeCompetence ?k ; edu:aPourPrerequis ?r ; edu:estEnseignePar ?e ; a ?type .
  ?e edu:enseigne edu:{ident} .
}}
INSERT {{
  {_triplets_cours(ident, d)}
}}
WHERE {{
  OPTIONAL {{ edu:{ident} edu:titre ?t }}   OPTIONAL {{ edu:{ident} edu:codeCours ?c }}
  OPTIONAL {{ edu:{ident} edu:duree ?d }}   OPTIONAL {{ edu:{ident} edu:niveau ?n }}
  OPTIONAL {{ edu:{ident} edu:developpeCompetence ?k }}
  OPTIONAL {{ edu:{ident} edu:aPourPrerequis ?r }}
  OPTIONAL {{ ?e edu:enseigne edu:{ident} }}
  OPTIONAL {{ edu:{ident} a ?type . FILTER(?type IN (edu:CoursPratique, edu:CoursTheorique,
              edu:CoursAvance, edu:CoursDebutant, edu:CoursAvecPrerequis)) }}
}}"""
    db.update(PREFIXES + q)
    regles = appliquer_regles()
    return [q.strip()] + regles


def supprimer_individu(ident):
    """Supprime toutes les informations sur un individu (en sujet ET en objet)."""
    ident_valide(ident)
    q = f"""DELETE WHERE {{ edu:{ident} ?p ?o }} ;
DELETE WHERE {{ ?s ?p edu:{ident} }}"""
    db.update(PREFIXES + q)
    return [q]


# ------------------------------------------------------------------ APPRENANTS : CRUD
def lister_apprenants(recherche="", formation=""):
    filtres = []
    if recherche:
        filtres.append(f"FILTER(CONTAINS(LCASE(STR(?nom)), LCASE({lit(recherche)})))")
    if formation:
        filtres.append(f"?a edu:suitFormation edu:{ident_valide(formation)} .")
    lignes, q = select(f"""
SELECT ?a ?nom ?email ?formation ?titreFormation
       (GROUP_CONCAT(DISTINCT ?k; separator="|") AS ?competences) WHERE {{
  ?a a edu:Apprenant ; edu:nom ?nom .
  OPTIONAL {{ ?a edu:email ?email }}
  OPTIONAL {{ ?a edu:suitFormation ?formation . ?formation edu:titre ?titreFormation }}
  OPTIONAL {{ ?a edu:possedeCompetence ?k }}
  {chr(10).join('  ' + f for f in filtres)}
}} GROUP BY ?a ?nom ?email ?formation ?titreFormation ORDER BY ?nom""")
    for l in lignes:
        l["id"] = court(l.pop("a"))
        l["formation"] = court(l.get("formation", ""))
        l["competences"] = [court(k) for k in l.get("competences", "").split("|") if k]
    return lignes, q


def lister_enseignants():
    lignes, q = select("""
SELECT ?e ?nom ?email (COUNT(DISTINCT ?c) AS ?nbCours)
       (GROUP_CONCAT(DISTINCT ?titre; separator=", ") AS ?cours) WHERE {
  ?e a edu:Enseignant ; edu:nom ?nom .
  OPTIONAL { ?e edu:email ?email }
  OPTIONAL { ?e edu:enseigne ?c . ?c edu:titre ?titre }
} GROUP BY ?e ?nom ?email ORDER BY ?nom""")
    for l in lignes:
        l["id"] = court(l.pop("e"))
    return lignes, q


def _triplets_personne(ident, d, classe):
    t = [f"edu:{ident} a edu:{classe}, edu:Personne, owl:NamedIndividual ;",
         f"  edu:nom {lit(d['nom'])} ;", f"  edu:email {lit(d.get('email', ''))} ."]
    if classe == "Apprenant":
        if d.get("formation"):
            t.append(f"edu:{ident} edu:suitFormation edu:{ident_valide(d['formation'])} .")
        for c in d.get("competences", []) or []:
            t.append(f"edu:{ident} edu:possedeCompetence edu:{ident_valide(c)} .")
    else:
        for c in d.get("cours", []) or []:
            c = ident_valide(c)
            t.append(f"edu:{ident} edu:enseigne edu:{c} . edu:{c} edu:estEnseignePar edu:{ident} .")
    return "\n  ".join(t)


def creer_personne(d, classe):
    if classe not in ("Apprenant", "Enseignant") or not d.get("nom"):
        raise ValueError("Le nom est obligatoire.")
    ident = nouvel_identifiant(d["nom"])
    q = f"""PREFIX owl: <http://www.w3.org/2002/07/owl#>
INSERT DATA {{
  {_triplets_personne(ident, d, classe)}
}}"""
    db.update(PREFIXES + q)
    return ident, [q.strip()] + appliquer_regles()


def modifier_apprenant(ident, d):
    ident_valide(ident)
    if not d.get("nom"):
        raise ValueError("Le nom est obligatoire.")
    q = f"""PREFIX owl: <http://www.w3.org/2002/07/owl#>
DELETE {{ edu:{ident} edu:nom ?n ; edu:email ?m ; edu:suitFormation ?f ; edu:possedeCompetence ?k . }}
INSERT {{
  {_triplets_personne(ident, d, "Apprenant")}
}}
WHERE {{
  OPTIONAL {{ edu:{ident} edu:nom ?n }} OPTIONAL {{ edu:{ident} edu:email ?m }}
  OPTIONAL {{ edu:{ident} edu:suitFormation ?f }} OPTIONAL {{ edu:{ident} edu:possedeCompetence ?k }}
}}"""
    db.update(PREFIXES + q)
    return [q.strip()] + appliquer_regles()


# ------------------------------------------------------------------ règles d'inférence (SPARQL)
REGLES = {
    "Cours avancé (niveau = Avancé)":
        'INSERT { ?c a edu:CoursAvance } WHERE { ?c a edu:Cours ; edu:niveau ?n . FILTER(STR(?n) = "Avancé") }',
    "Cours débutant (niveau = Débutant)":
        'INSERT { ?c a edu:CoursDebutant } WHERE { ?c a edu:Cours ; edu:niveau ?n . FILTER(STR(?n) = "Débutant") }',
    "Cours avec prérequis":
        'INSERT { ?c a edu:CoursAvecPrerequis } WHERE { ?c a edu:Cours ; edu:aPourPrerequis ?k }',
    "Enseignant ≡ Personne qui enseigne ≥ 1 cours":
        'INSERT { ?p a edu:Enseignant, edu:Personne } WHERE { ?p edu:enseigne ?c }',
    "Apprenant ≡ Personne qui suit ≥ 1 formation":
        'INSERT { ?p a edu:Apprenant, edu:Personne } WHERE { ?p edu:suitFormation ?f }',
    "Inverse : estEnseignePar":
        'INSERT { ?c edu:estEnseignePar ?p } WHERE { ?p edu:enseigne ?c }',
    "Transitivité : precede":
        'INSERT { ?a edu:precede ?c } WHERE { ?a edu:precede ?b . ?b edu:precede ?c }',
}


def appliquer_regles():
    """Mini-raisonneur en SPARQL : reproduit les déductions de HermiT sur les nouvelles données."""
    requetes = []
    for nom, r in REGLES.items():
        db.update(PREFIXES + r)
        requetes.append(f"# Règle : {nom}\n{r}")
    return requetes


# ------------------------------------------------------------------ valeur ajoutée : recommandation
def recommandation(apprenant, cours_cible=""):
    ident_valide(apprenant)
    res = {}
    acquis, q1 = select(f"""
SELECT ?k ?description WHERE {{ edu:{apprenant} edu:possedeCompetence ?k .
  OPTIONAL {{ ?k edu:descriptionCompetence ?description }} }}""")
    res["acquises"] = [{"id": court(a["k"]), "label": a.get("description", court(a["k"]))} for a in acquis]
    requetes = [q1]
    accessibles, q2 = select(f"""
SELECT DISTINCT ?cours ?titre ?niveau WHERE {{
  ?cours a edu:Cours ; edu:titre ?titre ; edu:niveau ?niveau ; edu:developpeCompetence ?nouvelle .
  FILTER NOT EXISTS {{ edu:{apprenant} edu:possedeCompetence ?nouvelle }}
  FILTER NOT EXISTS {{ ?cours edu:aPourPrerequis ?req .
                       FILTER NOT EXISTS {{ edu:{apprenant} edu:possedeCompetence ?req }} }}
}} ORDER BY ?titre""")
    res["accessibles"] = [{"id": court(a["cours"]), "titre": a["titre"], "niveau": a["niveau"]} for a in accessibles]
    requetes.append(q2)
    if cours_cible:
        ident_valide(cours_cible)
        # chemin : tous les cours qui précèdent la cible (precede est transitive) et pas encore validés
        chemin, q3 = select(f"""
SELECT ?cours ?titre ?niveau (COUNT(DISTINCT ?avant) AS ?ordre) WHERE {{
  ?cours edu:precede edu:{cours_cible} ; edu:titre ?titre ; edu:niveau ?niveau ;
         edu:developpeCompetence ?k .
  FILTER NOT EXISTS {{ edu:{apprenant} edu:possedeCompetence ?k }}
  OPTIONAL {{ ?avant edu:precede ?cours }}
}} GROUP BY ?cours ?titre ?niveau ORDER BY ?ordre""")
        manque, q4 = select(f"""
SELECT ?k ?description WHERE {{
  edu:{cours_cible} edu:aPourPrerequis ?k .
  OPTIONAL {{ ?k edu:descriptionCompetence ?description }}
  FILTER NOT EXISTS {{ edu:{apprenant} edu:possedeCompetence ?k }}
}}""")
        res["chemin"] = [{"id": court(c["cours"]), "titre": c["titre"], "niveau": c["niveau"]} for c in chemin]
        res["manquantes"] = [{"id": court(m["k"]), "label": m.get("description", court(m["k"]))} for m in manque]
        res["pret"] = not res["manquantes"]
        requetes += [q3, q4]
    return res, requetes


# ------------------------------------------------------------------ graphe (visualisation)
def _nom_court(valeur):
    if not isinstance(valeur, str):
        return str(valeur)
    if "#" in valeur:
        return valeur.split("#")[-1]
    if valeur.startswith("http"):
        return valeur.rstrip("/").rsplit("/", 1)[-1]
    return valeur


def graphe_individu(ident):
    """Graphe égocentré : un individu et toutes ses relations (cours, compétences, formation…)."""
    ident_valide(ident)
    lignes, q = select(f"""
SELECT ?s ?p ?o WHERE {{
  {{ BIND(edu:{ident} AS ?s) ?s ?p ?o . }}
  UNION
  {{ BIND(edu:{ident} AS ?o) ?s ?p ?o . }}
}}""")
    types, aretes, uris = {}, [], {ident}
    litteraux = []
    fiche = []

    def est_uri(v):
        return isinstance(v, str) and (v.startswith(EDU) or v.startswith("http://") or v.startswith("https://"))

    for l in lignes:
        s, p, o = l.get("s"), l.get("p"), l.get("o")
        pred = _nom_court(p)
        sid = court(s) if est_uri(s) and str(s).startswith(EDU) else (_nom_court(s) if est_uri(s) else None)
        oid = court(o) if est_uri(o) and str(o).startswith(EDU) else (_nom_court(o) if est_uri(o) else None)
        if pred in ("type", "NamedIndividual"):
            if sid and oid and oid not in ("NamedIndividual", "Thing", "Resource"):
                types.setdefault(sid, set()).add(oid)
            continue
        if sid and oid:
            uris.update((sid, oid))
            aretes.append((sid, pred, oid))
            if sid == ident:
                fiche.append({"predicat": pred, "valeur": oid, "cible": oid})
        elif sid and o is not None:
            lit_id = f"lit_{sid}_{pred}_{len(litteraux)}"
            litteraux.append((lit_id, str(o), pred))
            aretes.append((sid, pred, lit_id))
            if sid == ident:
                fiche.append({"predicat": pred, "valeur": str(o), "cible": None})

    labels = {}
    uri_list = [u for u in uris if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", u)]
    if uri_list:
        valeurs = " ".join(f"edu:{u}" for u in uri_list)
        labs, _ = select(f"""
SELECT ?i ?l WHERE {{
  VALUES ?i {{ {valeurs} }}
  OPTIONAL {{ ?i edu:titre ?t }} OPTIONAL {{ ?i edu:nom ?n }}
  OPTIONAL {{ ?i edu:descriptionCompetence ?d }}
  BIND(COALESCE(?t, ?n, ?d) AS ?l)
}}""")
        labels = {court(x["i"]): x["l"] for x in labs if x.get("l")}

    groupes_ok = {"Cours", "Apprenant", "Enseignant", "Formation", "Competence",
                  "Programme", "ParcoursApprentissage", "RessourcePedagogique",
                  "Evaluation", "Personne", "Certification"}
    noeuds = []
    for n in uris:
        gs = [t for t in types.get(n, []) if t in groupes_ok] or list(types.get(n, []))
        groupe = gs[0] if gs else "Ressource"
        noeuds.append({
            "id": n,
            "label": labels.get(n, decouper_camelcase(n)),
            "groupe": groupe,
            "centre": n == ident,
        })
    for lit_id, texte, pred in litteraux:
        noeuds.append({"id": lit_id, "label": texte, "groupe": "Info", "centre": False})
    return {
        "id": ident,
        "label": labels.get(ident, decouper_camelcase(ident)),
        "types": sorted(t for t in types.get(ident, []) if t in groupes_ok) or sorted(types.get(ident, [])),
        "fiche": fiche,
        "noeuds": noeuds,
        "aretes": [{"from": s, "to": o, "label": p} for s, p, o in aretes],
    }, q


def graphe():
    lignes, q = select("""
SELECT ?s ?p ?o ?ts ?to WHERE {
  VALUES ?p { edu:enseigne edu:suitFormation edu:developpeCompetence edu:aPourPrerequis
              edu:contientProgramme edu:contientCours edu:inclutCours edu:possedeCompetence }
  ?s ?p ?o .
  ?s a ?ts . ?o a ?to .
  VALUES ?ts { edu:Cours edu:Apprenant edu:Enseignant edu:Formation edu:Competence edu:Programme edu:ParcoursApprentissage }
  VALUES ?to { edu:Cours edu:Apprenant edu:Enseignant edu:Formation edu:Competence edu:Programme edu:ParcoursApprentissage }
}""")
    noeuds, aretes = {}, set()
    for l in lignes:
        for x, t in ((l["s"], l["ts"]), (l["o"], l["to"])):
            noeuds[court(x)] = court(t)
        aretes.add((court(l["s"]), court(l["p"]), court(l["o"])))
    labels, _ = select("""SELECT ?i ?l WHERE { { ?i edu:titre ?l } UNION { ?i edu:nom ?l } }""")
    lab = {court(x["i"]): x["l"] for x in labels}
    return {
        "noeuds": [{"id": n, "label": lab.get(n, decouper_camelcase(n)), "groupe": t} for n, t in noeuds.items()],
        "aretes": [{"from": s, "to": o, "label": p} for s, p, o in sorted(aretes)],
    }, q


# ------------------------------------------------------------------ console SPARQL (lecture seule)
def console(requete):
    r = requete.strip()
    sans_commentaires = re.sub(r"#.*", "", r)
    if re.search(r"\b(INSERT|DELETE|LOAD|CLEAR|DROP|CREATE|COPY|MOVE|ADD)\b", sans_commentaires, re.I):
        raise ValueError("La console est en lecture seule (SELECT / ASK). Utilisez les pages CRUD pour modifier.")
    if "PREFIX edu:" not in r:
        r = PREFIXES + r
    if re.search(r"\bASK\b", sans_commentaires, re.I) and not re.search(r"\bSELECT\b", sans_commentaires, re.I):
        return ["resultat"], [{"resultat": "true" if db.ask(r) else "false"}]
    return db.select(r)
