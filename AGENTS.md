# URS AI REPORT SYSTEM — persistent working instructions

Read docs/HANDOFF.md and docs/checklist.md before continuing work.

## Persistent user requirement: change the UI with the feature

- Whenever a feature changes, update its actual user-facing UI in the same change: input fields, button names, hints, visibility, enabled/disabled states, progress counts, saved-result links and next-step behavior. Backend-only changes or a usage explanation are not completion.
- Keep the normal path simple. For URS review, keep the original evidence/current sentence visible, let the employee enter a correction and press “수정 저장” once, or choose “수정 불필요” once. Do not reintroduce mandatory preview/save stages, source-check checkboxes or reason-entry chores without an explicit new user requirement. Never fabricate source-check evidence or mark employee actions as AI PASS.
- Do not hide essential editing behind disclosures. Keep technical/system details optional; use readable text and paragraph spacing. Test the real logged-in button path through saving, reopening, remaining-item counts and next-step activation with mocks before reporting completion. Preserve original reports and review history.
- Distinguish repository/GitHub changes, test-environment behavior and verified production deployment. If production cannot be accessed, say it is unverified and do not claim the user’s current screen has changed.
- Exact user instruction (2026-12-02): “기능이 바뀌면 그에맞게 ui도 수정”. Carry this requirement forward in future work and handoffs.

- Complete the authorized implementation and matching UI before testing. Use the two-pass policy below instead of repeatedly testing each development stage. Do not stop after a plan or a dependency install.
- API secret binding/live authentication/billing setup is explicitly deferred. Do not repeat key checks, source changes, personal/shared toggles, screenshots or key-entry requests. The user has already saved the key. Earlier advice inferred causes without sufficient evidence; do not repeat it.
- Do not ask the user for decisions already authorized or infer that missing live API validation passes. Keep live AI/customer acceptance BLOCKED/UNVERIFIED while independent development proceeds.
- Sentence-level technical meaning has priority. Correct words/numbers alone do not certify a correct engineering statement. Preserve negation, conditions, obligations, process order, entity relationships, quantities, units and product codes.
- Reference-backed terminology is contextual reference data, not model weight training. Do not label unreviewed candidate sources as official approved terms. Keep final evaluation documents separate from development examples.
- Use existing /workspace/urs-ai-report. Do not create worktrees unless requested. Do not modify /workspace/guion-vivo.
- Never expose secrets, process environments or credential files. Exclude .env, .runtime, .venv and credentials from packages. .env.example must remain blank.
- Tests use temporary databases and explicit fixture-only AI providers. Never qualify a real model or approve a real customer document using synthetic results.
- Testing policy (latest user instruction): implement the complete feature and UI first, then use two passes: one integrated check of the actual main flow and relevant regressions, fix identified issues, and one final confirmation. Choose checks appropriate to the change; do not repeat the entire suite at each stage or for small edits. Reuse unchanged verified results. If the final pass fails, report the remaining failure and do not claim completion or silently start another full testing cycle. Inspect every executed exit code and relevant source/evidence hashes; distinguish fixture-only, unrun and real API outcomes. Paid calls remain separately authorized.
- Update docs/checklist.md, docs/HANDOFF.md, docs/validation-report.md and the safe source archive when a milestone completes. Give concise progress and final evidence; do not claim every PDF or 99% accuracy without real evaluation.

- Keep docs/PROGRESS.md as the readable user-facing checklist (completed/pending/API-deferred tables), with docs/checklist.md as detail. Present a compact status table in milestone replies. The app checklist must reflect server results, never user-toggled completion or an invented accuracy percentage.

- Before new implementation, review the whole checklist and current evidence hashes, and report the complete/pending/API-deferred overview to the user first. Backup files contain private customer data/authentication hashes: keep them operator-only and exclude SQLite databases/journals from source archives even if outside .runtime.

- UI delivery: provide screenshots directly in the conversation, not only local file links. Verify image files can be decoded. Distinguish local image rendering from confirmed visibility in the user client; do not mark client delivery PASS without evidence.

## Accepted workflow: one independent verification after CSS

