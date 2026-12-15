"""상위 검색 결과의 이진 성공 여부를 위한 선택적 검수."""

from .case_comparison import compare_cases
from .gate import Gate, GateError, check_gate
from .comparison import Comparison, ReviewRequest, compare
from .provenance import Audit, AuditedPair, AuditError, audit, snapshot
from .protection import Protection
from .sensitivity import Sensitivity
from .diagnosis import Diagnosis, QueryDiagnosis
from .regression import Regression, check, check_cases
from .rerank import RerankError, RerankVerification, verify_rerank
from .stress import StressError, StressResult, stress_test
from .stress_replay import ReplayResult, replay_failure

__version__ = "0.12.0"
__all__ = [
    "Audit",
    "AuditedPair",
    "AuditError",
    "audit",
    "snapshot",
    "Comparison",
    "ReviewRequest",
    "compare",
    "compare_cases",
    "Regression",
    "Protection",
    "Sensitivity",
    "Diagnosis",
    "QueryDiagnosis",
    "RerankError",
    "RerankVerification",
    "verify_rerank",
    "StressError",
    "StressResult",
    "stress_test",
    "ReplayResult",
    "replay_failure",
    "check",
    "check_gate",
    "Gate",
    "GateError",
    "check_cases",
]
