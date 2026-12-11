# Experimental record

These runs used the implementation available at the time. Critic scores are subjective, and runs with different prompts or Critic instructions are not controlled comparisons.

### Recorded live results

The live Lehmus smoke tests passed through ADK and LiteLLM.

- **Text** returned “Helsinki”.
- **Tool** returned “17 multiplied by 23 is 391.” ADK recorded `multiply(a=17, b=23) -> 391`.
- **Vision** returned “The image contains two shapes: a red circle located in the upper left area and a blue square located in the lower right area.”

### Early Painter vision experiments

Lehmus accepted both the inline image and the surrounding tool history. In the first recognition run, the Painter correctly identified the red circle in the upper left and blue square in the lower right in 4.2 seconds. It made zero drawing calls, and the canvas bytes were unchanged. The house regression completed with eight successful drawing calls and no failures. The saved 200 × 200 RGB PNG shows the house, red roof, windows, door, grass, and sun.

The first guided edit reached the 24-model-call limit without a final reply. It turned 2,401 of 2,500 blue pixels green, leaving a one-pixel strip on the right and bottom edges. All 2,025 red pixels and 35,475 white pixels were preserved. Exact recoloring from the image alone remains sensitive to the Painter's coordinate estimates.

The repeat run recognized the fixture in 3.1 seconds with zero drawing calls. Its guided edit took 130.6 seconds and again reached the 24-model-call limit without a final reply. ADK executed 53 successful drawing calls, with zero failed or unconfirmed calls. A model call can request multiple tools. The repeat produced the same pixel counts as the first attempt.

### Live termination verification

The house run completed Painter → Critic and ended with `critic_stop` after 26.8 seconds. The Critic scored it 10/10 and approved the requested subject. ADK started no second Painter turn. All eight drawing operations succeeded. The saved image shows the requested house, red roof, two windows, door, grass, blue sky, and sun.


The winter run completed five Painter → Critic pairs and ended with `max_rounds` in 458.3 seconds. Its Critic scores were 4, 5, 3, 6, and 4 out of 10, all with `continue`. ADK observed 134 drawing calls, 115 successful and 19 failed. Neither live run had a partial round, model-call budget exit, or endpoint error. Painter 2 received the first Critic feedback and the exact existing image. The final winter PNG differs from the first-round image by 15,937 pixels. The cabin, windows, and tree silhouettes are clearer, while the large green shapes still read as terrain and the snow shadows are detached from their objects. The winter scene did not earn Critic approval.

### Earlier two-round workflow verification

The Lehmus cabin run completed Painter → Critic → Painter → Critic in 138.7 seconds. ADK observed 35 drawing calls, with 32 successes and three failures. Calls comprised 18 polygons, 12 rectangles, three ellipses, and two background fills. The run stayed within the invocation-wide model-call limit.

Painter 2's outgoing request contained Critic 1's validated feedback and a PNG byte-identical to the image Critic 1 evaluated. Comparing the saved diagnostic and final PNGs showed 14,880 changed pixels. The second image has two distinct yellow windows, more recognizable stepped pine silhouettes, and a rounded aurora outline. The aurora is still a solid green mass, and snow still obscures the cabin base. The Critic scored the images 5/10 and 6/10 and chose `continue` both times. The demo completed at its fixed iteration limit.

### Visual baseline

The Step 8 house uses readable silhouettes and flat colors. In the first winter round, the bright angular aurora dominates the sky and crowds the cabin roof, and the foreground is mostly white. The five-round winter image separates the cabin and its lit windows more clearly, but the green triangles resemble a second tree line and the blue-grey snow shadows are disconnected. The earlier two-round workflow image rounds the aurora into a solid green mass and still partly buries the cabin in snow. The earlier winter run recorded 19 failures in aggregate. Its retained output does not identify their individual arguments.

### Five-round winter comparison

Both runs used the original subject, Gemma model, 200 × 200 canvas, five-round cap, and 125-model-call budget.

| Run | Critic scores by round | Outcome | Drawing calls | Time |
| --- | --- | --- | --- | --- |
| Previous | 4, 5, 3, 6, 4 | Five rounds, all continue | 134 total, 115 successful, 19 failed | 458.3 s |
| Advanced | 6, 7, 5, 7, 7 | Five rounds, all continue | 118 total, 115 successful, 3 failed | 441.9 s |

