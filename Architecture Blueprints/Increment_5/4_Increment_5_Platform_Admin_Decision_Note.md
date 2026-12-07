# AgriGrid — Decision Note: The Compliance Officer Is the Platform Admin

**Decision:** The `compliance_officer` role is defined and portrayed as the **Platform Admin** — the account of the people who operate AgriGrid ("us"), not a market participant and not an external regulator.
**Status:** Decided by Ameer Muawiyah, Scrum Master — 2026-12-06.
**Companion decision:** Subsidies removed from the project definition (decision note, 2026-12-06). After that removal, the role's remaining work — verification, arbitration, audit, suspension — is platform operations, and this note names it as such.

---

## 1. Portrayal, not a code rename
The role key `compliance_officer` stays exactly as it is in the schema, JWT claims, tests, endpoints, and routes — renaming it in code buys nothing and risks plenty. What changes is the presentation layer:
- The console presents as the **Admin Console**.
- Documents written from now on, and the project presentation, refer to the role as the **Platform Admin**. "Compliance Officer" survives, if at all, as the formal title of the function.
- The seed account (`compliance_officer` / `CompliancePass1`) is the **bootstrap** operator account created at install.

## 2. What the Platform Admin is
The operator's desk for running the platform — monitoring the whole system and standing behind every trust decision in it:
- **Monitoring / audit:** master read-only access over the whole platform (audit logs, escrow ledger, order and delivery records). He can replay any transaction end to end.
- **One verification desk:** every credentialing decision goes through the admin. Transporter verification is the first queue (built, Increment 3). Agronomist credentialing joins the same desk in Increment 4 — the Increment 1 SRS already defines the agronomist as requiring "manual admin credentialing" — on the same pattern: application, recorded decision, recorded method.
- **Dispute adjudication:** ruling on disputed orders; the ruling triggers release or refund through the existing escrow service (Increment 4; seams built in Increment 2).
- **Suspension for cause:** any account — transporter, farmer, or buyer — may be suspended with a recorded reason. Suspension blocks the account's operative actions (for a transporter: new claims; in-flight deliveries finish). This generalises the transporter-suspension addition from the 2026-12-05 assessment.
- **Provisioning of privileged roles:** admin and agronomist accounts are created only by the operator. There is no self-registration path for them — registration must reject both roles (a code fix for the currently open registration route is specced separately).

## 3. What the Platform Admin is NOT — the limits survive the rename
He is an **operations admin, not a superuser**:
- **No money button.** He never moves funds himself. His decisions trigger the system's existing machinery (escrow release/refund with named triggers), exactly as buyer confirmation does today.
- **No record editing.** Audit access is read-only; he cannot alter or delete the records he oversees.
- **Accountable himself.** Every admin decision — approvals, rejections, rulings, suspensions — is a permanent record of who decided, when, and why. Each operator therefore holds a **personal named account** with this role; the shared seed login is bootstrap only, so a decision always names a person.
- **No routine user support.** Password resets and similar support tasks are out of scope for the admin desk; self-service recovery remains the defined path (deferred to Increment 4 in Increment 2 planning).

## 4. Governing principle (unchanged)
**The admin judges and records; the system moves the money; every judgment leaves a permanent record.**

## 5. Effect on other documents
No historical document is edited. Increment 4 planning is written against this note and the subsidy-removal note: the role it plans for is the Platform Admin with the responsibility set defined there (verification desk, dispute adjudication, read-only audit, suspension, decision records).

---

*Ratified: Ameer Muawiyah, Scrum Master — decided in chat, 2026-12-06.*
