# AgriGrid User Guide

## Introduction

AgriGrid is a web app for buying and selling crops. Farmers list crops for sale, and buyers buy them. The payment is held safely in "escrow" (a protected holding place) until delivery is confirmed. Transporters deliver the crops, and a Platform Admin supervises the platform.

This guide is for farmers and buyers.

---

## For Farmers

### How to sign in

1. Open the AgriGrid sign-in page.
2. Make sure the **Sign In** tab is selected.
3. Type your **Username**.
4. Type your **Password**. You can press the eye icon to see what you typed.
5. Press **Sign In to AgriGrid**.

**New to AgriGrid?** Open the **Register** tab and choose **Farmer** as the account type. Enter your farm name, a username and a password. The username needs 3 to 50 characters. The password needs at least 8 characters, with a capital letter, a small letter and a number.

**Forgot your password?** You cannot reset it yourself yet. Contact the platform operator for help.

### What you can see in your orders

Your orders page shows the orders buyers have placed with you. For each order you can see:

- The order number and the buyer's name.
- The crop, its batch and the quantity.
- The price per kg, the total and the delivery fee (if one is posted).
- The delivery address and the transporter's name (if there is one).
- The highest temperature allowed for the crop.
- The order status and dates.

You can also see your wallet balance.

To show only some orders, press a filter: **All**, **Escrow Funded**, **In Transit**, **Delivered**, **Completed**, **Cancelled** or **Disputed**. If you have many orders, use the next and previous buttons to move between pages.

### What the order statuses mean

| Status | What it means |
|---|---|
| **Awaiting Transporter** | The buyer's money is in escrow. No transporter has taken the job yet. |
| **Transporter Assigned** | A transporter has the job. The crop is not yet on its way. |
| **Picked Up** | The transporter has collected the crop. |
| **In Transit** | The crop is on its way. |
| **Delivered** | The crop has arrived. The order is not yet completed. |
| **Completed** | The order is finished. |
| **Cancelled** | The order was stopped. |
| **Disputed** | A problem was reported. The order is on hold. |

The **Escrow Funded** filter covers orders that are awaiting a transporter or have one assigned.

A **Temp Breach** label means the temperature went above the allowed limit.

You may also see **Received** and **Settled** amounts under the quantity.

### How to cancel an order

You can cancel only while the order is **Awaiting Transporter** or **Transporter Assigned**.

1. Find the order.
2. Press **Cancel**.
3. Read the message.
4. Press **Cancel Order** to confirm.

The buyer's escrow money is refunded. The crop goes back into your listing.

### How to raise a dispute

You can raise a dispute when the order is **Picked Up**, **In Transit** or **Delivered**.

1. Find the order.
2. Press **Dispute**.
3. Write the reason for the problem.
4. Press **Submit Dispute**.

The escrow money is then frozen.

### How to sign out

Press the logout button when you finish.

---

## For Buyers

### How to sign in

1. Open the AgriGrid sign-in page.
2. Make sure the **Sign In** tab is selected.
3. Type your **Username**.
4. Type your **Password**. You can press the eye icon to see what you typed.
5. Press **Sign In to AgriGrid**.

**New to AgriGrid?** Open the **Register** tab and choose **Buyer** as the account type. Enter your company name, phone number and warehouse address. Then choose a username (3 to 50 characters) and a password (at least 8 characters, with a capital letter, a small letter and a number). You can also mark your warehouse on the map. This is optional.

**Forgot your password?** You cannot reset it yourself yet. Contact the platform operator for help.

### What you can see in your orders

Your orders page shows each order's crop, farm, quantity, price, total, delivery fee, delivery address, transporter, temperature limit, status and dates. You can also see your wallet balance.

The statuses mean the same as in the table in the farmer section. You can use the same filters to find orders.

### How to confirm delivery

Do this only when you are happy with what arrived.

1. Find an order marked **Delivered**.
2. Check the crop you received.
3. Press **Confirm**.
4. Read the message. Watch for any temperature warning.
5. If you see a box for the received quantity, you may enter how many kg you got. You can also leave it empty.
6. Press **Confirm** again.

Confirming releases the money from escrow to the farmer. If the order has a delivery fee, it goes to the transporter.

Sometimes the order may be placed in dispute for review instead. A message will tell you.

### If something is wrong: raising a dispute

A dispute tells the platform there is a problem. It freezes the escrow money.

**If something arrives wrong, do not press Confirm. Press Dispute.**

1. Find the order.
2. Press **Dispute**.
3. Read the message.
4. Press **Submit Dispute**.

You can dispute an order when it is **Awaiting Transporter**, **Transporter Assigned** or **Delivered**. The button is not available to buyers while the crop is **Picked Up** or **In Transit**.

### How to cancel an order

You can cancel only while the order is **Awaiting Transporter** or **Transporter Assigned**.

1. Press **Cancel** next to the order.
2. Press **Cancel Order** to confirm.

Your escrow money is refunded to your wallet.

### How to raise the delivery fee

You can do this before a transporter takes the job.

1. Press **Raise Fee** next to the order.
2. Enter the new, higher delivery fee.
3. Press **Update Fee**.

### How to sign out

Press the logout button when you finish.

