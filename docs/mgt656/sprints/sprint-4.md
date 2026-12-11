# Sprint 4 report

**Sprint goal:** Finish the AI follow-up feature and our technical challenge items, release them, and keep production stable for the A/B bot run.

**What shipped:** Each feature through a reviewed pull request.

- AI follow-up suggestions that become tasks ([#41](https://github.com/OfirF1110/MGT656-Final-Project/issues/41)): pull request [#55](https://github.com/OfirF1110/MGT656-Final-Project/pull/55).
- Error tracking with Sentry on staging and production ([#42](https://github.com/OfirF1110/MGT656-Final-Project/issues/42)): pull request [#56](https://github.com/OfirF1110/MGT656-Final-Project/pull/56).
- Automatic staging deploys after the tests pass, with a manual production release ([#37](https://github.com/OfirF1110/MGT656-Final-Project/issues/37)): pull request [#53](https://github.com/OfirF1110/MGT656-Final-Project/pull/53), plus test commit [#57](https://github.com/OfirF1110/MGT656-Final-Project/pull/57).
- `technical.md` updated for Sprint 4 ([#49](https://github.com/OfirF1110/MGT656-Final-Project/issues/49)): pull request [#54](https://github.com/OfirF1110/MGT656-Final-Project/pull/54).

**What works on staging now:** [staging](https://offerchat-staging.onrender.com) runs `main`. Results are recorded in release check [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50).

- Fictional meeting notes produced two follow-up suggestions. Accepting one created a task, and the ignored one did not.
- A test error reached Sentry tagged `staging`, and `/health/` returned ok.
- A merge to `main` deployed staging by itself after the tests passed, in about one minute.
- All 209 tests and the linter run on every pull request.
- [Production](https://offerchat-production.onrender.com) is released by hand outside the bot window. Its `/health/` returns ok and the A/B stats are counting. The production check is recorded in [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50).

**Working with our agents:** Green checks did not mean it deployed. The agent set up automatic staging deploys and the tests passed, but the first merge never deployed. Render's GitHub App was installed only on the course organization, not on the account that owns our repository, so Render never saw the push. No test could catch that. Installing the app fixed it, and an empty test commit ([#57](https://github.com/OfirF1110/MGT656-Final-Project/pull/57)) proved the deploy. Now we check the live system after every infrastructure change, not only the checks.

**Backlog changes:** Sprint 4 issues got owners and a priority order at the start of the sprint. New issues cover the release check ([#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50)), the A/B bot run ([#51](https://github.com/OfirF1110/MGT656-Final-Project/issues/51)) and the retrospective ([#52](https://github.com/OfirF1110/MGT656-Final-Project/issues/52)). #51 stays open until the bot run ends, and #52 moves to the final submission on Dec 18. The product stories we did not build stay in the Backlog. None were deleted.
