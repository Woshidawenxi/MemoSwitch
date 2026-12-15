# Collecting conversations with platform-native tools

[简体中文](12-platform-native-collection.md)

## What MemoSwitch does

A portable skill guides an agent to use native tools permitted for reading or exporting the user's own conversations, or to accept official exports and content from authorized connectors. It saves the accessible user-visible text and original files locally, then compiles a Markdown Wiki that links back to its sources.

The aim is to preserve valuable history and prepare source material for future preferences, interests, task memory and shared agent context. Coverage depends on platform interfaces, account permissions, export scope and attachment availability.

## Choose your collection route

1. **Codex · direct archival with the skill (primary route).** Ask Codex to archive your chats with MemoSwitch. The host inventories authorized local records, reads visible prompts and replies, and checks time, branches and attachments. The bundled `codex-rollout` adapter reads one JSONL file per invocation; the host running the skill inventories and processes multiple files.
2. **Ordinary Gemini chats · send the user straight to Google Takeout.** In the first reply, link to [Google Takeout](https://takeout.google.com/) and give the selection: deselect all → My Activity → Gemini Apps → create a ZIP export. Import every part of the same account and batch with `import-takeout`. If agent task sessions are also requested, collect those separately with permitted native tools and report both scopes.
3. **Other chatbots or agents · try direct access, then fill gaps with exports.** Use a permitted native reader or connector to list the requested scope and actually read a historical conversation. If direct access covers the scope, follow the Codex workflow. If access covers only the current chat or a subset, keep what was acquired and request the product’s official export for the rest. Adapters already accept ChatGPT and Claude conversation JSON. Inspect unfamiliar formats before converting them to the common `threads` input.

Several exports can complement one another. Keep account, product, batch and material type. Reconcile overlaps using stable conversation or message IDs and keep ambiguous matches separate. Track transcripts, attachments, platform-saved memories and model-written summaries separately. A summary-only delivery leaves transcript coverage unknown.

Browser extension monitoring, extracting cookies, reverse engineering private endpoints and background bulk synchronization are outside the default workflow. Respect login, access and risk controls. A host browser tool alone cannot establish permission for automated collection.

## Evidence of completeness

For each batch report known and accessible sessions, retrieved messages/fragments, tags, bytes of source text, originals per reference, Wiki drafts/reviews and all pending or manual work. Do not calculate account-wide coverage without proof that the account was fully enumerated.

Count fragments separately from source messages and sessions. End-of-list, a visible final message and nonempty text cannot individually establish completeness. Attachment metadata, saved bytes and verified identity are distinct. Keep the original transcript and record branch, turn and media gaps.

## Current capabilities

The CLI normalizes and archives material already acquired. It registers replacements and prepares Wiki jobs for review. Authentication and online retrieval depend on the host. Verify skill loading, usable tools and export formats individually on each client.

### Gemini desktop sample

On a signed-in Windows client, one older conversation was opened from the visible history list. The host read the user message and used the reply's native copy action to obtain its full visible text. The two messages were normalized and archived. Importing the same window again added zero conversations. Four attachment previews were registered as missing originals. Original image bytes and message times were unavailable. The platform cursor stayed unchanged because only one session was enumerated. Account-wide time search, pagination and recovery of originals still require separate testing.

## Official sources and applicable rules

[OpenAI's export instructions](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data) describe ChatGPT data exports. Its [Terms of Use](https://openai.com/policies/terms-of-use/) also address automated or programmatic extraction of data or output. Check the applicable product, account and agreement before selecting a collection method. Running inside a client does not itself establish permission.

The source document records a check of these links on 2026-11-30. Terms, interfaces and support can change. Verify them again before a public release or adding a new platform. No effective date reported by a third party was used.

