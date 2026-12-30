
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.workspace import Workspace
from app.models.workspace_member import WorkspaceMember


async def ensure_default_workspace(
    db: AsyncSession,
    user: User,
) -> Workspace:
    """
    Ensure that a user has at least one workspace.
    Create a personal workspace if none exists.
    """

    result = await db.execute(
        select(WorkspaceMember.id)
        .where(WorkspaceMember.user_id == user.id)
        .limit(1)
    )

    existing_membership = result.scalar_one_or_none()

    if existing_membership is not None:
        workspace_result = await db.execute(
            select(Workspace)
            .join(
                WorkspaceMember,
                WorkspaceMember.workspace_id == Workspace.id,
            )
            .where(WorkspaceMember.user_id == user.id)
            .limit(1)
        )

        return workspace_result.scalar_one()

    owner_name = user.full_name or "My"

    workspace_name = f"{owner_name}'s Workspace"

    slug_base = re.sub(
        r"[^a-z0-9]+",
        "-",
        owner_name.lower(),
    ).strip("-") or "workspace"

    workspace_slug = (
        f"{slug_base}-{uuid.uuid4().hex[:8]}"
    )

    workspace = Workspace(
        name=workspace_name,
        slug=workspace_slug,
        created_by=user.id,
    )

    db.add(workspace)
    await db.flush()

    membership = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=user.id,
        role="owner",
    )

    db.add(membership)
    await db.flush()

    return workspace
