"""
Module NLP / TALN d'EduPath : question en langage naturel  ->  requête SPARQL
=============================================================================

Aucune API de LLM n'est utilisée. La conversion repose sur la bibliothèque spaCy
(modèle français fr_core_news_sm) et sur la difflib de Python :

  1. Analyse linguistique (spaCy)      : tokenisation, lemmatisation, étiquetage
                                          morpho-syntaxique (POS), détection des nombres
  2. Reconnaissance d'entités (spaCy)  : PhraseMatcher construit À PARTIR DE L'ONTOLOGIE
                                          (cours, personnes, formations, compétences,
                                          parcours, niveaux...) + correction des fautes
                                          de frappe avec difflib (distance de similarité)
  3. Détection de l'intention          : règles sur les lemmes + types d'entités trouvées
  4. Génération SPARQL                 : un gabarit (template) SPARQL par intention,
                                          rempli avec les URIs des entités reconnues

Exemple :
  "Qui enseigne le machine learning ?"
    lemmes   -> [qui, enseigner, le, machine, learning]
    entités  -> "machine learning" = edu:MachineLearning (Cours)
    intention-> enseignant_du_cours
    SPARQL   -> SELECT ?enseignant ?nom WHERE { ?enseignant edu:enseigne edu:MachineLearning ... }
"""
import re
import unicodedata
from difflib import get_close_matches

import spacy
from spacy.matcher import PhraseMatcher

EDU = "http://www.semanticweb.org/edupath/ontologies/2026/EduPath#"
PREFIXES = (
    "PREFIX edu: <%s>\n"
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n" % EDU
)

# Synonymes ajoutés à la main (en plus des libellés lus dans l'ontologie)
SYNONYMES = {
    "MachineLearning": ["ml", "machine learning", "apprentissage automatique"],
    "DeepLearning": ["dl", "deep learning", "apprentissage profond", "reseaux de neurones"],
    "TraitementLangageNaturel": ["nlp", "taln", "traitement du langage", "langage naturel", "traitement du langage naturel"],
    "BasesDeDonnees": ["bd", "bdd", "base de donnees", "bases de donnees", "sql"],
    "DeveloppementWeb": ["developpement web", "dev web", "html", "javascript"],
    "Statistiques": ["stat", "stats", "statistique", "statistiques", "probabilites"],
    "WebSemantique": ["web semantique", "ontologie", "ontologies", "sparql"],
    "Algorithmique": ["algo", "algorithmique", "algorithmes"],
    "Python": ["python"],
    "Django": ["django"],
    "GenieInformatique": ["genie informatique", "gi", "ingenieur", "cycle ingenieur"],
    "FormationDataAnalyst": ["data analyst", "formation data analyst"],
    "FormationDevWeb": ["formation dev web", "formation developpeur web", "developpeur web", "bootcamp"],
    "MasterIA": ["master ia", "mastere ia", "master intelligence artificielle", "master"],
    "ParcoursDataScience": ["data science", "parcours data science"],
    "ParcoursIA": ["parcours ia", "parcours intelligence artificielle"],
    "ParcoursDevWeb": ["parcours dev web", "parcours web", "parcours developpeur web"],
    "TravailEquipe": ["travail en equipe", "travail d equipe", "equipe"],
    "SQLCompetence": ["sql"],
    "Professeur1": ["professeur1", "professeur 1", "prof 1", "prof1"],
    "Professeur2": ["professeur2", "professeur 2", "prof 2", "prof2"],
    "Professeur3": ["professeur3", "professeur 3", "prof 3"],
    "Professeur4": ["professeur4", "professeur 4", "prof 4"],
}

NIVEAUX = {"debutant": "Débutant", "debutants": "Débutant", "facile": "Débutant",
           "intermediaire": "Intermédiaire", "intermediaires": "Intermédiaire", "moyen": "Intermédiaire",
           "avance": "Avancé", "avances": "Avancé", "avancee": "Avancé", "difficile": "Avancé"}
TYPES_COURS = {"pratique": "CoursPratique", "pratiques": "CoursPratique", "tp": "CoursPratique",
               "theorique": "CoursTheorique", "theoriques": "CoursTheorique"}

