# Evidence for vox_format.md

DLL addresses are for `soundvoltex.dll` from the 2026-10-27 build (MD5 `9dfd9bc96008ba55981621b5f33c4e17`). Counts are over 8806 charts: `data/music` of the NABLA install (2336 folders) plus the 29 folders of the KFC-2026102700 update. 5577 are v10, 2689 v12, 540 v13.

## Where things are

| what | address |
|---|---|
| version dispatch | `0x1802f6240`: v6 to 9 to `0x1802f8fc0`, v10 to 13 to `0x1802fb6b0` |
| parsed chart to gameplay data (`Game::FumenDataFromVoxFile`) | `0x1804806d0` |
| gameplay data to notes, bar lines and timed events | `0x180449db0` |
| chain defaults | `0x1803002e0` |
| laser audio curve | `0x1803020f0`, merged in `0x1803016f0` |
| laser note (`Game::TumamiNote`) and its drawing | `0x1804a0a50`, `0x1804a1f30` |
| camera, lane split, tilt | `0x1804790c0`, `0x18049e840`, `0x1804766e0` |
| gauge | `0x180471460`, `0x1804716d0` |
| lane colours | `0x1804f33d0`, defaults in `0x1804efa60` |
| extra background events | `0x180455440` |
| `SpecialN` rows to timed events | `0x1804806d0` (rows: C2 at `+0x40`, C4 to C7 at `+0x2c` to `+0x38`), event builder `0x180449db0` |
| `FRAME` | chart numbers `0x180481190`, event `0x180451870`, HUD labels `0x18045aef0` |
| `SIDEBG`, `NEMSYS`, `RENDER_PRESET` | `0x1804e8cd0` with `0x1804e5dc0`, `0x1804664b0` and `0x1804ef450`, `0x18047bd10` and `0x1804db7e0` |
| game world camera | view and projection `0x1804ff060`, placement `0x180502600` |
| post-effect layers per song | `0x1804aff70`, `0x1804ca960` |
| scripts | parse `0x1802f03a0`, `0x1802eec60`, `0x1802eedc0`, `0x1802ef5b0`, run `0x1802f5b50` |

## File

* Encoding: 105 charts have non-ASCII bytes, always after a `//`. 92 (34 songs) are only valid as Shift-JIS and 13 (4 songs: 1751, 1938, 2037, 2088) as UTF-8. No chart is valid as both.
* Text after `//` at the end of a row: 578 rows, all in the two `SPCONTROLER` sections.
* Tags inside a section: only `#334,01,00` in `1580_666_roughsketch` 1n, 2a and 3e.

## Metadata

* `#BPM INFO` C2: `4` 22265 times, `4-` 62, `8` 40 (`1972_guinevere_penoreri`, `2203_jupiter_technoplanet`). Only the character after the number is checked.
* `#BPM OPTION` is in 25 charts of 11 songs, always with both options and `ConstantScroll 1`. The scroll multiplier of each stretch becomes `multiplier / bpm * RepresentativeBpm`.
* `#GAUGE OPTION` is in the 4 charts of `2414_kacchronicle_floorlegends`, `TotalGaugeMag 1.5`.
* `#LYRIC INFO` and `#REVERB EFFECT PARAM` have no rows in any chart.
* Effect pairs of one type: every such pair in v10 and v12 has two identical rows (1311 pairs), so the overwrite never shows. In v13, 13 pairs differ.

## Tracks

* Laser columns: v10 has 7 (1115452 rows), 9 (25310) or 10 (2281); v12 has 9 (1899524) or 10 (1861); v13 has 10 (370771) or 11 (2711). None has 8, the count the game drops. C6 is always 0 and C7 is never 1.
* v13 C8: 0 339199 times, 1 21000, 2 13263, and 20 points in 6 charts with 3 to 28, mostly rolls with the length one column early (`2339_fluffyadventure_miini_5m`). `0x1803020f0` tests for 1 and for 2; the laser note stores anything else above 1 as 2.
* v13 C10: 2711 rows in 4 charts, all 12. It goes into the same field as v10/v12's C9.
* Roll length: v10/v12's C8 and v13's C9 go into one field, and nothing after the parser gets the version.
* Small steps: the threshold is `0.02068504`. The rule changes 36745 points in v10, 37 in v12 and 38 in v13. After rounding to ksh's 51 positions, 3899 of them in 561 charts still differ by one step.
* Mixed widths in one laser section: 1128 sections in 252 charts.
* `#TRACK ORIGINAL` is in 3305 charts, and the DLL doesn't contain the tag. `#TRACK9` is in none.

## `#SPCONTROLER`

* C2 other than 2 on a camera row: 12 rows, all in `0840_tutorial_grace` and `1219_tutorial_maxima`.
* Rare `SpecialN` types, rows and songs: `EXMC_PARAM` 240 (2037), `FRAME` 64 (1938, 2085, 2152, 2330, 2406), `NEMSYS` 28 (1766), `SE` 21 (0840, 1751), `SE2` 12 (1938), `RENDER_PRESET` 12 (2085), `SIDEBG` 11 (0642, 1766).
* `EXMC_PARAM`: C2's lowest digit is stored with the event, and the only consumer (case `0x14` of `0x180455440`) never reads it.
* `Realize`: `CAM_Radi` is 36.12, 60.12, 110.12 in 7115 rows and 17.12, 60.12, 110.12 in 1499; `CAM_RotX` is 0.62, 0.72, 1.03 in 7297 and 0.28, 0.72, 1.57 in 1494. The built-in defaults are the coefficients `46.5x^2 + 3.5x + 60.12` and `0.641409x^2 + 0.205076x + 0.720472`.
* `AIRL_ScaX` is 1.00 and `AIRR_ScaX` 2.00 in all but `1751_april2021_grace_5m` (`AIRL_ScaX` 3, 5 and 4 at measures 42, 46 and 58).
* `BAR`: 56 rows in 3 songs (0939, 1050, 1058), all of which also use `BAROFF`. The builder adds the line without looking at `BAROFF`.
* `#LOCKED_SPCONTROLER` is in 46 v12 and 17 v13 charts of 19 songs.
* Controls that do nothing: searching every function that reads a row's control number together with the row list finds only the gameplay-data builders, and those skip them.
* `LANECLEARCOL`: `0x80202020` is not a constant anywhere in the DLL. It comes from the charts, e.g. `0610_vertrages_riz_4i` measure 68. The game starts from 0, 0, 0, 0.

## Post effects and scripts

* `#POSTEFFECT` is in 38 charts of 11 songs. C1 is 2, or 0 for `SetFrameLabel` and `RandomShake`. The spelling in every chart is `ChromaticAbberation`; the DLL has `ChromaticAberration`.
* `Strength` on `LuminousEffect` (8 rows) matches no name in `0x180150230`, which then returns.
* Scripts are in 2 charts, `1751_april2021_grace_5m` and `2330_kiskillilia_laur_5m`.

## Effect 13

* The fourth function, time, is always the lambda at `0x1806f9420`, which returns its input. The wrapper is `0x1806ed2b0`.