- The employee path is report → CSS → one independent verification/corrections → technical analysis → employee approval (five screens). Do not restore a mandatory pre-CSS review plus a second final review.
- Employee completion is distinct from AI PASS. Saving a correction or choosing no change must never rewrite the model's stored verdict. Keep re-verification optional and explicit; recommend it for changed numbers, units, model codes or obligation/condition meaning. Never auto-run a paid call.
- Free browser layout checks may block onward navigation for overflow/hidden photos, but preserve the employee's correction as a new version. CSS-only validated descendants can retain review context. Unrelated generations or later failed reviews cannot inherit an old completion.

## Technical analysis: original URS and understandable reasoning

- Technical analysis must independently examine the original URS dimensions, tolerances, ranges, units, conditions, interfaces, responsibility and ambiguities. Independent-verification handoff questions supplement that review; they are not its entire scope.
- Explain in Korean what the source requires, what is unclear, why it matters to design/quotation/acceptance, the exact customer question, the needed answer/drawing/conditions, and what decision depends on the answer. Separate English evidence below. Never fabricate missing reasoning for historical results.
- Technical result pages must link directly to the same report's employee-approval screen, subject to current-version/latest-attempt/server prerequisites. Entering that screen is not approval, and neither navigation nor opening a result may call a paid model.


## Free editing of saved/final report text

- Keep the visible “문구 바꾸기” button available for any integrity-verified stored report, including after approval, without requiring an independent-review finding. Use two fields, automatic location/inline preview and one “수정 저장” action.
- Words repeated in the document need original page/context/occurrence selection; whole-document changes require explicit “모두 바꾸기”. Empty replacement never implies deletion.
- Edit only body text, preserve HTML tags/CSS/image src, and append a new report version. Refresh view/download and give visible save feedback. Reject stale report hashes and deduplicate retries.
- Free edits must never call OpenAI, count input tokens, reserve budget or start automatic revalidation/CSS work. Previous approvals/reviews remain historical; do not present them as current-version approval. New explicit revalidation/approval may subsequently apply to the edited version.

## Narrative technical report and visible onward navigation

- Present technical analysis as a connected, detailed Korean report with useful paragraph spacing and only necessary topic headings. Do not turn each reason, effect and question into a separate repeated field/card. Show relevant English evidence below the Korean prose; only internal structured records may remain folded.
- New explicitly requested analysis must return meaningful narrative paragraphs; never invent missing reasoning or silently regenerate historical results. Preserve handoff questions and unresolved issues.
- Place the same-report ‘검토 마치고 다음 →’ above and below the result, with real server prerequisites and visible blocking reasons. A free status refresh or navigation never calls a model or grants approval.

## Customer email from technical findings

- Technical-result pages must offer selectable recorded customer questions and an editable email draft with the fixed 우도산기 greeting. Keep title/body copy actions obvious; do not send email or call a model to compose it.
- Include independent-review handoff questions, deduplicate recorded questions and preserve valid original-page references. Never turn internal reasoning or an uncertain requirement into an invented customer answer.
- Question selection/copying must not modify reports, verdicts or customer-answer records. Preserve manually edited draft text when selection changes until the user explicitly rebuilds it.

## Automatic restart after locally received patches

- Service-managed web servers automatically detect stable code/static/prompt-file patches after git pull. Do not auto-pull GitHub, reset user changes, install dependencies or retry paid jobs.
- Drain new writes, wait without a forced timeout for report/review/CSS jobs and accepted writes to finish, then restart on the same port. Preserve manual stop, database, sessions and history.
- Show pending/completed update status in the web UI without auto-reloading unsaved forms. Existing installations need one explicit supervisor restart to bootstrap this capability; never claim it is deployed without access.

## Technical report reading and onward navigation

- Show essential technical analysis prose, page references, source evidence and uncovered Korean findings without requiring disclosure clicks. Optional raw/internal records may remain folded. Preserve stored results and do not fabricate absent explanations.
- A normally stored current technical result permits moving to employee approval even when its AI verdict is NEEDS_REVIEW or FAIL. Use “검토 마치고 다음 →”, retain the actual verdict/unresolved findings, and record navigation without claiming source checks or granting approval.
- Failed/running/missing/stale results and unfinished earlier stages remain blocked with specific reasons. Keep final approval safeguards (including technical PASS) separate and explain their actual requirements on the approval screen.

## Actual model schemas: do not hide prose in raw-field disclosures

