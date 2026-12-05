# Possession Play

## Research question and hypothesis

Which players cover the most possible unordered club pairs in the 240-club study universe and the 36-club shortlist? How strongly is that coverage associated with the number of eligible clubs they appeared for outside the relevant group?

I expected players who appeared for more clubs outside a study group to cover more club pairs inside it. The ranking measures how many possible club-pair prompts each player could answer if every pair counts equally.

## Data and method

The study uses recorded appearances from **3 July 2012 through 28 June 2026**, inclusive. The primary universe contains 240 first-tier clubs observed across England, Spain, Germany, Italy, France, Portugal, and the Netherlands. The 36-club shortlist is a subset of that universe. I applied the same dates and eligibility rules to both scopes.

I counted each player–club membership once when a player had positive recorded minutes in a qualifying senior competitive match for that club. The match-time club determined eligibility. Registrations and unused bench listings supplied no appearance evidence. The study also counted qualifying cup and continental matches for eligible clubs.

A player with *k* eligible clubs in a scope covers *k(k − 1)/2* unordered pairs. I retained players with exactly one eligible club and zero pairs in the correlation analysis. For each scope I used Spearman’s rank correlation, with average ranks for ties, to compare pair coverage with the number of observed clubs outside the group. I also computed the correlation with total observed clubs to show how including the in-group clubs affects the comparison.

## Results

| Measure | 240-club universe | 36-club shortlist |
|---|---:|---:|
| Players with at least one eligible in-group club | 15,706 | 4,308 |
| Players with at least one pair | 6,871 | 1,054 |
| Distinct club pairs covered by at least one player | 9,396 of 28,680 | 541 of 630 |
| Highest score | 45 pairs across 10 clubs | 21 pairs across 7 clubs |
| Players at the highest score | 1 | 1 |
| Spearman ρ with total observed clubs | +0.817 | +0.409 |
| Spearman ρ with outside-group clubs only | +0.078 | +0.055 |

Lucas Piazon led the 240-club ranking, and João Cancelo led the shortlist. Official sources corroborated one qualifying senior appearance for each of the 17 player–club memberships behind their scores. For example, Málaga’s Copa del Rey report documents Piazon entering against Barcelona, and Bayern’s DFB-Pokal report documents Cancelo’s debut against Mainz. [Málaga match report](https://www.malagacf.com/noticias/fin-al-sueno-de-la-copa-ante-un-gran-barcelona-2-4) · [Bayern match report](https://fcbayern.com/de/news/spielberichte/2023/02/spielbericht-dfb-pokal-1.-fsv-mainz-05-fc-bayern)

Restricting evidence to matches in the seven domestic top flights reduced the 240-club maximum from 45 to 36 pairs and left the shortlist maximum at 21. The result therefore depends in part on which competitions count as qualifying evidence.

## Verification

The raw-data recomputation reproduced 1,117,848 eligible in-scope appearance rows and all 28,775 player–club memberships in the frozen 240-club index. Separate supervised and autonomous Codex chats recomputed the analysis from the same raw archive and agreed on both leaders, the coverage totals, and all four correlations. Explicitly listing the unordered pairs reproduced every player’s calculated score. I also reviewed the verification myself.

I evaluated the separate career-question tool with six prompts in fresh Codex chats. Four factual known positives and two behavior criteria were fixed before the chats answered. Official sources supported all 12 players returned by the two modern queries. The four factual queries recovered two of four preselected known positives. The historical birth-cohort and senior-national-team queries each returned zero and missed a known positive. Both behavior cases passed. These counts describe the selected cases and the observed answer sets.

The code and generated evidence are in the project’s `src/31_analyze_club_combinations.py`, `results/club_combination_analysis.md`, and `results/club_combination_audit.csv`. The [leader match audit](results/leader-match-verification.md) lists the official sources behind both headline scores. The [blind evaluation summary](results/blind-evaluation-results.md) reports the official-match checks and the six first-response outcomes. The project’s `RUNNING.md` records the reproduction command.

## Conclusion

The rankings answer the practical Possession Play question for the two observed club groups. Playing for more clubs outside the group had very little association with covering more pairs inside it. The correlations of **+0.078** and **+0.055** give little support to the hypothesis. The larger total-club correlations are partly built in because the selected clubs contribute to the total-club count and determine the pair score.

The results apply to the observed archive and fixed eligibility rules. Missing match appearances and unresolved club or competition identifiers can change both a player’s observed career variety and pair count. The analysis describes an association within those records. It cannot establish how a player’s outside-group career affects their inside-group coverage.
