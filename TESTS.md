# What was tested

| What | Result |
|---|---|
| Unit tests in `tests/`: every tool, page and button, with a fake EOS and a fake Dify (EOS down, wrong key, broken replies, unknown action, too many passages) | 70 of 70 passed, 26 December 2026 |
| Fields sent to EOS compared with the EOS contract (`tests/contract_fields.json`, from the OpenAPI file of EOS 1.10) | passed |
| Package built with the Dify command line tool from this folder | built; tests and this file stay out of it |
| The plugin 0.9.1 installed in Dify 1.21.0, with EOS 1.12.0, a real language model and real PDF documents: 10 questions, each with EOS and with Think deeper | 20 of 20 answered and judged, no errors; median 25 s with EOS and 29 s with Think deeper, on a machine that was also doing other work |
| Online check from the button in the chat, same documents, EOS 1.10 | worked, 26 December 2026 |

These runs show that the plugin works from end to end. They do not measure how often EOS is right.

## Not tested

- Dify Cloud and the Dify Marketplace.
- Dify versions other than 1.21.0.

## Run the tests again

    pip install dify_plugin pytest pyyaml httpx werkzeug
    python -m pytest tests -q
