# Telemetry for the example runs

What each run cost, step by step, from the logs kept while it ran. All three runs were on 21 December 2026 with a one-hour limit.

How to read it:

- **Tokens are kept per model and never added across models**, because each model costs a different amount.
- Claude figures are the total per run. The tool does not split them into input, output and cached.
- "Not recorded" means the number was not visible to the run. It does not mean zero. The main session that ran each loop could not see its own tokens, so every run cost more than its tables show.
- Builders that ran side by side share a start time, so a round's build time is the longest one, not the sum.

The crab, octopus, turtles and fleet were made before we kept telemetry, so there are no figures for them.

## Side by side

| | Owl A | Owl B | Deckhand |
|---|---|---|---|
| Planner | Opus 5.5 high | Opus 5.6 high | Opus 5.6 high |
| Builder | Sonnet 5.5 high | Sonnet 5.6 high | Sonnet 5.6 extra high |
| Judge | Codex Astra 6.2 medium | Codex Astra 6.2 medium | Opus 5.6 high |
| Time used | 56 min | 60 min | 58 min |
| Judged rounds | 8 | 5 | 3 |
| Best score | 6.22 | 6.94 | 5.47 |
| Planner tokens | 132,101 | 166,574 | 180,086 |
| Builder tokens | not recorded | 968,445 | 1,486,026 |
| Judge tokens | 263,207 (Codex's "tokens used") | 520,472 in (427,149 of them cached), 7,900 out | 285,189 |
| Builder runs | 1 long session | 8 | 9 |
| Builder tool calls | about 132 | 156 | 263 |
| Gate on finished rounds | 8 passed, 1 failed | 5 passed | 2 passed, 1 failed |
| Changes to the locked pass marks | 0 | 0 | 0 |
| Waits on the user inside the hour | 0 | 0 | 0 |

The two owls' judge tokens were counted in different ways, so don't compare them.

## Owl A

Planner: 5.6 min, 23 tool calls. One builder session of about 44 min covered every round. The time is when the round's checks ran.

| Round | Time (UTC) | Gate | Judge time | Judge tokens (Astra 6.2) | Score |
|---|---|---|---|---|---|
| 1 | 21:25 | pass | 49 s | 31,818 | 5.24 |
| 2 | 21:31 | pass | 38 s | 35,150 | 5.96 |
| 3 | 21:34 | fail (flush faces 0.005028, limit 0.005) | not judged | | |
| 4 | 21:36 | pass | 41 s | 29,267 | **6.22** |
| 5 | 21:39 | pass | 32 s | 32,561 | 5.76 |
| 6 | 21:42 | pass | 33 s | 32,965 | 6.01 |
| 7 | 21:45 | pass | 30 s | 32,753 | 6.02 |
| 8 | 21:48 | pass | 32 s | 33,204 | 5.74 |
| 9 | 21:58 | pass | 33 s | 35,489 | 5.74 |

About 8 minutes of round 9 went to a judge call that hung because of a mistake in our script.

## Owl B

Planner: 9.7 min, 23 tool calls. Shape and paint builders ran side by side in rounds 1 to 3; rounds 4 and 5 were paint only.

| Round | Build time | Builder tokens (Sonnet 5.6) | Gate, colour and pictures | Judge time | Judge tokens (Astra 6.2) | Score |
|---|---|---|---|---|---|---|
| 1 | 11.7 min | 142,996 shape + 142,196 paint | 1.1 min, pass | 52 s | 121,580 in (103,090 cached), 1,637 out | 6.21 |
| 2 | 9.1 min | 130,086 shape + 129,638 paint | 1.4 min, pass | 59 s | 95,946 in (75,568 cached), 1,901 out | 6.86 |
| 3 | 9.2 min | 126,090 shape + 130,354 paint | 1.1 min, pass | 47 s | 90,942 in (72,736 cached), 1,472 out | 6.69 |
| 4 | 2.2 min | 89,222 paint | 1.0 min, pass | 43 s | 90,640 in (72,702 cached), 1,377 out | **6.94** |
| 5 | 1.6 min | 77,863 paint | 1.1 min, pass | 49 s | 121,364 in (103,053 cached), 1,513 out | 6.93 |

Round 2's judge was shown round 1's verdict by mistake; the others were fresh. The judge's feet and face crops in round 1 were at the wrong scale. The shared owl sheet was drawn before either hour started: two pictures by Codex's default image model, 108 s, 167,375 tokens in (144,051 cached), 1,493 out.

## Deckhand

Planner: 10.2 min, 25 tool calls. Body, head and paint builders ran side by side every round.

| Round | Build time | Builder tokens (Sonnet 5.6) | Gate, colour and pictures | Judge time | Judge tokens (Opus 5.6) | Score |
|---|---|---|---|---|---|---|
| 1 | 16.0 min | 205,201 body + 177,675 head + 212,857 paint | 2.2 min, fail (outline) | 50 s | 95,509 | 4.75 |
| 2 | 12.5 min | 175,043 body + 148,906 head + 187,413 paint | 1.2 min, pass | 44 s | 94,210 | 4.50 |
| 3 | 7.9 min | 108,804 body + 113,524 head + 156,603 paint | 1.5 min, pass | 40 s | 95,470 | **5.47** |

Round 1 was judged even though it failed the gate, because we wanted to see it scored.

**Skeleton and walk, after the hour:** about 25 min, done by the main session (Opus 5.6, tokens not recorded) with no subagents. That includes 6 builds and about 7 min rendering the preview. The bend check ran 4 times and failed each time: stretch passes in the walk, touching clothes do not.
