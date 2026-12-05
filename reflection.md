# Reflection on using Codex for Possession Play

## My choices and what I corrected

**I framed the first hypothesis too broadly.** The initial plan asked whether players with more varied careers covered more club pairs and used the number of all observed clubs as the main measure. That count includes the in-group clubs that determine the pair score. When I reviewed whether the question made sense, I saw that the two measures partly counted the same thing. I asked Codex to revise the question and make outside-group clubs the primary comparison. The correlations fell from 0.817 to 0.078 in the 240-club universe and from 0.409 to 0.055 in the shortlist. This changed the conclusion from an apparently strong relationship to little support for a meaningful outside-group association. Next time I would check how the variables are constructed before asking an agent to run a test.

**My initial verification focused on whether the calculations reproduced.** The raw-data recomputation and the supervised and autonomous runs established that the same rules produced the same numbers. I then asked for official match evidence on the leaders and a blind test of the separate career tool. The blind test kept preselected known positives out of the answering chats. That exposed misses the reproducibility checks could never catch. I reviewed the verification myself and kept player eligibility, citation support, and known-positive recovery as separate checks.

## Agent mistakes and how I addressed them

| What went wrong | How I found out and what changed |
|---|---|
| Codex’s name heuristic flagged Willem II and B SAD as possible reserve teams because it treated “II” and “B” as signals. | The review-flags file exposed both classifications. The project checked the club history and a federation decision, added source-backed overrides for those club IDs, and rebuilt the index. I would treat a name pattern as a reason to review a club and require identity evidence before excluding it. |
| Codex initially treated a display name as a unique identity during the historical pilot. | The identity check found two profiles sharing a public name and stopped before linking the evidence. The correction required a normalized name, an externally checked full birth date, and one unambiguous source record. This matters because a mistaken merge can combine two players’ clubs and create pairs neither player covers. |
| The autonomous run attributed 7,662 exclusions to missing club profiles. | I compared its audit with the supervised run, which identified two missing player profiles and 7,660 unresolved club IDs. The totals and rankings agreed, but the reason given for the exclusions differed. I used the more detailed breakdown in the project record. Next time I would keep separate counts for each join and compare the reason as well as the total. |
| The frozen career agent missed an externally supported player in each of two factual cases. | The pre-run official references exposed one miss in the historical birth-cohort question and one in the senior-national-team question. Both first responses accurately described the limits of the reviewed catalog. I recorded two coverage misses and kept the frozen answers for evaluation. I would independently check an empty result before using it to rule out candidates. |

## What I would rely on next time

I would use Codex to build reproducible queries, run deterministic calculations, and expose its filter counts. I would check identity rules and competition coverage before relying on the output. In this pilot, official records supported all 12 returned players, but only two of the four preselected known positives were recovered. Of the 24 required club appearances, 18 were directly corroborated in the originally cited fixture and six were substantiated by a different qualifying fixture. I would therefore keep checking whether a player qualifies, whether the cited match proves the claim, and whether the search may have missed valid answers.

The project’s `mistakes.md` records the original failures and corrections. The blind evaluation results and official match audit document the six-case test. The pilot offers examples of when supervision and external references matter, with too few cases to estimate how often those failures would occur in general use.
