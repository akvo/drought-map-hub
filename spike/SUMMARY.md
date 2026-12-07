# 🟢 GO — the spike says "build it"

**One line:** our own ESI and SPI maps reproduce NDMC's official maps for Eswatini.
We can stop depending on NDMC and build the pipeline in-house.

> 📄 Want the full detail and every number? See **[REPORT.md](REPORT.md)**.
> This page is the 2-minute version.

---

## The verdict at a glance

| What we tested | Where the data comes from | Match with NDMC | Verdict |
|---|---|---|---|
| **ESI** — how stressed the crops are | ERA5-Land | r = **0.87** | ✅ Pass |
| **SPI** — how wet/dry it's been | CHIRPS **v3.0** | r = **0.96** | ✅ Pass |
| **Decision** | — | — | 🟢 **GO** |

> **Reading `r`:** it's a similarity score. `1.0` = identical, `> 0.8` = strong match.
> Both of ours are well into "strong".

---

## See it on the map — Feb 2016 (the big drought)

Same month, same place. **Left = our pipeline, right = NDMC's official maps.** Darker
red = worse drought (the US Drought Monitor D0–D4 scale). If we got the sources and
math right, the two sides should look the same — and they do.

![Eswatini drought conditions, Feb 2016 — in-house pipeline vs NDMC, for SPI-3 (rainfall) and ESI (crop stress)](sample_eswatini_2016-02.png)

- **Top row (rainfall / SPI):** near-identical. The extreme-drought pocket in the
  north-east and the drier belt through the middle land in the same place —
  **~9 out of 10 cells fall in the exact same drought class** (every cell within one).
- **Bottom row (crop stress / ESI):** the big picture matches — severe drought across
  the north, easing to the south — with small local differences (r = 0.87, essentially
  all cells within one class).

*Rebuilt entirely from raw public data, then laid over NDMC's own published maps.*

---

## How we decided

```mermaid
flowchart TD
    Q["Are we using the right sources<br/>and doing the right math?"]
    Q --> ESI["Test 1 — ESI<br/>crop stress from ERA5-Land"]
    Q --> SPI["Test 2 — SPI<br/>rainfall from CHIRPS"]

    ESI --> ESIok["✅ matches NDMC<br/>r = 0.87"]

    SPI --> v2["CHIRPS v2.0<br/>❌ r = 0.58"]
    v2 -.->|switch version| v3["CHIRPS v3.0<br/>✅ r = 0.96"]

    ESIok --> GO["🟢 GO<br/>build on CHIRPS v3.0<br/>+ rolling baseline"]
    v3 --> GO

    classDef good fill:#e6f4ea,stroke:#34a853,color:#111;
    classDef bad fill:#fce8e6,stroke:#ea4335,color:#111;
    classDef go fill:#d2e3fc,stroke:#1a73e8,color:#111;
    class ESIok,v3 good;
    class v2 bad;
    class GO go;
```

---

## What "test" actually means

We rebuilt the maps ourselves from raw data, then laid them over NDMC's official
maps and checked how well they line up — for 3 very different months (a drought, a
wet month, a dry month).

```mermaid
flowchart LR
    R["Raw data<br/>ERA5-Land · CHIRPS"] --> C["Our calculation"]
    C --> CMP{{"Overlay &<br/>compare, cell by cell"}}
    N["NDMC's official maps"] --> CMP
    CMP --> S["Score:<br/>match, bias,<br/>drought-class"]

    classDef ndmc fill:#fef7e0,stroke:#f9ab00,color:#111;
    class N ndmc;
```

---

## The one plot twist: CHIRPS v2.0 → v3.0

Our rainfall maps *almost* matched — but were off in the dry season. The cause was
not our math; it was the **version of the CHIRPS rainfall dataset**. NDMC quietly
moved to v3.0. When we did the same, everything snapped into place:

| | CHIRPS v2.0 (what we had) | CHIRPS v3.0 (what NDMC uses) |
|---|---|---|
| Overall match | 0.58 ❌ | **0.96** ✅ |
| Drought-map agreement | 50 % | **89 %** |
| Dry-season error | +15 pts | **−4 pts** |

**Takeaway:** use CHIRPS v3.0 — and update the hub's old rainfall reference tables
to v3.0 at the same time, so they stay in step.

---

## What to do next

1. 🌧️ **Build SPI on CHIRPS v3.0** (not v2.0) — and migrate the hub's CHIRPS normals to v3.0 together.
2. 📅 **Use a rolling 40-year baseline** — it tightens ESI and mirrors how NDMC ranks.
3. 🔌 **Keep ESI swappable** — isolated behind one function, so the formula can be refined later without touching the rest.

> ⚠️ **Heads-up:** NDMC support has ended. That's fine — every question here was
> answered by **our own experiments**, not by waiting on NDMC. Future checks rely on
> what we control (these tests) plus, for extra confidence, local rain-gauge data.
