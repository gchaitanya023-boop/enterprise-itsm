from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class DepartmentIn(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=100,
            pattern=r"^[^\x00-\x1f]+$",
        ),
    ]


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
