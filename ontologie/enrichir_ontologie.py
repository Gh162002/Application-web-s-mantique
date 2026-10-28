"""
EduPath - Intégration de données (Atelier OWL / Owlready2)
-----------------------------------------------------------
1. Charge l'ontologie EduPath.owx (créée dans Protégé)
2. Ajoute des individus (cours, personnes, formations, compétences...)
3. Enregistre EduPath_final.owl  -> à ouvrir dans Protégé (faits déclarés)
4. Lance le raisonneur HermiT
5. Enregistre edupath_infere.ttl -> à charger dans Fuseki (faits déclarés + déduits)

Usage : python enrichir_ontologie.py EduPath.owx
Prérequis : pip install owlready2 rdflib  +  Java installé (pour HermiT)
"""

import sys, os
from owlready2 import get_ontology, sync_reasoner, default_world, FunctionalProperty
from rdflib import Graph, URIRef, RDF, Namespace, Literal
from rdflib.namespace import OWL, RDFS

SRC = sys.argv[1] if len(sys.argv) > 1 else "EduPath.owx"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
onto = get_ontology("file://" + os.path.abspath(SRC)).load()
NS = onto.base_iri
C = lambda n: onto[n]  # accès à une classe / un individu


def individu(_id, classe, **props):
    """Crée (ou récupère) un individu et lui affecte ses propriétés."""
    ind = onto[_id] or C(classe)(_id, namespace=onto)
    if C(classe) not in ind.INDIRECT_is_a:
        ind.is_a.append(C(classe))
    for p, v in props.items():
        prop = onto[p]
        vals = v if isinstance(v, list) else [v]
        if p not in DATA:  # ObjectProperty -> on récupère les individus
            vals = [onto[x] for x in vals]
        if (
            FunctionalProperty in prop.is_a
        ):  # propriété fonctionnelle : une seule valeur
            setattr(ind, p, vals[0])
        elif p in DATA:  # DataProperty non fonctionnelle : on remplace
            setattr(ind, p, vals)
        else:  # ObjectProperty : on ajoute sans doublon
            cur = getattr(ind, p)
            for x in vals:
                if x not in cur:
                    cur.append(x)
    return ind


DATA = {
    "titre",
    "nom",
    "email",
    "codeCours",
    "duree",
    "niveau",
    "description",
    "descriptionCompetence",
    "niveauCompetence",
    "dateDebut",
}

