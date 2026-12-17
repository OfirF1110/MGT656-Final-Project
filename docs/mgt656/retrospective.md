# Retrospective

**What went well**

- We shipped working software every sprint: the skeleton and A/B page, then contacts, the AI summary and production, then tasks and automated checks, then AI follow-ups, error tracking and automatic staging deploys.
- Small issues with clear acceptance criteria and one pull request per story kept the agents' work easy to check. Reviews caught real bugs, such as an edit that could undo a "mark done".
- Our test suite grew from 24 to 209 tests, and the checks are required before any merge to `main`.

**What we would do differently**

- Give at least two people access to hosting and monitoring from day one. Ours sat with one person, so when that person was away nobody could release or run the production error-tracking test.
- Assign owners and order the backlog at the start of every sprint, not only the last one.
- Set our own deadline one day early. Sprint 4 work bunched up on the last evening, and a few documentation changes were merged without a review.
- Add browser tests and cover the gaps we listed in `technical.md`.

**How our way of working with AI agents changed**

- At the start we accepted "done" when the agent's local tests passed. After Sprint 1, a story is Done only when a person has verified it on staging.
- After Sprint 2, an AI story needs a few real model calls on staging before merge, because mocked tests gave us false confidence.
- After Sprint 3, reviewers also ask what the tests might miss, because passing tests did not mean correct code.
- After Sprint 4, we check the live system after any infrastructure change, and we write timing and risk limits into the acceptance criteria, because agents build exactly what the issue says.
- Overall we moved from trusting agent output to treating it as a draft that a person must verify on the real system.
