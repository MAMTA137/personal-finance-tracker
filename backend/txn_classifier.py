"""Local AI categorizer for shops the rules don't recognise.

Uses Qwen/Qwen2.5-1.5B-Instruct (Apache 2.0), an instruction-tuned language model,
running on this machine (Apple GPU or CPU). It is told the user's category list,
with a short description of each, and must answer with one of those names.
Runs offline after the first download (~3 GB).
"""
import threading

MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
# Exact version (Hugging Face commit) this app was tested with, so a new upload
# by the model authors can't silently change results.
MODEL_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

# A few worked examples, so the model answers with just a category name.
_EXAMPLES = [
    ("UPI-BLINKIT-PAYU@HDFCBANK | payee: Blinkit", "Groceries"),
    ("UPI-RAMESH KUMAR-9876543210@ybl | payee: Ramesh Kumar", "To a Person"),
    ("UPI/DR/631766712211/AKASH/YESB/paytm.s22e/Paid | payee: Akash", "To a Person"),
    ("UPI-INOX LEISURE-inox@icici | payee: Inox Leisure", "Entertainment & Subscriptions"),
    ("UPI/DR/630103603329/SAGAR CAFE/YESB/sagarcafe/Paid | payee: Sagar Cafe", "Food & Dining"),
    ("UPI/DR/631536427539/MANJUNAT/UBIN/8088652430/Paid | payee: Manjunat | UPI ID: 8088652430", "To a Person"),
    ("UPI/DR/666579063565/Pani Pur/YESB/q942767202/Paid | payee: Pani Pur | UPI ID: q942767202 | "
     "paid at a shop's QR code | amount: Rs 20", "Food & Dining"),
    ("UPI/DR/629887184656/VODAFON E/HSBC/viposvf@hs/Sent | payee: Vodafon E | UPI ID: viposvf@hs | "
     "amount: Rs 532", "Bills & Recharges"),
]

_lock = threading.Lock()
_model = None
_tokenizer = None


def _load():
    """Load the model once, lazily, on first use."""
    global _model, _tokenizer
    if _model is not None:
        return
    with _lock:
        if _model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        dtype = torch.float16 if device == "mps" else torch.float32

        def load(local_only):
            tok = AutoTokenizer.from_pretrained(MODEL, revision=MODEL_REVISION, local_files_only=local_only)
            mdl = AutoModelForCausalLM.from_pretrained(MODEL, revision=MODEL_REVISION, dtype=dtype,
                                                       local_files_only=local_only)
            return tok, mdl

        try:
            tokenizer, model = load(local_only=True)   # offline, from the local cache
        except Exception:
            tokenizer, model = load(local_only=False)  # first run: download once
        _tokenizer, _model = tokenizer, model.to(device).eval()


def _system_prompt(categories):
    lines = "\n".join(f"- {name}: {hint}" if hint else f"- {name}" for name, hint in categories)
    return ("You categorize transactions from Indian bank and UPI statements. Use your knowledge of Indian "
            "brands and what the payee's name suggests. Answer with exactly one category name from this list "
            "and nothing else:\n" + lines)


def classify(description, payee, categories, context=''):
    """Pick a category for one transaction.

    description: the bank's text; payee: a readable payee name; context: extra facts
    such as the UPI ID, "paid at a shop's QR code" and the amount;
    categories: [(name, short description or ''), ...] the model must choose from.
    Returns one of the category names, or None if the answer wasn't one of them.
    """
    _load()
    import torch

    messages = [{"role": "system", "content": _system_prompt(categories)}]
    for question, answer in _EXAMPLES:
        messages += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    messages.append({"role": "user", "content": f"{description} | payee: {payee}" + (f" | {context}" if context else "")})

    text = _tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = _tokenizer(text, return_tensors="pt").to(_model.device)
    with torch.no_grad():
        output = _model.generate(**inputs, max_new_tokens=12, do_sample=False,
                                 pad_token_id=_tokenizer.eos_token_id)
    answer = _tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    names = sorted((name for name, _ in categories), key=len, reverse=True)   # longest first
    lowered = answer.lower()
    for name in names:
        if lowered.startswith(name.lower()):
            return name
    for name in names:
        if name.lower() in lowered:
            return name
    return None
