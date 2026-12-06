# AgriGrid — Transporter Payments: Settled Design Decisions

**Status:** Design direction APPROVED by Ameer, 2026-12-05. This is a decision note, not a build plan.
**Placement:** the next increment AFTER Phase 4 closes Increment 3. Not a Phase 4 add-on.

## The gap
The transporter is the only actor in AgriGrid who is never paid through the system (no transporter wallet; transport payment happens entirely outside AgriGrid). By the production-ready standard (Dec 5, 2026), that is the same class of hole the missing transporter registration was.

## Decisions
1. **Buyer pays.** The delivery destination is the buyer's warehouse, the order is the buyer's purchase, and the escrow is the buyer's money. The farmer's agreed crop price is never reduced by transport costs. Model: the real-world **load board** — the shipper posts a load with a rate; carriers see the rate before accepting; first to accept takes it. AgriGrid's claim board (D-INC3 §13.2 Q1) is already this shape.
2. **Fee posted at checkout.** The buyer sets a delivery fee when checking out. It is escrowed at checkout alongside the crop money, as a separately tracked amount.
3. **Computed floor under the fee** (Ameer's objection, Dec 5: a too-low fee means no transporter claims and the crop sits idle). The system holds both GPS points (listing, buyer warehouse) and the weight, so checkout computes a minimum fee from distance × tonnage against a pinned rate card and rejects anything below it. Rate-card constants are a policy decision to pin in the increment plan (same treatment as the yield engine's crop benchmarks). The buyer may post any amount at or above the floor.
4. **Raise-only repricing.** While the job is unclaimed, the buyer may increase the fee; the difference is escrowed from the buyer's wallet at that moment. The fee may never be decreased (the posted rate must be trustworthy to a transporter mid-decision).
5. **Release on buyer confirmation** — the existing single trigger. Crop escrow releases to the farmer; the fee releases to a NEW **transporter wallet** (same internal-balance model as the other wallets; no withdrawal, as with all AgriGrid wallets).
6. **Cancel and dispute semantics mirror the crop money.** Cancel before pickup refunds both amounts. A dispute freezes both — which correctly covers the cold-chain breach case (buyer disputes a spoiled load → the transporter's fee is frozen too).
7. **A stuck job already has an exit:** an unclaimed order sits in `Escrow_Funded`, which is exactly the state where either party may cancel for a full refund (FR-ORD-011). The floor and repricing exist so that exit is rarely needed.

## Explicitly out of scope
- Bidding / negotiation between buyer and transporters.
- Farmer-paid or split transport fees.
- Transporter withdrawal / payout rails (no wallet in AgriGrid has them).
- Any change to the escrow release trigger (buyer confirmation only; D-INC3-01 stands).