- The real customer result used fields such as finding_ko outside the prompted FIELDS list. Treat unfamiliar and nested prose as visible report content, not “추가 근거 기록”. Never use only prompt-shaped mock responses as evidence of compatibility.
- Preserve and display substantive text, numbers and model codes in arbitrary saved fields. Suppress only known internal IDs/status/reference metadata from the reading document; original JSON stays immutable. A title with genuinely no saved text must explicitly say the body is missing, never invent an analysis.
- Keep original-page references to one compact linked line. Do not repeat the page list as “N쪽 PDF” for every page. Keep technical controls separate from report prose and avoid repeated system explanations.
- Customer-uploaded text is private. Test observed schema names with anonymized fixtures in the public repository, and verify supplied passages locally without publishing customer data or claiming the hidden JSON/operating deployment was inspected.

## Focus technical analysis on numbered issues

- Latest UI preference: omit “검토 배경과 주요 사양”, general introductions and overview/specification lists from the reading view. Retain stored data; show technical issues, relevant customer confirmations/unresolved checks, email drafting/copy and onward navigation.
- Render issue entries with explicit decimal headings 1., 2., 3. and useful paragraph spacing, not bullet markers or an unnumbered stream. Preserve technical decimals (e.g. 2.5 mm) when formatting headings.
- Future explicit technical-analysis calls must explain source conditions, the discrepancy, why it affects design/quotation/acceptance and what answer is needed, in sufficient Korean prose. Do not auto-regenerate old results or invent missing explanations. Empty PASS results may explicitly report no findings without fabricated background text.

## Latest testing preference (2026-12-22)

- Exact user request: “완성 후 딱 두번 테스트 후 수정하는 방식으로 바꾸자”. Use complete implementation → first integrated check → fixes → second final check as the normal delivery flow. Avoid repeated stage-by-stage test loops and unnecessary broad reruns. Preserve the result logs; neither a test cap nor an employee action converts a failed or unrun check into PASS. This policy concerns this URS repository, not global Codex personalization.

## Customer email defaults to English (latest user preference)

- The copy-ready customer email defaults to English: subject prefix, greeting, questions, source-page labels and closing. English with Korean meanings and Korean-only remain optional modes. Keep the company proper name unless the user supplies its official English spelling; never invent a legal/company name.
- Reuse saved current-source English when opening either the integrated technical page or separate customer-question document. Do not call a model for greetings, selection, mode changes or copying. Missing English must not silently become Korean in an English email or enable incomplete copying; the existing explicit paid-conversion consent remains necessary. Preserve manual drafts and stored reports/reviews.

## Existing analysis after workflow reorder

- For onward navigation, inspect the real saved same-version analysis payload and recorded source hashes rather than requiring it to postdate the newest independent review. Allow a valid same-report stored result without an automatic paid rerun; label earlier analysis and missing historical transport hashes truthfully. Preserve the AI verdict and record navigation separately from approval. Never reuse another report/version merely because a result exists. Final approval retains strict latest-review/PASS prerequisites.

## Employee accounts are administrator-created

- Keep account creation simple: one operator-designated existing URS login only may create employees using ID/password/confirmation in the header dialog. No public signup, member-info screen, automatic first-user promotion or web self-assigned roles. Authorize every server write against the stored singleton and recheck at save; new accounts are ordinary employees with existing project isolation. Never guess the user's URS ID from GitHub. Preserve existing users/passwords/sessions/reports and never log or return credentials. Local operator CLI assignment is a one-time deployment step, not a verified live action without access.


## Administrator configuration and human-approved shared pairs (2026-12-29)

- AI/prompt settings UI and read/write APIs belong to the sole designated administrator. All users' new model work uses that administrator's active configuration; historical per-user rows remain preserved. Never expose settings to a reviewer merely because they can confirm publications.
- The administrator may create ordinary users or grant/revoke publication-confirmation capability. Role labels and account-access listings appear only to the administrator. Other sessions receive capabilities, not role names, and see only relevant actions. Do not promise that visible action differences cannot be inferred.
- Submitted translation URS and technical analysis are immutable snapshots, pending private to the author/current confirmers, approved visible only to all authenticated employees. Direct HTML/PDF upload and same-version stored result submission are both supported. Confirmers may approve their own pairs. Missing saved analysis is not fabricated or borrowed from another version.
- Human publication approval may happen before workflow completion. Keep it separate from AI PASS, workflow stage completion and employee technical approval; never rewrite those records. Preserve submitted files, original results, answer notes, decision history and retry integrity. Recheck revoked permissions on every decision/file request and keep approved HTML sandboxed.


