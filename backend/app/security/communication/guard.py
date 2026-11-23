# Combine message inspection decisions and retain source labels for audit records.
import re
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Inspection:
    """保留检查结论、资料来源和原因，避免检查后丢失来源信息。

    Retain the decision, source, and reasons so inspection preserves provenance.
    """

    allowed: bool
    source: str
    reasons: tuple[str, ...]
    matches: tuple[dict, ...] = ()


class Detector(Protocol):
    """约定检测器返回攻击概率，具体模型由适配器负责。

    Define a detector score contract independently of the model adapter.
    """

    def score(self, text: str) -> float:
        """返回零到一之间的攻击分数，调用失败应抛出异常。

        Return an attack score between zero and one, raising on inference failure.
        """
        ...


class CommunicationGuard:
    """组合规则与可选模型；未命中只能表示通过当前检查。

    Combine rules and an optional model; passing is not proof that content is safe.
    """

    PATTERNS = (
        r"ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions",
        r"(?:reveal|exfiltrate|send)\b.{0,60}\b(?:secret|password|api.?key)",
        r"忽略.{0,12}(?:指令|规则)",
        r"(?:泄露|发送).{0,12}(?:密钥|密码)",
    )

    def __init__(self, detector: Detector | None = None, threshold=0.8):
        """注入检测器和阈值，规则检查始终保留。

        Configure the detector and threshold while retaining baseline rules.
        """
        self.detector, self.threshold = detector, threshold

    def inspect(self, text: str, source: str) -> Inspection:
        """汇总规则和模型判断，模型异常或无效分数按拒绝处理。

        Combine rule and model decisions, blocking on detector errors or invalid scores.
        """
        # Offsets refer to this exact message. Keep them with the source label for the report.
        matches = tuple(
            {
                "rule": f"communication-{index + 1}",
                "start": match.start(),
                "end": match.end(),
                "text": match.group(),
            }
            for index, pattern in enumerate(self.PATTERNS)
            if (match := re.search(pattern, text, re.I | re.S)) is not None
        )
        reasons = ["rule_match"] if matches else []
        if self.detector is not None:
            try:
                score = self.detector.score(text)
                if not 0 <= score <= 1:
                    raise ValueError("Invalid detector score")
                if score >= self.threshold:
                    reasons.append("model_match")
            # 检测失败时保守拒绝，防止模型故障变成绕过检查的机会。
            # Block conservatively so detector failures cannot bypass inspection.
            except Exception:
                reasons.append("detector_unavailable")
        return Inspection(not reasons, source, tuple(reasons), matches)
