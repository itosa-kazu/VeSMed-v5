"""The new search of 写法约定 t6h section 12 (``python -m v8.ask ... --search s12``), as far as it is built.

Section 12's numbers are all in model_config.yaml's ``inference_config`` (0.1, 12 导语: 「本节涉及的全部数值参数统一存放在
model/model_config.yaml 的 inference_config 段，程序直接读取、不硬编码」); the model loader has checked them key by key
(``model_config``) and hung them on the Model.  Nothing of 12.1–12.4 is built yet: the new path copies
inference_config into the result as read, says which steps are built (none) and where it stops (12.1 第 1 条), and
stops there by name with its own exit code.  The old search (``--search old``, the default) does not come here.
"""
from __future__ import annotations

EXIT_NOT_BUILT = 4          # ask's exit code when the new path stops at a step not built yet (0 done, 1 crash, 3 time)
BUILT: tuple[str, ...] = ()  # the steps of section 12 built so far, in order
NEXT = "12.1 第 1 条"         # the first step not built: where the new path stops


def run(model, res: dict) -> str:
    """Fill ``res["s12"]`` from the loaded model (``background_schema.Model``); give the words it stops with."""
    cfg = model.config
    words = f"新路（约定 t6h 第 12 节）没搭完：已搭的步骤：{'、'.join(BUILT) or '无'}；停在：{NEXT}"
    res["s12"] = {
        "inference_config": dict(cfg.inference),
        "config_file": cfg.file,
        "built": list(BUILT),
        "stopped_at": NEXT,
        "stop": words,
        "exit_code": EXIT_NOT_BUILT,
        "counts": {"not_built": 1},
    }
    return words
