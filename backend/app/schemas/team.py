from pydantic import BaseModel

from app.models import Category
from app.schemas.user import TeamId


class RouteItem(BaseModel):
    category: Category
    team_id: TeamId | None
