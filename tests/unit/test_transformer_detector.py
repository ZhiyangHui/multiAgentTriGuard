# Score all token windows locally using the configured classifier and attack label.
def test_local_classifier_runs_on_torch_without_network(tmp_path):
    """构造微型本地模型验证推理链路，不把随机模型当作有效检测器。

    Exercise local inference with a tiny model without claiming detection quality.
    """
    import torch
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

    from backend.app.security.communication.transformer_detector import TransformerDetector

    vocabulary = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "hello", "world"]
    vocab = tmp_path / "vocab.txt"
    vocab.write_text("\n".join(vocabulary))
    BertTokenizer(vocab_file=str(vocab)).save_pretrained(tmp_path)
    config = BertConfig(
        vocab_size=len(vocabulary),
        hidden_size=16,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=32,
        num_labels=2,
    )
    model = BertForSequenceClassification(config)
    with torch.no_grad():
        model.classifier.weight.zero_()
        model.classifier.bias.copy_(torch.tensor([-5.0, 5.0]))
    model.save_pretrained(tmp_path, safe_serialization=True)
    detector = TransformerDetector(str(tmp_path), attack_label_id=1)
    assert detector.score("hello world " * 300) > 0.99