The advanced workflow called Bézier 19 times, ellipse 2, glow 6, gradient 2, line 51, grouped points 7, polygon 24, rectangle 6, and background fill once. Two Bézier calls and one polygon call failed on an out-of-range x-coordinate. The second Painter received the exact first-round canvas and feedback. The diagnostic PNGs show a strong initial cabin, layered aurora and snow drifts in round two, growing wall detail in rounds three and four, and heavy tree occlusion by round five. The sky and lighting improved compared with the earlier flat green triangles and detached snow shadows. The earlier image gives a clearer view of the cabin. The new image remains limited by flat foliage, broad aurora bands, and clutter around the focal point. Some Critic suggestions exceeded the raster toolset, such as group movement and gradient transparency at only one endpoint.

#### Reproduce the optional historical winter comparison

On a fresh checkout with Git history available, run these commands from the repository root to restore the exact two PNGs used in the original comparison. The `test -e` guards preserve any local files already at those paths. If a local file exists, compare its Git blob hash with the historical fixture before using it.

```sh
fixture_commit=23a037c3b40f4e340ae22875502595bb62d7737b
for fixture in outputs/termination_demo/winter.png outputs/artistic_quality_demo/winter/final.png; do
  mkdir -p "$(dirname "$fixture")" || break
  if ! test -e "$fixture"; then
    git show "$fixture_commit:$fixture" > "$fixture" || break
  fi
  test "$(git hash-object "$fixture")" = "$(git rev-parse "$fixture_commit:$fixture")" || break
  printf 'Verified %s\n' "$fixture"
done
```

After both files are verified, activate the virtual environment and configure Lehmus credentials and university network or VPN access. Run the optional live evaluation:

```sh
python -m scripts.demo_critic --compare-winter
```

The command evaluates both fixtures in independent sessions with the current Critic configuration and writes `previous.json` and `advanced.json` under `outputs/artistic_quality_demo/winter/comparison/`. Use a fresh checkout to keep any existing local comparison results. The historical evaluation scored both canvases 6/10 and chose continue for each. New evaluations can differ. Per-round scores across configurations are subjective, and the paired experiment does not establish a general quality or runtime improvement.

### Live production verification

The sailing-boat request completed three Painter–Critic rounds in 222.6 seconds with a 75-model-call budget. The Critic scored the rounds 6, 7, and 8 out of 10 and chose continue each time. The run terminated at `max_rounds`, with 46 drawing calls, 45 successful, one failed, and zero unconfirmed. There was no partial round or endpoint error. The final canvas shows a sailboat in front of a glowing sunset and layered reflections on the water. The Critic still suggested softer blending at the horizon and stronger rim lighting on the hull.

The production run was exercised through an explicit UTF-8 pseudo-terminal. At 24 columns it emitted 48 ANSI color rows and 1,152 half-blocks across three round previews and the final preview. Redirected output also produced readable paths. The [archived sunset sailboat run](../examples/runs/sunset-sailboat-round-limit/run_summary.json) records the verified run. Its three round PNGs are full-resolution, `final.png` is byte-identical to the third, and both transcripts were checked for credentials and image payloads. The Markdown transcript regenerated byte-for-byte from JSONL.

## Later production runs

### December 11 timeout and artifact preservation

The subject was “Draw a small red sailboat on a blue lake with a yellow sun and green hills.” The run was configured for three rounds. The first Painter and Critic finished, and the Critic returned 5/10 and `continue`. The next Painter turn ended with a Lehmus request timeout. The summary records 502.403 seconds of total run time, 23 tool calls (19 successful, four failed), `termination_reason=error`, and `partial_round=true`. That duration covers the entire run. The saved metadata does not establish how many HTTP attempts the failing request used.

The run directory contains the numbered round PNG, final and partial PNGs, JSONL and Markdown transcripts, and a JSON summary. `final.png` is byte-identical to `round_001.png`. Both final and partial are 200 × 200 RGB PNGs, and their pixels differ in the boat area. The summary recorded no artifact errors. The example images below are pixel-identical copies with metadata removed.

| Last evaluated round | Incomplete second round |
| --- | --- |
| ![Last evaluated red sailboat on a lake](../examples/timeout-final.png) | ![Canvas when the second Painter turn timed out](../examples/timeout-partial.png) |

### Other logged production observations

The five-round cozy-house run scored 7, 6, 5, 6, and 7, with `continue` throughout. It ended at the round cap after 1,877.2 seconds with 172 tool calls, of which 47 failed. A separate mountain-landscape run recorded scores of 7, 8, and 6 across three completed rounds, followed by a partial round when the run was interrupted. These runs illustrate that additional rounds can consume substantial time and scores can fall during refinement. They do not measure the effect of the current coordinate-grid feature.

