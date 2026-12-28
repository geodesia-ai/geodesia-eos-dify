<p align="center">
  <a href="https://www.geodesia.ai"><img src="https://raw.githubusercontent.com/geodesia-ai/geodesia-eos-dify/main/assets/banner.png" alt="Geodesia EOS for Dify: every sentence of an AI answer, checked against your documents" width="100%"></a>
</p>

<p align="center">
  <a href="https://www.geodesia.ai"><img src="https://img.shields.io/badge/website-www.geodesia.ai-0b1b3a?style=for-the-badge" alt="www.geodesia.ai"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/plugin_licence-Apache_2.0-e8b756?style=for-the-badge" alt="Apache 2.0"></a>
</p>

## What is Geodesia EOS?

**EOS, the Epistemic Operating System**, is self-hosted software that stands between your AI assistant and its user. An assistant can sound sure and be wrong: a value taken from a similar product, a rule from the wrong article, a fact that is not in your documents at all. EOS checks the answer before anyone relies on it.

| Step | What EOS does |
|---|---|
| Before the answer | Says whether the passages found are enough, and what to search for |
| After the answer | Judges every sentence: **supported**, **contradicted** or **not in your documents**, with the source |
| When something is wrong | Has the answer rewritten, then checks it again |
| For the record | Can keep a signed receipt of each check |

It works with any language model and runs on your own server, so your documents stay with you. This repository is the **Dify** integration. It needs a running EOS service.

