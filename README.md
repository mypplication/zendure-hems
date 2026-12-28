# Zendure HEMS pour Home Assistant

Change le **mode de fonctionnement** d'un système d'énergie Zendure depuis Home Assistant,
comme dans l'app. Conçu pour les installations avec Power Hub, où les commandes locales
envoyées aux batteries sont annulées par le hub.

> **Version de test.** L'envoi d'ordres n'a pas encore été vérifié sur une vraie installation.
> Projet non officiel, sans lien avec Zendure. L'API utilisée n'est pas documentée et peut changer.

## Entités

| Entité | Rôle |
|---|---|
| Mode | Auto, Autoconsommation, TOU, Perso ou ZENKI (IA) |
| Puissance du mode perso | Puissance de décharge en W. La régler ne change pas le mode. |
| Code du mode (diagnostic) | Valeur brute du cloud : 0, 9, 10, 11 ou 12 |

- Le mode affiché est toujours celui relu dans le cloud : après chaque ordre, puis toutes les 60 s.
- Si le téléphone reprend la session du même compte, le mode s'affiche « inconnu » pendant 15 min
  au plus. Un ordre envoyé depuis HA passe quand même et reprend la session.
- Un mode absent de la liste s'affiche « inconnu ».
- Démarrer, arrêter ou recharger l'intégration n'envoie aucun ordre.
- Les plages horaires du mode perso réglées dans l'app sont conservées.

- Passer en mode perso applique tout de suite la dernière puissance enregistrée : régler la
  puissance d'abord, puis le mode.
- L'app exige un compteur pour l'autoconsommation, un tarif configuré pour le TOU,
  et compteur, tarif et position du logement pour ZENKI. Faire ces
  réglages dans l'app avant d'utiliser ces modes ici.

## Compte

D'après le projet [zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud), se connecter
avec le même compte **déconnecte l'app du téléphone**. Mieux vaut créer un second compte et lui
partager le système. Avec le compte principal, chaque reconnexion de Home Assistant risque de
déconnecter à nouveau le téléphone. Il reste à vérifier qu'un compte partagé a le droit de changer le mode.

Le mot de passe et le jeton sont enregistrés par Home Assistant dans sa configuration, en clair,
comme pour les autres intégrations.

## Installation

Copier `custom_components/zendure_hems` dans le dossier `custom_components` de Home Assistant,
redémarrer, puis ajouter **Zendure HEMS** dans Paramètres > Appareils et services.
Il faut Home Assistant 2026.10 ou plus récent.

## Exemple

```yaml
action: select.select_option
target:
  entity_id: select.maison_mode
data:
  option: self_consumption  # ou auto, tou, custom, zenki
```

## Vérifier l'accès sans Home Assistant

Lecture seule, aucun ordre envoyé :

```bash
python3 -m venv .venv && .venv/bin/pip install aiohttp && .venv/bin/python tools/lire_mode.py
```

## Développement

```bash
pip install -r requirements-test.txt && pytest
```

## Licence

Apache 2.0. Le client et la signature des requêtes viennent de
[Ebenhoeh80/zendure_cloud](https://github.com/Ebenhoeh80/zendure_cloud) (Apache 2.0), modifiés.
