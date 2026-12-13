# Engine sound credits

The engine sounds in `Sounds/` are cut from real recordings on Freesound (freesound.org), from the
128 kbps previews, by `src/make_loops.py`: a steady stretch is taken, levelled to -18 dBFS RMS,
high-passed at 25 Hz, and its ends blended so it loops. Only recordings licensed CC0 or CC BY are used.

| File | Recording | Recorded by | License | Part used |
|---|---|---|---|---|
| `piston-cruise.wav` | "N386EP (2022 TEXTRON AVIATION INC 172S)": Cessna 172S, Lycoming IO-360-L2A, cruising at 2250 rpm, outside — https://freesound.org/people/TheRandomSoundByte2637/sounds/737571/ | TheRandomSoundByte2637 | CC0 1.0 | 0–3.95 s |
| `piston-idle.wav` | "Airplane - Piper - Engine Test.wav": engine test inside a small Piper before take-off — https://freesound.org/people/stereostereo/sounds/614788/ | stereostereo | CC BY 4.0 | 3.5–7.85 s (ground idle) |
| `piston-start.wav` | "Airplane - Piper - Startup.wav": engine start of a small Piper — https://freesound.org/people/stereostereo/sounds/614790/ | stereostereo | CC BY 4.0 | 0–6 s |
| `turboprop.wav` | "Single-Engine Turboprop KODIAK 100 landing log logo airstrip kenia.mp3": Kodiak 100, Pratt & Whitney PT6A-34, outside — https://freesound.org/people/Marschal/sounds/696394/ | Marschal | CC0 1.0 | 5.5–10.35 s |

CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/): "Airplane - Piper - Engine Test.wav" and
"Airplane - Piper - Startup.wav" by stereostereo, trimmed, looped and levelled as above.

## Which plane uses what

| Plane | Engine | Sound used | Match |
|---|---|---|---|
| Arrow (PA-28R-201) | Lycoming IO-360-C1C6 | piston | same engine family as the recorded 172S (IO-360) |
| Seminole (PA-44-180) | 2 x Lycoming O-360 | piston, one per engine | same 360 cu in Lycoming family |
| Decathlon (8KCAB) | Lycoming AEIO-360 | piston | same family |
| Citabria (7GCAA) | Lycoming O-320 | piston | closest recording (smaller Lycoming four) |
| Cessna 337 (FlightGear's stock model) | 2 x Continental IO-360 | piston, one per engine | closest recording (a Lycoming four; the 337's Continental is a six) |
| AT-502B | PT6A-34AG | turboprop | same engine as the recorded Kodiak 100 (PT6A-34) |
| AT-802 | PT6A-67AG | turboprop | closest recording (same PT6A family) |

Wind and ground-roll sounds are FlightGear's own (`Sounds/wind.wav`, `Sounds/rumble.wav`, GPL).
