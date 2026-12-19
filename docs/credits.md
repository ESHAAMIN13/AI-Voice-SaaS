# Weekly credits (Phase 35)

Code: `backend/apps/usage/credits.py` (all the rules), `apps/generations/resume.py`, `runner.py`.

## Plans and the week
- Free: 200 credits per week (2 minutes of audio). Pro: 500 per week (5 minutes). The numbers live in
  the `Plan` table, so an admin can change them. A new user gets Free at signup. Existing users were
  moved with `python manage.py assign_free_plan`.
- The week starts Monday 00:00 Pakistan time (UTC+5, `CREDIT_WEEK_UTC_OFFSET_HOURS`). Everyone has the same week.
- Unused credits EXPIRE. Each week a new GRANT line is added.
- Admins have no credit limit and no credit lines.

## Cost
50 credits per 30 seconds of audio, proportional and rounded up, at least 1 credit.
3 seconds = 5 credits, 120 seconds = 200 credits. Failed generations cost nothing.

## Ledger (`CreditTransaction`, lines are only added)
GRANT (weekly), RESERVE (job starts, expected cost), CHARGE (real length of the audio),
RELEASE (reservation given back), ADJUST (admin change). The balance of a week is the sum of its lines.
A database constraint allows one GRANT per user per week and one RESERVE, RELEASE and CHARGE per generation,
so repeating a step cannot book twice. Deleting a generation from History keeps its credit lines.

## Flow
1. POST /api/generations/ reserves the expected credits (`ESTIMATED_SECONDS_PER_CHAR` x characters).
2. Not enough credits: the job gets status WAITING_CREDITS (max 5 per user, not counted in the
   3 active jobs). If the plan itself is too small for one request the answer is 403.
3. Success: the real length is charged and the rest of the reservation is released.
   Failure, stuck job (`fail_stuck_generations`) or a queue that is down: everything is released.
4. Waiting jobs start by themselves (lazy resume) when the user creates a job or opens the
   dashboard or credits. There is no scheduler yet (Phase 46).

## API
- GET /api/credits/ -> plan, limit, used, reserved, available, weekly, resets_on, waiting (admin: `{unlimited: true}`)
- GET /api/dashboard/ -> `credits` has the same fields.

## Limits of this version
- The estimate (0.15 s per character) comes from ONE measurement and will be tuned later.
- Two requests at the same instant are serialised per user, but the real length can exceed the
  estimate, so the balance can end slightly negative; later jobs then wait.
- A waiting job only starts after the user visits; it does not start while nobody is online.
- There is no payment yet. A plan is changed by an admin (admin screen: Phase 36).