## Final live experiment — medieval castle

The final complex production request asked for a medieval stone castle on a rocky cliff above the ocean, with blue pointed roofs, warm windows, an arched entrance, a winding path, vegetation, crashing waves, distant ships, and a golden sunset. The run lasted **1,405.908 seconds** (about **23 min 26 s**) and completed four of its five configured rounds. [Original run summary](../examples/runs/medieval-castle-final-experiment/run_summary.json)

| Round | Calls | Successful | Failed | Critic score | Decision | Image |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 24 | 21 | 3 | 4/10 | Continue | [Round 1](../examples/runs/medieval-castle-final-experiment/round_001.png) |
| 2 | 21 | 20 | 1 | 5/10 | Continue | [Round 2](../examples/runs/medieval-castle-final-experiment/round_002.png) |
| 3 | 34 | 34 | 0 | 7/10 | Continue | [Round 3](../examples/runs/medieval-castle-final-experiment/round_003.png) |
| 4 | 55 | 55 | 0 | 5/10 | Continue | [Round 4](../examples/runs/medieval-castle-final-experiment/round_004.png) |
| 5, partial | 155 | 155 | 0 | — | — | [Partial](../examples/runs/medieval-castle-final-experiment/partial.png) |
| **Total** | **289** | **285** | **4** | | | |

Counts come from the JSONL tool-call and response events. Across **eight distinct tools**, **98.62%** of calls succeeded, with zero unconfirmed. The four failures were coordinate-boundary errors in polygon vertices and Bézier control points. The run does not isolate the effect of the coordinate grid on tool success. Later edits became repetitive and expensive. The unfinished fifth round alone logged 155 drawing calls, more than the four completed rounds combined. [JSONL event log](../examples/runs/medieval-castle-final-experiment/conversation.jsonl) · [Conversation transcript](../examples/runs/medieval-castle-final-experiment/conversation.md)

| Strongest evaluated round | Last evaluated round |
| --- | --- |
| ![Round 3 castle with a path on the cliff and visible white surf](../examples/runs/medieval-castle-final-experiment/round_003.png) | ![Round 4 castle with an isolated brown landform below the path](../examples/runs/medieval-castle-final-experiment/final.png) |

The blue roofs, glowing windows, arched entrance, and sunset remain recognizable throughout. Round 2 enlarged the visible ocean and added a path that appeared to run over the water. In Round 3 the Painter addressed that criticism by expanding the cliff beneath the path and replacing wave-like dots with more readable white surf. Round 3 was the strongest by both visual inspection and the Critic’s score, although the cliff still had a pillar-like shape and the ships were missing or unreadable. Round 4 preserved the castle and sunset but removed the surf and left the path disconnected from a brown shape in the ocean. The comparative Critic identified that regression. Iteration helped through Round 3, but later changes did not reliably preserve successful details or improve the composition.

The operator confirmed that external internet connectivity was lost during the fifth Painter turn. The application reported “Could not resolve the Lehmus hostname. Check the endpoint, DNS, and university VPN.” The archived summary retains `termination_reason: "error"` and `interrupted: false`. Neither normal Critic approval nor the round limit was reached. The run demonstrates graceful failure handling during actual connectivity loss. The four evaluated PNGs were preserved, [final.png](../examples/runs/medieval-castle-final-experiment/final.png) is byte-identical to Round 4, and the distinct [partial.png](../examples/runs/medieval-castle-final-experiment/partial.png) preserves the unfinished fifth round. Both conversation logs and the summary were finalized with zero artifact errors.

## Production experiment collection

- [Sunset sailboat](../examples/sailboat-sunset.png) is the evaluated final PNG from the three-round production run recorded above.
- [Winter cabin](../examples/winter-cabin.png) is the evaluated final PNG from the advanced five-round experiment.
- [Timeout final](../examples/timeout-final.png) and [timeout partial](../examples/timeout-partial.png) illustrate artifact preservation.

The [complete production experiment index](../examples/runs/README.md) includes the reviewed numbered PNGs, final or partial artwork, both transcripts, and summaries for all nine distinct runs. It includes the interrupted mountain scene, both timeout outcomes, and the two preliminary sailboat runs with their original round-count reporting errors. The four images above are preview copies. Local generated outputs stay under the ignored `outputs/` tree.