# Mots « classe » -> classe de l'ontologie (pour les questions de type liste / comptage)
CLASSES = {
    "cours": "Cours", "matiere": "Cours", "module": "ModuleFormation",
    "enseignant": "Enseignant", "professeur": "Enseignant", "prof": "Enseignant", "formateur": "Enseignant",
    "apprenant": "Apprenant", "etudiant": "Apprenant", "etudiants": "Apprenant",
    "eleve": "Apprenant", "eleves": "Apprenant",
    "formation": "Formation", "competence": "Competence", "parcours": "ParcoursApprentissage",
    "ressource": "RessourcePedagogique", "livre": "Livre", "video": "Video", "article": "Article",
    "certification": "Certification", "examen": "Examen", "evaluation": "Evaluation",
    "programme": "Programme", "personne": "Personne",
    "apprenants": "Apprenant", "enseignants": "Enseignant", "professeurs": "Enseignant",
}


MOTS_QUESTION = {
    "combien", "nombre", "liste", "lister", "donne", "donner", "afficher", "montre", "montrer",
    "quels", "quelles", "quel", "quelle", "qui", "quoi", "comment", "pourquoi",
    "enseigner", "enseigne", "suivre", "suit", "possede", "competence", "prerequis",
    "recommander", "parcours", "formation", "etudiant", "etudiants", "apprenant", "apprenants",
    "eleve", "eleves", "enseignant", "enseignants", "cours", "heure", "avance", "debutant",
}


MOTS_GENERIQUES = {"introduction", "cours", "framework", "donnees", "bases", "base", "programmation",
                   "developpement", "structures", "relationnelles", "langage", "naturel", "reseaux",
                   "neurones", "traitement", "learning", "competence", "formation", "module"}


def sans_accents(txt):
    txt = unicodedata.normalize("NFD", txt)
    return "".join(c for c in txt if unicodedata.category(c) != "Mn").lower()


VOCAB_CORRECTION = sorted(
    set(CLASSES) | set(NIVEAUX) | set(TYPES_COURS) | MOTS_QUESTION
    | {sans_accents(v) for vals in SYNONYMES.values() for v in vals if " " not in v}
)

# Fautes fréquentes trop éloignées pour difflib (ex. « duno » → « donne »)
FAUTES_FREQ = {
    "duno": "donne", "dunne": "donne", "done": "donne", "don": "donne", "donnes": "donne",
    "estudiant": "etudiant", "estudiants": "etudiants", "estudian": "etudiant",
    "estudia": "etudiant", "estudent": "etudiant", "student": "etudiant",
    "students": "etudiants", "etudian": "etudiant", "etudient": "etudiants",
    "studient": "etudiant", "etudiens": "etudiants",
    "ensigne": "enseigne", "enseingne": "enseigne", "ensegne": "enseigne",
    "combie": "combien", "combiens": "combien", "qels": "quels", "qel": "quel",
    "avence": "avance", "avanves": "avances",
}

MOTS_METIER = (
    "etudiant", "etudiants", "apprenant", "apprenants",
    "enseignant", "enseignants", "donne", "donner", "combien",
    "cours", "competence", "competences", "enseigne",
)


def decouper_camelcase(nom):
    nom = nom.replace("Competence", "")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nom).strip()


