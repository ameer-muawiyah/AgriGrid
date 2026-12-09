# AgriGrid

A smart agriculture marketplace that connects farmers, buyers, and transporters — with escrow-protected payments, verified logistics, cold-chain monitoring, and platform oversight built in from the start.

![Tests](https://img.shields.io/badge/tests-180%2F180%20passing-brightgreen)
![Flask](https://img.shields.io/badge/Flask-3.0.3-black)
![Database](https://img.shields.io/badge/database-SQLite-blue)
![Status](https://img.shields.io/badge/status-Increments%201--5%20complete-success)

---

## Overview

Farmers typically sell through chains of middlemen, carry the risk of non-payment, and have no visibility once a crop leaves the farm. AgriGrid replaces that chain with a single platform where a farmer lists a crop, a buyer funds the purchase into escrow, a verified transporter delivers it, and the money settles only when the delivery is confirmed — with a platform administrator able to verify participants, adjudicate disputes, and audit every decision.

AgriGrid was designed and built incrementally — five increments, each designed for integration with the ones before it — as a third-semester Software Engineering project at the University of Engineering and Technology, Peshawar. The current baseline covers **201 requirements (178 functional, 23 non-functional)**, a database schema of **18 tables across 9 versioned migrations**, and a regression gate of **180 automated tests, all passing**.

## Key Features

**Marketplace**
- Farmer crop listings with GPS location, pricing, and quantity
- Marketplace browsing and filtering for buyers; buyer warehouse profiles with a map-based location picker

**Escrow-protected orders**
- The buyer's payment is held in escrow and released to the farmer only on the buyer's confirmation — never automatically
- Every holding carries a complete, auditable trail of releases, refunds, and freezes

**Delivered-quantity settlement**
- The transporter records the loaded quantity at pickup, backed by an evidence reference (e.g. a weighbridge slip number)
- The buyer confirms the received quantity; within a ±3% tolerance, settlement is pro-rata — the farmer is paid for what arrived, the shortfall is refunded automatically, and the delivery fee is paid in full
- Beyond tolerance, the order cannot complete: it moves to dispute automatically and both holdings freeze for adjudication

**Logistics and cold chain**
- Transporter job board with claim, pickup, and delivery flow; only verified transporters can claim jobs
- Delivery detail shows both the farm pickup location and the destination warehouse on a map
- Temperature telemetry during transit, with every reading labelled by its data source

**Transporter payments**
- Delivery fee quoted from distance and weight (Rs 30 per tonne-kilometre, Rs 2,500 minimum), escrowed separately from the crop payment
- On completion the settlement splits: crop escrow to the farmer, delivery fee to the transporter's wallet

**Platform administration**
- A dedicated console for the platform administrator, one page per job: transporter verification, dispute adjudication, account suspension and privileged-account provisioning, and a read-only audit of orders, holdings, and decisions
- Every administrative decision is written to an append-only ledger naming the officer who made it

**AI forecast explanations (optional)**
- Yield forecasts are explained in plain language by a local language model (Ollama), streamed to the interface
- A numeric guard verifies every figure in the explanation against the real forecast before it is shown
- Entirely optional and fully local — the platform runs identically without it

**Security**
- bcrypt password hashing and JWT session tokens
- Role checks enforced server-side on every route; privileged roles cannot be self-registered

## Order Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Escrow_Funded
    Escrow_Funded --> In_Transit: Pickup
    In_Transit --> Delivered: Delivery
    Delivered --> Completed: Buyer confirms receipt
    Escrow_Funded --> Cancelled: Cancellation
    Escrow_Funded --> Disputed: Dispute raised
    Delivered --> Disputed: Dispute or quantity mismatch
    Disputed --> Completed: Adjudication - release or settle
    Disputed --> Cancelled: Adjudication - refund
```

## Architecture

AgriGrid is a modular monolith with a strict layered design:

- **Routes** (Flask blueprints) validate input and enforce role access
- **Services** hold all business rules — escrow, settlement, fees, adjudication — and are the only layer allowed to move money
- **SQLite database** accessed through versioned, checksummed migrations that are immutable once applied

The frontend is dependency-free HTML, CSS, and vanilla JavaScript — one page per user job, one script per page.

| Layer | Technology |
|---|---|
| Backend | Python, Flask 3.0.3 |
| Authentication | JWT (HS256), bcrypt |
| Database | SQLite — schema v9, 18 tables, 9 migrations |
| Frontend | HTML / CSS / vanilla JavaScript, Leaflet maps |
| AI (optional) | Ollama with a local model, server-side streaming |
| Testing | Custom regression gate (`run_gate.py`) + GitHub Actions CI |

## Project Structure

```
AgriGrid/
├── launch_agrigrid.py          # One-command launcher (database, servers, optional AI)
├── start-agri-grid.bat         # Windows launcher
├── start-agri-grid.sh          # Linux / macOS launcher
├── backend/
│   ├── app.py                  # Application factory and blueprint registration
│   ├── auth.py                 # Registration, login, JWT, password hashing
│   ├── crops.py / marketplace.py / orders.py
│   ├── logistics.py / telemetry.py / wallet.py / yield.py / ai.py
│   ├── compliance.py / admin.py        # Verification and Platform Admin routes
│   ├── services/               # Business logic (escrow, orders, payments, admin, ...)
│   ├── database/
│   │   ├── init_db.py          # Schema and seed data
│   │   └── migrations/         # 001-009, checksummed and immutable once applied
│   ├── test_*.py               # 15 test suites, 180 tests
│   └── run_gate.py             # The regression gate - the only way the suites are run
├── frontend/                   # One HTML page per job, matching script per page
├── Documentation/              # SRS addenda, API contracts, project documents
└── Architecture Blueprints/    # Master plans, sequence diagrams, integration reports
```

## Getting Started

**Prerequisites:** Python 3.10 or newer. Ollama is optional and only needed for the AI forecast explanations.

```bash
git clone https://github.com/ameer-muawiyah/AgriGrid.git
cd AgriGrid
pip install -r backend/requirements.txt
```

**Run the platform** — the launcher initialises the database, applies migrations, starts the API (port 5000) and the frontend (port 5500), and enables the AI explainer automatically if Ollama is available:

- Windows: double-click `start-agri-grid.bat`
- Linux / macOS: `./start-agri-grid.sh`
- Any platform: `python launch_agrigrid.py`

Then open **http://127.0.0.1:5500** in a browser.

**Seed demo accounts** (passwords are defined in `backend/database/init_db.py`):

| Role | Username |
|---|---|
| Farmer | `tahir_farmer` |
| Buyer | `sara_buyer` |
| Transporter | `ali_transporter` |
| Platform Admin | `compliance_officer` |

## Testing

The full regression gate runs all 15 suites (180 tests) against an isolated copy of the database, so a test run can never touch live data:

```bash
python backend/run_gate.py
```

The gate must report **180/180** before any change is merged. GitHub Actions runs the same gate on every pull request and every push to `main`. Suites cover authentication, crops and marketplace, escrow and orders, logistics and cold chain, transporter verification and payments, platform administration, delivered-quantity settlement, the AI explainer, and the frontend contract.

## Documentation

- `Documentation/` — software requirements specifications, API contracts, and the project documents
- `Architecture Blueprints/` — per-increment master plans, sequence diagrams, and integration reports (Increments 1–5)

## Project Status and Roadmap

**Complete:** Increments 1–5 — foundation and marketplace, escrow orders, logistics and cold chain, transporter payments, and the Platform Admin portal with delivered-quantity settlement. Regression gate: **180/180**.

**Planned (Increment 6):**
- Agronomist advisory role — platform-provisioned and credential-verified (the registration seam for it already exists)
- OTP-based transporter verification, replacing officer review through the seam designed in Increment 3
- Self-service password recovery

## Team

Department of Computer Science, UET Peshawar — BSc Computer Science, 3rd Semester, Software Engineering.

| Name | Role |
|---|---|
| Ameer Muawiyah | Scrum Master + Core Backend Engineer |
| Hasnain Hamza | Lead Data Architect |
| Bareera Noor | Database Administrator |
| Manahil Sohail | Requirements Engineer |
| Muhammad Hashir | QA & DevOps Engineer |
| Manahil Zardad | UI/UX Designer (Frontend) |
| Iqra Fayaz | Software Architect and API Designer |
