# Try MemoSwitch on a Gemini cloud computer

[中文](gemini-trial.zh-CN.md) · [English skill](../locales/en/skills/memoswitch/SKILL.md)

## Import ordinary Gemini chats

Sign in with the same account at [Google Takeout](https://takeout.google.com/). Deselect all, choose **My Activity**, open its activity selection, select **Gemini Apps** only, and create a ZIP export. Prefer JSON if offered. Select the separate Gemini product as well if you want to back up Gems. Download every ZIP part from this account and batch. [Google's instructions](https://support.google.com/gemini/answer/16920332?hl=en)

~~~sh
python -m memoswitch import-takeout --source takeout-001.zip takeout-002.zip --output ../gemini-private-batch
~~~

For a single part, supply just its name. Choose a fresh output directory. Read `activity.md` and check `receipt.json` for activities, identified conversations, ungrouped entries and parse gaps. `files.json` maps original member names to the bytes in `originals/`. File presence and message association are tracked separately. Keep your ZIPs for verification.

The importer reads recognized prompts and their accompanying `safeHtmlItem` replies from JSON, leaving an absent reply timestamp empty. HTML display cells retain their entire visible text. When the source supplies a unique conversation link, attributed messages also appear in `threads.json` for the existing `ingest` command. Ungrouped activities remain in `activity.md` and `activities.json`. A Gems-only ZIP produces a selection error. Only members under the Gemini activity directory are read from a mixed export. Common English and Chinese paths are supported; check the receipt for layout gaps.

## Optional client trial for one accessible conversation

1. Copy the ZIP to the cloud computer and extract it into a fresh directory. Give Gemini the single file `locales/en/skills/memoswitch/SKILL.md`. The Chinese edition is `skills/memoswitch/SKILL.md`. Pick one. Attach the file if the client accepts it, or paste the full text.
2. Send the trial request below. Choose one short conversation you may export. Ask Gemini to identify unavailable original timestamps or image files.
3. Compare the transcript with the original, follow key Wiki claims to their source messages, and check separate counts for attachment references and downloaded originals. If files can be written, import the same input again and verify zero new sessions. Keep this first trial partial and preserve the previous cursor.

> Run MemoSwitch. First report what you can actually list, read and save. Test one conversation I am authorized to use. Deliver the complete visible transcript, a source-linked Wiki draft, an attachment inventory and a receipt. If you cannot read history, tell me which material to supply. If you cannot write locally, give me a download or copyable text.

### Optional Python smoke test

Run the following from the extracted project root with Python 3.11+. Use the included fictional two-message fixture before sharing real content. Pick a new workspace path; init expects that directory not to exist.

~~~sh
python -m memoswitch init --workspace ../memoswitch-cloud-test
python -m memoswitch sync --config ../memoswitch-cloud-test/config.json --platform gemini --source examples/gemini-trial.json --end 2026-01-15T18:00:00Z
python -m memoswitch sync --config ../memoswitch-cloud-test/config.json --platform gemini --source examples/gemini-trial.json --end 2026-01-15T18:00:00Z
python -m memoswitch report --archive ../memoswitch-cloud-test/archive
~~~

The two sync results should report archived counts of 1 and 0. This verifies local writes and deduplication. Use the real conversation trial above to test whether Gemini can read account history.
