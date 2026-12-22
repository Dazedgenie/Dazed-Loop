# Telemetry for the example runs

What each run cost, from the logs kept while it ran, 2 to 22 December 2026. The pictures are in [the gallery](README.md).

How to read it:

- **Tokens are kept per model and never added across models**, because each model costs a different amount.
- Most Claude figures are one total per run, because the tool does not split them. Where the builder ran as Claude Code on a PC we have the split: new input, cache write, cache read and output. Cached tokens are far cheaper than new ones, so a large cache-read number is less alarming than it looks.
- Codex figures are either one "tokens used" total, or input (with the cached part) and output. The two can't be compared.
- "Time used" leaves out waits on us and, on the cloud snails, waits on the judge.
- "Not recorded" means the number was not visible to the run. It does not mean zero. The main session that ran each loop could not see its own tokens, so every run cost more than its tables show.
- Builders that ran side by side share a start time, so a round's build time is the longest one, not the sum.

The crab, octopus, turtles and fleet were made before we kept telemetry, and the kangaroo has no token log, so there are no figures for them.

Contents: [chests](#treasure-chests), [seahorses](#seahorses), [snails](#snails), [realistic man](#realistic-man), [owls and deckhand](#owls-and-deckhand-side-by-side), [fox](#red-fox), [mecha](#mecha), [fisherman bust](#fisherman-bust), [horse](#horse), [orc](#orc).

## Treasure chests

All: one hour, planner and builder at high effort, judge Codex Astra 6.2 medium, fresh each round.

| Planner / builder | Time used | Planner tokens | Builder tokens: input / cache write / cache read / output | Judge tokens ("tokens used") |
|---|---|---|---|---|
| Opus 5.6 / Sonnet 5.6 | 54 min | 164,229 (Opus 5.6) | 174 / 385,484 / 21,162,096 / 148,547 (Sonnet 5.6) | 265,071 |
| Opus 5.6 / Sonnet 5.5 | 57 min | 161,691 (Opus 5.6) | 156 / 173,240 / 17,608,440 / 98,697 (Sonnet 5.5) | 482,606 |
| Opus 5.5 / Sonnet 5.6 | 49 min | 161,033 (Opus 5.5) | 78 / 183,409 / 9,025,620 / 100,910 (Sonnet 5.6) | 305,624 |
| Opus 5.5 / Sonnet 5.5 | 54 min | 155,413 (Opus 5.5) | 104 / 171,542 / 11,359,200 / 100,507 (Sonnet 5.5) | 311,909 |

Builder counts were taken just before the last replies, so they are slightly low. Planners took 8.6 to 11.2 minutes.

Score each round, as judged during the run:

| Planner / builder | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Opus 5.6 / Sonnet 5.6 | 8.5 | 8.99 | 9.0 | 9.25 | 9.0 | 9.0 | 9.0 | **9.25** |  |  |  |  |  |  |
| Opus 5.6 / Sonnet 5.5 | 8.75 | 8.75 | 9.0 | 9.0 | 9.0 | 9.0 | **9.25** | 8.75 | 8.75 | 9.0 | 9.0 | 8.75 | 9.0 | 9.0 |
| Opus 5.5 / Sonnet 5.6 | 6.11 | 7.65 | 7.92 | 8.17 | 7.92 | **8.43** | 8.17 | 7.92 | 7.93 |  |  |  |  |  |
| Opus 5.5 / Sonnet 5.5 | 7.5 | 7.5 | 7.25 | 7.5 | 7.5 | 7.75 | 7.75 | **8.0** | 7.75 |  |  |  |  |  |

Bold is the round handed in. In both Opus 5.6 rows, round 1 is the planner's own model with nothing changed. In the second row, rounds 7 and 14 are the same file, scored 9.25 and then 9.0.

The final blind scoring took 16 fresh judges, 3.6 minutes and 475,677 tokens (Astra 6.2).

## Seahorses

Same setup, and no fix lists between rounds.

| Planner / builder | Time used | Planner tokens | Builder tokens: input / cache write / cache read / output | Judge tokens ("tokens used") |
|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | 59 min | 187,404 (Opus 5.6) | 80 / 349,556 / 8,815,518 / 98,466 (Opus 5.6) | 158,931 |
| Opus 5.6 / Sonnet 5.6 | 57 min | 158,640 (Opus 5.6) | 74 / 169,401 / 8,450,700 / 77,441 (Sonnet 5.6) | 192,321 |
| Opus 5.5 / Opus 5.5 | 59 min | 152,429 (Opus 5.5) | 164 / 147,682 / 17,271,227 / 79,476 (Opus 5.5) | 451,360 |
| Opus 5.5 / Sonnet 5.5 | 56 min | 163,961 (Opus 5.5) | 216 / 265,009 / 25,171,173 / 95,918 (Sonnet 5.5) | 355,112 |

| Planner / builder | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | 6.44 | 6.59 | 6.54 | 6.59 | **6.60** |  |  |  |  |  |  |  |  |  |
| Opus 5.6 / Sonnet 5.6 | gate fail | 6.53 | 6.46 | 6.40 | gate fail | 6.39 | **6.61** | 6.60 |  |  |  |  |  |  |
| Opus 5.5 / Opus 5.5 | 6.09 | 6.34 | 6.40 | 6.53 | 6.53 | 6.52 | 6.52 | 6.51 | 6.49 | 6.53 | 6.03 | 6.53 | **6.53** | 6.52 |
| Opus 5.5 / Sonnet 5.5 | 4.08 | 5.24 | 5.28 | 5.61 | 5.26 | 5.33 | 5.59 | **5.84** | 5.58 | 5.58 | 5.58 |  |  |  |

The final blind scoring took 16 fresh judges, 5.6 minutes and 462,858 tokens (Astra 6.2).

## Snails

All in the cloud, planner and builder at high effort, judge Opus 5.6 high.

| Planner / builder | Time used | Planner tokens | Builder tokens | Judge tokens (Opus 5.6) |
|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | 58 min | 155,120 (Opus 5.6) | 655,708 (Opus 5.6) | 297,388 |
| Opus 5.6 / Sonnet 5.6 | 59 min | 538,570 (Opus 5.6) | 530,368 (Sonnet 5.6) | 297,405 |
| Opus 5.5 / Sonnet 5.6 | 52 min | not recorded (Opus 5.5) | 592,212 (Sonnet 5.6) | 392,617 |
| Opus 5.5 / Opus 5.5 | 51 min | not recorded (Opus 5.5) | 540,687 (Opus 5.5) | 497,923 |

| Planner / builder | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | 5.43 | 5.22 | **5.87** |  |  |
| Opus 5.6 / Sonnet 5.6 | **5.61** | 5.11 | 5.00 |  |  |
| Opus 5.5 / Sonnet 5.6 | 4.30 | 4.31 | **4.73** | 4.48 |  |
| Opus 5.5 / Opus 5.5 | 4.40 | 4.54 | 4.06 | **5.03** | 4.78 |

The first run's final is round 3 plus a small paint touch-up that only the final judge saw. All 16 hand-ins passed the gate. The final blind judge used 145,478 tokens (Opus 5.6).

## Realistic man

Two hours: 57.5 and 55 minutes used. Planner Opus 5.6 extra high, builders Sonnet 5.6 extra high (two or three side by side), judge Opus 5.6 high.

| Round | Builder tokens (Sonnet 5.6) | Gate | Judge tokens (Opus 5.6) | Score |
|---|---|---|---|---|
| 1 | 580,595 | fail | 101,837 | 5.23 |
| 2 | 473,717 | fail (one mesh check) | 100,957 | 5.48 |
| 3 | 665,947 | fail (feet from the back, arms forward) | 109,362 | **6.74** |
| 4 | 577,391 | fail (flush faces, arms forward) | 110,225 | 6.24 |
| 5 | 405,588 | fail (mesh flow, arms forward) | 103,089 | **6.74** |

- **Planner:** 409,965 (Opus 5.6) over 2 runs.
- **Pictures:** 576,255 in (492,247 cached), 3,778 out (Codex Astra 6.3 medium).
- **Second opinion on round 1:** 480,505 in (424,334 cached), 4,016 out (Codex Astra 6.3 high). It scored 6.23.
- Every round was judged although it failed the gate, because we wanted to see the scores.

## Owls and deckhand side by side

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

## Red fox

1 h 42 min of a two-hour limit. Planner Opus 5.5 medium, judge Codex Astra 6.2 low.

| Round | Build time | Builder tokens | Gate | Judge tokens (Astra 6.2) | Score |
|---|---|---|---|---|---|
| 1 | 25.4 min | 248,503 (Sonnet 5.5) | pass | 80,929 in (68,352 cached), 1,164 out | 5.25 |
| 2 | 12.1 min | 297,749 (Sonnet 5.5) | pass | 81,688 in (68,992 cached), 1,445 out | 6.00 |
| 3 | 6.0 min | 320,280 (Sonnet 5.5) | pass | 81,207 in (68,736 cached), 1,366 out | **6.00** |
| 4 | 14.1 min | 140,361 (Opus 5.5) | pass | 82,416 in (69,376 cached), 1,418 out | 5.75 |
| 5 | 9.6 min | 159,750 (Opus 5.5) | pass | 82,607 in (69,376 cached), 1,455 out | 5.50 |

The planner used 405,885 tokens (Opus 5.5) over 2 runs. A stand-in judge for round 3 used 79,744 (Opus 5.5 low). The sheet took 208,843 in (188,416 cached), 2,143 out (Codex).

## Mecha

About 107 minutes, then a 35-minute extension for round 4. Planner Opus 5.5 high, 216,685 tokens. Judge Opus 5.5 medium.

| Round | Build time | Builder tokens (Astra 6.2 medium) | Gate | Judge tokens (Opus 5.5) | Score |
|---|---|---|---|---|---|
| 1 | 20.9 min | 5,208,362 in (5,115,648 cached), 32,050 out | fail (slivers) | not judged | |
| 2 | 9.6 min | 3,788,777 in (3,763,968 cached), 9,501 out | pass | 99,566 | 3.96 |
| 3 | 42.9 min | 12,500,644 in (12,404,864 cached), 42,827 out | pass | 96,716 | 4.55 |
| 4 | 25.5 min | 12,351,449 in (12,201,984 cached), 31,475 out | pass | 96,681 | **5.33** |

One stopped builder attempt used another 412,049 in (289,792 cached), 379 out. The sheet was picked from 24 pictures made on a home graphics card in about 6 minutes.

## Fisherman bust

About 83 of 90 minutes. Planner Fable 5.2 medium, 172,429 tokens, 9.3 min.

| Round | Build time | Builder tokens (Astra 6.3 medium) | Gate | Judge tokens (Astra 6.3 medium) | Score |
|---|---|---|---|---|---|
| 1 | 23.3 min | 7,964,331 in (7,729,024 cached), 38,667 out | pass | 270,219 in (242,048 cached), 2,217 out | 4.43 |
| 2 | 18.5 min | 17,328,206 in (17,262,080 cached), 26,538 out | fail (stretched texture) | not judged | |
| 3 | 5.3 min | 3,449,367 in (3,427,328 cached), 8,846 out | pass | 267,933 in (240,000 cached), 2,034 out | **4.67** |

## Horse

1 h 46 min of two hours. Planner Opus 5.5 medium, 323,909 tokens, 25.2 min. Judge Opus 5.5 medium.

| Round | Build time | Builder tokens (Astra 6.2 low) | Gate | Judge tokens (Opus 5.5) | Score |
|---|---|---|---|---|---|
| 1 | 8.9 min | 1,827,231 in (1,766,528 cached), 5,999 out | fail (back view) | not judged | |
| 2 | 12.2 min | 4,271,153 in (4,236,160 cached), 11,508 out | pass | 110,054 | 4.1 |
| 3 | 12.7 min | 4,917,820 in (4,882,560 cached), 14,307 out | fail (side view, by 0.001) | not judged | |
| 4 | 2.9 min | 1,485,204 in (1,473,792 cached), 1,622 out | pass | 92,439 | **4.6** |

## Orc

A two-hour run, part of it spent remaking the sheet, then one more hour. Planner Opus 5.5 medium, 348,498 tokens over 2 runs. Judge Codex Astra 6.2 low.

| Round | Builder tokens (Opus 5.5 medium) | Gate | Judge tokens (Astra 6.2) | Score |
|---|---|---|---|---|
| 1 | 181,553 | fail | not judged | |
| 2 | 33,344 | fail | not judged | |
| 3 | 19,896 | fail | not judged | |
| 4 | 6,095 | fail | not judged | |
| 5 | 8,536 | fail | not judged | |
| 6 | 35,763 | pass | 137,629 in (110,208 cached), 2,296 out | 2.96 |
| 7 (rig) | 38,806 | pass | not judged | |
| 8 | 27,545 | pass | 161,057 in (143,488 cached), 3,010 out | **3.26** |
| 9 | 111,823 | pass | not judged | |

Rounds 1 to 8 are the builder's own count and round 9 is the tool's, so round 9 looks larger than it was.