**Learn more at [www.geodesia.ai](https://www.geodesia.ai).**

---

# Geodesia EOS for Dify

This plugin checks AI answers against your documents, sentence by sentence.

In a Dify chatflow that answers from a knowledge base, it does two things:

- **before the answer**, it says whether the passages found are enough, what is missing, and whether a document contains hidden instructions;
- **after the answer**, it says which sentences your documents support, which they contradict and which could not be confirmed, and quotes the source.

The judgement is made by EOS (Epistemic Operating System), a separate service. This plugin connects Dify to it; it does not contain EOS or any model. EOS does not write the answers: your own model does.

## Requirements

- **A running EOS service** that Dify can reach over HTTP or HTTPS, and its key. EOS must have its memory switched on: the plugin needs the graph, available from EOS 1.5. "Think deeper" needs EOS 1.9.
- **Dify** with plugin support. The manifest does not set a minimum version; the plugin has been used on Dify 1.21.0, self-hosted. It runs on Python 3.12, amd64 or arm64.
- **A Dify Knowledge API key** (`dataset-…`), so that the graph can be built from your documents.

## Install

1. Package this folder with the Dify plugin command line tool:

   ```
   dify plugin package ./geodesia-eos-dify -o geodesia_eos.difypkg
   ```

2. In Dify open **Plugins → Install plugin → Local package file** and choose the file.

The package made this way is not signed. If your Dify only accepts signed plugins, your administrator has to sign it with a key your Dify trusts, or change that setting.

## Configure

Open the plugin in Dify and fill in its credentials. Dify tests the EOS address, both keys and the graph when you save.

| Field | Required | What to enter |
|---|---|---|
| EOS address | yes | IP or name with the port, for example `192.168.1.20:8791`. Without `http://` or `https://`, `http://` is used. |
| EOS key | yes | The key of your EOS service. |
| Dify Knowledge API key | yes | Used to read your documents and build the graph. It covers every knowledge base the key can open. |
| Dify API address | no | Default `http://nginx/v1`, which works inside the standard Docker installation of Dify. |
| EOS application name | no | Default `dify`. Keeps the memory of different applications apart. Lowercase letters, digits, `.`, `_` and `-`, up to 64 characters; any other name is replaced by `dify`. |
| Address of the graph pages | no | The URL of the plugin endpoint, see [Pages](#pages). Without it, answers have no link to a panel. |
| Days to keep panels | no | Default 30, from 1 to 365. |

The graph is built in the background, starting from the first question or the first visit to the Knowledge page. It then looks for new, changed and removed documents about every minute.

## Example flow

```
Start → Knowledge Retrieval → Check the context → Clean the context → LLM → Verify the answer → Answer
```

1. **Knowledge Retrieval** searches your documents as usual.
2. **Check the context**: set `question` to the user's question and `documents` to the result of Knowledge Retrieval.
3. **Clean the context**: set `documents` to the result of Knowledge Retrieval and `documents_2` to `graph_passages` from step 2, the extra passages EOS found in the whole documents.
4. **LLM**: give it only `documents` from step 3.
5. **Verify the answer**: set `question` as in step 2, `documents` to `documents` from step 3, and `answer` to the text of the LLM node.
6. **Answer**: show `state`, `answer_to_deliver` and `report`.

You can add branches: search again with `new_search` when `enough` is false, or ask the model to rewrite when `rewrite` is true, passing it `corrections`. For a second round, set `round` to 1 in the second Verify node.

**Treat an answer as verified only when `deliverable` is true.**

## Tools

Every parameter, output and message is in English. The names changed in 0.10.0: a workflow made with an earlier version must be updated (see "Coming from 0.9").

### Check the context (`check_context`)

| Input | Required | Meaning |
|---|---|---|
| `question` | yes | The question. |
| `documents`, `documents_2` | no | Passages from one or two searches; they are joined and exact duplicates are dropped. |
| `instructions` | no | System prompt of your model, if you want it considered. |
| `as_of` | no | Judge as of this date, `YYYY-MM-DD`. Default: today. |
| `eos_enabled`, `chat_switch` | no | EOS switch, button in the chat. |

| Output | Meaning |
|---|---|
| `enough` | True only if EOS says the passages are enough. |
| `action` | Recommended action, see [Outcomes](#outcomes). |
| `missing`, `searches` | Missing facts and suggested searches. |
| `new_search` | Text ready for a second search. |
| `graph_passages` | Extra passages from the whole documents, when the first ones are not enough. |
| `hidden_instructions`, `suspect_documents` | Whether hidden instructions were found, and in which passages (counted from 0). |
| `report` | Summary to show in the chat. |
| `verified`, `error` | Whether EOS gave a judgement, and the error code if not. |

### Clean the context (`clean_context`)

| Input | Required | Meaning |
|---|---|---|
| `question` | yes | The question. |
| `documents`, `documents_2` | no | Passages from one or two searches, or from the graph. |
| `as_of`, `eos_enabled`, `chat_switch` | no | As above. |

| Output | Meaning |
|---|---|
| `documents` | The passages to give to the model and to *Verify the answer*. |
| `removed_documents`, `removed` | The passages taken out, each with its reason, and how many they are. |
| `cleaned` | False if EOS did not check the passages: then none was taken out. |
| `report`, `error` | Text for the chat, and the error code if any. |

With this tool, EOS takes out of the passages found those that are **repeated** or carry **hidden instructions**, and says which and why.

- EOS decides, not the plugin. It needs EOS 1.12 or later: with an earlier one, or if EOS does not reply, nothing is taken out and `cleaned` is false.
- Passages that are off topic stay. Taking them out did not make the answers better in our test: out of 400 questions 19 answers got better and 24 got worse, read blind by an AI.
- A passage on the same subject but about another case (for example the dose for children when the question is about adults) counts as on topic. The check of the answer looks at that.

### Verify the answer (`verify_answer`)

| Input | Required | Meaning |
|---|---|---|
| `question`, `answer` | yes | The question and the answer to check. |
| `documents`, `documents_2` | no | The same passages the model was given. Without any, the outcome is `NOT_VERIFIED`. |
| `think_deeper` | no | Stricter reading, see [below](#the-eos-button-and-think-deeper). |
| `as_of` | no | Judge as of this date, `YYYY-MM-DD`. Default: today. |
| `case_id`, `round` | no | Case identifier, the same for all rounds, and round number (0 = first). |
| `eos_enabled`, `chat_switch` | no | EOS switch, button in the chat. |

| Output | Meaning |
|---|---|
| `deliverable` | True only if EOS accepts the whole answer without reservations. |
| `action` | Recommended action, see [Outcomes](#outcomes). |
| `supported`, `contradicted`, `not_verified` | Number of sentences supported, contradicted or stopped, and not verified. |
| `answer_to_deliver` | Text to show: the whole answer if accepted; otherwise only the supported part, or a statement that no verified answer can be given. If EOS gave no judgement, the original answer with a warning. If EOS is off, the original answer; `state` says it was not checked. |
| `safe_answer` | The safe answer proposed by EOS. |
| `state`, `report`, `highlighted`, `sufficiency` | Texts for the chat: status line, sentence-by-sentence result, highlighted answer, whether the sources were enough. |
| `rewrite`, `corrections`, `corrected_prompt`, `sent_prompt` | Whether to rewrite, and what to tell the model. |
| `graph_passages` | Extra passages for the rewrite, in the first round only. |
| `panel`, `panel_id` | Link to the answer panel and its identifier. |
| `evaluation_id`, `receipt_id` | Identifiers of the evaluation and of its signed receipt in EOS. |
| `verified`, `error` | `verified` means that EOS gave a judgement, **not** that the answer is right. |

### Optional tools

- **Correct the prompt** (`correct_prompt`): from a prompt containing `{{CONTEXT}}` exactly once (`prompt_template`), the documents and the answer (`answer`), returns `corrected_prompt` and `modified`. If EOS cannot help, the original prompt comes back.
- **Memory and receipts** (`memory_and_receipts`): `what` chooses what to read: conflicts between sources, proposals, history, reviews to do, or a signed receipt (which needs `evaluation_id`). Returns `count` and `items`, or `receipt_id`, `intact` and `valid_signature`. A valid receipt proves that the record has not changed, not that it is true.
- **EOS status** (`eos_status`): no inputs. Returns `ready`, `memory`, `archive` and `modules`.

## Coming from 0.9

In 0.9 and earlier the tools, the inputs and the outputs had Italian names. From 0.10.0 they are all in English, so a workflow made before must be updated: delete the old EOS nodes, add the new ones and connect their outputs again.

| Before | Now |
|---|---|
| `verifica_risposta`, `controlla_contesto`, `pulisci_contesto` | `verify_answer`, `check_context`, `clean_context` |
| `correggi_prompt`, `memoria_e_ricevute`, `stato_eos` | `correct_prompt`, `memory_and_receipts`, `eos_status` |
| `domanda`, `documenti`, `risposta`, `alla_data` | `question`, `documents`, `answer`, `as_of` |
| `consegnabile`, `azione`, `risposta_da_consegnare` | `deliverable`, `action`, `answer_to_deliver` |

The language setting is gone: every message is in English. Answer panels saved by an earlier version cannot be opened.

## Outcomes

| `action` | Meaning |
|---|---|
| `ACCEPT` | Supported by the sources. If `deliverable` is false, EOS accepted it with a flag: use it with caution. |
| `RETRIEVE` | Information is missing: search again. |
| `REGENERATE` | Part of the answer does not hold: rewrite it. |
| `VERIFY` | Verify it before using it. |
| `REVIEW` | A person needs to check it. |
| `ABSTAIN` | With these sources it is better not to answer. |
| `NOT_VERIFIED` | EOS gave no judgement, for example because it did not reply. |
| `OFF` | EOS was switched off: nobody checked the answer. |

In the chat each sentence is marked 🟢 confirmed, 🔴 wrong, not in the documents found or stopped, or 🟠 not confirmed.

## True, but for another case

With EOS on, every accepted sentence is read once more together with the question. A sentence that the document does say, but about another product, patient, rule or condition, is shown as not verified, and the report says what it holds for when EOS can tell. This reading needs EOS 1.8 or newer. It can also stop a few true sentences: in our own small test, labelled by an AI, EOS accepted 83 true sentences out of 89 without it and 78 with it, while the sentences about another case that got through went from 15 to 5 out of 34.

## The EOS button and "Think deeper"

Both main tools have a switch, **EOS – Epistemic Operating System** (`eos_enabled`). When it is off, EOS is not called.

To let people choose in the chat, turn on **Button in the chat to switch EOS on and off** (`chat_switch`) in both nodes, with `state` shown in the Answer node. A button above each answer asks the same question again the other way, and the choice holds for that conversation. Leave it off if nobody may switch the checks off. To offer the choice before the first question, add a checkbox variable to the Start node and bind the switch of both nodes to it.

**Think deeper** makes the same model also read again the article or section that a sentence names. It is slower and stricter: it can also stop true sentences. Turn it on in the Verify node (`think_deeper`) or, when the button is enabled, let people tick it next to the button. If your EOS does not support it, the normal check is made and a warning is recorded in the JSON output.

## Online check

**Online check** is a second look on the web, after the check on your documents. It needs EOS 1.10 with the online check switched on by its administrator.

- **References:** each entry of a bibliography is looked up in OpenAlex and Crossref. You see whether it exists, whether authors and year match, and whether the article was retracted.
- **Sentences:** each one is searched on the web, and the same model that reads your documents reads the pages found.

It never changes the check on your documents. "Not found" and "not confirmed" do not mean false.

**What leaves your network:** the references, and search words made from the sentences and the question. Your documents are never sent. Each result lists exactly what was sent. The plugin setting "Online check" can forbid it for everyone, leave the choice to the node (`online_check`) or to the button in the chat, or keep it always on.

## Pages

The pages are optional. Create an endpoint in the plugin settings, then copy its URL into the credential "Address of the graph pages".

| Page | Path | Content |
|---|---|---|
| Answer panel | `/ui/panel` | One checked answer with its sources; opened from the button under the answer. |
| Knowledge | `/ui/graph` | The graph built from your documents, and how far the building has got. |
| Chat | `/ui/chat` | A chat with your Dify app, with EOS, without it, or side by side. |
| Lab | `/ui/lab` | Try a question, documents and an answer by hand. |
| Memory | `/ui/memory` | Conflicts, version history, and proposals to approve or reject. |
| Dashboard | `/ui/dashboard` | Counts and times of the checks. The checks of your flows are counted only if the address of the pages is set. |

Endpoint settings: the Dify app for the Chat page, suggested questions separated by `|`, and an EOS address, key and application name. These last three are used only until a tool has run: after that, the plugin credentials take their place. The Chat page sends the choice "with or without EOS" to the app as an input named `eos`: add a checkbox variable with that name to the Start node and bind the switch of both nodes to it.

**The pages have no password.** Anyone who can reach the endpoint address can read the graph and the dashboard, open the checks listed there, use the chat and the lab, and approve or reject proposals. Keep the address inside your network.

## Data sent, and where

The plugin contacts only the EOS address and the Dify address you set.

- **To EOS, for each check:** the question, the passages with their titles, dates and source identifiers, the answer and, if given, the system prompt. EOS is asked to update its memory and to store a receipt.
- **To EOS, for the graph:** the full text of the documents in every knowledge base the Knowledge API key can open. EOS stores it. A document removed from Dify is marked as no longer in use; its text is not erased automatically.
- **In the plugin storage in Dify:** the credentials needed by the pages, the choice made with the button and, if the pages are set up, the checked answers with their passages. These expire after the days you set, 7 days for the Lab, and are erased when a later check is saved.
- **When EOS is off** in a node, that node sends nothing to EOS. Graph building already started by an earlier question or by the pages goes on.

The keys are never sent to the browser. See also [PRIVACY.md](PRIVACY.md).

## What EOS says beside the outcome

With a recent EOS the report also says:
- **The answer does not cover the whole question:** you asked two things and the answer has only one. It is not delivered as verified, and the part without an answer is named.
- **⚠️ The source adds…:** the sentence is right, but the source has an exception that the answer does not mention.
- **💡 The document gives…:** the value that the document has instead of the wrong one. It is a suggestion to check, not a verification.
- **A check that your rules require could not run:** the answer is not delivered as verified.
- **🔒 Not sent online:** the online check found private data (an e-mail address, a phone number, a key, a term on your list) and kept the sentence inside.

An older EOS does not say these things, and everything else works as before.

## Tables and scans: the original file

In a passage of plain text a table loses its rows and columns. With the original file EOS reads headings, pages and tables cell by cell, and reads scanned pages with text recognition (OCR) on its own machine. EOS does not keep the file.

The plugin does it by itself: for each document of your knowledge bases it downloads the file from your Dify and sends it to EOS together with the passages. After the update, documents already in the graph are sent once more.

- It needs EOS 1.14 or later. With an older EOS, or a file it cannot use, the text is loaded alone, as before.
- **PDF, HTML and Markdown**, up to 11 MB and 2,000 passages for each document. Word and Excel files are not read: export them to PDF.
- What EOS cannot read with certainty is marked as not readable and never used to confirm a sentence.
- **Scans can still be misread.** On 44 scanned pages of public documents, the wrong numbers taken as certain were 0 in about 2,150 at 200 dpi, 3 in about 2,120 at 150 dpi and 11 in about 1,810 at 110 dpi. Between 5% and 19% of the numbers were not read. Below 140 dpi EOS says that the scan is coarse. In a scanned table without lines, rows can be misaligned.
- A scanned page takes 3 to 15 seconds, depending on the machine. After 4 minutes the remaining pages are left unread, and EOS says how many.

## Limits

- **EOS can be wrong.** When a single detail of the answer is changed, it recognises the error in 82.8% of cases, and in 34.7% of the hard ones. Keep a person in charge of decisions that matter.
- **Think deeper is stricter, not infallible.** It can stop true sentences, and wrong ones can still pass.
- **If EOS does not reply, the outcome is "not verified"**, never "verified".
- EOS compares the answer with your documents. If a document is wrong, an answer that repeats it can be confirmed.
- Between two versions of a document without dates, the order is a guess. Add dates to the document metadata (`valid_from`, `valid_to`).
- Until the graph is complete, a sentence can stay "not confirmed" because its document is not in it yet.
- One check accepts up to 64 passages, 200,000 characters each and 1,500,000 in total.

## Tests

See [TESTS.md](TESTS.md).

## Licences

Licence: **Apache 2.0**, see [LICENSE](LICENSE). It covers this integration only: the Geodesia EOS service it connects to is a commercial product, see [www.geodesia.ai](https://www.geodesia.ai).

The fonts in `web/` are under the SIL Open Font License 1.1, see [web/FONTS-LICENSE.txt](web/FONTS-LICENSE.txt).
