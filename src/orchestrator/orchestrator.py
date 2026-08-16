"""Phase 7 pipeline coordinator. It does not write output files."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import Tier1Cache, metrics
from src.context import ContextBuilder
from src.evaluation import Evaluator
from src.reasoning import ConfidenceEngine, DecisionReasoner, EvidenceAggregator
from src.state import MessageState
from src.state.schemas import Action, FinalPrediction, MessageType, RawMessage
from .activation_gate import ActivationGate
from .routing_rules import content_fallback, preference_fallback, trust_fallback


class RouterOrchestrator:
    def __init__(
        self,
        context_builder: ContextBuilder,
        content_analyst: ContentMediaAnalyst,
        trust_analyst: TrustContextAnalyst,
        preference_analyst: UserPreferenceAnalyst,
        *,
        model_router=None,
        cache=None,
    ) -> None:
        self.context_builder = context_builder
        self.content_analyst, self.trust_analyst, self.preference_analyst = content_analyst, trust_analyst, preference_analyst
        self.gate = ActivationGate()
        self.aggregator = EvidenceAggregator()
        self.reasoner = DecisionReasoner(model_router=model_router, cache=cache)
        self.confidence = ConfidenceEngine()
        self.evaluator = Evaluator()
        self._tier1: Tier1Cache | None = Tier1Cache(cache) if cache is not None else None

    def process(self, message: RawMessage) -> MessageState:
        state = MessageState(raw=message)

        # ── Tier-1 Cache Check ─────────────────────────────────────────────
        if self._tier1 is not None:
            cached = self._tier1.get(message)
            if cached is not None:
                metrics.record("tier1", hit=True)
                state.output = FinalPrediction(
                    message_id=message.message_id,
                    action=Action(cached["action"]),
                    message_type=MessageType(cached["message_type"]),
                    reason=cached["reason"],
                    confidence=cached["confidence"],
                    evidence_message_ids=cached["evidence_message_ids"],
                )
                # Synthesise a pre-passed evaluation — only clean outputs are stored in Tier-1
                from src.state.schemas import EvaluationState
                state.evaluation = EvaluationState(
                    schema_valid=True,
                    confidence_valid=True,
                    reason_valid=True,
                    evidence_valid=True,
                    contradiction_detected=False,
                    warnings=[],
                )
                state.execution_trace["workers_skipped"].append("tier1_cache_hit")
                return state
            metrics.record("tier1", hit=False)

        # ── Full Pipeline ──────────────────────────────────────────────────
        plan = self.gate.plan(message)
        state.execution_trace["workers_skipped"].extend(plan.skipped)
        try:
            state.context = self.context_builder.build(message)
            state.execution_trace["workers_executed"].append("context_builder")
        except Exception:
            state.execution_trace["errors_recovered"].append("CONTEXT_BUILD_FAILED")
            raise

        work = {
            "content_media": (self.content_analyst.analyze, (message,)),
            "trust_context": (self.trust_analyst.analyze, (message, state.context)),
            "user_preference": (self.preference_analyst.analyze, (message, state.context)),
        }
        fallbacks = {"content_media": content_fallback, "trust_context": trust_fallback, "user_preference": preference_fallback}
        results = {}
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(work[name][0], *work[name][1]): name for name in plan.workers}
            for future in as_completed(futures):
                name = futures[future]
                try:
                    results[name] = future.result()
                    state.execution_trace["workers_executed"].append(name)
                except Exception:
                    results[name] = fallbacks[name]()
                    state.execution_trace["fallbacks_triggered"].append(f"{name}_fallback")
                    state.execution_trace["errors_recovered"].append(f"{name.upper()}_FAILED")

        state.content_media, state.trust_context, state.user_preference = (
            results["content_media"], results["trust_context"], results["user_preference"]
        )
        state.aggregated = self.aggregator.aggregate(state.content_media, state.trust_context, state.user_preference)
        state.reasoning = self.reasoner.decide(state.aggregated, state.content_media)
        confidence = self.confidence.calculate(
            state.aggregated, state.content_media, state.trust_context, state.user_preference, state.execution_trace
        )
        evidence_ids = ";".join(state.aggregated.evidence_message_ids) or "none"
        prediction = FinalPrediction(
            message.message_id, state.reasoning.action, state.reasoning.message_type,
            state.reasoning.reason, confidence, evidence_ids,
        )
        valid_ids = {row["message_id"] for row in self.context_builder.joins.history_by_user.get(message.user_id, [])}
        state.evaluation, calibrated = self.evaluator.evaluate(prediction, state.reasoning, state.aggregated, valid_ids)
        state.output = FinalPrediction(
            message.message_id, prediction.action, prediction.message_type,
            prediction.reason, calibrated, prediction.evidence_message_ids,
        )

        # ── Store in Tier-1 Cache ──────────────────────────────────────────
        if self._tier1 is not None and state.evaluation and all([
            state.evaluation.schema_valid,
            state.evaluation.confidence_valid,
            state.evaluation.reason_valid,
            state.evaluation.evidence_valid,
            not state.evaluation.contradiction_detected,
        ]):
            self._tier1.set(message, Tier1Cache.to_dict(
                action=state.output.action.value,
                message_type=state.output.message_type.value,
                reason=state.output.reason,
                confidence=state.output.confidence,
                evidence_ids=state.output.evidence_message_ids,
            ))

        return state
