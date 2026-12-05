"""Connexion unique à Gmail. À lancer UNE fois :  python connect_gmail.py

    python connect_gmail.py              -> lecture seule (palier 1)
    python connect_gmail.py --brouillons -> lecture + création de brouillons (palier 2 minimal)

Prérequis : secrets/credentials.json (même fichier que pour le calendrier).
Une page Google s'ouvre dans le navigateur ; connecte-toi avec le compte de TEST.
Le jeton est enregistré dans secrets/token_gmail.json (séparé du calendrier ; un jeton par service).
--brouillons demande en plus gmail.compose : c'est le plus petit scope qui permet de créer un brouillon, mais
Google y inclut aussi l'envoi. AgentFlow n'expose AUCUN outil d'envoi avec Gmail (registre strict par backend).
Pour revenir à la lecture seule : supprimer secrets/token_gmail.json, retirer l'accès dans le compte Google
(Sécurité > Applications tierces), puis relancer  python connect_gmail.py
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "servers"))

from google_auth import (SCOPES_GMAIL_BROUILLONS, SCOPES_GMAIL_READONLY, default_paths,  # noqa: E402
                         get_credentials)


def main():
    parser = argparse.ArgumentParser(description="Connexion à Gmail (compte de test)")
    parser.add_argument("--brouillons", action="store_true",
                        help="autoriser aussi la création de brouillons (palier 2 minimal)")
    args = parser.parse_args()
    credentials_path, token_path = default_paths("gmail")
    if not credentials_path.exists():
        print(
            f"Fichier introuvable : {credentials_path}\n"
            "Télécharge-le depuis la console Google Cloud et place-le dans secrets/."
        )
        sys.exit(1)
    if args.brouillons:
        scopes, consigne = SCOPES_GMAIL_BROUILLONS, "la lecture de Gmail ET la gestion des brouillons"
        if token_path.exists():          # jeton lecture seule existant : on le remplace par une nouvelle connexion
            token_path.unlink()
    else:
        scopes, consigne = SCOPES_GMAIL_READONLY, "la lecture seule de Gmail"
    print(f"Une page Google va s'ouvrir. Connecte-toi avec le compte de test et accepte {consigne}.")
    reconnexion = "python connect_gmail.py" + (" --brouillons" if args.brouillons else "")
    creds = get_credentials(scopes, credentials_path, token_path, interactive=True, reconnect_hint=reconnexion)

    from googleapiclient.discovery import build

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    profil = service.users().getProfile(userId="me").execute()
    adresse = profil.get("emailAddress") or "(adresse non fournie par l'API)"
    print(f"Connecté. Compte Gmail : {adresse}")
    print(f"Jeton enregistré dans {token_path} (ne le partage jamais).")


if __name__ == "__main__":
    main()
