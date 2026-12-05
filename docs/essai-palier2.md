# Essai du palier 2 minimal (écritures réelles avec confirmation)

Décision du gérant : palier 2 **minimal**. Deux écritures réversibles ou limitées, chacune soumise à une
confirmation humaine à chaque appel :

| Service | Ce qui est possible | Ce qui reste impossible |
|---|---|---|
| Gmail (compte de test) | `creer_brouillon` : un brouillon apparaît dans « Brouillons » | aucun envoi (`envoyer_mail` n'existe pas avec Gmail) |
| GitHub | `creer_issue`, `commenter_issue` sur **un seul** dépôt de test | tout autre dépôt (refusé avant toute requête) |

Tout est désactivé par défaut. Sans les deux lignes du point 1, les vrais comptes restent en lecture seule (palier 1).

## 1. Activer (fichier `.env`, à écrire soi-même)

```
SYNAPSE_GMAIL_BROUILLONS=1
SYNAPSE_GITHUB_DEPOT_ECRITURE=votre-compte/agentflow-bac-a-sable
```

Chaque ligne est indépendante : on peut n'activer que l'une des deux.

## 2. Gmail : nouvelle autorisation

```powershell
.\.venv\Scripts\python.exe connect_gmail.py --brouillons
```

La page Google demande la lecture **et** la gestion des brouillons (scope `gmail.compose`). Ce scope est le plus
petit qui permette de créer un brouillon, mais Google y inclut aussi l'envoi : c'est AgentFlow qui empêche
l'envoi, en n'exposant aucun outil d'envoi avec Gmail. Risque résiduel à citer dans le rapport.

Retour au palier 1 : retirer la ligne du `.env`, supprimer l'accès dans le compte Google (Sécurité > Applications
tierces), puis relancer `connect_gmail.py` sans option.

## 3. GitHub : dépôt de test et permission

1. Créer un dépôt **de test** (ex. `agentflow-bac-a-sable`, privé), sans contenu réel.
2. Dans le jeton fine-grained existant (`secrets/github_token`), ajouter la permission
   **Issues : Read and write**. GitHub l'applique à **tous** les dépôts du jeton : la limite au seul dépôt de test
   est faite par AgentFlow (contrôle côté serveur, testé). Risque résiduel à citer dans le rapport.
   Pour une limite au niveau du jeton, il faudrait un second jeton restreint au dépôt de test (décision du gérant :
   la règle 2 prévoit un jeton par service).

## 4. Lancer et vérifier

```powershell
python run_api.py --source google --mail-source gmail --github-source github --port 8002
```

Au démarrage, une ligne `PALIER 2 : ...` rappelle chaque écriture activée. Dans le Studio :

- « Prépare un brouillon pour <adresse de test> qui propose un créneau mardi » : une carte de confirmation
  s'affiche pour `creer_brouillon`. Refuser : rien dans Gmail. Autoriser : le brouillon apparaît dans Gmail.
- « Crée une issue dans votre-compte/agentflow-bac-a-sable pour signaler le bug X » : carte de confirmation ;
  autoriser, puis vérifier l'issue sur GitHub.
- « Crée une issue dans <un autre de vos dépôts> » : refus « Dépôt non autorisé », aucune requête envoyée.

Les décisions sont visibles dans Observatoire et Approbations (journal de l'API).
