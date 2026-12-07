# AgriGrid — Decision Note: Delivered-Quantity Settlement (Pro-Rata Release with Dual Attestation)

**Date:** 2026-12-07
**Status:** DESIGN DECIDED by Ameer Muawiyah (Scrum Master) — **not yet built**. **Placement DECIDED 2026-12-07: this is the FINAL PHASE (Part B) of Increment 5**, built after Part A (Platform Admin portal + dispute adjudication) is verified. This is a money/settlement change: it gets the full spec treatment (SRS delta, API contracts delta, migration, dedicated test suite) exactly as Increment 4 did. It is NOT a patch.
**Dependency:** the out-of-tolerance path requires dispute adjudication + escrow unfreezing (Platform Admin, Increment 5 Part A). The dependency runs one way only — if the schedule squeezes, Part B splits into Increment 6 without breaking Part A. Compatibility seam (decided with the placement): the new quantity fields are OPTIONAL at the API level (unrecorded loaded quantity defaults to the listed figure; confirmation without a received quantity settles exactly as today), so the existing gate is never modified — the new behaviour gets its own test suite.
**Keep this note with Muse. It goes to no agent until a build is scoped.**

---

## 1. The problem (found by the owner, 2026-12-07)

AgriGrid settles escrow on the **listed quantity** and has no concept of a received quantity anywhere in the system. Confirmation releases the full holding or nothing; the only alternative is Dispute, which freezes everything.

Worked example (real figures from the owner's own testing): a farmer lists rice at the forecast figure of 3,336.61 kg @ Rs 55/kg. A buyer checks out and escrows **Rs 183,514**. The actual harvest delivers **2,000 kg**. The buyer can only:

- **Confirm** → the farmer is paid Rs 183,514 for 2,000 kg — an overpayment of **Rs 73,514** for crop that never existed; or
- **Dispute** → all funds freeze, including payment for the 2,000 kg that did arrive.

The gap runs in both directions: a farmer can over-declare at listing time just as easily as a harvest can fall short honestly. The forecast is an *estimate*; the listed quantity is a *declaration*; neither is a measured fact, yet settlement treats the declaration as fact.

## 2. Why the naive fix fails (also found by the owner)

Letting the buyer enter the received quantity at confirmation and settling pro-rata on that figure alone simply moves the exploit: a buyer who received 200 kg enters 100 kg, is refunded half, and the order completes — after which no dispute path exists and the farmer has been robbed by design. **Any rule under which one interested party's number settles money is gameable by that party.**

## 3. The decided design

**Principle:** no single party's word settles money. The settling quantity is derived from an independent witness figure and the buyer's figure *agreeing*, with adjudication — never completion — when they do not.

Four quantities are kept distinct end to end:

| Quantity | Source | Role |
|---|---|---|
| **Listed** | Farmer, at listing | What is offered and escrowed (`listed × price`) |
| **Forecast** | System model | Advisory only; never settles anything |
| **Loaded** | **Transporter, at pickup** | Independent witness figure; caps settlement |
| **Received** | Buyer, at confirmation | Buyer's attestation, checked against Loaded |

Rules:

1. **Pickup record.** When the transporter picks up, he records the loaded quantity on the delivery, with a photo of the scale/weighbridge reading as evidence. Settlement can never exceed the loaded quantity — phantom crop cannot be paid for.
2. **Confirmation with received quantity.** The buyer enters the received quantity instead of a bare confirm. The system compares Received against Loaded.
3. **Tolerance band: ±3%** (a named constant at spec time). Grain genuinely loses weight in transit (moisture, spillage); real trade contracts carry such an allowance.
   - **Within tolerance:** settled quantity = Received. Escrow releases `settled × price` to the farmer and refunds `(listed − settled) × price` to the buyer, in the same transaction. The order completes. The delivery fee is paid whole — the trip was made.
   - **Outside tolerance:** the order **does not complete**. It transitions to Disputed automatically; crop and fee holdings freeze (the Inc-4 freeze semantics); the Platform Admin adjudicates from the evidence (pickup record + photo vs the buyer's claim) and settlement follows the ruling.
4. **Consequences are structural.** A false claim leaves a permanent record in the officer-decision audit trail, and the Platform Admin may suspend an account for cause. Lying is visible and costly, not free.
5. **Completion means agreement.** An order can only reach Completed when the two figures agree within tolerance or an officer has ruled. There is no path where a disputed quantity quietly completes.

## 4. Forecast honesty (companion UI decision)

- The forecast must be displayed as a **range**, not a point estimate to two decimals ("3,336.61 kg" is false precision on a weather-dependent estimate).
- The confidence figure scores **data provenance** (how much of the input was measured vs cached/fixture), not the probability that the yield lands at the estimate — labelling must not imply otherwise.

## 5. Residual risk, stated plainly

Collusion between the transporter and one party can still game the figures. No design removes trust entirely; this one ensures cheating requires a conspiracy, produces evidence, and carries consequences (audit record, suspension). That is the same ceiling real weighbridge-based trade operates under.

## 6. Presentation line (owner-approved wording)

*"No single party's word settles money. The transporter records the loaded weight as an independent witness; settlement is automatic when the buyer's received figure agrees within a shrinkage tolerance — and any larger gap freezes the escrow for adjudication instead of completing the order."*
