# General guidance before optional context

The answer contract already permits cited `background` with `needs_clarification`. The generation prompt now asks for one or two relevant general points there before optional factual questions. When a general answer satisfies the request, use `answered` rather than demand personal details. Missing evidence still requires abstention; missing material facts still prevent an individual conclusion. Citation IDs and exact source quotes retain the same validation. The UI renders guidance first and labels the following questions as optional.

This is a prompt policy, not a deterministic guarantee. A smoke test using one synthetic defective-appliance scenario produced two general points, citations to sections 39/83/86 and two optional factual questions. This is not independent validation of legal applicability or a claim that other retrieval failures are fixed. No contract, retrieval pool or hosted coverage was expanded.

In `ChatPanel`, submission captures the question in `pendingQuestion` immediately. A pending turn displays it above the loading facts. The layout effect aligns this turn with the conversation container; completion replaces it with the normal answered turn. The pending turn is not included in request history, so it cannot duplicate the submitted question. Failure clears the pending display and keeps the original input draft. Reset aborts and invalidates the current request. No browser persistence was added.

The textarea calls the existing form's `requestSubmit()` on Enter. Shift+Enter keeps native multiline behaviour, and active IME composition is ignored. The existing synchronous pending guard prevents duplicate network requests. Browser tests used delayed synthetic responses for timing, completion and failure checks, then reloaded to clear mocks before the real request.

Optional learning exercise: trace the same submitted text through `question`, the request payload, `pendingQuestion` and the completed turn. Explain why adding the pending turn to `turns` would duplicate history or require an unfinished-answer contract. Then check how resetting while a response is pending prevents stale results appearing.

Verification details are in `data/reports/general_guidance_chat.verification.json`. These changes are available locally; production rollout remains a separate review step.
