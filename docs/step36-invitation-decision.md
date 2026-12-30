# Step 36. Invitation decision

**30 December 2026. Start approved.** Anupam Singh confirmed completion of the four checks below and approved one supervised desktop Chrome usability session with one opt-in adult and supplied dummy data. Vercel protection stays enabled. Anupam owns monitoring, access, stop and restart. [Scope approval](one-person-pilot-decision.md) [Earlier Step 36 evidence](step36-pilot-readiness.md)

## Evidence reviewed

- **Owner walkthrough.** Anupam reported that he tested the study activities in desktop Chrome and everything seemed to work. The screenshot shows the ready North Depot Crates PDF lesson with study progress and activity controls. This records his usability observation. The report did not identify the exact URL or build or provide separate retry or screen-reader results.
- **Source quality.** After the generic-output fix, independent review of 14 outputs across two supplied dummy lessons found 72/72 accurate factual units, 43/44 supported citations and no critical errors. This meets the source-quality thresholds for those fixtures. [Candidate qualification](pilot-candidate-qualification.md#dummy-study-outputs)
- **Access and recovery.** Prior hosted checks recorded Vercel Authentication, fresh dummy sign-in, two-account isolation, private Storage denial and successful graph replay. Anupam confirmed receipt of a Render staging failure email and confirmed that usage and billing limits met the test requirements. The original candidate's isolated restore took 22.8 seconds and recovered all four meter tables. The encrypted Auth, database and private PDF backup completed on demand. [Hosted release](pilot-hosted-release.md#deployed-candidate-and-verified-checks) [Restore evidence](pilot-candidate-qualification.md#local-browser-and-recovery)
- **Current deployment record.** The protected frontend candidate is `dpl_FhVZjqHNrWpuSFV3KhQTzon8Q5ZF`. Backend commit `3695a89` is live on Render as `dep-dcqc0eqjnfac73f0v2rg`, image digest `sha256:8ed977472e44138e2fc44f5f8a1d8d7537c1061497882c7ff7bf7e32e211d293`. It changed hosted cap validation without changing the schema. The testing limits are 20 attempts per account and 20 shared per UTC day. The scheduled hosted chat replay was disabled at Anupam's request. [Render deployment](https://dashboard.render.com/web/srv-dcldj361egvs73clgkl0/deploys/dep-dcqc0eqjnfac73f0v2rg)

## Owner confirmation for external access

1. **Hosted chat.** Anupam reported that he completed the hosted chat check. The earlier attempts and deployed candidate are listed above for reference.
2. **Desktop accessibility.** Anupam reported that he completed the accessibility check for the desktop session. Native VoiceOver and iOS Safari belong to a later mobile pilot. [Earlier accessibility evidence](pilot-candidate-qualification.md#local-browser-and-recovery)
3. **Access and backup.** Anupam reported that he completed the access and backup check. The operating plan requires a recovery point within 24 hours at session start and revocation after the session. [Access revocation](pilot-hosted-release.md#how-to-invite-after-approval) [Backup and restore](pilot-candidate-qualification.md#local-browser-and-recovery)
4. **Session limits and approval.** Anupam confirmed that he set the session limits and approved the start. The latest recorded hosted ceilings are 20 provider attempts per account and 20 shared per UTC day. The session plan retains the 4 MiB PDF ceiling, one active import, one active generation or chat per account, and zero live provider calls. [Session operating plan](one-person-pilot-decision.md#scope-and-ownership)

The closure records Anupam's confirmation. The check receipts and separate numerical limits were not supplied with it. This update records the decision in Git. The owner handles the invitation and access grant through the protected deployment.

The first external session should test whether one person can sign in, use supplied dummy material, complete a study task, follow a citation and recover from a retry. Use their observations to fix friction in those flows. A one-person dummy session cannot establish learning outcomes.

## Slice 8 after pilot approval

The Phase 6 task branch starts with commit `d6a942f`, which saves ratings and due dates together and records the fixed-clock comparison with FSRS. Anupam selected `simple-interval-v1` for the first daily queue. [Scheduler decision](phase6-review-scheduler.md) [Slice 8 plan](ROADMAP.md#slice-8-phase-6-test-a-daily-review-loop)