with onto:
    # ------------------------------ Compétences
    competences = {
        "AlgorithmiqueCompetence": ("Concevoir et analyser des algorithmes", 2),
        "ProgrammationPython": ("Écrire des programmes en Python", 1),
        "MachineLearningCompetence": ("Entraîner et évaluer des modèles de ML", 3),
        "TravailEquipe": ("Collaborer efficacement en équipe", 2),
        "SQLCompetence": (
            "Concevoir et interroger une base de données relationnelle",
            1,
        ),
        "StatistiquesCompetence": ("Analyser des données avec les statistiques", 1),
        "DeveloppementWebCompetence": ("Créer des applications web (HTML, CSS, JS)", 2),
        "DjangoCompetence": ("Développer un back-end avec Django", 2),
        "DeepLearningCompetence": ("Construire des réseaux de neurones profonds", 3),
        "NLPCompetence": ("Traiter automatiquement le langage naturel", 3),
        "WebSemantiqueCompetence": (
            "Modéliser des ontologies et interroger en SPARQL",
            3,
        ),
    }
    for nom, (desc, niv) in competences.items():
        individu(nom, "Competence", descriptionCompetence=desc, niveauCompetence=niv)

    # ------------------------------ Ressources pédagogiques
    for nom, cls, titre in [
        ("LivrePython", "Livre", "Apprendre Python pas à pas"),
        ("VideoMachineLearning", "Video", "Vidéo : bases du Machine Learning"),
        ("ArticleAlgorithmique", "Article", "Article : complexité des algorithmes"),
        ("VideoSQL", "Video", "Vidéo : SQL pour débutants"),
        ("LivreDeepLearning", "Livre", "Deep Learning avec Python"),
        ("ArticleWebSemantique", "Article", "Article : introduction au Web sémantique"),
        ("VideoDjango", "Video", "Vidéo : créer une API avec Django"),
        ("LivreStatistiques", "Livre", "Statistiques pour la data science"),
    ]:
        individu(nom, cls, titre=titre)

    # ------------------------------ Évaluations
    for nom, cls, titre in [
        ("ExamenML", "Examen", "Examen final Machine Learning"),
        ("ProjetPython", "Projet", "Mini-projet Python"),
        ("ExamenBD", "Examen", "Examen Bases de données"),
        ("ProjetDjango", "Projet", "Projet application Django"),
        ("ProjetWebSemantique", "Projet", "Mini-projet Web sémantique"),
        ("ExamenDeepLearning", "Examen", "Examen Deep Learning"),
    ]:
        individu(nom, cls, titre=titre)

    # ------------------------------ Objectifs pédagogiques
    for nom in [
        "ApprendrePython",
        "ApprendreML",
        "MaitriserDjango",
        "ConstruireOntologie",
    ]:
        individu(nom, "ObjectifPedagogique")

    # ------------------------------ Cours (10)
    cours = [
        # nom, classe, titre, code, durée, niveau, compétence développée, prérequis, ressource, évaluation
        (
            "Algorithmique",
            "CoursPratique",
            "Algorithmique et structures de données",
            "ALGO001",
            45,
            "Intermédiaire",
            "AlgorithmiqueCompetence",
            [],
            "ArticleAlgorithmique",
            None,
        ),
        (
            "Python",
            "CoursTheorique",
            "Programmation Python",
            "PY001",
            40,
            "Débutant",
            "ProgrammationPython",
            [],
            "LivrePython",
            "ProjetPython",
        ),
        (
            "MachineLearning",
            "CoursPratique",
            "Introduction au Machine Learning",
            "ML001",
            50,
            "Avancé",
            "MachineLearningCompetence",
            [
                "AlgorithmiqueCompetence",
                "ProgrammationPython",
                "StatistiquesCompetence",
            ],
            "VideoMachineLearning",
            "ExamenML",
        ),
        (
            "BasesDeDonnees",
            "CoursPratique",
            "Bases de données relationnelles et SQL",
            "BD001",
            30,
            "Débutant",
            "SQLCompetence",
            [],
            "VideoSQL",
            "ExamenBD",
        ),
        (
            "Statistiques",
            "CoursTheorique",
            "Statistiques et probabilités",
            "STAT001",
            30,
            "Débutant",
            "StatistiquesCompetence",
            [],
            "LivreStatistiques",
            None,
        ),
        (
            "DeveloppementWeb",
            "CoursPratique",
            "Développement Web (HTML, CSS, JavaScript)",
            "WEB001",
            35,
            "Intermédiaire",
            "DeveloppementWebCompetence",
            ["SQLCompetence"],
            None,
            None,
        ),
        (
            "Django",
            "CoursPratique",
            "Framework Django",
            "DJ001",
            30,
            "Intermédiaire",
            "DjangoCompetence",
            ["ProgrammationPython", "DeveloppementWebCompetence"],
            "VideoDjango",
            "ProjetDjango",
        ),
        (
            "DeepLearning",
            "CoursTheorique",
            "Deep Learning et réseaux de neurones",
            "DL001",
            45,
            "Avancé",
            "DeepLearningCompetence",
            ["MachineLearningCompetence"],
            "LivreDeepLearning",
            "ExamenDeepLearning",
        ),
        (
            "TraitementLangageNaturel",
            "CoursPratique",
            "Traitement du langage naturel (NLP)",
            "NLP001",
            40,
            "Avancé",
            "NLPCompetence",
            ["DeepLearningCompetence", "ProgrammationPython"],
            None,
            None,
        ),
        (
            "WebSemantique",
            "CoursTheorique",
            "Web sémantique et ontologies",
            "WS001",
            24,
            "Avancé",
            "WebSemantiqueCompetence",
            ["SQLCompetence", "ProgrammationPython"],
            "ArticleWebSemantique",
            "ProjetWebSemantique",
        ),
    ]
    for nom, cls, titre, code, duree, niveau, comp, prereq, res, ev in cours:
        props = dict(
            titre=titre,
            codeCours=code,
            duree=duree,
            niveau=niveau,
            developpeCompetence=comp,
        )
        if prereq:
            props["aPourPrerequis"] = prereq
        if res:
            props["utiliseRessource"] = res
        if ev:
            props["aPourEvaluation"] = ev
        individu(nom, cls, **props)

    # ordre pédagogique (precede est TRANSITIVE -> HermiT complète la chaîne)
    for a, b in [
        ("Algorithmique", "Python"),
        ("Python", "MachineLearning"),
        ("Statistiques", "MachineLearning"),
        ("MachineLearning", "DeepLearning"),
        ("DeepLearning", "TraitementLangageNaturel"),
        ("BasesDeDonnees", "DeveloppementWeb"),
        ("DeveloppementWeb", "Django"),
        ("Python", "Django"),
        ("BasesDeDonnees", "WebSemantique"),
        ("Python", "WebSemantique"),
    ]:
        individu(a, "Cours", precede=b)
    individu("Python", "Cours", aPourObjectif="ApprendrePython")
    individu("MachineLearning", "Cours", aPourObjectif="ApprendreML")
    individu("Django", "Cours", aPourObjectif="MaitriserDjango")
    individu("WebSemantique", "Cours", aPourObjectif="ConstruireOntologie")

    # ------------------------------ Programmes, modules, parcours
    individu(
        "ProgrammeGenieInformatique",
        "Programme",
        titre="Programme Génie Informatique",
        contientCours=[
            "Algorithmique",
            "Python",
            "MachineLearning",
            "BasesDeDonnees",
            "Statistiques",
            "WebSemantique",
            "DeepLearning",
        ],
    )
    individu(
        "ProgrammeDevWeb",
        "Programme",
        titre="Programme Développement Web",
        contientCours=["BasesDeDonnees", "DeveloppementWeb", "Django", "Python"],
    )
    individu(
        "ProgrammeDataAnalyst",
        "Programme",
        titre="Programme Data Analyst",
        contientCours=["Python", "Statistiques", "BasesDeDonnees", "MachineLearning"],
    )
    individu(
        "ModuleProgrammation",
        "ModuleFormation",
        titre="Module Programmation",
        inclutCoursModule=["Algorithmique", "Python"],
    )
    individu(
        "ModuleIA",
        "ModuleFormation",
        titre="Module Intelligence Artificielle",
        inclutCoursModule=[
            "MachineLearning",
            "DeepLearning",
            "TraitementLangageNaturel",
        ],
    )
    individu(
        "ModuleWeb",
        "ModuleFormation",
        titre="Module Web",
        inclutCoursModule=["DeveloppementWeb", "Django", "WebSemantique"],
    )
    individu(
        "ParcoursDataScience",
        "ParcoursApprentissage",
        titre="Parcours Data Science",
        inclutCours=["Algorithmique", "Python", "Statistiques", "MachineLearning"],
    )
    individu(
        "ParcoursIA",
        "ParcoursApprentissage",
        titre="Parcours Intelligence Artificielle",
        inclutCours=["MachineLearning", "DeepLearning", "TraitementLangageNaturel"],
    )
    individu(
        "ParcoursDevWeb",
        "ParcoursApprentissage",
        titre="Parcours Développeur Web",
        inclutCours=["BasesDeDonnees", "DeveloppementWeb", "Django"],
    )

    # ------------------------------ Certifications et formations
    for nom, titre in [
        ("CertificationPython", "Certification Python"),
        ("CertificationDataAnalyst", "Certification Data Analyst"),
        ("CertificationDevWeb", "Certification Développeur Web"),
        ("CertificationIA", "Certification Intelligence Artificielle"),
    ]:
        individu(nom, "Certification", titre=titre)
    individu(
        "GenieInformatique",
        "FormationUniversitaire",
        titre="Diplôme national d'ingénieur en Génie Informatique",
        description="Formation universitaire de 5 ans en informatique",
        contientProgramme="ProgrammeGenieInformatique",
        contientModule=["ModuleProgrammation", "ModuleIA"],
        delivreCertification="CertificationPython",
    )
    individu(
        "FormationDataAnalyst",
        "FormationProfessionnelle",
        titre="Formation professionnelle Data Analyst",
        description="Formation courte orientée analyse de données",
        contientProgramme="ProgrammeDataAnalyst",
        contientModule="ModuleIA",
        delivreCertification="CertificationDataAnalyst",
    )
    individu(
        "FormationDevWeb",
        "FormationProfessionnelle",
        titre="Formation professionnelle Développeur Web",
        description="Bootcamp de 6 mois en développement web full stack",
        contientProgramme="ProgrammeDevWeb",
        contientModule="ModuleWeb",
        delivreCertification="CertificationDevWeb",
    )
    individu(
        "MasterIA",
        "FormationUniversitaire",
        titre="Mastère professionnel en Intelligence Artificielle",
        description="Mastère de 2 ans spécialisé en IA",
        contientModule=["ModuleIA", "ModuleProgrammation"],
        delivreCertification="CertificationIA",
    )
    # MasterIA n'a pas de programme -> on lui en donne un pour respecter Formation ⊑ ∃contientProgramme
    individu(
        "ProgrammeIA",
        "Programme",
        titre="Programme Intelligence Artificielle",
        contientCours=[
            "MachineLearning",
            "DeepLearning",
            "TraitementLangageNaturel",
            "Statistiques",
        ],
    )
    individu("MasterIA", "FormationUniversitaire", contientProgramme="ProgrammeIA")

    # ------------------------------ Enseignants
    # (Professeur3 et Professeur4 : seulement déclarés Personne -> HermiT les classe Enseignant)
    for nom, cls, nm, mail, cours_ens in [
        (
            "Professeur1",
            "Enseignant",
            "Professeur1",
            "Professeur1@esprit.tn",
            ["Algorithmique", "MachineLearning"],
        ),
        ("Professeur2", "Personne", "Professeur2", "Professeur2@esprit.tn", ["Python"]),
        (
            "Professeur3",
            "Personne",
            "Sarra Ben Ali",
            "sarra.benali@esprit.tn",
            ["BasesDeDonnees", "WebSemantique"],
        ),
        (
            "Professeur4",
            "Personne",
            "Karim Trabelsi",
            "karim.trabelsi@esprit.tn",
            [
                "DeveloppementWeb",
                "Django",
                "DeepLearning",
                "TraitementLangageNaturel",
                "Statistiques",
            ],
        ),
    ]:
        individu(nom, cls, nom=nm, email=mail, enseigne=cours_ens)

    # ------------------------------ Apprenants
    for nom, cls, nm, mail, form, comps in [
        (
            "Ghada",
            "Apprenant",
            "Ghada",
            "ghada.mahmoud@esprit.tn",
            "GenieInformatique",
            [
                "ProgrammationPython",
                "TravailEquipe",
                "AlgorithmiqueCompetence",
                "SQLCompetence",
            ],
        ),
        (
            "Sami",
            "Personne",
            "Sami",
            "sami@esprit.tn",
            "FormationDataAnalyst",
            ["AlgorithmiqueCompetence"],
        ),
        (
            "Yasmine",
            "Personne",
            "Yasmine Gharbi",
            "yasmine.gharbi@esprit.tn",
            "MasterIA",
            [
                "ProgrammationPython",
                "StatistiquesCompetence",
                "MachineLearningCompetence",
            ],
        ),
        (
            "Rami",
            "Personne",
            "Rami Haddad",
            "rami.haddad@esprit.tn",
            "FormationDevWeb",
            ["SQLCompetence"],
        ),
        (
            "Ines",
            "Personne",
            "Ines Jlassi",
            "ines.jlassi@esprit.tn",
            "GenieInformatique",
            ["ProgrammationPython", "DeveloppementWebCompetence"],
        ),
        (
            "Omar",
            "Personne",
            "Omar Mansouri",
            "omar.mansouri@esprit.tn",
            "FormationDataAnalyst",
            ["ProgrammationPython", "SQLCompetence", "StatistiquesCompetence"],
        ),
    ]:
        individu(
            nom, cls, nom=nm, email=mail, suitFormation=form, possedeCompetence=comps
        )

