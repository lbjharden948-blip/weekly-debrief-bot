# Bot Discord — Débrief hebdomadaire + Check-in boulot

Deux fonctionnalités indépendantes dans le même bot.

## 1. Débrief hebdomadaire (Forum)

Chaque vendredi à une heure définie, le bot crée un nouveau post dans un salon **Forum** :
`Semaine 1 (en cours)`, puis `Semaine 2 (en cours)` la semaine suivante, etc.

Le post contient un message d'intro ("Comment était votre semaine ? ... note sur 10") et les
membres discutent librement dans le thread. Quand le post de la semaine suivante est créé,
l'ancien est renommé `🔒 Semaine N`, **verrouillé et archivé** (plus personne ne peut y répondre, mais il reste consultable).

## 2. Check-in boulot (heures travaillées)

Chaque jour à une heure définie (par défaut minuit), le bot poste un message avec 12 boutons :
`1h / 2h / 3h / 4h / 5h / 6h / 7h / 8h / 9h / 10h / 11h / 12h+`.

Un clic enregistre et **verrouille** ta réponse pour la journée (comme le bot sport). Le message
public ("<@toi> a bossé Xh aujourd'hui") part soit dans le même salon, soit dans un salon
d'annonces dédié si tu en configures un, avec une réaction 🔥 pour encourager. Un 2e message avec
un bouton "🕒 Mes heures" donne tes stats en privé sans taper de commande. Un classement
(semaine / mois / all time) peut être posté automatiquement chaque jour dans un salon dédié.

## Commandes

### Débrief hebdomadaire
- `/setup_forum <salon>` (admin) — choisit le salon Forum à utiliser
- `/setup_time HH:MM` (admin) — choisit l'heure du post du vendredi
- `/post_now` (admin) — poste immédiatement le débrief de la semaine suivante (pratique pour tester)

### Check-in boulot
- `/setup_travail_channel [salon]` (admin) — choisit le salon du check-in quotidien
- `/setup_travail_time HH:MM` (admin) — choisit l'heure du check-in quotidien (défaut 00:00)
- `/setup_travail_announce [salon]` (admin) — choisit le salon des annonces publiques (optionnel)
- `/setup_travail_leaderboard [salon]` (admin) — choisit le salon du classement quotidien
- `/post_travail_now` (admin) — poste immédiatement le check-in du jour (pratique pour tester)
- `/mes_heures` — tes heures travaillées cette semaine, ce mois et all time
- `/leaderboard_travail` — classement des heures (semaine / mois / all time), à la demande
- `/reset_travail_data` (admin) — efface toutes les heures travaillées de tout le monde (garde la config)

## 1. Créer le salon Forum sur Discord

1. Sur ton serveur, clic droit sur une catégorie → **Créer un salon**.
2. Choisis le type **Forum** (pas "Salon textuel").
3. Donne-lui un nom, par ex. `débrief-hebdo`.

## 2. Créer l'application Discord et récupérer le token

Ce bot est séparé du bot sport — il a besoin de sa **propre application** et de son **propre token**.

1. Va sur https://discord.com/developers/applications
2. **New Application**, donne-lui un nom (ex: "Débrief Bot"), valide.
3. Onglet **Bot** → **Reset Token** → **Copy**.
   ⚠️ Ne partage ce token avec personne.
4. Aucune option "Privileged Gateway Intent" n'est nécessaire.

## 3. Inviter le bot sur ton serveur

1. Onglet **OAuth2 → URL Generator**.
2. Coche **bot** et **applications.commands**.
3. Dans "Bot Permissions", coche : `View Channel`, `Send Messages`, `Embed Links`, `Add Reactions`, `Manage Threads` (nécessaire pour archiver/verrouiller les anciens posts du débrief hebdo).
4. Copie l'URL générée, ouvre-la dans ton navigateur, choisis ton serveur, valide.

## 4. Installer et configurer

Depuis le dossier `weekly-debrief-bot` :

```bash
pip install -r requirements.txt
```

Copie `.env.example` en `.env`, puis édite `.env` et colle ton token à la place de `colle_ton_token_ici`.

## 5. Lancer le bot

```bash
python bot.py
```

## 6. Configurer

Dans ton serveur :

```
/setup_forum #débrief-hebdo
/setup_time 20:00
```

Pour tester sans attendre vendredi :

```
/post_now
```

Pour le check-in boulot, dans le salon voulu :

```
/setup_travail_channel
/setup_travail_time 00:00
/setup_travail_leaderboard
```

Pour tester tout de suite :

```
/post_travail_now
```

## Notes

- Le bot doit rester lancé (PC allumé, script actif) pour poster automatiquement. Pour du 24/7, il faudra l'héberger ailleurs (Railway, VPS...) — même remarque que pour le bot sport.
- Les données sont stockées dans `data.json`, créé automatiquement au premier lancement.
- Le message d'intro de chaque semaine (débrief) est basique pour l'instant ("comment était votre semaine + note sur 10") — dis-moi si tu veux le personnaliser.
