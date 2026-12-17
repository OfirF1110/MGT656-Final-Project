# Retrospective

**What went well**

- We shipped working software every sprint: the skeleton and A/B page, then contacts, the AI summary and production, then tasks and automated checks, then AI follow-ups, error tracking and automatic staging deploys.
- Small issues with clear acceptance criteria and one reviewed pull request per story kept the agents' work easy to check. Reviews caught real bugs, such as an edit that could undo a "mark done".
- Our test suite grew from 24 to 209 tests, and the checks are required before any merge to `main`.

**What we would do differently**

- Give at least two teammates access to hosting and monitoring from day one so releases can move forward when someone is away. Check hosting plan limits early, too. Our free production instance lacked the shell access needed to run the Sentry test.
- Assign owners and order the backlog at the start of every sprint, not only the last one.
- Set our own deadline one day early. Sprint 4 work bunched up on the last evening, and a few documentation changes were merged without a review.
- Add browser tests and cover the gaps we listed in `technical.md`.

**How our way of working with AI agents changed**

- At the start we accepted "done" when the agent's local tests passed. After Sprint 1, a story is Done only when a person has verified it on staging.
- Before marking an AI story done, we verify it on staging with real model calls as well as running mocked tests. For AI follow-ups, we checked that accepting a suggestion created a task and ignoring one created none.
- After Sprint 3, reviewers also ask what the tests might miss, because passing tests did not mean correct code.
- After Sprint 4, we check the live system after any infrastructure change, and we write timing and risk limits into the acceptance criteria, because agents build exactly what the issue says.
- When CI passed but Render did not deploy because its GitHub App lacked access to the repository, we saw why we needed to check which commit was actually running after an infrastructure change.
