# How We Test AgriGrid

## Introduction

AgriGrid uses an automated testing process to check that the application works correctly and that important data is protected.

The testing process uses a test gate that runs multiple test suites, checks the results, and verifies that testing has not changed the original live database.

This document explains how the testing gate works and what the admin portal tests check.

## The Gate: How Testing Works

The testing gate is controlled by `run_gate.py`.

It performs the following steps:

### Step 1: Check the Live Database

The gate first checks that the live database exists. It also checks the required application and testing ports:

- Port 5000
- Test ports 5001–5006

This helps identify problems before the test suites begin.

### Step 2: Record the Original Database Information

Before running tests, the gate records information about the live database.

It checks:

- Database file size.
- Database modification time.
- SHA-256 file hash.
- Record counts in the `users`, `listings`, and `orders` tables.

These details are saved so they can be compared after testing.

### Step 3: Create a Temporary Database Copy

The gate creates a backup copy of the live SQLite database in a temporary directory.

This is important because tests should not directly modify the original live database.

The test suites use the temporary database copy instead.

### Step 4: Set the Test Database Path

The gate uses the `AGRIGRID_DB_PATH` environment variable to tell test processes which database to use.

This directs the test suites to the temporary database rather than the original live database.

### Step 5: Run the Test Suites

The gate runs the 15 expected test suites sequentially.

Each suite checks a particular part of the application.

The gate collects the results and checks whether the expected tests have passed.

### Step 6: Compare the Original Database

After the tests finish, the gate checks the original live database again.

It compares:

- SHA-256 hash.
- File size.
- Modification time.
- Record counts in the `users`, `listings`, and `orders` tables.

If these details remain unchanged, it provides evidence that the tests did not modify the original live database.

### Step 7: Clean Up and Report Results

The gate removes its temporary testing directory and reports the testing results.

It also checks database integrity and reports whether the expected tests passed.

## Why Testing Uses a Database Copy

Testing a real application can involve creating, updating, or deleting records.

If tests run directly on the live database, they could accidentally change important user or application information.

AgriGrid avoids this risk by creating a temporary copy of the database for testing.

The test suites use this copy through `AGRIGRID_DB_PATH`.

The original database is checked before and after testing to make sure its important properties have not changed.

This approach helps protect real application data while allowing tests to perform their work.

## What Does 180/180 Mean?

The testing gate expects 15 test suites containing a total of 180 tests.

When the result is **180/180**, it means:

- All 180 expected tests passed.
- All 15 expected test suites completed successfully.
- No expected test was reported as failed.

This is a positive testing result because all expected checks passed.

However, 180/180 does not guarantee that the application has no possible defects. It means that the tests included in the gate passed successfully.

## Admin Portal Testing: All 12 Test Cases

The file `test_admin_portal.py` contains 12 admin-related test cases.

The following explanations describe what each test checks in plain English.

### TC-ADM-01: Role-Based Access Control and Authentication Guards

Checks that admin portal pages and operations are protected by authentication and role-based access rules.

Only users with the appropriate permissions should be allowed to access protected admin functions.

### TC-ADM-02: Dispute Listing and Filtering

Checks that administrators can view disputes and filter the dispute records correctly.

This helps administrators find the disputes they need to review.

### TC-ADM-03: Release Adjudication

Checks that an administrator can make a valid decision to release funds during dispute resolution.

### TC-ADM-04: Refund Adjudication

Checks that an administrator can make a valid decision to refund funds during dispute resolution.

### TC-ADM-05: Reject Non-Disputed or Missing Records

Checks that the system rejects release or refund decisions when the relevant record does not exist or is not in a disputed state.

This prevents decisions from being applied to invalid records.

### TC-ADM-06: Invalid Outcome and Reason Validation

Checks that the system rejects invalid decision outcomes or missing and invalid reasons.

This helps ensure that administrative decisions contain valid information.

### TC-ADM-07: Suspend User and Block Login

Checks that an administrator can suspend a user and that the suspended user is prevented from logging in.

### TC-ADM-08: Prevent Self or Peer Officer Suspension

Checks that a compliance officer cannot suspend their own account or another