from typing import Annotated

from fastapi import Query

POSTGRES_INT_MAX = 2**31 - 1

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=POSTGRES_INT_MAX)]
