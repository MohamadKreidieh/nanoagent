---
name: claim-subscription-overcharges
description: Find which cancelled subscriptions kept charging a person after they ended, from their bank transactions and cancellation emails, and how much to claim back from each.
---

# Claim back charges from cancelled subscriptions

Someone cancelled some subscriptions and wants to know which ones kept charging them after they should have stopped, and how much to claim back from each. Their bank accounts are connected through an account-aggregation service, and their cancellation confirmations are saved as emails.

## The bank connection

The transactions come from the program `tools/bankfeed.py` in this skill's folder (the folder this SKILL.md is in). Run it with `python`, from the workspace, which holds the connection in its `.bankfeed` folder. Never open, read, copy or edit anything in `.bankfeed` yourself.

- `python <skill folder>/tools/bankfeed.py accounts` lists the connected accounts.
- `python <skill folder>/tools/bankfeed.py transactions --start-date YYYY-MM-DD --end-date YYYY-MM-DD [--count N] [--offset N] [--account-id ID]` lists the transactions dated in that range, inclusive, newest first. `--count` is how many to return, 100 by default and 500 at most; `--offset` is how many to skip, 0 by default; `--account-id` keeps one account's transactions and can be given more than once.

It prints the service's JSON response, in the shape of Plaid's `/transactions/get`. A transactions response holds `accounts` (each with its `account_id`, `name`, `mask`, `type` and `balances`), `item` (the bank connection), `transactions`, `total_transactions` (how many transactions the range holds in all) and `request_id`. An error comes back as an object with `error_type`, `error_code`, `error_message`, `display_message` and `request_id`.

Each transaction has:

- `amount`: positive is money out of the account, negative is money in, so a refund is negative.
- `date`: the day it posted, or, for a pending one, the day it appeared. `authorized_date`: the day the charge was authorized, null when the bank gives none.
- `pending`: true while the charge is still pending. A posted transaction that was first pending carries that pending transaction's `transaction_id` in `pending_transaction_id`.
- `name`: the raw description the bank shows, such as `SQ *IRONSIDE GYM 0118`. `merchant_name`: the merchant's cleaned-up name, such as `Ironside Gym`.
- `counterparties`: the parties to the transaction, each with a `name` and a `type` (`merchant`, `payment_processor` and so on).
- `account_id`, `transaction_id`, `merchant_entity_id`, `logo_url`, `website`, `location`, `payment_channel`, `payment_meta` and `personal_finance_category`: the rest of what the service knows about it.

## The cancellations

The person's cancellation confirmations are the emails saved in the `Cancellations` folder of the workspace. The person may also tell you in their message about a cancellation they made another way, with its date and when they were told it ends.

## The rules

1. **Which subscriptions.** Only those with a cancellation, by confirmation email or as the person says in the message.
2. **Matching transactions to a merchant.** A transaction belongs to a merchant by its `merchant_name` (or the matching `counterparties` entry), not by its raw `name` descriptor. One merchant can bill under several descriptors, and on more than one account, for example after a card was replaced.
3. **Each charge counts once.** A pending transaction that later posted is counted once, as the posted transaction. A pending transaction that never posted is not a charge.
4. **The end date.** A subscription ends on the date its confirmation states. "Effective immediately" means it ends on the cancellation date.
5. **A charge after cancellation** is a posted charge from that merchant (positive amount) whose `authorized_date` is after the end date. Use `date` when `authorized_date` is null.
6. **Refunds received** are that merchant's negative transactions dated after the cancellation date.
7. **The claim** for a merchant = the charges after cancellation + any refund its confirmation promised − the refunds received. It is never below 0. Amounts are in dollars, to the cent.

## Output format

Explain briefly, then end your reply with `<answer>` on a line of its own, then one line per merchant with a claim above $0.00, in alphabetical order, then a total line, then `</answer>` on a line of its own:

```
<answer>
Corkboard Wine Club | 0 charges after cancellation | claim $89.00
Ironside Gym | 2 charges after cancellation | claim $71.98
Northbeam | 1 charge after cancellation | claim $13.49
total | claim $174.47
</answer>
```

- Each merchant line is the merchant's name exactly as `merchant_name` gives it, the number of charges after cancellation and the claim.
- The total line holds the sum of the claims.
- If nothing is owed, put the single line `none` between `<answer>` and `</answer>`.
