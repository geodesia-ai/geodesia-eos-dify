# What was tested

| What | Result |
|---|---|
| Unit tests in `tests/`: every tool, page and button, with a fake EOS and a fake Dify (EOS down, wrong key, broken replies, unknown action, too many passages) | 70 of 70 passed, 26 December 2026 |
| Fields sent to EOS compared with the EOS contract (`tests/contract_fields.json`, from the OpenAPI file of EOS 1.10) | passed |
| Package built with the Dify command line tool from this folder | built; tests and this file stay out of it |
| The plugin 0.9.2 installed in Dify 1.21.0, with EOS 1.12.1, a real language model and real PDF documents: 10 questions, each with EOS and with Think deeper | 20 of 20 answered and judged, no errors; median 26 s with EOS and 28 s with Think deeper, on a machine that was also doing other work |
| Online check from the button in the chat, same documents, EOS 1.10 | worked, 26 December 2026 |

These runs show that the plugin works from end to end. They do not measure how often EOS is right.

## Not tested

- Dify Cloud and the Dify Marketplace.
- Dify versions other than 1.21.0.

## Run the tests again

    pip install dify_plugin pytest pyyaml httpx werkzeug
    python -m pytest tests -q

## 27 December 2026: new fields of EOS
Parts of the question without an answer, suggestion, exception, required check that did not run, sentence not sent online, old text kept until the last piece of a document is in: all tested without network, with the shared cases. The shared Python client was also run on a real EOS that has these fields. NOT tested again inside the real host product after this change.

## 28 December 2026: the original file
The file goes with the passages (PDF, HTML, Markdown); an older EOS, a file too large, of another kind or that cannot be downloaded leaves the text alone and never stops the loading: tested without network.

Later the same day, inside a real, empty Dify 1.21.0, separate from any Dify in use, with a test build of EOS 1.14 and signature check on: package 0.9.2 signed and installed, two pages of a public medicine leaflet with tables uploaded as PDF, a chatflow with *Knowledge Retrieval* and *Check the Answer* with Think Deeper. The plugin sent the PDF to EOS by itself and EOS read the 4 tables from it.

- Six answers, three true and three with the number of another cell: the three false ones were stopped. Of the three true ones, one was accepted. For the other two the retrieval of Dify (economy index, keywords) had not returned the passage with those rows; EOS said "Not in the documents found" for one and "Wrong" for the other, where "not found" would have been the right word.
- With the automatic split of Dify the search returned two passages of another study, and EOS accepted nothing: the answer depends on what the knowledge base finds.

One document that had been used before in the tests: it shows that the path works, not how often EOS is right.

## 28 December 2026: two versions of a document, an exception left out

A sentence that is true only in the older version of a document is shown as not confirmed, with the reason. An answer that leaves out an exception of the source is shown with a warning and with what it leaves out. Tested without network, with the shared cases.
