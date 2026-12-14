from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AlertIncidentOut(BaseModel):
    """Serialized NOC alert incident"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_id: UUID
    hostname: str
    collector_node_id: str
    rule_code: str
    severity: str
    status: str
    summary: str
    trigger_value: float | None
    opened_at_utc: datetime
    acknowledged_at_utc: datetime | None
    resolved_at_utc: datetime | None