class TraducteurSPARQL:
    """Transforme une question en français en requête SPARQL sur l'ontologie EduPath."""

    def __init__(self, catalogue):
        """
        catalogue : liste de dicts {"id": "Python", "label": "Programmation Python", "type": "Cours"}
                    lue depuis Fuseki -> le module s'adapte automatiquement aux nouvelles données.
        """
        self.nlp = spacy.load("fr_core_news_sm")
        self.catalogue = {}
        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        self.mots_simples = {}
        self.charger_catalogue(catalogue)

    # ------------------------------------------------------------------ entités
    def charger_catalogue(self, catalogue):
        self.catalogue = {}
        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        self.mots_simples = {}
        variantes, mots_cours = {}, {}
        for e in catalogue:
            self.catalogue.setdefault(e["id"], {"id": e["id"], "label": e["label"], "types": set()})
            self.catalogue[e["id"]]["types"].add(e["type"])
            forms = {sans_accents(e["label"]), sans_accents(decouper_camelcase(e["id"]))}
            forms |= set(SYNONYMES.get(e["id"], []))
            if e["type"] in ("Apprenant", "Enseignant"):          # prénom et nom séparément
                forms |= {sans_accents(w) for w in e["label"].split() if len(w) > 2}
            # libellé sans ponctuation ni parenthèses : "React.js" -> "react js"
            propre = re.sub(r"\(.*?\)", " ", sans_accents(e["label"]))
            forms.add(" ".join(re.findall(r"[a-z0-9]+", propre)))
            for f in forms:
                if f and len(f) > 1:
                    variantes.setdefault(f, set()).add(e["id"])
            # mots « discriminants » des titres de cours (ex. "react", "javascript")
            if e["type"] == "Cours":
                for w in re.findall(r"[a-z0-9]+", sans_accents(e["label"] + " " + decouper_camelcase(e["id"]))):
                    if len(w) >= 4 and w not in MOTS_GENERIQUES:
                        mots_cours.setdefault(w, set()).add(e["id"])
        for w, ids in mots_cours.items():
            if len(ids) == 1:                                      # le mot désigne UN SEUL cours
                variantes.setdefault(w, set()).update(ids)
        for forme, ids in variantes.items():
            cle = "ENT::" + "|".join(sorted(ids))
            self.matcher.add(cle, [self.nlp.make_doc(forme)])
            if " " not in forme and len(forme) >= 4:
                self.mots_simples[forme] = ids

    def _reconnaitre_entites(self, texte_norm):
        doc = self.nlp.make_doc(texte_norm)
        trouvees = []
        for match_id, start, end in self.matcher(doc):
            ids = self.nlp.vocab.strings[match_id][5:].split("|")
            trouvees.append((start, end, doc[start:end].text, ids, "exact"))
        # garder les plus longues correspondances (ex. "deep learning" plutôt que "learning")
        trouvees.sort(key=lambda m: (-(m[1] - m[0]), m[0]))
        retenues, occupe = [], set()
        for s, e, txt, ids, mode in trouvees:
            if not occupe & set(range(s, e)):
                retenues.append((s, e, txt, ids, mode))
                occupe |= set(range(s, e))
        # correction des fautes de frappe (difflib) sur les mots non reconnus
        for tok in doc:
            if tok.i in occupe or len(tok.text) < 4 or tok.is_stop:
                continue
            proche = get_close_matches(tok.text, self.mots_simples.keys(), n=1, cutoff=0.82)
            if proche:
                retenues.append((tok.i, tok.i + 1, tok.text, sorted(self.mots_simples[proche[0]]),
                                 "corrigé → " + proche[0]))
        retenues.sort()
        entites = []
        for s, e, txt, ids, mode in retenues:
            cands = [{"id": i, "label": self.catalogue[i]["label"], "types": sorted(self.catalogue[i]["types"])}
                     for i in ids if i in self.catalogue]
            if cands:
                entites.append({"texte": txt, "candidats": cands, "mode": mode})
        return entites

    @staticmethod
    def _premiere(entites, *types):
        """Première entité dont un candidat a l'un des types demandés."""
        for ent in entites:
            for c in ent["candidats"]:
                if set(c["types"]) & set(types):
                    return c
        return None

    def _corriger_texte(self, question):
        """Corrige les fautes de frappe sans API. Ne touche pas aux noms propres."""
        proteges = {
            "nomme", "nommee", "nommer", "appele", "appelle", "appeler", "classe",
            "twin", "chniti", "amin", "med", "mohamed", "ali",
        }
        corrections = []
        mots = re.findall(r"[A-Za-zÀ-ÿ0-9']+|[^A-Za-zÀ-ÿ0-9']+", question)
        vocab = list(VOCAB_CORRECTION)
        corriges = []
        zone_nom = False
        for mot in mots:
            brut = mot.strip()
            forme = sans_accents(brut) if brut else ""
            if forme in ("nomme", "nommee", "nommer", "appele", "appelle", "appeler"):
                zone_nom = True
                corriges.append(mot)
                continue
            if zone_nom and forme in ("de", "dans", "classe", "formation", "groupe", "qui", "avec"):
                zone_nom = False
            if zone_nom or forme in proteges:
                corriges.append(mot)
                continue
            neuf = FAUTES_FREQ.get(forme)
            if not neuf and re.fullmatch(r"[A-Za-zÀ-ÿ']{4,}", brut):
                if forme in vocab or any(forme.startswith(v) or v.startswith(forme) for v in CLASSES if len(v) >= 6):
                    corriges.append(mot)
                    continue
                proche = get_close_matches(forme, MOTS_METIER, n=1, cutoff=0.70)
                if not proche:
                    proche = get_close_matches(forme, vocab, n=1, cutoff=0.78)
                if proche and proche[0] != forme:
                    neuf = proche[0]
            if neuf and neuf != forme:
                if brut[:1].isupper():
                    neuf = neuf[:1].upper() + neuf[1:]
                corrections.append({"de": brut, "vers": neuf})
                corriges.append(neuf)
            else:
                corriges.append(mot)
        texte = "".join(corriges)

        def _mi_vers_les(m):
            if not any(c["de"].lower() == m.group(2).lower() for c in corrections):
                corrections.append({"de": m.group(2), "vers": "les"})
            return m.group(1) + " les"
        texte = re.sub(
            r"\b(donne|donner|montre|montrer|liste|lister|affiche|afficher)\s+(mi|me|mo|mu|moi|mon|ma|mes)\b",
            _mi_vers_les, texte, flags=re.I)

        def _det_classe(m):
            if not any(c["de"].lower() == m.group(1).lower() for c in corrections):
                corrections.append({"de": m.group(1), "vers": "les"})
            return "les " + m.group(2)
        texte = re.sub(
            r"\b(mi|me|mo|mu|moi|mon|ma|mes)\s+(etudiants?|apprenants?|enseignants?|cours|competences?)\b",
            _det_classe, texte, flags=re.I)

        def _pluriel(m):
            cible = {"etudiant": "etudiants", "apprenant": "apprenants", "enseignant": "enseignants"}.get(
                sans_accents(m.group(2)))
            if not cible:
                return m.group(0)
            if not any(c["vers"] == cible for c in corrections):
                corrections.append({"de": m.group(2), "vers": cible})
            return m.group(1) + " " + cible
        texte = re.sub(r"\b(les)\s+(etudiant|apprenant|enseignant)\b", _pluriel, texte, flags=re.I)
        return texte, corrections

    @staticmethod
    def _presenter(texte):
        """Met en forme professionnelle : accents courants et capitale initiale."""
        accents = {
            "etudiant": "étudiant", "etudiants": "étudiants",
            "eleve": "élève", "eleves": "élèves",
            "prerequis": "prérequis",
            "competence": "compétence", "competences": "compétences",
            "debutant": "débutant", "debutants": "débutants",
            "avance": "avancé", "avances": "avancés",
            "theorique": "théorique", "theoriques": "théoriques",
            "maitrise": "maîtrise", "maitriser": "maîtriser",
            "certifiante": "certifiante", "certifiantes": "certifiantes",
        }
        parties = re.findall(r"[A-Za-zÀ-ÿ0-9']+|[^A-Za-zÀ-ÿ0-9']+", texte)
        out = []
        for p in parties:
            cle = sans_accents(p) if p.strip() else ""
            if cle in accents and re.fullmatch(r"[A-Za-zÀ-ÿ']+", p):
                neuf = accents[cle]
                if p[:1].isupper():
                    neuf = neuf[:1].upper() + neuf[1:]
                out.append(neuf)
            else:
                out.append(p)
        s = re.sub(r"\s+", " ", "".join(out)).strip(" ,;")
        if s:
            s = s[0].upper() + s[1:]
        return s

    def _extraire_nom(self, question):
        m = re.search(
            r"(?:nomm[ée]e?|appel[ée]e?)\s+(.+?)(?=\s+(?:de la classe|de la formation|classe|formation|groupe|dans|qui|avec)\b|[.?!]|$)",
            question, flags=re.I | re.S)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip(" .,;:")
        m = re.search(
            r"(?:etudiant(?:e|s)?|apprenant(?:e|s)?|eleve(?:s)?|enseignant(?:e|s)?|professeur(?:s)?|cours)\s+(.+?)(?=\s+(?:de la classe|classe|formation|groupe)\b|[.?!]|$)",
            question, flags=re.I | re.S)
        if m:
            nom = re.sub(r"^(?:nomm[ée]e?|appel[ée]e?)\s+", "", m.group(1).strip(), flags=re.I)
            return re.sub(r"\s+", " ", nom).strip(" .,;:")
        return ""

    def _extraire_formation(self, question):
        m = re.search(r"(?:classe|formation|groupe)\s+(.+)$", question, flags=re.I)
        if not m:
            return "", ""
        brut = re.sub(r"\s+", " ", m.group(1)).strip(" .,;:")
        formes = {}
        for i, d in self.catalogue.items():
            if "Formation" in d["types"]:
                formes[sans_accents(d["label"])] = i
                formes[sans_accents(i)] = i
                formes[sans_accents(decouper_camelcase(i))] = i
        if not formes:
            return "", brut
        proche = get_close_matches(sans_accents(brut), list(formes), n=1, cutoff=0.72)
        if proche:
            return formes[proche[0]], brut
        return "", brut

    def _email(self, nom):
        slug = re.sub(r"[^a-z0-9]+", ".", sans_accents(nom)).strip(".")
        return (slug or "apprenant") + "@edupath.tn"

    def _detecter_action(self, question, a, Papp, Pens, C):
        qn = sans_accents(question)
        creer = a("ajouter", "ajoute", "creer", "inserer", "nouveau", "nouvelle") or any(
            w in qn for w in ("ajouter", "ajoute", "creer", "créer", "inserer", "nouveau"))
        supprimer = a("supprimer", "effacer", "enlever", "retirer") or any(
            w in qn for w in ("supprimer", "effacer", "enlever", "retirer"))
        if creer and a("etudiant", "apprenant", "eleve"):
            nom = self._extraire_nom(question)
            if not nom:
                return {"type": "erreur", "message": "Indiquez le nom : « ajouter un étudiant nommé … »."}
            formation, brut = self._extraire_formation(question)
            return {
                "type": "creer_apprenant",
                "donnees": {"nom": nom, "email": self._email(nom), "formation": formation, "competences": []},
                "avertissement": (f"« {brut} » n'est pas une formation de l'ontologie : étudiant créé sans formation."
                                  if brut and not formation else ""),
            }
        if creer and a("enseignant", "professeur", "prof", "formateur"):
            nom = self._extraire_nom(question)
            if not nom:
                return {"type": "erreur", "message": "Indiquez le nom de l'enseignant."}
            return {"type": "creer_enseignant", "donnees": {"nom": nom, "email": self._email(nom), "cours": []}}
        if creer and a("cours"):
            titre = self._extraire_nom(question)
            if not titre:
                return {"type": "erreur", "message": "Indiquez le titre : « ajouter un cours nommé … »."}
            return {"type": "creer_cours", "donnees": {
                "titre": titre, "niveau": "Débutant", "type": "CoursPratique", "duree": 30,
                "competences": [], "prerequis": []}}
        if supprimer and (Papp or Pens or C):
            cible = Papp or Pens or C
            classe = "Apprenant" if Papp else ("Enseignant" if Pens else "Cours")
            return {"type": "supprimer", "ident": cible["id"], "classe": classe, "label": cible["label"]}
        return None

    # ------------------------------------------------------------------ traduction
    def traduire(self, question):
        question_corr, corrections = self._corriger_texte(question)
        doc = self.nlp(question_corr)
        texte_norm = sans_accents(question_corr)
        lemmes = {sans_accents(t.lemma_) for t in doc} | {sans_accents(t.text) for t in doc}
        nombres = [int(t.text) for t in doc if t.like_num and t.text.isdigit()]
        entites = self._reconnaitre_entites(texte_norm)

        question_affichee = self._presenter(question_corr)
        meme_texte = question_affichee.strip() == question.strip()
        analyse = {
            "tokens": [{"texte": t.text, "lemme": t.lemma_, "pos": t.pos_} for t in doc if not t.is_punct],
            "entites": entites,
            "nombres": nombres,
            "corrections": corrections,
            "question_corrigee": None if meme_texte else question_affichee,
        }

        P = self._premiere(entites, "Apprenant", "Enseignant")
        Pens = self._premiere(entites, "Enseignant")
        Papp = self._premiere(entites, "Apprenant")
        C = self._premiere(entites, "Cours")
        F = self._premiere(entites, "Formation")
        R = self._premiere(entites, "ParcoursApprentissage")
        K = self._premiere(entites, "Competence")
        niveau = next((NIVEAUX[m] for m in lemmes if m in NIVEAUX), None)
        type_cours = next((TYPES_COURS[m] for m in lemmes if m in TYPES_COURS), None)
        def a(*mots):
            """Vrai si un des mots (ou un mot de même racine) apparaît dans la question."""
            return any(m in lemmes or (len(m) >= 6 and any(l.startswith(m) for l in lemmes)) for m in mots)

        action = self._detecter_action(question_corr, a, Papp, Pens, C)
        if action:
            analyse.update({"intention": action["type"], "parametres": {
                k: v for k, v in action.items() if k in ("ident", "classe", "label", "avertissement")
                or k == "donnees"}})
            if action.get("donnees"):
                analyse["parametres"].update(action["donnees"])
            return {"analyse": analyse, "sparql": None, "action": action}

        intention, params, sparql = self._choisir(a, P, Pens, Papp, C, F, R, K, niveau, type_cours,
                                                  nombres, texte_norm)
        if intention and a("combien", "nombre") and not a("nomme", "nommer") and sparql and intention.startswith("liste"):
            intention = "compter_" + intention
            sparql = self._compter(sparql)
        analyse.update({"intention": intention or "inconnue", "parametres": params})
        return {"analyse": analyse, "sparql": (PREFIXES + sparql) if sparql else None, "action": None}

    def _choisir(self, a, P, Pens, Papp, C, F, R, K, niveau, type_cours, nombres, texte):
        u = lambda e: "edu:" + e["id"]

        # 1) recommandation / ce qui manque à un apprenant
        if Papp and a("recommander", "recommandation", "conseiller", "conseil", "manquer", "manque",
                      "pret", "proposer", "suggerer", "devrait", "faut"):
            if C:
                return "manque_pour_suivre", {"apprenant": Papp["label"], "cours": C["label"]}, f"""
SELECT DISTINCT ?competence ?description ?coursConseille ?titreCours WHERE {{
  {u(C)} edu:aPourPrerequis ?competence .
  ?competence edu:descriptionCompetence ?description .
  FILTER NOT EXISTS {{ {u(Papp)} edu:possedeCompetence ?competence }}
  OPTIONAL {{ ?coursConseille edu:developpeCompetence ?competence ; edu:titre ?titreCours }}
}}"""
            return "recommandation_cours", {"apprenant": Papp["label"]}, f"""
SELECT DISTINCT ?cours ?titre ?niveau WHERE {{
  ?cours a edu:Cours ; edu:titre ?titre ; edu:niveau ?niveau ; edu:developpeCompetence ?nouvelle .
  FILTER NOT EXISTS {{ {u(Papp)} edu:possedeCompetence ?nouvelle }}
  FILTER NOT EXISTS {{ ?cours edu:aPourPrerequis ?req .
                       FILTER NOT EXISTS {{ {u(Papp)} edu:possedeCompetence ?req }} }}
}} ORDER BY ?titre"""

        # 2) cours AVANT / APRÈS un cours (propriété transitive precede)
        if C and a("avant", "precede", "preceder", "prealable"):
            return "cours_avant", {"cours": C["label"]}, f"""
SELECT DISTINCT ?cours ?titre WHERE {{
  ?cours edu:precede {u(C)} ; edu:titre ?titre .
}} ORDER BY ?titre"""
        if C and a("apres", "ensuite", "suite", "suivant", "continuer", "prochain"):
            return "cours_apres", {"cours": C["label"]}, f"""
SELECT DISTINCT ?cours ?titre ?niveau WHERE {{
  {u(C)} edu:precede ?cours . ?cours edu:titre ?titre ; edu:niveau ?niveau .
}} ORDER BY ?titre"""

        # 3) prérequis d'un cours
        if C and a("prerequis", "requis", "necessaire", "exiger", "falloir", "besoin"):
            return "prerequis_du_cours", {"cours": C["label"]}, f"""
SELECT ?competence ?description ?niveauRequis WHERE {{
  {u(C)} edu:aPourPrerequis ?competence .
  OPTIONAL {{ ?competence edu:descriptionCompetence ?description }}
  OPTIONAL {{ ?competence edu:niveauCompetence ?niveauRequis }}
}}"""

        # 4) ressources / évaluations d'un cours
        if C and a("ressource", "livre", "video", "article", "support", "documentation", "lire"):
            return "ressources_du_cours", {"cours": C["label"]}, f"""
SELECT ?ressource ?titre ?type WHERE {{
  {u(C)} edu:utiliseRessource ?ressource . ?ressource edu:titre ?titre ; a ?type .
  FILTER(?type IN (edu:Livre, edu:Video, edu:Article))
}}"""
        if C and a("evaluation", "examen", "evaluer", "evalue", "noter", "note"):
            return "evaluation_du_cours", {"cours": C["label"]}, f"""
SELECT ?evaluation ?titre ?type WHERE {{
  {u(C)} edu:aPourEvaluation ?evaluation . ?evaluation edu:titre ?titre ; a ?type .
  FILTER(?type IN (edu:Examen, edu:Projet))
}}"""

        # 5) compétences
        if a("competence", "apprendre", "developper", "acquerir", "maitriser", "maitrise", "savoir", "posseder", "connaitre"):
            if P and Papp:
                return "competences_apprenant", {"apprenant": Papp["label"]}, f"""
SELECT ?competence ?description ?niveau WHERE {{
  {u(Papp)} edu:possedeCompetence ?competence .
  OPTIONAL {{ ?competence edu:descriptionCompetence ?description }}
  OPTIONAL {{ ?competence edu:niveauCompetence ?niveau }}
}}"""
            if a("qui", "apprenant", "etudiant", "eleve") and (K or C):
                comp = f"{u(K)}" if K else f"?k . {u(C)} edu:developpeCompetence ?k"
                return "apprenants_avec_competence", {"competence": (K or C)["label"]}, f"""
SELECT DISTINCT ?apprenant ?nom WHERE {{
  ?apprenant a edu:Apprenant ; edu:nom ?nom ; edu:possedeCompetence {comp} .
}} ORDER BY ?nom"""
            if C:
                return "competences_du_cours", {"cours": C["label"]}, f"""
SELECT ?competence ?description WHERE {{
  {u(C)} edu:developpeCompetence ?competence .
  OPTIONAL {{ ?competence edu:descriptionCompetence ?description }}
}}"""

        # 6) certifications
        if a("certification", "certifier", "certifiant", "certifiante", "diplome", "delivrer"):
            if F:
                return "certification_formation", {"formation": F["label"]}, f"""
SELECT ?certification ?titre WHERE {{
  {u(F)} edu:delivreCertification ?certification . ?certification edu:titre ?titre .
}}"""
            return "liste_formations_certifiantes", {}, """
SELECT ?formation ?titre ?certification WHERE {
  ?formation a edu:FormationCertifiante ; edu:titre ?titre ;
             edu:delivreCertification ?c . ?c edu:titre ?certification .
} ORDER BY ?titre"""

        # 7) questions sur un enseignant
        if Pens and not C:
            return "cours_enseignes_par", {"enseignant": Pens["label"]}, f"""
SELECT ?cours ?titre ?niveau ?duree WHERE {{
  {u(Pens)} edu:enseigne ?cours . ?cours edu:titre ?titre ; edu:niveau ?niveau ; edu:duree ?duree .
}} ORDER BY ?titre"""

        # 8) qui enseigne un cours
        if C and a("qui", "enseignant", "enseigner", "professeur", "prof", "formateur", "donner", "assurer"):
            return "enseignant_du_cours", {"cours": C["label"]}, f"""
SELECT ?enseignant ?nom ?email WHERE {{
  ?enseignant edu:enseigne {u(C)} ; edu:nom ?nom .
  OPTIONAL {{ ?enseignant edu:email ?email }}
}}"""

        # 9) questions sur un apprenant
        if Papp:
            return "formation_apprenant", {"apprenant": Papp["label"]}, f"""
SELECT ?formation ?titre ?type WHERE {{
  {u(Papp)} edu:suitFormation ?formation . ?formation edu:titre ?titre ; a ?type .
  FILTER(?type IN (edu:FormationUniversitaire, edu:FormationProfessionnelle))
}}"""

        # 10) contenu d'un parcours (ordonné grâce à precede)
        if R:
            return "cours_du_parcours", {"parcours": R["label"]}, f"""
SELECT ?cours ?titre ?niveau (COUNT(?avant) AS ?ordre) WHERE {{
  {u(R)} edu:inclutCours ?cours . ?cours edu:titre ?titre ; edu:niveau ?niveau .
  OPTIONAL {{ ?avant edu:precede ?cours . {u(R)} edu:inclutCours ?avant }}
}} GROUP BY ?cours ?titre ?niveau ORDER BY ?ordre"""

        # 11) formation : apprenants inscrits ou cours contenus
        if F:
            if a("qui", "apprenant", "etudiant", "inscrit", "inscrire", "suivre", "eleve"):
                return "apprenants_formation", {"formation": F["label"]}, f"""
SELECT ?apprenant ?nom ?email WHERE {{
  ?apprenant edu:suitFormation {u(F)} ; edu:nom ?nom .
  OPTIONAL {{ ?apprenant edu:email ?email }}
}} ORDER BY ?nom"""
            return "cours_de_la_formation", {"formation": F["label"]}, f"""
SELECT DISTINCT ?cours ?titre ?niveau WHERE {{
  {u(F)} edu:contientProgramme ?programme . ?programme edu:contientCours ?cours .
  ?cours edu:titre ?titre ; edu:niveau ?niveau .
}} ORDER BY ?titre"""

        # 12) filtre sur la durée
        if nombres and a("heure", "h", "duree", "moins", "plus", "inferieur", "superieur", "max", "min", "depasser"):
            n = nombres[0]
            op = ">=" if a("plus", "superieur", "min", "minimum", "depasser", "au-moins") or "au moins" in texte else "<="
            return "liste_cours_par_duree", {"operateur": op, "heures": n}, f"""
SELECT ?cours ?titre ?duree ?niveau WHERE {{
  ?cours a edu:Cours ; edu:titre ?titre ; edu:duree ?duree ; edu:niveau ?niveau .
  FILTER(?duree {op} {n})
}} ORDER BY ?duree"""

        # 13) filtre niveau / type de cours
        if niveau or type_cours:
            filtres = []
            if type_cours:
                filtres.append(f"?cours a edu:{type_cours} .")
            if niveau:
                filtres.append(f'FILTER(STR(?niveau) = "{niveau}")')
            return "liste_cours_filtres", {"niveau": niveau, "type": type_cours}, f"""
SELECT ?cours ?titre ?niveau ?duree WHERE {{
  ?cours a edu:Cours ; edu:titre ?titre ; edu:niveau ?niveau ; edu:duree ?duree .
  {' '.join(filtres)}
}} ORDER BY ?titre"""

        # 14) un cours seul -> fiche descriptive
        if C:
            return "detail_cours", {"cours": C["label"]}, f"""
SELECT ?titre ?code ?duree ?niveau ?enseignant WHERE {{
  {u(C)} edu:titre ?titre ; edu:codeCours ?code ; edu:duree ?duree ; edu:niveau ?niveau .
  OPTIONAL {{ ?e edu:enseigne {u(C)} ; edu:nom ?enseignant }}
}}"""

        # 15) listes simples d'une classe
        for mot, classe in CLASSES.items():
            if a(mot):
                return "liste_" + classe, {"classe": classe}, f"""
SELECT DISTINCT ?individu ?libelle WHERE {{
  ?individu a edu:{classe} .
  OPTIONAL {{ ?individu edu:titre ?t }} OPTIONAL {{ ?individu edu:nom ?n }}
  OPTIONAL {{ ?individu edu:descriptionCompetence ?d }}
  BIND(COALESCE(?t, ?n, ?d, STRAFTER(STR(?individu), "#")) AS ?libelle)
}} ORDER BY ?libelle"""

        return None, {}, None

    @staticmethod
    def _compter(sparql):
        corps = sparql[sparql.index("WHERE"):]
        corps = re.sub(r"ORDER BY.*$", "", corps.strip(), flags=re.S)
        return "\nSELECT (COUNT(DISTINCT ?individu) AS ?nombre) " + corps if "?individu" in corps else \
            "\nSELECT (COUNT(*) AS ?nombre) " + corps
