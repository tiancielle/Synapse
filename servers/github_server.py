"""Serveur MCP GitHub.

Backend choisi par SYNAPSE_GITHUB_BACKEND :
  fixture (défaut) : dépôts synthétiques (data/fixtures/github.json) ; lectures + creer_issue et commenter_issue,
                     qui n'écrivent que dans SYNAPSE_STATE_DIR/github_state.json (aucun réseau)
  github           : vrai GitHub, API REST en lecture seule (requêtes GET uniquement), AUCUN outil d'écriture
  github_ecriture  : palier 2 minimal ; lectures de « github » + creer_issue / commenter_issue sur UN seul dépôt
                     (SYNAPSE_GITHUB_DEPOT_ECRITURE), refus de tout autre dépôt avant toute requête
Liste blanche des dépôts : SYNAPSE_GITHUB_REPOS (« proprietaire/depot,... », 10 au maximum).
  fixture : dépôts demo/ par défaut ; github : si vide, découverte (D7) au premier appel d'outil des dépôts dont
  le compte du jeton est propriétaire (GET /user/repos, 50 au maximum).
Jeton (backend github) : SYNAPSE_GITHUB_TOKEN ou secrets/github_token, lu au premier appel d'outil.
  Lancé par l'agent (chat.py, run_api.py) : SEUL le fichier secrets/github_token est utilisé, car le SDK mcp
  ne transmet pas os.environ au serveur et le runtime ne lui passe jamais le jeton.
Les outils exposés sont exactement core.registry.outils_github_attendus(backend).
"""
import logging
import os
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from github_backend import (LIMITE_DEFAUT, LIMITE_MAX, MAX_COMMENTAIRE, MAX_CORPS, MAX_DEPOTS, MAX_TITRE,
                            ErreurOutil, FixtureGithubBackend, GithubBackend, GithubEcritureBackend, lire_jeton,
                            lire_liste_blanche)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.registry import outils_github_attendus  # noqa: E402

DEPOTS_FIXTURE = "demo/agentflow-test,demo/projet-y"
logging.getLogger("httpx").setLevel(logging.WARNING)        # pas d'URL de requête dans les journaux du serveur

BACKEND_NAME = os.getenv("SYNAPSE_GITHUB_BACKEND", "fixture")
OUTILS_ATTENDUS = outils_github_attendus(BACKEND_NAME)      # valeur inconnue -> ValueError claire au démarrage

if BACKEND_NAME == "fixture":
    state_dir = Path(os.getenv("SYNAPSE_STATE_DIR", ROOT / "data" / "private"))
    backend = FixtureGithubBackend(ROOT / "data" / "fixtures" / "github.json",
                                   lire_liste_blanche(os.getenv("SYNAPSE_GITHUB_REPOS", DEPOTS_FIXTURE)),
                                   state_dir / "github_state.json")
elif BACKEND_NAME == "github":   # SYNAPSE_GITHUB_REPOS vide -> découverte (D7) des dépôts du compte au 1er appel
    backend = GithubBackend(lire_liste_blanche(os.getenv("SYNAPSE_GITHUB_REPOS", "")),
                            source_jeton=lambda: lire_jeton(ROOT), decouverte=True)
else:   # "github_ecriture" (palier 2 minimal) : mêmes lectures + écritures sur UN dépôt de test
    backend = GithubEcritureBackend(lire_liste_blanche(os.getenv("SYNAPSE_GITHUB_REPOS", "")),
                                    source_jeton=lambda: lire_jeton(ROOT), decouverte=True,
                                    depot_ecriture=os.getenv("SYNAPSE_GITHUB_DEPOT_ECRITURE", ""))

if getattr(backend, "decouverte", False):       # liste inconnue au démarrage (aucun appel réseau ici)
    DEPOTS = "ceux du compte, voir lister_depots"
    _TOUS = f"vide = les {MAX_DEPOTS} dépôts poussés le plus récemment ({DEPOTS})"
