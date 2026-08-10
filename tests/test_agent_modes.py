# -*- coding: utf-8 -*-
"""扩展2：agent 模式分发（debate/explainability）测试，mock LLM 依赖。"""
from unittest import mock

from finpilot.agent import graph


class _FakeDebate:
    research_data = "研究数据"
    bull_arguments = ["看多论点1"]
    bear_arguments = ["看空论点1"]
    risk_assessment = "风险中等"
    final_decision = "建议关注"
    confidence = 0.7
    evidence_chain = [{"step": "s1"}]

    def to_dict(self):
        return {"question": "q", "decision": self.final_decision}


class _FakeReport:
    def to_dict(self):
        return {"factors": [{"name": "营收", "value": 1.0}], "evidence": [], "explanation": "推理说明"}


class _FakeAgent:
    def invoke(self, state, config=None):
        state.update({
            "answer": "标准答案", "intent": "react", "confidence": 0.6,
            "react_steps": [{"action": "nl2sql", "action_input": "x", "observation": "o"}],
            "tool_result": {},
        })
        return state


class _Config:
    def __init__(self, agent_type):
        self.agent_type = agent_type


class TestAgentModeDispatch:
    def test_debate_mode(self):
        with mock.patch("finpilot.agent.debate.run_debate", return_value=_FakeDebate()):
            r = graph.run_agent("分析某公司", tenant_id="t1", user_id="u1",
                                db=None, agent_config=_Config("debate"))
        assert r["intent"] == "debate"
        assert "多智能体辩论" in r["answer"]
        assert r["confidence"] == 0.7
        assert r["tool_result"]["debate"]["decision"] == "建议关注"

    def test_explainability_mode_attaches_report(self):
        with mock.patch("finpilot.agent.explainability.explain_decision", return_value=_FakeReport()):
            with mock.patch("finpilot.agent.graph.build_agent", return_value=_FakeAgent()):
                r = graph.run_agent("问题", tenant_id="t1", user_id="u1",
                                    db=None, agent_config=_Config("explainability"))
        assert r["answer"] == "标准答案"
        assert r["explanation"]["explanation"] == "推理说明"

    def test_default_react_unchanged(self):
        with mock.patch("finpilot.agent.graph.build_agent", return_value=_FakeAgent()):
            r = graph.run_agent("问题", tenant_id="t1", user_id="u1",
                                db=None, agent_config=None)
        assert r["answer"] == "标准答案"
        assert "explanation" not in r

    def test_unknown_type_falls_back_to_react(self):
        with mock.patch("finpilot.agent.graph.build_agent", return_value=_FakeAgent()):
            r = graph.run_agent("问题", tenant_id="t1", user_id="u1",
                                db=None, agent_config=_Config("weird"))
        assert r["answer"] == "标准答案"
