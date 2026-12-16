# Narrows · Reading the chokepoints

[English](README.md) · **Français**

Narrows suit le trafic des navires dans six passages maritimes et prévoit ce qu'il annonce pour le
fret conteneur Asie–Europe, à une et à quatre semaines. Chaque prévision est enregistrée ici avant de
connaître le résultat, puis notée face à la réalité et face aux fréquences historiques (la part des baisses,
stabilités et hausses observées dans le passé).

- Site : [readingthenarrows.github.io](https://readingthenarrows.github.io)
- Les prévisions hebdomadaires verrouillées commencent le jeudi 17 décembre 2026 (modèle v0.2).
  Le [dossier du modèle](data/model/) contiendra les prévisions dans `forecast_log.csv` et les scores dans `forecast_scores.csv`.
  Chaque ligne porte l'heure UTC exacte de son verrouillage. Une prévision qui n'a pas pu être verrouillée est listée
  avec sa raison dans `forecast_skipped.csv`, et une semaine sans résultat publié est « non notée », jamais effacée.

## Fonctionnement

```mermaid
flowchart LR
    A[Collecte quotidienne] --> B[Trafic normal<br/>par passage]
    B --> C[Alertes<br/>vert / orange / rouge]
    C --> D[Modèle]
    D --> E[Prévisions verrouillées<br/>chaque jeudi]
    E --> F[Scores face aux<br/>fréquences historiques]
```

1. **Collecte.** Des automatisations GitHub récupèrent chaque jour le trafic, le fret, les contrats à
   terme, les marchés et l'actualité.
2. **Normale et alertes.** Pour chaque passage, la normale est la moyenne de la même semaine en 2019 et
   de janvier à octobre 2023. Orange au-delà de 2 écarts habituels, rouge au-delà de 3.
3. **Prévision.** 6 variables × 2 horizons (1 et 4 semaines) = 12 prévisions par semaine, chacune sous
   forme de probabilités *baisse / stable / hausse* : Drewry WCI Shanghai → Rotterdam et Shanghai → Gênes ;
   passages à Suez, Bab el-Mandeb et Ormuz ; part du cap de Bonne-Espérance dans le trafic Suez + Cap.
   Le modèle de fret lit six variables : deux variations passées du prix sur la route, deux signaux des contrats à
   terme (INE EC), le Brent, et un seul signal maritime, le trafic au cap de Bonne-Espérance. Les autres passages
   sont surveillés et, pour trois d'entre eux, prévus ; ils n'entrent pas dans le modèle de fret.
4. **Score.** Ranked probability score (RPS), comparé aux fréquences historiques de chaque classe.

Les six passages maritimes : Malacca, Ormuz, Bab el-Mandeb, Suez, le cap de Bonne-Espérance et Gibraltar.

## Versions du modèle

Chaque changement du modèle prend une version, listée dans [CHANGELOG.md](CHANGELOG.md). Une nouvelle version
n'est adoptée que si elle bat la version en place sur l'historique ; les deux sont ensuite notées côte à côte.

- **v0.1** (figée) : fret seul, testée sur l'historique. Son bilan reste dans [`data/model/archive/v0.1`](data/model/archive/v0.1).
- **v0.2** (actuelle) : v0.1 plus les quatre prévisions de trafic, entraînée sur l'historique Drewry corrigé. Première prévision verrouillée le 17 déc. 2026.
- **v0.3** (janvier 2027) : les news en entrée des prévisions de trafic, adoptées seulement si elles battent la v0.2.

## Test sur l'historique

Test semaine par semaine : à chaque date, les modèles n'apprennent que des résultats déjà connus. Le « gain » dit
de combien le RPS est plus bas que celui de la référence, qui répète la fréquence historique de chaque classe.
Cette référence ne prévoit pas « toujours stable » ; cette règle est dans la colonne `hit_no_change` de l'historique du fret.

| Prévision | 1 semaine | 4 semaines |
| --- | --- | --- |
| WCI Shanghai → Rotterdam | +31 % | +22 % |
| WCI Shanghai → Gênes | +44 % | +27 % |
| Passages à Suez | +15 % | +8 % |
| Passages à Bab el-Mandeb | +13 % | +5 % |
| Part du Cap | +9 % | +1 % |
| Passages à Ormuz | +3 % | +2 % |

Dates d'origine testées : fret du 15 août 2024 au 3 déc. 2026 à une semaine (121 semaines par route) et du
5 sept. 2024 au 12 nov. 2026 à quatre semaines (115 semaines) ; trafic depuis janvier 2024 (151 et 148 semaines).

**À lire avec prudence.** Les seuils de stabilité du fret ont été fixés sur des données allant jusqu'en 2026, donc en
partie dans la période testée, et ces tests ont aussi servi à choisir la méthode. Routes et horizons se
chevauchent : les cas ne sont pas indépendants. Le Brent est lu à la clôture du jeudi, quelques heures après
l'ouverture possible du verrouillage. Le vrai test est le bilan public des prévisions verrouillées, à partir du 17 décembre 2026.

Une prévision est marquée « fiabilité faible » quand son gain est inférieur à 5 % : Ormuz aux deux horizons (la crise
de 2026 n'a pas non plus d'équivalent dans l'historique), la part du Cap et Bab el-Mandeb à quatre semaines.
Aucun test séparé ne mesure encore ce que le trafic seul apporte à la prévision du fret.

Sources : [`champion_record_summary.csv`](data/model/champion_record_summary.csv) (version « with EC ») et
[`traffic_backtest_summary.csv`](data/model/traffic_backtest_summary.csv).

## Sources

Le tableau complet est dans la [version anglaise](README.md#data-sources). Toutes les données sont
publiques et gratuites.

**Les données Drewry ne sont pas dans ce dépôt.** Le World Container Index appartient à Drewry. Narrows le
collecte dans un dépôt privé. Le [site](https://readingthenarrows.github.io/fr/) affiche les prix en citant Drewry,
sans les inclure dans ses téléchargements. Les journaux de prévisions de ce dépôt gardent nos probabilités,
la classe observée et les scores, sans les taux de fret.

## Licence

Code sous [licence MIT](LICENSE). Les données restent soumises aux conditions de leur source : voir [DATA_LICENSE.md](DATA_LICENSE.md).

*Information uniquement. Pas un conseil d'investissement, aucun pari.*