else:
    DEPOTS = ", ".join(backend.depots_autorises)
    _TOUS = f"vide = tous les dépôts ({DEPOTS})"

DEPOTS_ECRITURE = getattr(backend, "depot_ecriture", None) or DEPOTS    # palier 2 : un seul dépôt d'écriture

mcp = MCPServer("github")

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False)


def _ou_erreur_lisible(appel):
    """Les erreurs ATTENDUES (ErreurOutil : dépôt non autorisé, chemin invalide, introuvable, accès refusé...)
    deviennent des ToolError : leur message, écrit dans github_backend sans aucun contenu, arrive au modèle.
    Toute autre exception (même un ValueError de bibliothèque, qui pourrait citer des octets du contenu)
    reste un plantage : le modèle ne voit que « Error executing tool »."""
    try:
        return appel()
    except ErreurOutil as exc:
        raise ToolError(str(exc)) from exc


_DEPOT_FACULTATIF = f"- depot : proprietaire/depot ; {_TOUS}.\n"
_LIMITE = f"- limite : {LIMITE_DEFAUT} par défaut, {LIMITE_MAX} au maximum.\n"
_LISTE = (_DEPOT_FACULTATIF + "- etat : open (défaut), closed ou all.\n"
          "- auteur : identifiant GitHub de l'auteur (facultatif).\n" + _LIMITE)


@mcp.tool(
    annotations=READ_ONLY,
    description=("Liste les issues GitHub, les plus récentes d'abord.\n" + _LISTE +
                 "Renvoie un résumé de chaque issue ; utiliser lire_issue pour le texte et les commentaires."),
)
def lister_issues(depot: str = "", etat: str = "open", auteur: str = "", limite: int = LIMITE_DEFAUT) -> dict:
    issues, il_en_reste = _ou_erreur_lisible(lambda: backend.lister_issues(depot, etat, limite, auteur))
    return {"issues": issues, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Décrit les dépôts GitHub disponibles : description, langage, sujets, dernier push, "
                 "privé ou public, branche par défaut."),
)
def lister_depots() -> dict:
    return {"depots": _ou_erreur_lisible(backend.lister_depots)}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Liste les commits GitHub, les plus récents d'abord : sha court, première ligne du message, "
                 "auteur, date.\n" + _DEPOT_FACULTATIF +
                 "- branche : vide = branche par défaut.\n"
                 "- depuis, jusqu_a : AAAA-MM-JJ ou AAAA-MM-JJTHH:MM (heure locale, bornes incluses).\n"
                 "- auteur : identifiant GitHub (facultatif).\n" + _LIMITE),
)
def lister_commits(depot: str = "", branche: str = "", depuis: str = "", jusqu_a: str = "", auteur: str = "",
                   limite: int = LIMITE_DEFAUT) -> dict:
    commits, il_en_reste = _ou_erreur_lisible(
        lambda: backend.lister_commits(depot, branche, depuis, jusqu_a, auteur, limite))
    return {"commits": commits, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Liste les versions d'un dépôt GitHub (tags et releases), les plus récentes d'abord : nom, titre, "
                 f"sha court, release oui/non, date.\n- depot : proprietaire/depot ({DEPOTS}).\n"
                 "- version : texte cherché dans le nom (ex. v1.2) ; vide = toutes.\n" + _LIMITE),
)
def lister_versions(depot: str, version: str = "", limite: int = LIMITE_DEFAUT) -> dict:
    versions, il_en_reste = _ou_erreur_lisible(lambda: backend.lister_versions(depot, version, limite))
    return {"versions": versions, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Cherche des mots dans les issues et pull requests GitHub (titre et texte).\n"
                 "- requete : mots simples.\n" + _DEPOT_FACULTATIF +
                 "- etat : all (défaut), open ou closed.\n" + _LIMITE),
)
def chercher_issues(requete: str, depot: str = "", etat: str = "all", limite: int = LIMITE_DEFAUT) -> dict:
    resultats, il_en_reste = _ou_erreur_lisible(lambda: backend.chercher_issues(requete, depot, etat, limite))
    return {"resultats": resultats, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Cherche des projets publics sur tout GitHub : nom, description, langage, sujets, étoiles.\n"
                 "- requete : mots simples (ex. détection toxicité).\n"
                 "- langage : un mot, facultatif (ex. Python).\n" + _LIMITE),
)
def chercher_projets(requete: str, langage: str = "", limite: int = LIMITE_DEFAUT) -> dict:
    projets, il_en_reste = _ou_erreur_lisible(lambda: backend.chercher_projets(requete, langage, limite))
    return {"projets": projets, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Lit une issue GitHub : titre, texte, étiquettes, auteur et commentaires.\n"
                 f"Dépôts disponibles : {DEPOTS}."),
)
def lire_issue(depot: str, numero: int) -> dict:
    return {"issue": _ou_erreur_lisible(lambda: backend.lire_issue(depot, numero))}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Liste les pull requests GitHub, les plus récentes d'abord.\n" + _LISTE +
                 "Renvoie un résumé de chaque pull request ; utiliser lire_pull_request pour le détail."),
)
def lister_pull_requests(depot: str = "", etat: str = "open", auteur: str = "", limite: int = LIMITE_DEFAUT) -> dict:
    prs, il_en_reste = _ou_erreur_lisible(lambda: backend.lister_pull_requests(depot, etat, limite, auteur))
    return {"pull_requests": prs, "limite_atteinte": il_en_reste}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Lit une pull request GitHub : titre, texte, branches, fichiers modifiés et commentaires.\n"
                 f"Dépôts disponibles : {DEPOTS}."),
)
def lire_pull_request(depot: str, numero: int) -> dict:
    return {"pull_request": _ou_erreur_lisible(lambda: backend.lire_pull_request(depot, numero))}