# ---------------------------------------------------------------- 3) sauvegarde pour Protégé
owl_path = os.path.join(OUT_DIR, "EduPath_final.owl")
onto.save(file=owl_path, format="rdfxml")
print("Ontologie (faits déclarés) :", owl_path)

# ---------------------------------------------------------------- 4) raisonnement HermiT
with onto:
    sync_reasoner(infer_property_values=True, debug=0)
print(
    "Classes incohérentes :",
    list(default_world.inconsistent_classes()) or "aucune -> ontologie cohérente",
)

# ---------------------------------------------------------------- 5) export pour Fuseki
nt = os.path.join(OUT_DIR, "_tmp.nt")
onto.save(file=nt, format="ntriples")
g = Graph()
g.parse(nt, format="nt")
os.remove(nt)
EDU = Namespace(NS)
# on matérialise tous les types (y compris super-classes) pour simplifier les requêtes SPARQL
for ind in onto.individuals():
    for cls in ind.INDIRECT_is_a:
        if hasattr(cls, "iri") and cls.iri.startswith(NS):
            g.add((URIRef(ind.iri), RDF.type, URIRef(cls.iri)))
    g.add((URIRef(ind.iri), RDF.type, OWL.NamedIndividual))
# on matérialise aussi les propriétés inverses et les super-propriétés déduites
for prop in onto.object_properties():
    inv = prop.inverse_property
    supers = [
        s
        for s in prop.ancestors()
        if s is not prop and hasattr(s, "iri") and s.iri.startswith(NS)
    ]
    for s_, o_ in list(g.subject_objects(URIRef(prop.iri))):
        if inv is not None:
            g.add((o_, URIRef(inv.iri), s_))
        for sp in supers:
            g.add((s_, URIRef(sp.iri), o_))
g.bind("edu", EDU)
g.bind("owl", OWL)
g.bind("rdfs", RDFS)
ttl = os.path.join(OUT_DIR, "edupath_infere.ttl")
g.serialize(ttl, format="turtle")
print(f"Export Fuseki : {ttl} ({len(g)} triplets)")
print("Individus :", len(list(onto.individuals())))
