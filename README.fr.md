# Zendure HEMS pour Home Assistant

[English](README.md) | **Français**

Change le **mode de fonctionnement** d'un système d'énergie Zendure depuis Home Assistant,
comme dans l'app. Le mode est **lu en local** sur les batteries ; le cloud ne sert qu'à le changer.
Conçu pour les installations avec Power Hub, où les commandes locales
envoyées aux batteries sont annulées par le hub.

> **Version de test.** Vérifié en réel sur une installation (Power Hub 1P et deux SolarFlow 4000
> Mix Pro) : passages Perso → Autoconsommation → Perso. Les autres modes et le réglage de la
> puissance n'ont pas encore été essayés depuis cette intégration.
> Projet non officiel, sans lien avec Zendure. L'API utilisée n'est pas documentée et peut changer.

## Entités

| Entité | Rôle |
|---|---|
| Mode | Auto, Autoconsommation, TOU, Perso ou ZENKI (IA) |
| Puissance du mode perso | Puissance enregistrée par Zendure, en W : positive pour décharger, négative pour charger (y compris sur le réseau). La régler ne change pas le mode. |
| Niveau de charge minimal / maximal | Réserve (5 à 50 %) et niveau à ne pas dépasser (70 à 100 %) |
| Puissance de charge / de décharge maximale | Limites du système, en W, à partir de 600 W |
| Dernier ordre (diagnostic) | Réussi ou Échoué, avec en attributs l'ordre, la valeur, l'heure et la cause. Conservé au redémarrage. |
| Code du mode (diagnostic, désactivé par défaut) | Valeur brute, avec le détail par batterie : 0, 9, 10, 11 ou 12 |

- Les noms suivent la langue de HA (français ou anglais) ; les identifiants sont toujours en
  anglais et finissent par le nom du système, par exemple `number.hems_custom_mode_power_maison`.
- La puissance du mode perso est lue dans le cloud au démarrage, au passage en mode perso et après un
  ordre. Un autre réglage fait dans l'app n'est pas vu ici. Si elle est illisible, la dernière
  valeur connue est affichée, ou 0. Cette lecture ne se reconnecte jamais : elle ne déconnecte pas
  l'app.
- Le mode est lu toutes les 10 s sur les batteries, sans compte ni Internet.
- Après un ordre, HA attend jusqu'à 30 s que toutes les batteries affichent le nouveau mode.
  Sinon, l'action échoue avec un message.
- Si les batteries se contredisent, ou si le mode n'est pas dans la liste, il s'affiche « inconnu ».
- Rien n'est jamais écrit sur les batteries : avec un Power Hub, un ordre local ne change pas
  le mode du système.
- Les quatre limites sont lues sur les batteries et changées par le cloud, comme dans l'app.
- **Un niveau minimal au-dessus de la charge actuelle fait charger les batteries tout de suite, à
  forte puissance, sur le réseau** (4000 W mesurés).
- Les puissances maximales ne peuvent pas dépasser la plus haute limite déjà vue par HA : au-delà
  d'un seuil propre au pays, l'app fait signer un accord de sécurité. Pour aller plus haut, régler
  d'abord la limite dans l'app.
- Démarrer, arrêter ou recharger l'intégration n'envoie aucun ordre.
- Les plages horaires du mode perso réglées dans l'app sont conservées.
- Passer en mode perso applique tout de suite la dernière puissance enregistrée : régler la
  puissance d'abord, puis le mode.
- L'app exige un compteur pour l'autoconsommation, un tarif configuré pour le TOU,
  et compteur, tarif et position du logement pour ZENKI. Faire ces
  réglages dans l'app avant d'utiliser ces modes ici.

## Compte

- **Home Assistant : le compte propriétaire du système.** Un compte invité n'a pas le droit de
  changer le mode.
- **Téléphone : un compte invité**, pour consulter le système (Gérer le système > Membres de la
  famille > Inviter des membres).

D'après le projet [zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud), une connexion
ferme l'autre session du même compte. Se reconnecter dans l'app avec le compte propriétaire, pour
changer un réglage, reste possible : au prochain ordre, HA se reconnecte et l'app est déconnectée.
La lecture du mode n'est pas touchée, elle est locale.

Le mot de passe et le jeton sont enregistrés par Home Assistant dans sa configuration, en clair,
comme pour les autres intégrations.

## Installation

**Avec HACS :** menu > Dépôts personnalisés, ajouter `https://github.com/mypplication/zendure-mode-switcher`
(type Intégration), puis télécharger **Zendure HEMS**.

**Sans HACS :** copier `custom_components/zendure_hems` dans le dossier `custom_components` de Home
Assistant.

Redémarrer ensuite, puis ajouter **Zendure HEMS** dans Paramètres > Appareils et services. Les
batteries du système sont cherchées sur le réseau et proposées dans une liste. S'il en manque une,
saisir son adresse IP (pas celle du hub). Si une batterie change d'adresse plus tard,
HA la suit automatiquement ; sinon, utiliser **Reconfigurer**.

Il faut Home Assistant 2026.10 ou plus récent.

## Exemple

```yaml
action: select.select_option
target:
  entity_id: select.hems_mode_maison
data:
  option: self_consumption  # ou auto, tou, custom, zenki
```

Pour passer en mode perso à une puissance précise, utiliser l'action dédiée. Elle règle d'abord la
puissance, pour que le changement n'applique jamais l'ancienne :

```yaml
action: zendure_mode_switcher.set_custom_mode
target:
  entity_id: select.hems_mode_maison
data:
  power: 300
```

## Vérifier l'accès sans Home Assistant

Lecture seule, aucun ordre envoyé :

```bash
python3 -m venv .venv && .venv/bin/pip install aiohttp && .venv/bin/python tools/read_mode.py
```

## Versions

Actions > **Release** > Run workflow, puis choisir `patch`, `minor` ou `major`. Les contrôles sont
lancés, puis la version est mise à jour, étiquetée et publiée avec l'archive utilisée par HACS.

## Développement

```bash
pip install -r requirements-test.txt && pytest
```

## Licence

Apache 2.0. Le client et la signature des requêtes viennent de
[Ebenhoeh80/zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud) (Apache 2.0), modifiés.

L'icône reprend le logo de Zendure, qui appartient à Zendure.
