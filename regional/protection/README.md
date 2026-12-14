# Opposite traffic under a stricter rule

[Exploration](pilot/overview.csv) · [Frozen choice](selection.json) · [Fresh demand](confirm/overview.csv) · [All 4,800 paired rows](confirm/paired.csv) · [Audit](confirm/audit.json)

**Why.** After inspecting the first transfer study, we found that opposite trips often cost more even when total time fell. This extension tests how much service a second veto can preserve. It uses previously studied maps. The separate test set changes arrival and disturbance seeds. The 1.0 baseline, released game code and earlier preselected comparison stay unchanged.

**Rule.** The [veto](Guard.cs) consumes two directional reports and current widths. It cannot add a lane. It can only reject a proposal from the original algorithm. For the side that gives up space, combine estimated rates at its source and destination with weights 0.65 and 0.35. Smooth with weight 0.27 on new readings. Delay borrowing for the first three 15-second samples. Demand above 0.18 vehicles per model second vetoes a new transfer. An active loan can retain 0.045 more. High instantaneous demand or growing stopped density can also force a return. A blockage or low confidence imposes four recovery windows. Independent clearance is still required. An earlier veto at 0.13 is the conservative comparison.

**Pilot.** Five maps × ten load designs × seeds 3101–3104 gave 200 cases. Applying the loan only before the common junction saved 0.17% using two sites, compared to 12.30% with the original rule. After the junction alone saved 3.85% and lost time in 85 cases. We selected both-zone protection at 0.18 for the primary repeat and 0.13 as a sensitivity check before opening seeds 8101–8112. The settings, seed list and policy inputs are hashed. Each variant compiles a wrapper around the unmodified controller, simulator and message service.

| Two sites, 600 cases | All time saved | Mean opposing cost | Opp. P95 over +10% | Worst opposing P95 | Total time worse |
|---|---:|---:|---:|---:|---:|
| Original | 11.28% | +5.72% | 210 | +138.10% | 35 |
| Reserve | 6.34% | +1.77% | 61 | +96.43% | 10 |
| Early veto | 3.23% | +0.64% | 16 | +27.66% | 11 |

Each policy saw 1,833,313 requests, including repeated background route fragments. All comparisons use the matched fixed road. The reserve reduced the number of large opposing delays but still had eight cases above +50%. There is no guaranteed harm limit. Its 95% seed-block bootstrap interval for total savings was 5.70% to 6.97%. The original pair saved more total time. No setting is automatically deployed.

```powershell
# Set $numpyPython as in regional/README.md. Use fresh output directories.
& ./regional/control/Build.ps1
& $numpyPython -B regional/protection/trial.py build/regional/my-pilot
& $numpyPython -B regional/protection/trial.py build/regional/my-repeat --confirm
```

The two commands regenerate demand, run the unchanged link model, recheck the trip ledgers and gates and replay anonymous messages. Use `--verify` to recheck a working directory with compiled controllers. For a source-only archive, first run `python regional/protection/rebuild.py` with the same NumPy interpreter and the original controller build in place.
