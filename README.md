# CAC40 Live

Surveillance locale du CAC40 avec interface web (serveur local, ouvert dans le navigateur).

## Installation (Windows)

⚠️ Utilisez une installation **officielle** de Python (3.10+ recommandé) depuis python.org.
Une « Portable Python » incomplète provoque `ImportError: DLL load failed while importing select`
(erreur de l'environnement, pas du programme).

```
pip install -r requirements.txt
```

## Lancement

```
python cac40_live.py          # données réelles (Yahoo Finance, suffixe .PA)
python cac40_live.py --demo   # données simulées, hors ligne (pour tester l'interface)
```

Ouvre http://127.0.0.1:5000 dans le navigateur (ouverture automatique).

## Fonctionnalités

- Analyse toutes les `interval_min` minutes entre `start_time` et `end_time`.
- Tableau : Action, Cours, % Jour, % sur J-config, % J-1 .. % J-n (n = `days`, 1 à 10 max), ISIN, Mnémonique.
- En-tête : menu **marché** (Tous les marchés Euronext / CAC 40 / SBF 120 / CAC Small — la sélection
  charge l'indice correspondant) puis champ **recherche** (nom, mnémonique ou ISIN ; ex. « AIR FRANCE » → AF).
  Si aucun actif du marché courant ne correspond et que « Tous les marchés » est actif, recherche large
  Euronext Paris et proposition de l'actif trouvé (clic pour l'afficher).
- Menu **listes** : liste « CAC 40 » (marché courant), listes personnalisées (bouton ＋ pour créer une
  liste nommée depuis la recherche courante) et **historique des recherches** (ordre décroissant d'ancienneté).
  Les listes sont stockées dans `lists.json`.
- Tri de toutes les colonnes du tableau par clic sur l'en-tête (alternance croissant/décroissant).
- Clic sur une ligne → panneau latéral : graphique en chandeliers japonais couvrant J-config jours
  (zoom/dezoom roulette sur toute la plage, infos OHLC au pointeur) + carnet d'ordres
  (DEMANDES/OFFRES, colonnes Prix et Qté triables par clic, profondeur = `depth`).
- Alarme visuelle (lignes qui clignotent) et sonore (bip) si |% Jour| >= `threshold_pct`.
- Bouton « ⚙ Configurer » : modifie intervalle, horaires, nombre de jours, profondeur,
  seuil d'alarme, alarmes oui/non → enregistré dans `config.ini`.

## Notes importantes

- **Carnet d'ordres** : Yahoo Finance n'expose pas le carnet réel des actions
  Euronext. `fetch_order_book()` dans `cac40_live.py` renvoie un carnet **simulé**
  autour du dernier cours (champ `"simulated": true` dans l'API). Remplacez cette
  fonction par l'appel à votre fournisseur réel (Euronext, courtier) pour des
  données réelles.
- **ISIN** : la table `STOCKS` est éditable ; les ISIN marqués `A_VERIFIER` sont à
  contrôler/corriger.
- **Robustesse** : si `lists.json` est corrompu, il est renommé en `lists.json.bak` et
  réinitialisé automatiquement. Si Yahoo refuse certaines valeurs en téléchargement groupé,
  un repli individuel par valeur est tenté.
- **Packaging en .exe** (plus tard) :
  `pip install pyinstaller` puis
  `pyinstaller --onefile --noconsole --add-data "config.ini;." cac40_live.py`
