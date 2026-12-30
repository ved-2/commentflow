from types import SimpleNamespace
import uuid

import pytest
from fastapi import HTTPException

from app.api.deps import WorkspaceContext
from app.api.v1.endpoints import knowledge
from app.schemas.knowledge import GroundedAnswerRequest


class EmptyDatabase:
    async def execute(self, _statement):
        raise AssertionError("No ownership query expected")


class MissingScopeResult:
    def scalar_one_or_none(self):
        return None


class MissingScopeDatabase:
    async def execute(self, _statement):
        return MissingScopeResult()


@pytest.mark.asyncio
async def test_answer_endpoint_returns_safe_abstention_when_assessment_disabled(
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    request = GroundedAnswerRequest(query="What happened?")
    workspace = WorkspaceContext(
        workspace=SimpleNamespace(id=workspace_id),
        membership=SimpleNamespace(),
    )

    async def no_results(*_args, **_kwargs):
        return []

    monkeypatch.setattr(knowledge, "search_hybrid_chunks", no_results)
    monkeypatch.setattr(knowledge.settings, "CONTEXT_EXPANSION_ENABLED", False)
    monkeypatch.setattr(knowledge.settings, "EVIDENCE_ASSESSMENT_ENABLED", False)

    response = await knowledge.generate_grounded_knowledge_answer(
        request,
        workspace=workspace,
        db=EmptyDatabase(),
    )

    data = response["data"]
    assert data["answer"] is None
    assert data["is_abstained"] is True
    assert data["generation_status"] == "abstained"
    assert data["evidence_assessment"]["assessment_status"] == "disabled"


@pytest.mark.asyncio
async def test_answer_endpoint_rejects_video_outside_workspace():
    request = GroundedAnswerRequest(
        query="What happened?",
        video_id=uuid.uuid4(),
    )
    workspace = WorkspaceContext(
        workspace=SimpleNamespace(id=uuid.uuid4()),
        membership=SimpleNamespace(),
    )

    with pytest.raises(HTTPException) as error:
        await knowledge.generate_grounded_knowledge_answer(
            request,
            workspace=workspace,
            db=MissingScopeDatabase(),
        )

    assert error.value.status_code == 404
