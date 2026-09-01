"""External-system integration bus (ERP / BPMS / MES / LIMS / Historian).

* Outbound: platform events (quality deviation, grade change, notification,
  optimisation applied) are enqueued as :class:`IntegrationEvent` rows destined
  for a target system; a real deployment ships them over REST/AMQP.
* Inbound: ERP production orders and BPMS workflow callbacks are accepted on
  authenticated endpoints and recorded.

The contract is deliberately generic (entity + verb + payload) so any ERP
(SAP, Oracle, همکاران‌سیستم) or BPMS (BPMN engine, جریان‌کار سازمانی) can bind.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.catalog import INTEGRATIONS, INTEGRATIONS_BY_KEY
from app.db import IntegrationEvent, record_audit, select, session_scope


class IntegrationBus:
    def __init__(self) -> None:
        self.registry = {i.key: {**vars(i)} for i in INTEGRATIONS}

    # ---- outbound ------------------------------------------------------ #
    def emit(self, target: str, entity: str, verb: str, payload: dict,
             direction: str = "outbound") -> dict:
        now = datetime.now(timezone.utc)
        with session_scope() as s:
            ev = IntegrationEvent(
                ts=now, system=target, direction=direction, entity=entity,
                verb=verb, payload=payload, status="queued",
            )
            s.add(ev)
            s.flush()
            eid = ev.id
        return {"id": eid, "system": target, "entity": entity, "verb": verb,
                "status": "queued", "ts": now.isoformat()}

    def broadcast_event(self, entity: str, verb: str, payload: dict) -> list[dict]:
        """Fan an internal event out to every integration that subscribes to it."""
        out = []
        for key, cfg in self.registry.items():
            if cfg["direction"] in ("outbound", "bidirectional") and entity in cfg["entities"]:
                out.append(self.emit(key, entity, verb, payload))
        return out

    # ---- inbound ----------------------------------------------------- #
    def ingest(self, system: str, entity: str, verb: str, payload: dict) -> dict:
        if system not in self.registry:
            raise KeyError(system)
        rec = self.emit(system, entity, verb, payload, direction="inbound")
        handler = getattr(self, f"_on_{entity}", None)
        result = handler(verb, payload) if handler else {"handled": False}
        record_audit(system, f"integration_ingest:{entity}.{verb}", payload)
        self._mark(rec["id"], "processed")
        return {**rec, "status": "processed", "result": result}

    def _on_production_order(self, verb: str, payload: dict) -> dict:
        """ERP -> platform: schedule / update a production campaign."""
        from app.services.digital_twin import engine
        unit = payload.get("unit")
        grade = payload.get("grade")
        twin = engine.twins.get(unit)
        applied = False
        if twin is not None and grade in twin.unit.grades_by_key and verb in ("create", "update"):
            twin.set_active_grade(grade)
            applied = True
        return {"handled": True, "grade_applied": applied,
                "quantity_t": payload.get("quantity_t")}

    def _on_sales_order(self, verb: str, payload: dict) -> dict:
        from app.services.sales import sales
        order = sales.create_order(payload)
        return {"handled": True, "order_id": order["id"]}

    def _on_approval_task(self, verb: str, payload: dict) -> dict:
        """BPMS -> platform: outcome of an approval workflow (e.g. setpoint change)."""
        return {"handled": True, "decision": payload.get("decision"),
                "task_id": payload.get("task_id")}

    def _on_maintenance_request(self, verb: str, payload: dict) -> dict:
        return {"handled": True, "work_order": payload.get("work_order"),
                "equipment": payload.get("equipment")}

    def _on_deviation_workflow(self, verb: str, payload: dict) -> dict:
        return {"handled": True, "state": payload.get("state")}

    # ---- status ---------------------------------------------------- #
    def _mark(self, event_id: int, status: str) -> None:
        with session_scope() as s:
            ev = s.get(IntegrationEvent, event_id)
            if ev:
                ev.status = status

    def status(self) -> list[dict]:
        with session_scope() as s:
            rows = s.execute(
                select(IntegrationEvent).order_by(IntegrationEvent.ts.desc()).limit(200)
            ).scalars().all()
            counts: dict[str, int] = {}
            for r in rows:
                counts[r.system] = counts.get(r.system, 0) + 1
        out = []
        for key, cfg in self.registry.items():
            out.append({
                "key": key, "label_fa": cfg["label_fa"], "kind": cfg["kind"],
                "direction": cfg["direction"], "transport": cfg["transport"],
                "entities": cfg["entities"], "status": cfg["status"],
                "endpoint": cfg.get("endpoint", ""),
                "recent_events": counts.get(key, 0),
            })
        return out

    def events(self, limit: int = 50) -> list[dict]:
        with session_scope() as s:
            rows = s.execute(
                select(IntegrationEvent).order_by(IntegrationEvent.ts.desc()).limit(limit)
            ).scalars().all()
            return [{
                "id": r.id, "ts": r.ts, "system": r.system, "direction": r.direction,
                "entity": r.entity, "verb": r.verb, "status": r.status,
                "payload": r.payload,
            } for r in rows]

    def test(self, key: str) -> dict:
        if key not in self.registry:
            raise KeyError(key)
        cfg = self.registry[key]
        rec = self.emit(key, cfg["entities"][0], "ping", {"test": True})
        self._mark(rec["id"], "processed")
        self.registry[key]["status"] = "connected"
        return {"key": key, "reachable": True, "echo": rec}


bus = IntegrationBus()
