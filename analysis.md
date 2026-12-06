# Possession Play

## Question

Which players cover the most possible unordered club pairs in the 240-club study universe and the 36-club shortlist? Within each group, how strongly is a player's pair coverage associated with the number of eligible clubs they appeared for outside that group?

The first question identifies players who can answer a wide range of Possession Play prompts. The second asks whether outside-group career variety is a useful clue to that ability. The study treats all possible pairs equally because the archive provides appearance records and no information on how often the game presents each pair.

## Theory and hypothesis

A player who has appeared for clubs in many settings may also have accumulated experience at more clubs in the selected group. If that pattern holds, players with more **observed outside-group clubs** should tend to cover **more in-group pairs**. I expected a positive association in both study groups. A coefficient close to zero would indicate that outside-group variety carries little information about how players rank by inside-group pair coverage.

The distinction between two measures matters. A player's total observed club count includes the in-group clubs, and their in-group club count directly determines their pair score. The comparison with **all** observed clubs therefore contains a built-in overlap. I report it for context. The comparison with clubs **outside** the group is the primary test of the hypothesis.

## Data

The study uses the **Football Data from Transfermarkt** archive and covers **3 July 2012 through 28 June 2026**, inclusive. The unit of observation at the input stage is a player appearance in a match. I used the appearance records together with the match, player, club, and competition records to establish who played, for which club, when, and in what competition. The original archive remained unchanged. [Dataset source](https://www.kaggle.com/datasets/davidcariboo/player-scores) · [Data dictionary and audit](data/README.md)

The primary group contains **240 clubs** observed as first-tier domestic-league participants in England, Spain, Germany, Italy, France, Portugal, and the Netherlands during the study window. The **36-club shortlist** is a fixed subset of those clubs. It gives a smaller set of clubs for the same analysis. Both scopes use the same observation window and appearance rules. Outside-group membership is defined separately for each scope, so a club can count inside the 240-club universe and outside the 36-club shortlist. [Eligibility policy](eligibility_policy.json) · [Shortlist policy](historical_scope36_policy.json)

The raw scan began with **1,894,350 appearance rows**. After checking competition eligibility, player identity, positive recorded minutes, and club identity, **1,869,458 rows** remained across in-group and eligible outside-group clubs. Collapsing repeated appearances for the same player and club yielded **55,421 distinct player–club memberships**. The 240-club group accounted for **1,117,848 appearance rows** and **28,775 memberships**. [Filter and join audit](results/club_combination_audit.csv)

## Method

1. **Establish eligible participation.** Match each recorded appearance to its game and check that the date, competition, and participating club agree. Count positive recorded minutes in a qualifying senior competitive match for the club the player represented in that match. Loan spells qualify through actual appearances. Registrations and unused bench listings provide no appearance evidence. The competition rules include qualifying domestic cup and continental matches.
2. **Count and rank pairs.** Retain one membership per player and club. If a player appeared for *k* eligible clubs in a scope, their score is *k(k − 1)/2*. Club order is irrelevant, repeated spells do not add pairs, and equal scores share a rank. The total number of attainable pairs across all players counts each distinct pair once, even if several players cover it.
3. **Test career variety.** For each scope, compare pair coverage with counts of distinct outside-group clubs and, separately, all observed clubs. Use Spearman's rank correlation with average ranks for ties. Include every player with at least one eligible in-group club, including one-club players with zero pairs and players with zero recorded outside-group clubs.
4. **Check sensitivity to coverage and competition rules.** Repeat the ranking using appearances from the seven domestic top flights only. Also check the outside-group correlation among players whose matched domestic club-seasons have appearance records for at least 95% of their games. A game enters that coverage measure once it has any appearance record.

The ranking and correlation calculations are deterministic. [Analysis script](src/31_analyze_club_combinations.py) · [Reproduction commands](RUNNING.md)

## Results

| Measure | 240-club universe | 36-club shortlist |
|---|---:|---:|
| Players with an eligible in-group club | 15,706 | 4,308 |
| Players with at least one pair | 6,871 | 1,054 |
| One-club players with zero pairs | 8,835 | 3,254 |
| Distinct club pairs covered by at least one player | 9,396 of 28,680 (32.8%) | 541 of 630 (85.9%) |
| Highest score | **45 pairs across 10 clubs** | **21 pairs across 7 clubs** |
| Players at the highest score | 1 | 1 |
| Spearman ρ with all observed clubs | +0.817 | +0.409 |
| Spearman ρ with outside-group clubs only | **+0.078** | **+0.055** |

**Lucas Piazon** led the 240-club ranking, and **João Cancelo** led the shortlist. Official sources corroborate one qualifying senior appearance for each of the 17 player–club memberships behind their scores. For example, Málaga documents Piazon entering the Copa del Rey match against Barcelona, and Bayern documents Cancelo making his DFB-Pokal debut against Mainz. [Leader match audit](results/leader-match-verification.md) · [Málaga match report](https://www.malagacf.com/noticias/fin-al-sueno-de-la-copa-ante-un-gran-barcelona-2-4) · [Bayern match report](https://fcbayern.com/de/news/spielberichte/2023/02/spielbericht-dfb-pokal-1.-fsv-mainz-05-fc-bayern)

With domestic top-flight evidence only, the 240-club maximum fell to **36 pairs**, with five players tied at that maximum. The shortlist maximum stayed at **21 pairs**, with one leader. In the higher-coverage subset, the outside-group correlations remained small at **+0.075** for the 240 clubs (14,880 players) and **+0.036** for the shortlist (3,994 players). [Detailed results and sensitivities](results/club_combination_analysis.md) · [Career-variety figure](results/club_combination_career_variety.svg)

## Interpretation

The standings give a concrete answer to the ranking question under the study's appearance rules. The two groups also have different overall pair coverage. At least one observed player could cover about one-third of the possible pairs in the broad universe and more than four-fifths in the shortlist. The denominators and club selections differ, so the percentages describe the two pools of prompts directly.

The primary correlations of **+0.078** and **+0.055** provide little support for the hypothesis. Players with more observed clubs outside the group ranked only slightly higher on in-group pair coverage. The larger correlations using all observed clubs partly reflect the shared in-group club count. That overlap explains why the all-club comparison is a poor test of whether a player's career beyond the group helps predict coverage within it.

The domestic-league sensitivity shows that the competition rules matter for the ranking, especially in the broader study universe. An analyst using these results for a game with different competition rules or unequal prompt frequencies would need to rank the players under those rules.

## Limitations

- **Incomplete careers.** The archive covers a fixed period and a limited set of competitions, particularly outside the 240-club universe. Earlier or later spells, missing lower-tier matches, and unrecorded appearances can reduce the observed club count. A player with zero observed outside clubs may have played for outside clubs that the archive misses.
- **Uneven match coverage.** The supervised scan found that 14,526 of 86,988 games in allowed competitions had no appearance rows. A game having some rows still provides no guarantee of a complete lineup. Unresolved club and competition IDs caused further exclusions. The higher-coverage check addresses one visible dimension of missingness, while the smallest low-coverage groups are too sparse for stable comparisons.
- **Scope and inference.** The shortlist is a specific club selection, and the findings describe the observed records in each group. Career length, age, playing exposure, and coverage can affect both quantities. The analysis estimates a rank association in this archive and makes no causal or all-time claim.

## Verification

**From the raw data.** A separate raw-CSV recomputation reproduced exactly the **28,775** in-group memberships in the frozen 240-club index and the **1,117,848** qualifying appearance rows behind them. Explicit enumeration of unordered pairs reproduced each player's score. This checks both entry into the ranking and the scoring calculation. [Reconciliation audit](results/club_combination_audit.csv)

**Across Codex workflows.** Two fresh chats recomputed the analysis from the same raw inputs. I approved the supervised run at three checkpoints covering eligibility, calculations, and interpretation. The autonomous run made its implementation choices without those checkpoints. Both reproduced the leaders, pair coverage, and all four correlations. The supervised audit identified two missing player profiles and 7,660 unresolved club IDs where the autonomous report attributed the combined 7,662 exclusions to missing club profiles. The retained total and headline results agreed. [Planning and run record](plan.md)

**Against official match records.** The leader audit confirms ten eligible club memberships for Piazon and seven for Cancelo. Those counts imply **10 × 9 ÷ 2 = 45** and **7 × 6 ÷ 2 = 21**. Official appearances substantiate the two scores, and the full frozen-data population establishes first place and ties. I also reviewed the verification myself. [Leader match audit](results/leader-match-verification.md)

**Blind check of the career-question tool.** Six fresh Codex chats answered one prompt each. Four factual known positives and two behavior criteria were fixed before the chats answered. Official records supported both club conditions for **all 12 players returned** across the two modern cases. Eighteen of the 24 checks supported participation in the originally cited fixture. Six used another qualifying fixture. The four factual cases recovered **two of four** preselected known positives. The historical birth-cohort and senior-national-team queries each missed one known positive, and both behavior cases passed. These checks show that supported returned answers and incomplete coverage can coexist. The selected references do not provide an exhaustive measure of recall. [Blind evaluation results](results/blind-evaluation-results.md) · [Reflection](reflection.md)
