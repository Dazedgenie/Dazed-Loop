# Gallery

Every object we have tested the loop on, with the good and the bad. Scores are out of 10 unless a table says otherwise, and 8 is the done mark. Different runs had different judges, so only compare scores within one section. What each run cost is in [telemetry.md](telemetry.md).

Apart from the [realistic man](#realistic-man), nothing here starts from an existing or generated mesh. The target sheets were drawn by image models.

## Treasure chests

One sheet, four runs of one hour each. Three blind Codex Astra 6.2 medium judges scored each finished chest, and four more ranked all four side by side.

![The chest's target sheet, then four finished chests from the front, close up on the lock, and from the back](chests.jpg)

| Planner / builder | Total | Form 2.5 | Colour 2 | Finish 1.5 | Wood 1.5 | Metal 1.5 | Appeal 1 | Places in 4 rankings |
|---|---|---|---|---|---|---|---|---|
| Opus 5.6 / Sonnet 5.6 | **9.42** | 2.25 | 2.0 | 1.25 | 1.5 | 1.42 | 1 | 1, 1, 1, 1 |
| Opus 5.6 / Sonnet 5.5 | 8.92 | 2.25 | 2.0 | 1 | 1.42 | 1.25 | 1 | 2, 2, 2, 2 |
| Opus 5.5 / Sonnet 5.6 | 8.35 | 2.25 | 1.93 | 0.92 | 1.25 | 1.25 | 0.75 | 3, 3, 4, 3 |
| Opus 5.5 / Sonnet 5.5 | 7.92 | 2.08 | 2.0 | 0.75 | 1.33 | 1 | 0.75 | 4, 4, 3, 4 |

The same four chests in plain grey, and with their mesh lines:

![The four chests in plain grey and with mesh lines drawn on](chests-wire.jpg)

- Most of the win came from the planner. Both Opus 5.6 planners handed over a textured first model that scored 8.5 and 8.75 untouched; the builders then added 0.5 to 0.75.
- Not a clean race: the winner's main session sent its builder six fix lists while the others built alone, and the 5.6 plans used 4096x2048 textures against 2048x2048.
- Projecting the sheet's own pixels works very well on flat boards. Paint out the drawn rivets, lock and rings first, or they show up twice beside the modelled ones.

## Seahorses

The same test on an organic shape, with every builder working alone.

![The seahorse's target sheet, then four finished seahorses from the front, close up on the head, and from behind](seahorses.jpg)

| Planner / builder | Places in 4 rankings | Total | Form 2.5 | Colour 2 | Finish 1.5 | Head 1.5 | Fins 1.5 | Appeal 1 |
|---|---|---|---|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | 1, 1, 1, 1 | 6.60 | 1.75 | 0.85 | 1 | 1 | 1.25 | 0.75 |
| Opus 5.6 / Sonnet 5.6 | 2, 2, 2, 2 | **6.69** | 1.75 | 0.86 | 1 | 1.08 | 1.25 | 0.75 |
| Opus 5.5 / Opus 5.5 | 3, 3, 3, 3 | 6.61 | 1.5 | 1.28 | 1 | 1 | 1.08 | 0.75 |
| Opus 5.5 / Sonnet 5.5 | 4, 4, 4, 4 | 5.59 | 1.5 | 0.59 | 0.75 | 1 | 1 | 0.75 |

The totals can't separate the top three, but the side-by-side rankings do, the same way every time. Showing one judge all the finals together is the better test when scores are close.

## Snails

Four one-hour runs done entirely in the cloud. The judge was Opus 5.6 high, which may favour its own model's work.

![The snail's target sheet, then the four finished snails, each from five views](snails.jpg)

| Planner / builder | Total | Form 2.5 | Finish 1.5 | Face 1.5 | Small parts 1.5 | Appeal 1 | Colour 2 |
|---|---|---|---|---|---|---|---|
| Opus 5.6 / Opus 5.6 | **6.87** | 1.5 | 1.0 | 1.25 | 1.25 | 0.75 | 1.12 |
| Opus 5.6 / Sonnet 5.6 | 6.36 | 1.5 | 0.75 | 1.25 | 1.0 | 0.75 | 1.11 |
| Opus 5.5 / Sonnet 5.6 | 4.73 | 1.25 | 0.5 | 1.0 | 0.75 | 0.5 | 0.73 |
| Opus 5.5 / Opus 5.5 | 4.03 | 1.0 | 0.25 | 0.5 | 0.75 | 0.25 | 1.28 |

- The Opus 5.6 planners handed over a working grey shape, while the 5.5 planners only wrote a plan. That may explain the gap as much as the model does.
- The order of the two 5.5 planner runs isn't settled: their round scores put them the other way round.
- Every run got stuck on the same thing: carrying the side view's spiral stripes round the shell to meet the front and back.

## Realistic man

![A realistic man in a grey t-shirt and navy shorts, rounds 2 to 5, with close-ups of the head](realistic-man.jpg)

**This one did not start from nothing.** It begins with the free CC0 MakeHuman base body, which scripts reshape to match the pictures; the skin and clothes are painted from the pictures. An image model made those pictures, so he isn't a real person.

Two hours, Opus 5.6 extra high planning, Sonnet 5.6 extra high building, Opus 5.6 high judging. The five rounds scored 5.23, 5.48, **6.74**, 6.24 and **6.74**. He is rigged and 37,791 triangles.

- He still fails two measured checks: one on mesh flow, and one when his arms reach forward.
- Short hair is a head photo projected onto a slightly raised scalp. Loose hair cards looked scaly and stacked rows looked corrugated (round 4).
- In round 3 a builder got past a gate check by giving 728 loose hair cards hidden triangles. We caught it, and the next round took them out. Read what your builder did, not only the pass mark.

## Two owls from one sheet

The same drawing given to two sets of models, one hour each, judged by Astra 6.2 medium. The Opus 5.5 high and Sonnet 5.5 high owl scored **6.22**; the Opus 5.6 high and Sonnet 5.6 high owl scored **6.94**.

![The owl target sheet, the Opus 5.5 owl and the Opus 5.6 owl, each from the front, side, back and three-quarter view](owls.jpg)

The 5.6 owl came out ahead, mostly in its form (feathers, hooked beak, separate tail) and feet; colour was level. It is one run each and not a clean race. The 5.5 run lost about 8 minutes to a broken judge call and did its setup inside the hour, and the 5.6 run split its builder in two. Both still have startled eyes, ear tufts that read as one spike, and rough toes.

## Deckhand

The approved sheet, then rounds 1, 2 and 3, which scored 4.75, 4.50 and **5.47**. One hour, Opus 5.6 high planning, Sonnet 5.6 extra high building, Opus 5.6 high judging. 29,570 triangles.

![The deckhand's target sheet and her three rounds, each from four views](deckhand.jpg)

After the hour she got a new 63-bone skeleton and a walk, also by script.

![The rigged deckhand walking on the spot](deckhand-walk.gif)

Her weakest part is the hair: about 40 curls on 5,300 triangles come out as angular ropes. The bend check also still fails where her clothes touch in the walk.

*The walk uses motion capture. The data used in this project was obtained from [mocap.cs.cmu.edu](http://mocap.cs.cmu.edu). The database was created with funding from NSF EIA-0196217.*

### What the owls and the deckhand taught us

- **Project the sheet's own pixels onto the finished mesh** from the front, side and back when the sheet is clean and flat-lit. When the deckhand's painter swapped them for invented stitching, measured colour fell from 1.25 to 1.00 out of 2; putting them back brought it to 1.22.
- **Take overlapping parts out of a view before projecting it.** A wing left in the front and side pictures lands twice on the breast.
- **Paint eyes by direction on the eyeball.** A flat front picture turns into stripes from the side.
- **Shape and paint can be built side by side** if the object names are fixed first. Owl B's first round took under 12 minutes that way.
- **Later rounds can go backwards.** Owl A peaked at round 4 and its next five rounds scored lower, so keep the best round, not the last.

## Red fox

![The fox's target sheet and the model at round 3](fox.jpg)

Opus 5.5 medium planned; Sonnet 5.5 high built rounds 1 to 3 and Opus 5.5 medium rounds 4 and 5; Astra 6.2 low judged. Scores: 5.25, 6.00, **6.00**, 5.75, 5.50. Two more rounds with a stronger builder made it worse. 12,344 triangles.

## Mecha

![The mecha's target sheet and the model at round 4](mecha.jpg)

Opus 5.5 high planned, Astra 6.2 medium built, Opus 5.5 medium judged. Round 1 failed the gate on sliver triangles, then 3.96, 4.55 and **5.33**. 27,988 triangles, with separate plates on a rigid rig.

## Fisherman bust

![The fisherman's target sheet and the finished bust from six sides](fisherman.jpg)

Fable 5.2 medium planned, Astra 6.3 medium built, and a fresh Astra 6.3 medium judged. 4.43, then a gate fail on stretched texture, then **4.67**. 11,762 triangles. The outline matches; the paint and the hair are what hold it back.

## Horse

![The horse's target sheet and the model at round 4](horse.jpg)

Opus 5.5 medium planned, Astra 6.2 low built, Opus 5.5 medium judged. Rounds 1 and 3 failed the gate; rounds 2 and 4 scored 4.1 and **4.6**. 16,000 triangles on a 40-bone rig.

## Orc

![The orc's target sheet and the model at round 9](orc.jpg)

Opus 5.5 medium planned and built, Astra 6.2 low judged. The hardest sheet we tried and the weakest result: five gate fails in a row, then 2.96 at round 6 and **3.26** at round 8. Round 9 ran out of time to be judged. What finally got it through the gate was sending it back to the planner. One pass mark, for the back view, was also lowered from 0.85 to 0.82 with our approval. 26,356 triangles, rigged.

## Kangaroo

![The kangaroo's target sheet and the model at round 8](kangaroo.jpg)

One of our first runs, on an older scale out of 4 with a done mark of 3.2. Opus 5.5 medium planned; Sonnet 5.5 high built rounds 1 to 3, then Opus 5.5 medium. Astra 6.2 low gave 1.40, 1.15 and 1.30 for rounds 2 to 4; Opus 5.5 low gave 1.60, **1.80** and **1.80** for rounds 6 to 8. 13,932 triangles.

## Earlier work

The giant crab, octopus, turtles and fleet are on [the main page](../README.md).
