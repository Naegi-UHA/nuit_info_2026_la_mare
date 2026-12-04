"""Processus séparé du modèle Oculus : un plantage natif n'arrête pas le jeu.

Protocole : une ligne JSON par message sur l'entrée et la sortie standard.
"""

import json
import logging
import os
from pathlib import Path
import struct
import sys

from backend.tools.emit import threshold
from backend.tools.sensors.hf_detector import MODEL_DIR, check_loading, free_ram_mb


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _model_class() -> type:
    """Classe de la fiche models/oculus/README.md."""
    import torch
    from torch import nn
    from transformers import AutoConfig, AutoModel, PreTrainedModel

    class DesklibAIDetectionModel(PreTrainedModel):
        config_class = AutoConfig

        def __init__(self, config):
            super().__init__(config)
            self.model = AutoModel.from_config(config)
            self.classifier = nn.Linear(config.hidden_size, 1)
            self.init_weights()

        def forward(self, input_ids=None, attention_mask=None, **kwargs):
            outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)
            last_hidden = outputs[0]
            mask_expanded = attention_mask.unsqueeze(-1).expand(last_hidden.size()).float()
            sum_embeddings = torch.sum(last_hidden * mask_expanded, dim=1)
            sum_mask = torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
            pooled = sum_embeddings / sum_mask
            pooled = pooled.to(self.classifier.weight.dtype)
            logits = self.classifier(pooled)
            return {"logits": logits}

    return DesklibAIDetectionModel


def load_weights_without_mmap(model, path: Path) -> dict[str, list[str]]:
    """Lit model.safetensors tenseur par tenseur.

    La lecture « mmap » de from_pretrained provoque une violation d'accès sur ce
    poste. Renvoie les écarts de clés et de formes ; rien n'est ignoré en silence.
    """
    import torch

    expected = model.state_dict()  # mêmes mémoires que les paramètres
    with path.open("rb") as handle:
        size = struct.unpack("<Q", handle.read(8))[0]
        header = json.loads(handle.read(size))
        header.pop("__metadata__", None)
        info = {
            "missing_keys": sorted(set(expected) - set(header)),
            "unexpected_keys": sorted(set(header) - set(expected)),
            "mismatched_keys": [
                name for name, meta in header.items()
                if name in expected
                and (meta["dtype"] != "F32" or list(expected[name].shape) != meta["shape"])
            ],
        }
        if any(info.values()):
            return info
        for name, meta in sorted(header.items(), key=lambda item: item[1]["data_offsets"]):
            start, end = meta["data_offsets"]
            buffer = bytearray(end - start)
            handle.seek(8 + size + start)
            if handle.readinto(buffer) != len(buffer):
                raise OSError("model.safetensors tronqué")
            with torch.no_grad():
                expected[name].copy_(
                    torch.frombuffer(buffer, dtype=torch.float32).reshape(meta["shape"])
                )
    return info


MODES = ("float32", "bfloat16", "int8")


def _quantize_linears(model) -> None:
    """int8 dynamique (torch.ao.quantization.quantize_dynamic), couche par couche.

    Une couche à la fois : le pic de RAM reste bas. Le classifieur final reste
    en float32 (son poids est lu par forward()).
    """
    import torch
    from torch import nn
    from torch.ao.quantization import quantize_dynamic

    for name, module in list(model.named_modules()):
        for child_name, child in list(module.named_children()):
            if isinstance(child, nn.Linear) and f"{name}.{child_name}".strip(".") != "classifier":
                wrapped = quantize_dynamic(nn.Sequential(child.float()), {nn.Linear}, dtype=torch.qint8)
                setattr(module, child_name, wrapped[0])
    model.float()  # le reste (plongements, normalisations) en float32


