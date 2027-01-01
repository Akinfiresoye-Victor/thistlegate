# thistlegate

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Did the AI actually do it, or is it only claiming it did?**

thistlegate checks AI-generated claims against evidence from your application
before those claims reach a user. It is an evidence gate, not a prompt or a
language model:

1. Your application performs an action or reads a source file.
2. thistlegate records a receipt or typed evidence span.
3. The model points to that evidence.
4. thistlegate renders a labelled answer, blocks unsupported claims, and shows
   an action ledger.

The model does not get to invent the success sentence. In the easy API,
`render_ok` is supplied by your code; in the core API, `render_ok` is called
with the original arguments and result.

- No runtime dependencies.
- Python 3.10 or newer.
- Works with any model provider that can be called from Python.
- Alpha software: review [Limitations and security](#limitations-and-security)
  before production use.

## Contents

- [Install](#install)
- [Quick start: easy API](#quick-start-easy-api)
- [What the easy API does](#what-the-easy-api-does)
- [Using the easy API in a real application](#using-the-easy-api-in-a-real-application)
- [Core API](#core-api)
- [Evidence and response segments](#evidence-and-response-segments)
- [File evidence](#file-evidence)
- [Calculations](#calculations)
- [Connecting a model](#connecting-a-model)
- [Strict mode and checkers](#strict-mode-and-checkers)
- [Answer objects and statuses](#answer-objects-and-statuses)
- [Turn and session lifecycle](#turn-and-session-lifecycle)
- [Error handling](#error-handling)
- [Limitations and security](#limitations-and-security)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Contributing and community](#contributing-and-community)
- [License](#license)

## Install

### Install from PyPI

```console
python -m pip install thistlegate
```

### Install this checkout

From the repository root:

```console
python -m pip install .
```

For local development, install in editable mode:

```console
python -m pip install -e .
```

Confirm the installation:

```console
python -c "import thistlegate; print(thistlegate.__version__)"
```

The package is `thistlegate`; it has no third-party runtime dependencies.

## Quick start: easy API

The easy API is the shortest path for ordinary application tools:

```python
from thistlegate import Guard

guard = Guard()


@guard.tool("Email sent to {to}.", proof="message_id")
def send_email(to: str, body: str) -> dict:
    # Replace this stub with a real email-provider call.
    return {"message_id": "msg-123"}


send_email("bob@example.com", "Hello")
print(guard.reply("I also emailed Alice."))
```

Output:

```text
[VERIFIED] Email sent to bob@example.com.
[BLOCKED: a claim was removed]
```

The `send_email` call created evidence. The model-like text
`I also emailed Alice.` was inspected and removed because it contains an
unsupported action claim. The success sentence came from the `render_ok`
template supplied to `@guard.tool`, not from the model.

The easy API starts a fresh private temporary log by default. The temporary
directory is owned by the `Guard` and cleaned up when it is discarded.

## What the easy API does

```python
guard = Guard(strict=True)
```

`Guard(strict=True)` is the default for the easy API.

| Part | Purpose |
| --- | --- |
| `@guard.tool(message, proof=...)` | Registers a Python function as a guarded tool and defines the success sentence. |
| `proof="key"` | Requires the returned dictionary to contain a truthy value for `key`. |
| `proof=lambda result: bool(...)` | Uses custom logic to decide whether a result proves success. |
| `guard.reply(text)` | Checks text, renders safe output, and starts a fresh turn. |
| `guard.read(path)` | Registers a UTF-8 text file as evidence. |
| `guard.ask(model, question)` | Builds a prompt containing available evidence, calls a model function, and gates the answer. |

The easy API has no separate receipt handling in application code. A tool call
is recorded automatically, and `guard.reply()` returns the checked answer.
Actions are rendered in call order.

### Tool success and failure

For a dictionary proof, the result must be a dictionary and the selected key
must be truthy:

```python
@guard.tool("Order {order_id} was created.", proof="order_id")
def create_order(order_id: str) -> dict:
    return {"order_id": order_id}
```

For custom success logic:

```python
@guard.tool(
    "Payment {payment_id} was captured.",
    proof=lambda result: (
        isinstance(result, dict)
        and result.get("status") == "captured"
        and bool(result.get("payment_id"))
    ),
)
def capture_payment(payment_id: str) -> dict:
    return {"payment_id": payment_id, "status": "captured"}
```

The proof function receives the tool result, not the arguments. A postcondition
that incorrectly returns `True` can produce a false success receipt. Use
provider-confirmed identifiers or other real evidence.

### Tool arguments and templates

The success template can reference tool parameters and `result`:

```python
@guard.tool(
    "File {name} uploaded as {result[file_id]}.",
    proof=lambda result: bool(result.get("file_id")),
)
def upload_file(name: str) -> dict:
    return {"file_id": "provider-file-123"}
```

The template is formatted with named arguments at render time. Positional-only
parameters, `*args`, `**kwargs`, async functions, and templates that reference
unknown parameters are rejected.

The Python function remains unchanged by the decorator. Call it normally.
Exceptions are re-raised to application code after their failure is recorded.

```python
try:
    send_email("bob@example.com", "Hello")
except Exception:
    # The call was recorded before the exception was raised.
    ...

print(guard.reply())
```

## Using the easy API in a real application

A typical request-scoped flow is:

```python
from thistlegate import Guard


def handle_request(user_id: str, prompt: str) -> str:
    guard = Guard(strict=True)

    @guard.tool("Account {account_id} was updated.", proof="updated")
    def update_account(account_id: str) -> dict:
        # Call the real provider and return provider evidence.
        return {"updated": True}

    update_account(user_id)

    # Ask the model for untrusted text, then gate it.
    model_text = call_your_model(prompt)
    return guard.reply(model_text)
```

Use a separate `Guard` for each user/session/request boundary that must not share
evidence. Never expose one session's guard or data directory to another user.

The easy API is intended for a single turn at a time. `guard.reply()` completes
the current turn and automatically starts a new one. Tool calls and file reads
made after `reply()` belong to the next turn.

## Core API

Use `CoreGuard` when you need explicit turns, receipt objects, response
segments, answer objects, file references, or custom model adapters.

```python
from thistlegate import CoreGuard

guard = CoreGuard(data_dir="./thistlegate-data", strict=True)


@guard.tool(
    postcondition=lambda args, result: bool(result.get("message_id")),
    render_ok=lambda args, result: f"Email sent to {args['to']}.",
)
def send_email(to: str, body: str) -> dict:
    return {"message_id": "msg-123"}


turn = guard.begin_turn()
receipt = guard.call(
    "send_email",
    {"to": "bob@example.com", "body": "Hello"},
    turn,
)

answer = guard.render(
    [
        {"type": "action", "receipt": receipt.receipt_id},
        {"type": "fact", "text": "I also emailed Alice."},
    ],
    turn,
)

print(answer.text)
```

The output is labelled and includes the action ledger:

```text
[VERIFIED] Email sent to bob@example.com.
[BLOCKED: a claim was removed]

--- Action ledger ---
- send_email: OK (receipt 1a2b3c4d…)
```

The exact receipt prefix changes on every run.

### Core registration

The `guard.tool()` decorator takes:

```python
@guard.tool(
    postcondition=callable,
    render_ok=callable,
    mutating=True,
    idempotent=False,
)
def tool_name(...):
    ...
```

At present:

- `postcondition(args, result) -> bool` decides success.
- `render_ok(args, result) -> str` constructs the user-visible success sentence.
- `mutating` and `idempotent` are accepted by the API but do not currently change
  the execution or rendering behavior.
- Tool arguments and results must be JSON serializable.

The core API's `guard.call(tool_name, args_dict, turn)`:

- validates the arguments against the registered function signature;
- writes an intent record;
- executes the tool;
- writes an outcome record;
- returns a `Receipt`;
- does not re-raise `TimeoutError`, `TypeError`, `ValueError`, or ordinary
  exceptions from the tool. The receipt status records the failure.

Check `receipt.status`:

| Status | Meaning |
| --- | --- |
| `OK` | The tool returned and the postcondition was truthy. |
| `FAIL` | The tool failed or the postcondition was false. |
| `UNKNOWN` | The tool did not return a serializable result or raised a class that could make outcome uncertain. |

Do not blindly retry `UNKNOWN`; the action may have happened even though
thistlegate could not safely record the outcome.

Receipt IDs belong to a turn. Passing a receipt to `render()` with a different
turn produces a blocked action.

## Evidence and response segments

The core API renders a list of typed segments:

```python
answer = guard.render(
    [
        {"type": "action", "receipt": receipt.receipt_id},
        {"type": "fact", "text": "The release is planned for 2027."},
    ],
    turn,
)
```

Each segment is checked independently. Supported types are:

| Type | Required fields | Behavior |
| --- | --- | --- |
| `action` | `receipt` | Renders only if the receipt is in this turn and succeeded. |
| `quote` | `span` | Copies a complete sentence span from a registered file. |
| `value` | `span`, optional `text` | Renders a typed number span and its sentence context. |
| `calc` | `expr`, `inputs` | Calculates using numbers obtained from file spans. |
| `paraphrase` | `refs`, `text` | Requires references; optional NLI checker can accept or reject it. |
| `fact` | `text` | Subject to action filtering and optional external verification. |
| `chat` | `text` | Withheld or unverified unless the text contains an action or risk marker. |

Every segment can be rendered as:

- `VERIFIED`: evidence was found and checked.
- `CHECKED`: an optional checker accepted the claim.
- `UNVERIFIED`: no proof or checker result was available.
- `BLOCKED`: the claim was rejected or removed.

Labels are part of `answer.text`. The underlying `answer.segments` is useful
for application code that needs to inspect status without parsing text.

## File evidence

Register UTF-8 text files with `add_file()` or the easy API's `read()`:

```python
source_id = guard.read("finance.txt")
```

The ID looks like `s1`, `s2`, and so on. A file is split into:

- sentence spans such as `s1.1`, `s1.2`;
- typed number spans such as `s1.n1`, `s1.n2`.

For example:

```python
with open("finance.txt", "w", encoding="utf-8") as f:
    f.write("Revenue was $12500. Cost was $8000.")

source = guard.add_file("finance.txt")

answer = guard.render(
    [
        {"type": "quote", "span": f"{source}.1"},
        {"type": "value", "span": f"{source}.n1"},
    ],
    turn,
)

print(answer.text)
```

Number parsing supports:

- integers and decimals;
- comma-separated values;
- optional leading `-`;
- `$`, `€`, and `£`;
- `K`, `M`, `B`, `thousand`, `million`, `billion`, and `trillion`;
- percentage values.

The original number text is preserved in the answer. Internally, values are
represented as exact decimal strings to avoid floating-point rounding.

File snapshots are kept in memory for the lifetime of the `Guard`. The file
content and metadata are also stored in the local notary. Restarting with the
same `data_dir` does not reload files into the in-memory snapshot map, so
re-add files after creating a new `Guard`.

## Calculations

Calculations use only typed number spans from registered files:

```python
answer = guard.render(
    [
        {
            "type": "calc",
            "expr": "revenue - cost",
            "inputs": {
                "revenue": f"{source}.n1",
                "cost": f"{source}.n2",
            },
        }
    ],
    turn,
)
```

The expression is evaluated by a restricted calculator, not Python's arbitrary
`eval`. Supported operations are defined by the package implementation and
reject unknown identifiers and unsafe expressions.

Units are checked:

```python
# "Revenue $2 million. Cost $500K. Growth 5%."
revenue = f"{source}.n1"  # $2 million
cost = f"{source}.n2"     # $500K
growth = f"{source}.n3"   # 5%

# Allowed: both values have the same currency unit.
guard.render([{
    "type": "calc",
    "expr": "revenue - cost",
    "inputs": {"revenue": revenue, "cost": cost},
}], turn)

# Blocked: currency and percentage units do not match.
guard.render([{
    "type": "calc",
    "expr": "revenue + growth",
    "inputs": {"revenue": revenue, "growth": growth},
}], turn)
```

To use a calculation result, reference the checked answer rather than allowing
the model to invent a number.

## Connecting a model

### Easy model adapter

The easy API expects a model function with this shape:

```python
def model(prompt: str) -> str:
    ...
```

For example:

```python
def model(prompt: str) -> str:
    raw_text = call_provider(prompt)
    return raw_text

print(guard.ask(model, "What happened?"))
```

The prompt contains the current turn's action statuses and file evidence.
The model is instructed to quote file evidence using markers such as
`[s1.1]`. The model must not report actions; the application program supplies
the verified action sentence.

### Core model adapter

The core API adapter receives messages and a JSON schema:

```python
def model(messages, schema):
    raw_text, usage = call_provider(messages, schema)
    return raw_text, {
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
    }
```

Then:

```python
answer = guard.wrap(model).ask(
    "Did the email send?",
    turn=turn,
)
```

The wrapper:

1. sends receipts and file evidence to the model;
2. asks for JSON with a `segments` array;
3. retries once if the JSON is invalid;
4. renders the parsed segments;
5. returns an `Answer`.

The model adapter should return exactly a tuple:

```python
(raw_text, usage)
```

`usage` must be a mapping with optional `input_tokens` and `output_tokens`
integer values. Missing usage values are treated as zero.

The model can point to evidence using:

```json
{
  "segments": [
    {"type": "action", "receipt": "<receipt-id>"},
    {"type": "quote", "span": "s1.1"}
  ]
}
```

The schema passed to the adapter is available as `schema`; it describes the
supported segment fields.

## Strict mode and checkers

### Strict mode

The easy API defaults to `strict=True`. The core API defaults to
`strict=False`.

Strict mode hides ordinary unverified text with `[withheld]`. Non-strict mode
shows unverified text with `[UNVERIFIED]`.

```python
guard = Guard(strict=True)

answer = guard.render(
    [{"type": "fact", "text": "A set of primes is infinite."}],
    turn,
)
```

Strict mode does not prove a fact; it only prevents the program from displaying
text with no proof or checker result.

### Optional NLI checker

For paraphrases, supply an NLI function:

```python
def nli(source_text: str, claim: str) -> bool:
    # Return True only if the source supports the claim.
    return provider_entails(source_text, claim)


guard = CoreGuard(nli=nli)
```

The function is called as `nli(source_text, claim)`.

### Optional external verifier

For higher-risk facts, supply a verifier:

```python
def verifier(claim: str):
    passed = provider_checks(claim)
    tokens_used = 25
    return passed, tokens_used


guard = CoreGuard(
    verifier=verifier,
    verifier_max_tokens=50,
)
```

The verifier:

- receives only the text of the fact;
- is used for riskier facts containing indicators such as years, money,
  percentages, URLs, absolute words, or capitalized names;
- is constrained to a token budget equal to 14% of model tokens earned through
  `wrap().ask()`;
- does not run for `render()` calls made directly, because those calls earn no
  model-token budget;
- can return either `bool` or `(passed, tokens_used)`;
- is optional; no verifier is included.

A checker result is not an absolute truth guarantee. The checker can be wrong,
and the application remains responsible for validating its provider and policy.

## Answer objects and statuses

Core `Guard.render()` returns an `Answer`:

```python
answer = guard.render(segments, turn)
```

`Answer` fields:

| Field | Purpose |
| --- | --- |
| `answer.text` | Final labelled reply plus the action ledger. Show this to users. |
| `answer.segments` | The status and text of every segment, including blocked text. |
| `answer.ledger` | Receipts from the turn, including status and tool name. |

Do not show `answer.segments` text directly as a replacement for
`answer.text`; it can contain blocked or withheld text.

The easy API's `reply()` and `ask()` return strings. The core API's
`wrap().ask()` returns an `Answer`.

### Status labels

| Label | Meaning |
| --- | --- |
| `VERIFIED` | A receipt or file span supported the output. |
| `CHECKED` | A supplied checker accepted the output. |
| `UNVERIFIED` | No proof or checker result was available. |
| `BLOCKED` | Unsupported or rejected content was removed. |
| `FAILED` | A tool receipt did not indicate success. |
| `UNKNOWN` | A tool outcome could not be safely determined. |

`VERIFIED` means the evidence was found and the local checks passed. It does
not mean the underlying provider data is universally true.

## Turn and session lifecycle

### Core API

Create a turn before running tools:

```python
turn = guard.begin_turn()
receipt = guard.call("tool_name", {"arg": "value"}, turn)
answer = guard.render([...], turn)
```

A turn scopes receipts. A receipt created for one turn cannot authenticate an
action in a different turn.

Begin a new turn for a new request or model exchange:

```python
next_turn = guard.begin_turn()
```

### Easy API

The easy API creates an internal turn for you:

```python
guard.reply(text)
```

`reply()`:

1. renders every recorded action and supplied text;
2. verifies the local log;
3. returns checked output;
4. resets the internal turn.

The next tool call belongs to the next turn.

### Session isolation

Use one `Guard` per user/session boundary. When persisting a core guard log,
use one `data_dir` per user/session boundary and keep it private.

Data stored in `data_dir` includes:

- `chain.db`: the HMAC-chained receipt log;
- `head.json`: the log head/count;
- `.notary_key`: the local HMAC key;
- `blobs/`: argument, result, and file content blobs.

Protect this directory like application evidence.

## Error handling

### Easy API

The decorated tool call raises the original exception after recording it:

```python
@guard.tool("Email sent.", proof="message_id")
def send_email():
    raise TimeoutError("provider timed out")


try:
    send_email()
except TimeoutError:
    pass

print(guard.reply())
```

The reply reports the failed tool in the ledger rather than pretending the
action succeeded.

If a proof is missing, the result is considered failed:

```text
[FAILED] send_email did not succeed.
```

### Core API

The core dispatcher catches tool exceptions and returns a receipt. Exceptions
are not re-raised by `guard.call()`:

```python
receipt = guard.call("send_email", args, turn)

if receipt.status != "OK":
    # Handle timeout, provider failure, or failed postcondition.
    ...
```

For the core API, inspect `receipt.status` before rendering or retrying. A
provider call may have succeeded even if local evidence was incomplete.

## Limitations and security

Read these limitations before relying on thistlegate:

- **Not a security boundary.** Code that can read or modify `data_dir` can forge
  or alter evidence. Protect it with normal filesystem permissions.
- **Local notary, not distributed trust.** The default notary is process-local
  and uses a local HMAC key. It is intended to detect accidental or
  model-induced tampering, not a hostile administrator.
- **Not safe for multiple processes sharing one `data_dir`.** Concurrent
  writers can conflict or create inconsistent state.
- **No cross-process locking.** The in-process lock does not coordinate
  independent processes.
- **Not a provider-side transaction system.** A tool's postcondition decides
  success. A bad postcondition can create a false receipt.
- **No automatic retry policy.** thistlegate records outcomes but does not
  decide whether a provider action should be retried.
- **Action-claim filtering is heuristic.** The action filter uses an English
  word pattern and can miss claims or block valid sentences.
- **Model evidence selection can be irrelevant.** A model may point to real
  evidence that does not support the answer. Add checkers or policy-specific
  validation where needed.
- **File evidence is text only.** `add_file()` expects UTF-8 text.
- **File snapshots are not reloaded after restart.** Re-add files to a new
  `Guard`.
- **Log verification costs time.** The whole local log is checked on reads;
  long sessions can become slower.
- **No live model benchmark.** The package is alpha and does not claim a
  hallucination rate.
- **No runtime model provider integration.** You supply the model adapter.

For a deployment, keep evidence directories private, rotate or recreate them
according to your session policy, and treat the model, provider, and application
tool implementations as independent trust boundaries.

## Troubleshooting

### `ModuleNotFoundError: No module named 'thistlegate'`

Install the package:

```console
python -m pip install -e .
```

Or run from an environment where the project was installed.

### `ValueError: message uses {x}, which is not a parameter`

The easy API template references a parameter that does not exist on the
decorated function:

```python
@guard.tool("Sent to {to}.", proof="id")
def send_email(to):
    ...
```

Check spelling and the function signature.

### `TypeError: tools need plain named parameters`

Easy API tools cannot use positional-only parameters, `*args`, or `**kwargs`.
Use named parameters:

```python
def send_email(to, body):
    ...
```

### `TypeError: async tools are not supported yet`

The easy API does not support async functions. Call an async provider through a
normal synchronous wrapper or use the core API with the appropriate application
integration.

### The tool returned `UNKNOWN`

The result was not JSON serializable or its outcome could not be safely
recorded. Check:

- the provider call completed;
- the result contains only JSON-compatible values;
- the provider result is not an object that cannot be serialized.

Do not assume the action did not happen.

### The output says the log failed verification

The local HMAC chain or evidence did not verify. Possible causes include:

- editing `chain.db`, `head.json`, `.notary_key`, or a blob;
- deleting or truncating records;
- sharing a `data_dir` across processes;
- copying only part of the evidence directory.

Stop using that evidence and investigate the data directory. Do not trust the
answer.

### A file quote or value is blocked

Check:

- the file was added before rendering;
- the span ID is correct;
- the file is UTF-8 text;
- the file was not modified after its snapshot;
- the span is typed correctly (`.1` for a sentence, `.n1` for a number).

### A fact is blocked or withheld

The text may contain an action heuristic match, a risky fact, or no available
evidence. Check whether:

- the text should be a `quote`, `value`, `calc`, or `paraphrase`;
- a valid evidence reference was supplied;
- strict mode is enabled;
- an optional checker is configured.

## Development

Run tests from the repository root:

```console
python -m pip install -e .
python -m unittest discover -s tests -v
```

The test suite uses Python's standard `unittest` module and does not require
third-party test packages.

Build/install metadata is in `pyproject.toml`. Runtime code is in `src/`.

## Contributing and community

Contributions are welcome. Before opening a pull request, read
[CONTRIBUTING.md](CONTRIBUTING.md).

- Report bugs or request features through [GitHub Issues](https://github.com/Akinfiresoye-Victor/thistlegate/issues).
- Review the [Code of Conduct](CODE_OF_CONDUCT.md) before participating.
- Read [SECURITY.md](SECURITY.md) before reporting a vulnerability.
- Review [published releases](https://github.com/Akinfiresoye-Victor/thistlegate/releases) for changes.

## License

[MIT](LICENSE)
