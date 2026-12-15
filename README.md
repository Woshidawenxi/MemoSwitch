# MemoSwitch

**[Visit the homepage →](https://woshidawenxi.github.io/MemoSwitch/)**　·　**[Walk through an example →](https://woshidawenxi.github.io/MemoSwitch/tour.html)**

**Switch AI. Keep your memory.** If the best model changes every three months, do you have to teach each new assistant everything again? MemoSwitch saves your original conversations locally so you can pick up the project where you left off.

![Chatbots, working agents, personal agents and connected apps feed a local archive. Choose a handoff, core memory or a source-linked LLM Wiki.](site/assets/flow-en.png)

**More than one chat window.** Combine authorized chatbot history with selected logs from working agents like Codex and personal agents like OpenClaw. Add context from supported app connectors and exported files. Check the coverage report for gaps.

**Chat history** stays on your computer. Save every conversation you can access or just the ones that matter. Revisit a decision in the original words, continue a thread, or turn it into a source-linked Wiki later.

**Core memory** is what you choose to share. Ask your previous assistant to draft a handoff. Keep your everyday preferences separate from the methods and decisions that belong to a single project. Edit the draft, then give your next assistant only what it needs.

**LLM Wiki** links a topic or project back to source messages. The tool builds the index locally. An authorized assistant can draft pages for you to review. You can analyze a copy later, including patterns in your interests. Automated long-term memory and interest extraction is planned and is not included in this version.

![MemoSwitch offers separate paths for original chats, personal context, local agents and connected apps.](site/assets/start-en.png)

*Local app with fictional data.*　[简体中文](README.zh-CN.md)

## What should the next assistant know?

A chat might say “I like reports to lead with the conclusion. In this monthly report, cite a source for every number.” Those two sentences have different scopes. Here’s a handoff you can try in the walkthrough.

> **My preference** — Lead with the conclusion when writing reports.  
> **This project** — Cite a source for each number in the monthly report.  
> **Next step** — Make a mobile preview. Leave the numbers blank until I confirm the data.

Ask the new assistant to tell you what applies to this project before it continues. Saving a local copy does not write anything to another assistant’s long-term memory.

## Choose a language

The skill asks **English or 简体中文** on first use unless you already specified a language. The desk remembers your choice per workspace. Switch from the header at any time. Your original messages and files stay in their original language. [English guide](docs/guide.en.md)

## Try it with two sample chats

Use Git and Python 3.11 or newer. The demo needs no API key or account. From a terminal, run

~~~sh
git clone https://github.com/Woshidawenxi/MemoSwitch.git
cd MemoSwitch
python -m memoswitch recover --demo --lang en
~~~

Or give Codex this instruction in an empty working folder.

~~~text
Clone https://github.com/Woshidawenxi/MemoSwitch.git and check for Python 3.11+.
From the checkout, run python -m memoswitch recover --demo --lang en.
Show me the local address and verify that two sample chats appear.
Use demo data only. Do not read my history or sign in to any accounts.
~~~

Choose **Open archive** and select **Monthly report template**. Check the original request, then export only that chat. The ZIP keeps the transcript, available files, an index and a list of gaps. To prepare a handoff, return home and choose **Context and profile**. Copy the prompt to your previous assistant and check its answer against the transcript.

![Review the personal context prompt before sharing it with the previous assistant.](site/assets/context-en.png)

You can also back up just the originals.

![Export dialog with one of two conversations selected.](site/assets/export-en.png)

Stop the demo with Ctrl+C. Its workspace is temporary. To keep your own archive, run `python -m memoswitch recover --workspace ../my-archive`. On Windows, [打开回收台.cmd](打开回收台.cmd) starts the regular desk with its default workspace in `Documents/MemoSwitch Library`. Keep each account in a separate private folder outside this checkout.

## Choose what to bring

| Source | What you can do |
| --- | --- |
| Chats and files | Import ChatGPT or Claude exports, or Gemini Takeout. An authorized Codex host can also [retrieve visible ChatGPT history](docs/guide.en.md), including updated conversations. |
| Personal context | Ask your previous assistant for a [handoff](docs/personal-context.en.md) or an [evidence-based profile](docs/personal-profile.en.md). Review its claims before sharing them. Both templates are available in English and Chinese. |
| Local agents | Select Codex or Claude Code logs and project notes. See the [source guide](docs/guide.en.md). |
| Connected apps | Use permitted conversations, saved items or order files. Check [collection options and questions for each source](docs/guide.en.md). |

The browser desk imports selected files up to 128 MB each. Use `python -m memoswitch import-takeout --help` for multipart Gemini exports. Keep the raw backup on its own, or add source pages, compilation inputs and reviewed [Wiki material](docs/14-memory-migration.en.md). Generating inputs does not call a model.

## Come back later

When collecting ChatGPT history through Codex, follow the [bounded collection steps](docs/guide.en.md) in the same workspace. Confirm a complete window only after checking the list and all message pages. The next run starts at the previous successful cutoff. A partial run leaves that cutoff unchanged. For normalized records, see [time windows and retries](docs/13-time-windows.en.md).

Some sources only provide snapshots or files. A successful import covers the input you supplied. It cannot prove that you captured an entire account. No background schedule is installed. See the [English skill](locales/en/skills/memoswitch/SKILL.md) and [command-line examples](docs/quickstart.md).

## Privacy and removal

Raw archives and ZIPs can contain private content. They are unencrypted. Keep them out of public repositories and shared folders. Authorized connectors contact their respective services. Review the scope before using them. To remove a checkout, stop the local process and remove the project folder. The separate archive remains until you choose to remove it.

## License

Original MemoSwitch contributions use [PolyForm Noncommercial 1.0.0](LICENSE). Commercial use requires separate permission. Earlier MIT-licensed portions retain their terms. See [NOTICE](NOTICE). MemoSwitch is independent of the services it supports.

## DeepSeek Harness

Enable Custom plugin indexes in Plugins, then add this [MemoSwitch index](https://woshidawenxi.github.io/MemoSwitch/dsh/index.json) in Discover. Review the Git source before installing. This is a publisher-maintained index. You can also run `dsh plugin --profile web add github:Woshidawenxi/MemoSwitch` and restart the profile.

Ask “Use MemoSwitch to try a fictional demo in English.” Python 3.11+ is required. For real chats, select a local export and a private workspace outside the plugin. A DSH install does not grant access to ChatGPT history.
