import os
import re
import random
import torch
import torch.nn as nn


PROMPTS = [
    "die vernunft ist",
    "der mensch erkennt",
    "was ist wahrheit",
    "am euter der ziege",
    "vermögen und entwöhnung",
    "das wesen der dinge",
    "wer sich selbst kennt",
]


def load_model(v5_dir: str) -> dict:
    from tokenizers import ByteLevelBPETokenizer

    vocab_path  = os.path.join(v5_dir, "vocab.json")
    merges_path = os.path.join(v5_dir, "merges.txt")
    ckpt_path   = os.path.join(v5_dir, "diogenes_epoch55.pt")

    tokenizer = ByteLevelBPETokenizer(vocab_path, merges_path)
    assert tokenizer.get_vocab_size() == 8296, f"Vocab mismatch: {tokenizer.get_vocab_size()}"

    vocab_size  = 8296
    embed_dim   = 512
    num_heads   = 8
    num_layers  = 8
    context_len = 64
    dropout     = 0.1

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    class DiogenesTransformer(nn.Module):
        def __init__(self):
            super().__init__()
            self.embedding     = nn.Embedding(vocab_size, embed_dim)
            self.pos_embedding = nn.Embedding(context_len, embed_dim)
            encoder_layer = nn.TransformerEncoderLayer(
                d_model=embed_dim, nhead=num_heads,
                dim_feedforward=embed_dim * 4,
                dropout=dropout, batch_first=True,
            )
            self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
            self.norm   = nn.LayerNorm(embed_dim)
            self.output = nn.Linear(embed_dim, vocab_size)

        def forward(self, x):
            B, T = x.shape
            tok = self.embedding(x)
            pos = self.pos_embedding(torch.arange(T, device=x.device))
            x   = tok + pos
            mask = nn.Transformer.generate_square_subsequent_mask(T, device=x.device)
            x = self.transformer(x, mask=mask, is_causal=True)
            x = self.norm(x)
            return self.output(x)

    model = DiogenesTransformer().to(device)
    checkpoint = torch.load(ckpt_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model"])
    model.eval()
    print(f"[Diogenes] Modell geladen — Epoch {checkpoint.get('epoch', '?')} auf {device}")

    return {
        "model": model,
        "tokenizer": tokenizer,
        "device": device,
        "context_len": context_len,
    }


def generate_raw(model_data: dict, prompt: str | None = None,
                 length: int = 40, temperature: float = 0.9) -> str:
    if prompt is None:
        prompt = random.choice(PROMPTS)

    model     = model_data["model"]
    tokenizer = model_data["tokenizer"]
    device    = model_data["device"]
    ctx_len   = model_data["context_len"]

    tokens = tokenizer.encode(prompt).ids
    window = tokens[-ctx_len:]

    with torch.no_grad():
        result = prompt
        for _ in range(length):
            x = torch.tensor([window]).to(device)
            logits      = model(x)
            next_logits = logits[0, -1, :] / temperature
            probs       = torch.softmax(next_logits, dim=-1)
            next_token  = torch.multinomial(probs, 1).item()
            result     += tokenizer.decode([next_token])
            window      = window[1:] + [next_token]

    # Trim to last complete sentence
    matches = list(re.finditer(r"[.!?]", result))
    if matches:
        result = result[: matches[-1].end()].strip()

    return result
