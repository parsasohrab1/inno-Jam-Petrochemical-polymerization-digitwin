# Invention Disclosure — JAM-DT-001

> **Confidential — trade secret of Jam Petrochemical.**
> Circulation limited to named inventors, IP counsel and R&D management.
> Do **not** distribute with the open source tree. The implementing code is held
> encrypted in `backend/app/proprietary/_vault/` (see `SECURITY_IP_ZONE.md`).

| Field | Value |
|-------|-------|
| Disclosure ID | JAM-DT-001 |
| Title | Minimum-off-spec grade-transition trajectory optimization for polyolefin reactors with prediction-interval-gated APC dispatch |
| Date of conception | 2026-08-31 (first reduction to practice: this repository) |
| Status | Trade secret — provisional patent application recommended |
| Related product | Process Digital Twin platform (SRS v1.0), units HDPE-1 / LLDPE-1 / PP-1 |

## 1. Technical field

Advanced process control and real-time optimization of continuous gas-phase and
slurry polyolefin polymerization reactors; specifically the automated management
of **product grade changes** (grade transitions), during which the reactor
inventory of polymer is off-specification and represents a direct economic loss.

## 2. Problem

During a grade change the operator (or a rule-based sequence) steps or ramps the
manipulated variables — hydrogen/monomer ratio, reactor temperature,
comonomer/monomer ratio, catalyst feed — from the old recipe to the new one.
Because a CSTR-type polymer reactor has a residence time of ~50–60 min and the
molecular-weight response lags the hydrogen change, a naive step produces a long
tail of off-spec ("wide-spec" or "transition") polymer, typically **several to
tens of tonnes per transition**.

Existing tools address this only partially:

* steady-state hybrid soft sensors predict quality but do not plan the move;
* regime-switching / clustering soft sensors *tolerate* transitions in the model
  but do not optimize them;
* academic dynamic-optimization of grade transitions uses a *purely mechanistic*
  model and open-loop trajectories, and does not gate automatic dispatch on model
  trust.

## 3. Summary of the invention

A method and system that, at the moment a grade change is requested:

1. **Anchors** the destination by a fast steady-state search over the operating
   envelope for the manipulated-variable vector that lands the destination grade
   (MI and density within tolerance).
2. **Parameterizes the transition as a per-MV trajectory**: for each manipulated
   variable a triple `(t_start, ramp_duration, u_target)`, **plus** for the
   hydrogen ratio an additional decaying Gaussian **transient pulse amplitude**
   `pulse` centred shortly after the ramp begins. The pulse deliberately
   over- or under-shoots hydrogen to accelerate the molecular-weight change and
   then relaxes to the destination value — this feed-forward pulse is the
   non-obvious step and is what removes most of the off-spec tail.
3. **Optimizes** the trajectory parameters against the objective

   ```
   J = ∫ offspec_indicator(t) · production_rate(t) dt        (tonnes off-spec)
       + w_settle · settling_time
       + penalty if destination not in-spec at end of window
       + w_move · Σ ((u_target − anchor)/envelope)²
   ```

   evaluated by rolling the plant's **hybrid mechanistic + learned-residual
   model** forward over the transition window in piecewise-constant sub-steps
   (chained initial-value problems). Search: Latin-hypercube global sampling with
   structured seeds (instant step, fast feed-forward ramp+pulse, gentle ramp),
   followed by an SLSQP local polish.
4. **Confidence gate for automatic APC dispatch.** The half-width of the 95 %
   prediction interval of the destination quality is estimated from the hybrid
   corrector's residual dispersion inflated by the trajectory's own late-window
   variability. The optimized set-point trajectory is flagged
   `auto-dispatch-to-APC` **iff** `|q_final − target| + PI_halfwidth ≤ tolerance`
   for both MI and density; otherwise it is downgraded to `advisory-only` and
   requires operator confirmation. This binds closed-loop write-back to a
   quantified model-trust criterion.
5. Emits the executable schedule (per-MV ramp table), the predicted quality
   trajectory, the estimated **off-spec tonnes saved vs. a step change**, and the
   dispatch decision with its numeric margins.

## 4. Claims (draft directions — for counsel to refine)

1. A method of controlling a continuous polyolefin polymerization reactor during
   a product grade change, comprising: parameterizing each manipulated variable
   as a start-delay / ramp-duration / target triple and the hydrogen ratio
   additionally as a transient pulse amplitude; optimizing said parameters to
   minimize an integral of off-specification production mass over a transition
   window using a hybrid first-principles-plus-learned-residual quality model;
   and applying the resulting time-varying set-points to the reactor's advanced
   process control system.
2. The method of claim 1 wherein the hydrogen transient pulse is a decaying
   function centred within the first half of the hydrogen ramp and having a sign
   equal to the sign of the required steady hydrogen change.
3. The method of claim 1 further comprising computing a prediction interval for
   the destination product quality and enabling automatic transfer of the
   optimized set-points to the advanced process control system only when the
   entire prediction interval lies within the destination grade specification
   band, and otherwise presenting the set-points as an operator advisory.
4. The method of claim 1 wherein the learned residual model is periodically
   recalibrated from laboratory (LIMS) measurements, and the transition
   trajectory is re-optimized using the updated model.
5. A system comprising a data-ingestion service, a hybrid reactor model, and an
   optimization service configured to perform the method of claims 1–4, wherein
   the optimization service is deployed as an access-controlled module whose
   source is stored encrypted at rest and loaded only upon presentation of an
   authorized key.

## 5. Advantages / evidence of unexpected results

* On the platform's synthetic HDPE/LLDPE/PP models, large transitions
  (e.g. LLDPE FT5230 → MDPE-R) show a **~35–60 % reduction in off-spec tonnage**
  vs. an idealized instantaneous set-point step, driven almost entirely by the
  hydrogen feed-forward pulse.
* The confidence gate prevents the known failure mode of RTO systems that push
  set-points to APC when the underlying model is locally untrustworthy.

## 6. Inventors & witnesses

| Role | Name | Signature | Date |
|------|------|-----------|------|
| Inventor | _(to be completed)_ | | |
| Inventor | _(to be completed)_ | | |
| Witness (understood, not an inventor) | _(to be completed)_ | | |

## 7. Bar-date / disclosure log

| Date | Event | Audience |
|------|-------|----------|
| 2026-08-31 | Reduction to practice in internal repository (encrypted module) | R&D |

_No public disclosure, offer for sale, or non-NDA third-party disclosure has
occurred. Maintain this status until counsel advises._
