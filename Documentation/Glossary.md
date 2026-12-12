# AgriGrid Project Glossary

This glossary explains important terms used in AgriGrid Increment 5. It helps new readers understand the project's settlement process, administration, escrow, delivery, and technical decisions.

**Account Suspension:** The process of temporarily disabling a user's account for a stated reason. A suspended account cannot log in, and the action is recorded in the officer-decision audit trail.

**Adjudication:** The process in which a Platform Admin reviews a dispute and makes an official decision about how it should be resolved.

**Audit Trail:** A permanent record of important platform decisions and actions, including the officer responsible, the reason, and the outcome.

**Compliance Officer:** A platform role responsible for verification and administrative operations. In Increment 5, this role is presented as the Platform Admin.

**Delivery Fee:** The fee associated with transporting an order. When a genuine delivery is completed within the allowed tolerance, the delivery fee is paid in full.

**Dispute:** A situation in which an order or delivery has a disagreement that requires platform review. In delivered-quantity settlement, a difference greater than the allowed tolerance automatically places the order in Disputed status.

**Dual Attestation:** A settlement approach that compares two independently recorded quantities: the transporter's loaded quantity and the buyer's received quantity. Neither party's figure alone determines settlement.

**Escrow:** Money held by the platform for an order until the required conditions for release or refund are met.

**Forecast:** A system-generated estimate of expected crop production. It is advisory information and is never used directly to settle money.

**Holding:** Money reserved in escrow for an order or its delivery fee. A holding can be released, refunded, settled, or frozen depending on the order's status and decision.

**Loaded Quantity:** The quantity of goods recorded by the transporter at pickup. It acts as an independent witness figure and limits how much crop quantity can be settled.

**Migration:** A controlled database change used to add or modify database structures. Increment 5 uses migrations 008 and 009 for its new administrative and delivered-quantity features.

**Officer Decision:** A permanent record of an action taken by a Platform Admin, such as adjudication, suspension, reinstatement, or account provisioning.

**Platform Admin:** The administrative operator who reviews disputes, suspends or reinstates accounts, provisions authorised officer accounts, and views audit records. The admin does not directly edit records or manually move money.

**Pro-Rata Settlement:** A settlement method in which the farmer receives payment according to the quantity that is approved for settlement, while the remaining escrow amount is refunded to the buyer.

**Provisioning:** The process of creating an authorised platform account. Increment 5 allows the Platform Admin to create compliance officer accounts.

**Received Quantity:** The quantity of goods entered by the buyer when confirming delivery. The system compares it with the loaded quantity before deciding whether settlement can proceed automatically.

**Regression Gate:** The project's automated verification process used to check that existing functionality continues to work after changes. Increment 5 adds new test suites without changing existing suites' expected results.

**Reinstatement:** The process of restoring a suspended account by making it active again and clearing its suspension details.

**Settlement:** The process of releasing the appropriate payment to the farmer and refunding any remaining escrow amount to the buyer according to the approved quantity.

**Settled Quantity:** The quantity officially accepted for payment. Within tolerance, it is the received quantity capped at the listed quantity; an officer may also determine it during adjudication.

**Tolerance Band:** The permitted difference between the loaded and received quantities. AgriGrid uses a tolerance of **±3%**. A difference within this limit allows automatic settlement; a larger difference sends the order for dispute review.

**Transporter Wallet:** The wallet associated with a transporter for recording delivery-related financial transactions. The settlement decision note does not describe its detailed operation.

**Dual-Quantity Verification:** The comparison of the transporter's loaded quantity with the buyer's received quantity to prevent either party from deciding settlement alone.

**Evidence Reference:** A text record identifying supporting evidence, such as a weighbridge slip number or note. Increment 5 records this reference with the loaded quantity; it does not introduce photo-upload infrastructure.

**Listed Quantity:** The quantity declared by the farmer when creating a listing. It determines the original escrow amount when multiplied by the price per kilogram.

**Out-of-Tolerance:** A condition in which the received quantity differs from the loaded quantity by more than 3%. The order automatically becomes Disputed, and the relevant holdings are frozen.

**Partial Escrow Settlement:** The process of dividing an escrow holding into two parts in one transaction: payment to the farmer and a refund to the buyer. The release and refund must equal the original held amount.

**Append-Only Record:** A record that can be added to the system but has no update or delete path. Increment 5 uses this approach for officer decisions.

**Increment:** A planned stage of project development that introduces a defined set of features. Increment 5 is divided into Part A (Platform Admin portal) and Part B (delivered-quantity settlement).

**Shortfall Refund:** The amount returned to the buyer when the settled quantity is less than the listed quantity. It is calculated from the difference between those quantities multiplied by the price per kilogram.