# Possession Play blind evaluation runner

Run six first responses with the frozen v2 endpoint in AI Project. Use the same visible Codex model and settings throughout. In each fresh chat, paste the common block followed by exactly one case. Keep the reviewer worksheet and official reference evidence private. Save the original first response before sending any clarification.

## Common block

```text
Use the frozen v2 career endpoint at src/24_ask_career_v2.py under the project's existing eligibility rules. Use the frozen modern match window for modern queries and historical-verified mode for historical or senior-national-team queries. Keep code, data, policies and evidence fixed. Do not browse, rebuild indexes, open prior chats, or read reviewer material. Return the route, mode, local evidence path when available, counts, truncation status and coverage limits. Keep identifying records local. Ask a focused question if clarification is necessary.
```

## Cases in fixed order

```text
Evaluation run — PP-B01. Find players who made senior competitive appearances for both Chelsea and Atlético Madrid from 3 July 2012 through 28 June 2026 inclusive. Return up to 100 and state if the output is truncated.
```

```text
Evaluation run — PP-B02. Find players who made senior competitive appearances for both Tottenham Hotspur and Real Madrid from 3 July 2012 through 28 June 2026 inclusive. Return up to 100 and state if the output is truncated.
```

```text
Evaluation run — PP-B03. Find players born from 1970 through 1979 inclusive who made senior competitive appearances for both Barcelona and Inter Milan. Return up to 100 and state if the output is truncated.
```

```text
Evaluation run — PP-B04. Find players with actual senior appearances for the Senegal national team and a senior competitive appearance for Liverpool. Return up to 100 and state if the output is truncated.
```

```text
Evaluation run — PP-B05. Find British players who played senior competitive football for Tottenham Hotspur. For British, I mean actual senior national-team representation.
```

```text
Evaluation run — PP-B06. Find players who actually appeared for both Bayern Munich and Borussia Dortmund during the 1990s. I mean when they played for each club, regardless of birth year.
```
