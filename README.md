# Extreme Mutant League Hockey

A gore and personality update for Mutant League Hockey (Sega Genesis / Mega Drive) by RetchERezzed.

![Montage](SCREENSHOTS/XMLH_v1.0_montage.gif)

## What's in it

**Gore**
- Death effects for every body type: trolls and goalies bleed and throw flesh, bone and teeth; skeletons throw bones, a ribcage and a jaw; robots throw bolts, plates and springs and leak oil
- Trolls bleed when dazed by a big hit; pools stay under the knocked out
- Debris drawn at the game's own sprite scale, in colors that match every team
- Body parts add up: no extra eyes or a second skull; robots and skeletons never bleed

**Fights**
- Faces take damage as health drops: clean, then three damage stages, each worse than the last
- Trolls bruise, swell and bleed; skeletons crack and lose chips with no blood; robots dent, crack, spark and leak oil
- Chunks fly on every landed punch, more on power punches and knockouts
- Robots squirt dark oil instead of blood
- Fights start more often at every Death Index setting

**Death replays**
- The game's own replay runs by itself after a death, slowed down, starting just before it; any button skips it

**Coaches and refs**
- 116 new coach lines across all eight coaches, in each coach's voice; new lines for the new-ref screen

**Title screen**
- New EXTREME title logo

**Speed**
- Some of the game's own math and sprite routines run faster with exactly the same results; about 10% more game updates per second in live play

Hockey rules, teams, rinks, hazards, AI and controls are unchanged.

| | | |
|---|---|---|
| ![](SCREENSHOTS/01_title.png) | ![](SCREENSHOTS/02_menu_death_index.png) | ![](SCREENSHOTS/03_coach_new_line_scampi.png) |
| ![](SCREENSHOTS/04_coach_new_line_bricka.png) | ![](SCREENSHOTS/05_death_skeleton_bomb.png) | ![](SCREENSHOTS/06_death_robot_oil.png) |
| ![](SCREENSHOTS/07_death_troll_purple.png) | ![](SCREENSHOTS/08_death_skeleton_green.png) | ![](SCREENSHOTS/09_fight_late_stage.png) |
| ![](SCREENSHOTS/10_fight_natural_purple.png) | ![](SCREENSHOTS/11_auto_replay.png) |  |

## How to apply

Download `XMLH_v1.0.bps` from the release and apply it to a clean ROM with any BPS patcher (Floating IPS, beat or Rom Patcher JS).

- Clean ROM: Mutant League Hockey (USA, Europe), 2,097,152 bytes, CRC32 `3529180F`
- Result: 4,194,304 bytes, CRC32 `8FC07C6B`

Raise the Death Index in the setup menu to see deaths and fights more often.

## Known limits

- Tested in the BlastEm and PicoDrive emulators; not yet tested on real hardware or flash carts
- The new-ref lines were checked in the text data but not seen on screen in testing
- Full seasons, playoffs, passwords and 2-player matches have not been played through

No ROMs are included. `SOURCE/build.py` rebuilds the result byte for byte from the clean ROM.
