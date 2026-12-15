# Collection windows and resuming

[简体中文](13-time-windows.md)

Use a separate private workspace per account. Each platform has its own cursor. Ask for a window before enumerating the source. With no first-run start time the returned start is null, meaning the earliest history the source makes available. The end is fixed before enumeration.

~~~sh
python -m memoswitch window --config ../private-chats/config.json --platform gemini
~~~

Pass the returned start and end to the authorized source. Enumerate new or changed sessions by update time, including both boundaries. When an export has no time filter, read the available export and let the CLI filter sessions by latest activity. If only a few conversations are visible, record a partial collection. Reacquire the full accessible snapshot when an old session receives a new reply. The input represents complete acquired snapshots rather than patches containing only new messages. Keep stable IDs and source times. Record acquisition time separately.

~~~sh
python -m memoswitch sync --config ../private-chats/config.json --platform gemini --source ../private-chats/normalized/batch.json --end 2026-01-15T18:00:00Z
~~~

This example imports the sample and leaves the platform cursor in place. In a real run, substitute the end returned by window. Add `--complete-window` only after checking all pages, confirming source coverage for the interval and verifying storage. Even an empty window needs upstream confirmation. A failure, export of unknown coverage or a one-session sample leaves the previous successful cursor in place. Report missing attachments separately.

The next window returns the committed end as its start. Use `--start` to overlap an earlier period without skipping an uncovered interval. Content fingerprints identify duplicate snapshots; changed sessions receive a new version. Normalize times to UTC, report missing dates under unknown_time and preserve them for review. Never substitute collection time for message time.

To recover late-arriving records with timestamps before the cursor, overlap the interval by choosing a start earlier than those records. Report source outages. The local cursor documents confirmed input coverage; inaccessible, deleted or unauthorized content remains outside it.

