# Extreme Mutant League Hockey

A gore and personality update for Mutant League Hockey (Sega Genesis / Mega Drive) by RetchERezzed.

![Montage](SCREENSHOTS/XMLH_v1.0_montage.gif)

## What's in it

**Gore**
- Death effects for every body type: trolls and goalies bleed and throw flesh, bone and teeth; skeletons throw bones, a ribcage and a jaw; robots throw bolts, plates and springs and leak oil
- Every big check throws a spray: blood, oil or bone chips by body type
- Troll and goalie deaths throw brain matter, a loop of intestine and a bone that land and stay
- Blood, guts, oil and bone stains stay on the ice where players died, until the period ends
- Debris drawn at the game's own sprite scale, in colors that match every team
- Body parts add up: no extra eyes or a second skull; robots never bleed

**Fights**
- Faces take damage as health drops: clean, then three damage stages, each worse than the last
- Chunks fly on every landed punch, more on power punches and knockouts; robots squirt dark oil
- Fights start more often at every Death Index setting

**Extreme rules**
- Death Index ANNIHILATION hits harder: about a third more deaths than the original, and about twice as many fights
- RESERVES now starts ENABLED: a reserve with a new name and number takes a fallen player's place, so teams never run out; DISABLED plays as the original
- New Special Play APOCALYPSE, 4th in the Special Play list on the timeout screen, for every team: arm it like the other Special Plays, then hold A while your skater has the puck; for about 5 seconds every computer-run skater on both teams goes after the nearest opponent and checks him (goalies, the puck carrier and the skaters you control are left alone), then normal play goes on; once per team per game; computer teams call it now and then too; the word APOCALYPSE comes up for 2 seconds when it starts

**Death replays**
- The game's own replay runs by itself after a death, slowed down, starting just before it; any button skips it

**Coaches and refs**
- 116 new coach lines across all eight coaches, in each coach's voice; new lines for the new-ref screen

**Title and menu**
- New EXTREME title logo, setup-menu logo and playoff bracket logo

**Speed**
- Some of the game's own math and sprite routines run faster with exactly the same results; about 10% more game updates per second in live play

Teams, rinks, hazards and controls are unchanged, and so is the AI outside an APOCALYPSE brawl.

| | | |
|---|---|---|
| ![](SCREENSHOTS/01_title.png) | ![](SCREENSHOTS/02_menu_reserves_enabled_annihilation.png) | ![](SCREENSHOTS/03_playoff_bracket_extreme_logo.png) |
| ![](SCREENSHOTS/04_coach_new_line_scampi.png) | ![](SCREENSHOTS/13_troll_brain_and_guts.png) | ![](SCREENSHOTS/06_death_skeletons_frozen_palace.png) |
| ![](SCREENSHOTS/07_death_robot_prig_palace.png) | ![](SCREENSHOTS/08_bone_blood_stains_puck_dome.png) | ![](SCREENSHOTS/09_check_spray_prig_palace.png) |
| ![](SCREENSHOTS/10_fight_late_stage.png) | ![](SCREENSHOTS/11_auto_replay_freeze_land.png) | ![](SCREENSHOTS/12_reserve_new_name_giblet.png) |

## How to apply

Download `XMLH_v1.0.bps` from the release and apply it to a clean ROM with any BPS patcher (Floating IPS, beat or Rom Patcher JS).

- Clean ROM: Mutant League Hockey (USA, Europe), 2,097,152 bytes, CRC32 `3529180F`
- Result: 4,194,304 bytes, CRC32 `ED5D9D34`

Set the Death Index to ANNIHILATION for the full carnage.

## Known limits

- Tested in the BlastEm, PicoDrive and Genesis Plus GX emulators; not yet tested on real hardware or flash carts
- A slot's reserve names repeat after 3 call-ups
- Playoffs, passwords, 2-player matches and APOCALYPSE were tested in emulators with scripted input, not by hand

No ROMs are included. `SOURCE/build.py` rebuilds the result byte for byte from the clean ROM.

---

Unofficial fan project. Ownership, reuse and warranty: [legal notice](LEGAL.md)
