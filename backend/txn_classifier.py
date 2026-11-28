"""Local transaction classifier for Indian bank statements.

Uses the SahilGoel/indian-txn-classifier LoRA adapter (MIT) on top of
Qwen/Qwen2.5-0.5B (Apache 2.0). Runs fully offline after the first download.
"""
import json
import re
import threading

BASE_MODEL = "Qwen/Qwen2.5-0.5B"
ADAPTER_REPO = "SahilGoel/indian-txn-classifier"
ADAPTER_SUBFOLDER = "lora-adapter"
# Exact versions (Hugging Face commits) this app was tested with, so a new
# upload by the model authors can't silently change results.
BASE_MODEL_REVISION = "060db6499f32faf8b98477b0a26969ef7d8b9987"
ADAPTER_REVISION = "4bf4772603ab7abec9e814500973a880d1235a1a"

SYSTEM_PROMPT = (
    "You are a bank transaction classifier for Indian bank statements. "
    "Given a raw transaction description, infer both its category and the actual "
    "company when evidence exists. Respond with ONLY a JSON object: "
    '{"category": "<category>", "company_name": "<company_or_null>", '
    '"is_income": false, "confidence": 0.0}.'
)

_lock = threading.Lock()
_model = None
_tokenizer = None
_device = None


def _load():
    """Load the model once, lazily, on first use."""
    global _model, _tokenizer, _device
    if _model is not None:
        return
    with _lock:
        if _model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from peft import PeftModel

        _device = "mps" if torch.backends.mps.is_available() else "cpu"

        def load(local_only):
            tok = AutoTokenizer.from_pretrained(ADAPTER_REPO, subfolder=ADAPTER_SUBFOLDER,
                                                revision=ADAPTER_REVISION, local_files_only=local_only)
            base = AutoModelForCausalLM.from_pretrained(BASE_MODEL, dtype=torch.float32,
                                                        revision=BASE_MODEL_REVISION,
                                                        local_files_only=local_only)
            # Only adapter_config.json + adapter_model.safetensors are fetched here.
            mdl = PeftModel.from_pretrained(base, ADAPTER_REPO, subfolder=ADAPTER_SUBFOLDER,
                                            revision=ADAPTER_REVISION, local_files_only=local_only)
            return tok, mdl

        try:
            tokenizer, model = load(local_only=True)   # offline, from the local cache
        except Exception:
            tokenizer, model = load(local_only=False)  # first run: download once
        model = model.merge_and_unload().to(_device).eval()
        _tokenizer, _model = tokenizer, model


def _parse(text):
    match = re.search(r"\{.*?\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def classify(description):
    """Classify one raw transaction description.

    Returns a dict: category, company_name, is_income, confidence, raw.
    """
    _load()
    import torch

    prompt = f"### System:\n{SYSTEM_PROMPT}\n\n### Input:\n{description}\n\n### Output:\n"
    inputs = _tokenizer(prompt, return_tensors="pt").to(_device)
    with torch.no_grad():
        output = _model.generate(
            **inputs,
            max_new_tokens=100,
            do_sample=False,
            pad_token_id=_tokenizer.eos_token_id,
        )
    generated = _tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    parsed = _parse(generated) or {}
    return {
        "category": parsed.get("category") or "unclassified",
        "company_name": parsed.get("company_name"),
        "is_income": bool(parsed.get("is_income", False)),
        "confidence": float(parsed.get("confidence") or 0.0),
        "raw": generated.strip(),
    }
