# Step 31. Phase 5 staging qualification

**Roadmap position.** Slice 7, Phase 5, simplify the application and qualify a pilot. The tested application revision is `e6c3171149207e37455f74616dd8ca52795ad102` on `feat/phase-5-integration-polish`. [Roadmap](ROADMAP.md#slice-7-phase-5-simplify-the-application-and-qualify-a-pilot)

The rollout targeted only `pocketprofessor-staging`. Supabase recorded additive migrations `20261229160000` and `20261229170000`. The library RPC runs with caller privileges and grants execution to authenticated accounts. The before and after meter checksums matched. Render served the pinned private image `sha256:b208cc6c9b2a15020f53b522a2c1db6f7fc36c95376d0fe2fde97c6755ffbcb3` in deployment `dep-dcpv9at6e07s73f48pj0`. The frontend candidate is `dpl_36TPL9gJ4CvxhjnwiZqpC8xxRtnU`. [Staging backend](https://pocketprofessor-staging-api.onrender.com) [Protected frontend candidate](https://pocketprofessor-staging-qrv5kewrj.vercel.app)

This qualification reuses the hosted PDF, flashcard, quiz, chat and saved-progress evidence from Step 21, the source links and cross-account denial from Step 23, and the managed synthetic Auth, database and Storage restore from Step 24. Step 27 independently rechecked the saved graph's source quality. Step 30 supplied the larger offline pagination baseline and cache tests. [Study browser flow](step21-22-verification.md) [Source-linked features](step23-private-release.md) [Managed restore](step24-pilot-decision.md#managed-staging-restore) [Independent source review](step27-pilot-qualification.md#independent-source-review) [Pagination proof](step30-library-pagination.md)

## Candidate checks on protected Vercel

- Keyboard input signed in and searched 25 temporary lesson summaries. At 390 × 690 pixels an emulated touch opened page 2, which showed the remaining matching lesson.
- A second synthetic account saw an empty Library. Its authenticated API reads for the first account's graph and source passage returned 404. Signing out removed the first account's graph from the browser.
- Blocking the saved graph request produced a retry action. Restoring connectivity recovered the same saved graph, and a fresh document reopened it. The API matched the retained version `5` payload and its source passage after backend replacement. The browser issued no study-generation requests.

Cleanup removed the temporary summaries and the second test account, revoked the temporary Vercel automation credential, and kept the retained lessons. All 62 prior work, daily usage and PDF batch records matched their before checksums. The new spend reservation table remained empty. Earlier attempts stopped at credential setup and touch emulation. The corrected run used a 32-character credential and explicit touch events, with the same meter baseline. [Hosted trial receipt](../.proof/step31-browser-result.json) [Migration readback](../.proof/step31-migration.json)

The candidate passed this staging qualification and now serves the canonical staging alias. After promotion, all eight anonymous app and API probes across the checked origins still challenged for Vercel authentication. The invitation pilot remains on hold. [Protected staging](https://pocketprofessor-staging.vercel.app) [Promotion readback](../.proof/step31-vercel-readback.json)

## Next

32. **Review pilot readiness.** Agree on the eligible provider, adult cohort, data retention and recovery targets. Confirm monitoring and stop owners, capacity limits, and which exact-candidate spending and source-quality checks remain open. Ask for a separate invitation decision when those gates are satisfied. [Pilot decision](step29-final-pilot-decision.md)

Slice 8, Phase 6, is the proposed spaced-review loop. The roadmap places it after pilot approval. [Slice 8](ROADMAP.md#slice-8-phase-6-test-a-daily-review-loop)
