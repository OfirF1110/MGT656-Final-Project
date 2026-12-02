# Sprint 3 report

**Sprint goal:** Add follow-up tasks, keep the core features and AI working on staging, and start our technical challenge items.

**What shipped:** Each through a reviewed pull request.

- Follow-up tasks ([#38](https://github.com/OfirF1110/MGT656-Final-Project/issues/38)): pull request [#44](https://github.com/OfirF1110/MGT656-Final-Project/pull/44).
- Tests and linting on every pull request, with merging blocked on failure ([#36](https://github.com/OfirF1110/MGT656-Final-Project/issues/36)): pull request [#43](https://github.com/OfirF1110/MGT656-Final-Project/pull/43).
- Technical challenge items and testing strategy in `technical.md` ([#27](https://github.com/OfirF1110/MGT656-Final-Project/issues/27)): pull request [#45](https://github.com/OfirF1110/MGT656-Final-Project/pull/45).

**What works on staging now:** [staging](https://offerchat-staging.onrender.com) and [production](https://offerchat-production.onrender.com) both run `main`.

- Contacts, the AI summary (`/summaries/`) and the new task list (`/tasks/`).
- All 181 tests and the linter run on every pull request.
- Known issue: the AI summary sometimes hits the model's output limit and shows a safe error.

**Working with our agents:** Passing tests did not mean correct code. Leo's agent wrote the task feature and all its tests passed, but Sijie's review found that an edit could undo a "mark done". We fixed it and added tests that fail on the old code. Now reviewers also ask what the tests might miss.

**Backlog changes for next sprint:** Sprint 4 holds AI suggestions that become tasks ([#41](https://github.com/OfirF1110/MGT656-Final-Project/issues/41)), error tracking ([#42](https://github.com/OfirF1110/MGT656-Final-Project/issues/42)) and automatic deploys ([#37](https://github.com/OfirF1110/MGT656-Final-Project/issues/37)).
