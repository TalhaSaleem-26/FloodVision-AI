from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert

from app.integrations.intelligence import Area, IntelligenceSettings, discover
from app.models.identity import Membership
from app.models.intelligence import Notification, WatchRun, WatchZone
from app.services.orchestration import now


@dataclass(frozen=True)
class Lease:
    id: UUID
    claim: UUID
    area: Area


def reserve(sessions):
    moment = now()
    with sessions.begin() as db:
        previous = db.scalar(select(WatchRun).where(WatchRun.state == "running", WatchRun.lease_until <= moment)
                             .order_by(WatchRun.lease_until).limit(1).with_for_update(skip_locked=True))
        token = uuid4()
        if previous:
            zone = db.get(WatchZone, previous.zone_id)
            if previous.attempts >= 3 or not zone.enabled:
                previous.state, previous.claim, previous.lease_until = "unavailable", None, None
                return None
            previous.attempts += 1
            previous.claim, previous.lease_until = token, moment + timedelta(seconds=90)
            run = previous
        else:
            zone = db.scalar(select(WatchZone).where(WatchZone.enabled.is_(True), WatchZone.next_check <= moment)
                             .where(~exists().where(WatchRun.zone_id == WatchZone.id, WatchRun.state == "running"))
                             .order_by(WatchZone.next_check).limit(1).with_for_update(skip_locked=True))
            if zone is None:
                return None
            run = WatchRun(id=uuid4(), zone_id=zone.id, workspace_id=zone.workspace_id, scheduled_at=zone.next_check,
                           state="running", claim=token, attempts=1, lease_until=moment + timedelta(seconds=90))
            db.add(run)
            zone.next_check = moment + timedelta(hours=zone.interval_hours)
        day = run.scheduled_at.date()
        return Lease(run.id, token, Area(bounds=zone.bounds, start=day - timedelta(days=7), end=day))


def tick(sessions, settings: IntelligenceSettings):
    if not settings.scheduler_enabled or settings.provider_mode == "disabled":
        return
    lease = reserve(sessions)
    if lease is None:
        return
    context = discover(settings, lease.area)
    with sessions.begin() as db:
        run = db.get(WatchRun, lease.id, with_for_update=True)
        if run.claim != lease.claim or run.lease_until <= now():
            return
        zone = db.get(WatchZone, run.zone_id, with_for_update=True)
        available = any(state in {"available", "simulated"} for state in (context.catalog, context.weather, context.river))
        run.context = context.model_dump(mode="json")
        if zone.enabled and not available and run.attempts < 3:
            run.lease_until = now() + timedelta(minutes=5 * run.attempts)
            return
        run.state = "succeeded" if zone.enabled and available else "unavailable"
        run.claim = run.lease_until = None
        if run.state != "succeeded":
            return
        zone.last_success = context.retrieved_at
        if zone.notify and context.mode != "fixture":
            recipients = list(db.scalars(select(Membership.user_id).where(Membership.workspace_id == zone.workspace_id)))
            for scene in context.scenes:
                for recipient in recipients:
                    db.execute(insert(Notification).values(
                        id=uuid4(), workspace_id=zone.workspace_id, zone_id=zone.id, recipient_id=recipient,
                        scene_id=scene.id, title="Sentinel-1 acquisition discovered",
                    ).on_conflict_do_nothing(index_elements=["zone_id", "recipient_id", "scene_id"]))