## Windows PowerShell entry-point encoding

- Windows-facing PS1 files must have exactly one UTF8 BOM, with param as the first decoded token. When editing, read utf-8-sig and strip any remaining leading U+FEFF before writing utf-8-sig; never prepend a BOM to text that already contains one.
- ParseFile errors alone cannot prove parameter binding: a doubled BOM can turn param into an unknown command without syntax errors. Verify a real ParamBlock and execute safe -File preflight cases before delivery. Keep native Windows execution distinct from PowerShell7 checks.


## Shared library: report only and authorized removal (latest user requirement)

- Shared-library listing/submission/confirmation shows only the translated URS, not a technical-analysis upload field or links. Stored-report submission must not require technical analysis or all workflow stages. Preserve historical pairs and the technical-analysis workflow itself. Legacy pair API compatibility is retained for already open clients, but the current UI submits report only.
- Only the designated administrator and current publication confirmers may remove shared submissions. Recheck capability on each server request; ordinary authors cannot remove their own submissions. Removal hides the item across tabs/badges and blocks old view/download URLs, preserves immutable bytes/source/decisions/events, and appends an immutable removal record. Do not physically purge customer records or modify the source report.


## Shared existing technical results and account removal (latest requirement)

- Shared URS may link the same stored report version/hash technical result using the original integrated renderer and email composer, never a newly generated summary or arbitrary private-workspace redirect. Keep technical-file upload removed. Existing published attachments require current confirmer action; new submitted stored reports may snapshot a matching existing analysis for approval. Retain immutable source/snapshot/audit and protect private PDF/workspace/note writes.
- Shared email selection/edit/languages/copy remain free; reuse matching saved English. Missing English requires the established cost quote and explicit consent, with only selected questions sent; no automatic paid call. Shared translations append to shared cache, not original reports/verdicts/notes.
- Only the sole designated administrator may remove staff accounts. Reject self/admin deletion, revoke sessions and confirmation capability, exclude from active lists, block deleted identities from login, preserve documents/identity/audit. Account deletion is access removal, not physical destruction of all historical data. Never claim actual operating SG4 verification or Windows application based on mock results.


## Patching must resume the verified server

- Future PC patch commands use the latest WINDOWS-SHARING-UPDATE.ps1 with the matching pinned manifest. Download/hash preflight before stopping, wait for the owned scheduled task to drain, back up, apply, restart and verify fresh readiness plus the child-owned port and actual URS HTTP. Do not treat a Stop request or process-start return as completion.
- Recover old code and restart after application failures, preserving the current DB and all job records. Never force-stop jobs, auto-retry paid calls, overwrite unrelated local changes, auto-pull, or mutate another task. Healthy identical installs should not restart unnecessarily. External connection success/failure is separate; resume only an existing owned registration and never claim registration/reboot/native execution from fixtures.


## Reusing a deleted staff login (latest user requirement)

- Administrator may create the same visible login after its previous account was deleted. Active duplicate logins still fail. Use a distinct new identity/password and current explicit role; do not reactivate the archived account, rename historical document owners or grant old private projects/submissions/roles/sessions. Repeated delete/recreate must remain isolated.
- Keep visible login IDs in account management, session headers and publisher labels; archived authorship may be labelled deleted. Server-side identity determines “my submissions”, never a reused display name. Retain all old source/audit records and reject direct login with hidden identity keys. Update the creation hint with the changed behavior.


## Windows redirector readiness and host deployment

- A Windows venv launcher PID may differ from the real worker PID. Never require equality to mark readiness. Validate the fresh protected instance/port receipt and actual HTTP; report real worker as child_pid and launcher_pid separately. Reject stale/invalid receipts and preserve graceful-stop/startup-blocked behavior. Include a real two-process redirector test, not just same-PID Linux workers or Windows cmdlet mocks.
- PC fixes to windows_always_on.py must actually ship into URS-Host through the pinned host_files allowlist with hashes/backups and rollback, not only into the application source folder. Verify both code areas. Do not write ready into an unhealthy/stale status file or loosen nonce/port/HTTP checks to conceal a failure.
