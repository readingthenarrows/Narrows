# Narrows · Reading the chokepoints

[English](README.md) · **Français**

Narrows suit le trafic des navires dans six détroits maritimes et prévoit ce qu'il annonce pour le
fret conteneur Asie–Europe, à une et à quatre semaines. Chaque prévision est enregistrée ici avant de
connaître le résultat, puis notée face à la réalité et face à une référence « rien ne change ».

- Site : [readingthenarrows.github.io](https://readingthenarrows.github.io) (mise en ligne prévue le 15 décembre 2026)
- Les prévisions hebdomadaires verrouillées commencent le jeudi 17 décembre 2026 (modèle v0.2), dans
  [`forecast_log.csv`](data/model/forecast_log.csv), notées dans [`forecast_scores.csv`](data/model/forecast_scores.csv).

## Fonctionnement

```mermaid
flowchart LR
    A[Collecte quotidienne] --> B[Trafic normal<br/>par détroit]
    B --> C[Alertes<br/>vert / orange / rouge]
    C --> D[Modèle]
    D --> E[Prévisions verrouillées<br/>chaque jeudi]
    E --> F[Scores face à<br/>« rien ne change »]
```

1. **Collecte.** Des automatisations GitHub récupèrent chaque jour le trafic, le fret, les contrats à
   terme, les marchés et l'actualité.
2. **Normale et alertes.** Pour chaque détroit, la normale est la moyenne de la même semaine en 2019 et
   de janvier à octobre 2023. Orange au-delà de 2 écarts habituels, rouge au-delà de 3.
3. **Prévision.** 6 variables × 2 horizons (1 et 4 semaines) = 12 prévisions par semaine, chacune sous
   forme de probabilités *baisse / stable / hausse* : Drewry WCI Shanghai → Rotterdam et Shanghai → Gênes ;
   passages à Suez, Bab el-Mandeb et Ormuz ; part du cap de Bonne-Espérance dans le trafic Suez + Cap.
4. **Score.** Ranked probability score (RPS), comparé aux fréquences historiques de chaque classe.

Les six détroits : Malacca, Ormuz, Bab el-Mandeb, Suez, le cap de Bonne-Espérance et Gibraltar.

## Versions du modèle

Chaque changement du modèle prend une version, listée dans [CHANGELOG.md](CHANGELOG.md). Une nouvelle version
n'est adoptée que si elle bat la version en place sur l'historique ; les deux sont ensuite notées côte à côte.

- **v0.1** (figée) : fret seul, testée sur l'historique. Son bilan reste dans [`data/model/archive/v0.1`](data/model/archive/v0.1).
- **v0.2** (actuelle) : v0.1 plus les quatre prévisions de trafic, entraînée sur l'historique Drewry corrigé. Première prévision verrouillée le 17 déc. 2026.
- **v0.3** (janvier 2027) : les news en entrée des prévisions de trafic, adoptées seulement si elles battent la v0.2.

## Test sur l'historique

Test semaine par semaine depuis janvier 2024 : le modèle n'utilise que ce qui était connu le jeudi.
Le « gain » mesure l'amélioration du RPS par rapport à « rien ne change ».

| Prévision | 1 semaine | 4 semaines |
| --- | --- | --- |
| Passages à Suez | +15 % | +8 % |
| Passages à Bab el-Mandeb | +13 % | +5 % |
| Part du Cap | +9 % | +1 % |
| Passages à Ormuz | +3 % | +2 % |

Sources : [`traffic_backtest_summary.csv`](data/model/traffic_backtest_summary.csv) et, pour le fret,
[`champion_record_summary.csv`](data/model/champion_record_summary.csv). Ormuz et la part du Cap sont
marqués « fiabilité faible » : la crise d'Ormuz de 2026 n'a pas d'équivalent dans l'historique.

## Sources

Le tableau complet est dans la [version anglaise](README.md#data-sources). Toutes les données sont
publiques et gratuites.

**Les données Drewry restent privées.** Le World Container Index de Drewry est publié pour un usage
personnel. Narrows le collecte dans un dépôt privé et ne republie jamais la série ici. Les journaux de
prévisions de ce dépôt gardent nos probabilités, la classe observée et les scores, sans les taux de fret.

## Licence

Code sous [licence MIT](LICENSE). Les données restent soumises aux conditions de leur source : voir [DATA_LICENSE.md](DATA_LICENSE.md).

*Information uniquement. Pas un conseil d'investissement, aucun pari.*
