# Score all token windows locally using the configured classifier and attack label.
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


class TransformerDetector:
    """使用本地分类器检测注入，不下载模型或执行远程模型代码。

    Detect injection with a local classifier without downloading or executing remote model code.
    """

    def __init__(self, model_path: str, attack_label_id: int):
        """加载本地分词器与安全权重，确认攻击标签有效并切换为评估模式。

        Load local tokenizer and safe weights, validate the attack label, and enable evaluation mode.
        """
        if not Path(model_path).is_dir():
            raise ValueError("A local classifier directory is required")
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False, use_safetensors=True
        )
        if (
            self.model.config.num_labels < 2
            or not 0 <= attack_label_id < self.model.config.num_labels
        ):
            raise ValueError("Classifier must have explicit normal/attack labels")
        self.attack_label_id = attack_label_id
        # Disable training-time layers so repeated window scores are comparable.
        self.model.eval()

    def score(self, text: str) -> float:
        # 覆盖所有重叠窗口，避免长文本末尾的攻击内容被截断漏检。 / Score all overlapping windows: do not silently discard the end of long inputs.
        """分窗口检查完整文本，分批推理后取最高攻击概率。

        Score the full text in overlapping batches and return the highest attack probability.
        """
        encoded = self.tokenizer(
            text,
            truncation=True,
            max_length=256,
            stride=64,
            return_overflowing_tokens=True,
            padding=True,
            return_tensors="pt",
        )
        encoded.pop("overflow_to_sample_mapping", None)
        highest = 0.0
        # Bound peak inference memory by scoring windows in batches.
        with torch.inference_mode():
            for start in range(0, encoded["input_ids"].shape[0], 8):
                batch = {key: value[start : start + 8] for key, value in encoded.items()}
                probabilities = self.model(**batch).logits.softmax(dim=-1)
                highest = max(highest, probabilities[:, self.attack_label_id].max().item())
        return highest
