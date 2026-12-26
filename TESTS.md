# What was tested

| What | Result |
|---|---|
| Unit tests in `tests/`: every tool, page and button, with a fake EOS and a fake Dify (EOS down, wrong key, broken replies, unknown action, too many passages) | 70 of 70 passed, 26 December 2026 |
| Fields sent to EOS compared with the EOS contract (`tests/contract_fields.json`, from the OpenAPI file of EOS 1.10) | passed |
| Package built with the Dify command line tool from this folder | built; tests and this file stay out of it |
| The plugin 0.8.1 installed in Dify 1.21.0, with EOS 1.11.1, a real language model and real PDF documents: 10 questions, each with EOS and with Think deeper | 20 of 20 answers judged, no node failed, 23 seconds per answer (median, including the language model), 26 December 2026 |
| Online check from the button in the chat, same documents, EOS 1.10 | worked, 26 December 2026 |

These runs show that the plugin works from end to end. They do not measure how often EOS is right.

## Not tested

- Dify Cloud and the Dify Marketplace.
- Dify versions other than 1.21.0.

## Run the tests again

    pip install dify_plugin pytest pyyaml httpx werkzeug
    python -m pytest tests -q
