# Production experiments

This collection includes all seven runs in the production output directory and two distinct preliminary production-CLI attempts. Scores and completed-round counts below come from the original summaries. Durations are total run times. Critic scores are subjective and may fall during refinement.

| Experiment and subject | Completed rounds | Critic scores (/10) | Termination | Duration |
| --- | ---: | --- | --- | ---: |
| [sunset sailboat round limit](#sunset-sailboat-round-limit) · Draw a sailing boat during sunset with reflections on the water | 3 | 6, 7, 8 | `max_rounds` | 222.6 s |
| [cozy house garden round limit](#cozy-house-garden-round-limit) · Draw a cozy house with a red roof, a white fence, a colorful flower garden, a winding path and a bright blue sky. | 5 | 7, 6, 5, 6, 7 | `max_rounds` | 1877.2 s |
| [mountain lake interrupted](#mountain-lake-interrupted) · Draw a beautiful mountain landscape at sunset with snow-covered mountain peaks, a calm lake reflecting the mountains and the sunset, pine trees along the shoreline, and a warm orange and purple sky. Create a balanced composition with a sense of depth and natural lighting. | 3 | 7, 8, 6 | `error` · interrupted | 4966.0 s |
| [red sailboat read timeout](#red-sailboat-read-timeout) · Draw a small red sailboat on a blue lake with a yellow sun and green hills. | 1 | 5 | `error` · request timeout | 502.4 s |
| [apple and pear deadline](#apple-and-pear-deadline) · Draw a red apple and a yellow pear on a wooden table with a light blue background and soft shadows. | 0 | — | `error` · request deadline | 360.3 s |
| [apple and pear critic stop](#apple-and-pear-critic-stop) · Draw a red apple and a yellow pear on a wooden table with a light blue background and soft shadows. | 3 | 7, 8, 9 | `critic_stop` | 2273.9 s |
| [sunset sailboat preliminary first](#sunset-sailboat-preliminary-first) · Draw a sailing boat during sunset with reflections on the water | 1 | 6, 7, 8 | `error` | 176.7 s |
| [sunset sailboat preliminary second](#sunset-sailboat-preliminary-second) · Draw a sailing boat during sunset with reflections on the water | 2 | 6, 6, 7 | `error` | 178.9 s |
| [Medieval castle, final live experiment](#medieval-castle-final-experiment) · Draw a medieval stone castle on a rocky cliff above the ocean. | 4 | 4, 5, 7, 5 | `error` · external connectivity loss in Round 5 | 1405.9 s |

## Files by experiment

### sunset-sailboat-round-limit

Original run ID `20261209_144810_draw-a-sailing-boat-during-sunset-with-r_sgl49aqe`

[round_001.png](sunset-sailboat-round-limit/round_001.png) · [round_002.png](sunset-sailboat-round-limit/round_002.png) · [round_003.png](sunset-sailboat-round-limit/round_003.png) · [final.png](sunset-sailboat-round-limit/final.png) · [conversation.md](sunset-sailboat-round-limit/conversation.md) · [conversation.jsonl](sunset-sailboat-round-limit/conversation.jsonl) · [run_summary.json](sunset-sailboat-round-limit/run_summary.json)

### cozy-house-garden-round-limit

Original run ID `20261209_202832_draw-a-cozy-house-with-a-red-roof-a-whit_z4fye9on`

[round_001.png](cozy-house-garden-round-limit/round_001.png) · [round_002.png](cozy-house-garden-round-limit/round_002.png) · [round_003.png](cozy-house-garden-round-limit/round_003.png) · [round_004.png](cozy-house-garden-round-limit/round_004.png) · [round_005.png](cozy-house-garden-round-limit/round_005.png) · [final.png](cozy-house-garden-round-limit/final.png) · [conversation.md](cozy-house-garden-round-limit/conversation.md) · [conversation.jsonl](cozy-house-garden-round-limit/conversation.jsonl) · [run_summary.json](cozy-house-garden-round-limit/run_summary.json)

### mountain-lake-interrupted

Original run ID `20261211_105829_draw-a-beautiful-mountain-landscape-at-s_eutw15p3`

[round_001.png](mountain-lake-interrupted/round_001.png) · [round_002.png](mountain-lake-interrupted/round_002.png) · [round_003.png](mountain-lake-interrupted/round_003.png) · [final.png](mountain-lake-interrupted/final.png) · [partial.png](mountain-lake-interrupted/partial.png) · [conversation.md](mountain-lake-interrupted/conversation.md) · [conversation.jsonl](mountain-lake-interrupted/conversation.jsonl) · [run_summary.json](mountain-lake-interrupted/run_summary.json)

### red-sailboat-read-timeout

Original run ID `20261211_130651_draw-a-small-red-sailboat-on-a-blue-lake_8dh16h3m`

[round_001.png](red-sailboat-read-timeout/round_001.png) · [final.png](red-sailboat-read-timeout/final.png) · [partial.png](red-sailboat-read-timeout/partial.png) · [conversation.md](red-sailboat-read-timeout/conversation.md) · [conversation.jsonl](red-sailboat-read-timeout/conversation.jsonl) · [run_summary.json](red-sailboat-read-timeout/run_summary.json)

### apple-and-pear-deadline

Original run ID `20261211_132307_draw-a-red-apple-and-a-yellow-pear-on-a-_yiqkaxzj`

[partial.png](apple-and-pear-deadline/partial.png) · [conversation.md](apple-and-pear-deadline/conversation.md) · [conversation.jsonl](apple-and-pear-deadline/conversation.jsonl) · [run_summary.json](apple-and-pear-deadline/run_summary.json)

The request deadline expired before any round was evaluated, so the run contains a partial canvas and has no final or numbered PNG.

### apple-and-pear-critic-stop

Original run ID `20261211_133117_draw-a-red-apple-and-a-yellow-pear-on-a-_yxdys_3t`

[round_001.png](apple-and-pear-critic-stop/round_001.png) · [round_002.png](apple-and-pear-critic-stop/round_002.png) · [round_003.png](apple-and-pear-critic-stop/round_003.png) · [final.png](apple-and-pear-critic-stop/final.png) · [conversation.md](apple-and-pear-critic-stop/conversation.md) · [conversation.jsonl](apple-and-pear-critic-stop/conversation.jsonl) · [run_summary.json](apple-and-pear-critic-stop/run_summary.json)

### sunset-sailboat-preliminary-first

Original run ID `20261209_144401_draw-a-sailing-boat-during-sunset-with-r_qmb46yrf`

[round_001.png](sunset-sailboat-preliminary-first/round_001.png) · [round_002.png](sunset-sailboat-preliminary-first/round_002.png) · [round_003.png](sunset-sailboat-preliminary-first/round_003.png) · [final.png](sunset-sailboat-preliminary-first/final.png) · [partial.png](sunset-sailboat-preliminary-first/partial.png) · [conversation.md](sunset-sailboat-preliminary-first/conversation.md) · [conversation.jsonl](sunset-sailboat-preliminary-first/conversation.jsonl) · [run_summary.json](sunset-sailboat-preliminary-first/run_summary.json)

This early production-CLI attempt hit the historical turn-counting bug. Its original summary reports fewer completed rounds than the three saved round images and Critic evaluations. The stored count, outputs, and error are preserved.

### sunset-sailboat-preliminary-second

Original run ID `20261209_144648_draw-a-sailing-boat-during-sunset-with-r_ubs0l5d0`

[round_001.png](sunset-sailboat-preliminary-second/round_001.png) · [round_002.png](sunset-sailboat-preliminary-second/round_002.png) · [round_003.png](sunset-sailboat-preliminary-second/round_003.png) · [final.png](sunset-sailboat-preliminary-second/final.png) · [partial.png](sunset-sailboat-preliminary-second/partial.png) · [conversation.md](sunset-sailboat-preliminary-second/conversation.md) · [conversation.jsonl](sunset-sailboat-preliminary-second/conversation.jsonl) · [run_summary.json](sunset-sailboat-preliminary-second/run_summary.json)

This early production-CLI attempt hit the historical turn-counting bug. Its original summary reports fewer completed rounds than the three saved round images and Critic evaluations. The stored count, outputs, and error are preserved. Two lines in the Markdown transcript had trailing spaces removed. The JSONL event log is byte-identical to the original.

### medieval-castle-final-experiment

Original run ID `20261211_142235_draw-a-medieval-stone-castle-standing-on_eanhd8uc`

[round_001.png](medieval-castle-final-experiment/round_001.png) · [round_002.png](medieval-castle-final-experiment/round_002.png) · [round_003.png](medieval-castle-final-experiment/round_003.png) · [round_004.png](medieval-castle-final-experiment/round_004.png) · [final.png](medieval-castle-final-experiment/final.png) · [partial.png](medieval-castle-final-experiment/partial.png) · [conversation.md](medieval-castle-final-experiment/conversation.md) · [conversation.jsonl](medieval-castle-final-experiment/conversation.jsonl) · [run_summary.json](medieval-castle-final-experiment/run_summary.json)

Round 4 is the last evaluated image. Round 5 is a separate partial image. See the [experiment analysis](../../docs/experiments.md#final-live-experiment--medieval-castle) for the network failure and visual progression.