@mcp.tool(
    annotations=READ_ONLY,
    description=("Lit un fichier texte d'un dépôt GitHub (branche par défaut).\n"
                 f"Dépôts disponibles : {DEPOTS}.\n"
                 "- chemin : relatif à la racine du dépôt, avec des « / » (ex. docs/installation.md)."),
)
def lire_fichier(depot: str, chemin: str) -> dict:
    return {"fichier": _ou_erreur_lisible(lambda: backend.lire_fichier(depot, chemin))}


# Écritures : backend de test seulement (outils_github_attendus("github") ne les contient pas).
if "creer_issue" in OUTILS_ATTENDUS:
    @mcp.tool(
        annotations=WRITE,
        description=("Crée une issue GitHub.\n"
                     f"- depot : proprietaire/depot ({DEPOTS_ECRITURE}).\n"
                     f"- titre : titre de l'issue ({MAX_TITRE} caractères au maximum).\n"
                     f"- corps : texte de l'issue ({MAX_CORPS} caractères au maximum)."),
    )
    def creer_issue(depot: str, titre: str, corps: str) -> dict:
        return {"issue": _ou_erreur_lisible(lambda: backend.creer_issue(depot, titre, corps))}


if "commenter_issue" in OUTILS_ATTENDUS:
    @mcp.tool(
        annotations=WRITE,
        description=("Ajoute un commentaire à une issue GitHub.\n"
                     f"- depot : proprietaire/depot ({DEPOTS_ECRITURE}).\n"
                     "- numero : numéro de l'issue.\n"
                     f"- texte : texte du commentaire ({MAX_COMMENTAIRE} caractères au maximum)."),
    )
    def commenter_issue(depot: str, numero: int, texte: str) -> dict:
        return {"commentaire": _ou_erreur_lisible(lambda: backend.commenter_issue(depot, numero, texte))}


if __name__ == "__main__":
    mcp.run()