def _build(directory: Path, mode: str):
    import torch
    from transformers import AutoConfig, AutoTokenizer

    needed = threshold(f"oculus_ram_{mode}_mo")
    free = free_ram_mb()
    # OCULUS_MESURE=1 : script de mesure seulement, jamais en jeu.
    if free is not None and free < needed and os.environ.get("OCULUS_MESURE") != "1":
        raise MemoryError(f"RAM libre insuffisante pour {mode} : {free:.0f} Mo < {needed:.0f} Mo")
    collector = _Collector()
    logger = logging.getLogger("transformers")
    logger.addHandler(collector)
    previous = torch.get_default_dtype()
    try:
        tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
        config = AutoConfig.from_pretrained(directory, local_files_only=True)
        # Construit directement en bfloat16 : jamais de copie float32 complète.
        # La config impose son dtype (float32) à la construction : on le remplace aussi.
        if mode != "float32":
            torch.set_default_dtype(torch.bfloat16)
            config.dtype = torch.bfloat16
        model = _model_class()(config)
        torch.set_default_dtype(previous)
        info = load_weights_without_mmap(model, directory / "model.safetensors")
    finally:
        torch.set_default_dtype(previous)
        logger.removeHandler(collector)
    check_loading(info, collector.messages)
    if mode == "int8":
        _quantize_linears(model)
    model.eval()
    return tokenizer, model


def load_model(directory: Path = MODEL_DIR, modes: tuple[str, ...] | None = None):
    """Charge le modèle local ; renvoie (texte, remplissage) -> P(IA).

    Ordre : float32 si la RAM le permet, puis bfloat16, puis int8 dynamique,
    puis abandon propre. Un mode léger n'est tenté que s'il a été validé
    (dérive mesurée par scripts/mesure_oculus_leger.py, voir weights.yaml).
    """
    if not (directory / "model.safetensors").is_file():
        raise FileNotFoundError("model.safetensors introuvable")
    if modes is None:
        forced = os.environ.get("OCULUS_MODE")
        modes = (forced,) if forced else ("float32", *threshold_list("oculus_modes_legers_valides"))
    import torch

    errors = []
    for mode in modes:
        try:
            tokenizer, model = _build(directory, mode)
        except MemoryError as error:
            errors.append(str(error))
            continue
        break
    else:
        raise MemoryError(" ; ".join(errors) or "aucun mode autorisé")
    load_model.mode = mode
    max_tokens = int(threshold("oculus_tokens_max"))

    def predict(text: str, pad: bool = False) -> float:
        inputs = tokenizer(
            text, return_tensors="pt", truncation=True, max_length=max_tokens,
            padding="max_length" if pad else False,
        )
        with torch.inference_mode():
            logits = model(**inputs)["logits"].squeeze(-1)
        return float(torch.sigmoid(logits.float()).item())

    return predict


def _rss_mb(peak: bool = False) -> float:
    try:
        import psutil
        info = psutil.Process().memory_info()
        return getattr(info, "peak_wset", info.rss) / 2**20 if peak else info.rss / 2**20
    except Exception:
        return 0.0


def threshold_list(name: str) -> list[str]:
    from backend.scoring.settings import load_weights
    return [m for m in load_weights()["seuils"].get(name, []) if m in MODES]


def main() -> int:
    channel = sys.stdout
    sys.stdout = sys.stderr  # seul le protocole sort sur le canal

    def send(message: dict) -> None:
        channel.write(json.dumps(message) + "\n")
        channel.flush()

    try:
        predict = load_model()
    except Exception as error:
        send({"error": f"{type(error).__name__} : {error}"[:300]})
        return 1
    send({"ready": True, "mode": getattr(load_model, "mode", "float32"), "ram_mo": round(_rss_mb()), "pic_mo": round(_rss_mb(peak=True))})
    for line in sys.stdin:
        try:
            request = json.loads(line)
            send({"p": predict(request["text"], request.get("pad", False))})
        except Exception as error:
            send({"error": f"{type(error).__name__} : {error}"[:300]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
