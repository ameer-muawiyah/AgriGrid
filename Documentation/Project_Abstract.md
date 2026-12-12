# AgriGrid — Project Abstract

AgriGrid is a smart agriculture platform built to make crop trading safer and fairer for everyone involved. In ordinary crop sales, a farmer can deliver produce and then wait, uncertain, for payment, while a buyer who pays in advance has no guarantee of receiving the agreed quantity or quality. AgriGrid solves this trust problem by connecting farmers, buyers, and transporters in one system where money is protected at every step. Farmers list their crops, buyers purchase them with payment held safely in escrow, and transporters deliver the produce. The escrow money is released only when delivery is confirmed, and the delivery fee is held separately so it can be settled independently. AgriGrid also records the quantity loaded by the transporter and the quantity received by the buyer: if the two agree within a ±3% tolerance, payment settles automatically in proportion to what was delivered, and if they differ by more, both holdings freeze and the order becomes a dispute. A Platform Admin supervises the system, adjudicates disputes, manages accounts, and every decision is kept as a permanent record, so no single person's word ever moves the money alone.

## Key achievements

- Five completed increments, growing the system step by step to a final schema of 18 tables with 201 requirements.
- Escrow-based payments: crop money and delivery fee are held separately and released only on confirmed delivery or an officer's adjudication.
- Delivered-quantity settlement: loaded and received quantities are compared within a ±3% tolerance, with pro-rata payment inside tolerance and an automatic dispute outside it.
- Platform Admin operations: dispute adjudication, account suspension and reinstatement, officer provisioning, and a read-only audit, with every decision recorded permanently.
- 180 automated tests passing across 15 suites, proving the whole system works end to end.

Future work will add the planned agronomist role in a later increment, bringing expert agricultural advice into the platform.
