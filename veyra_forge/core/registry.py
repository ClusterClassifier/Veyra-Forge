"""Central ObjectRegistry managing human-readable IDs, immutable UUIDs, and referential integrity."""

from __future__ import annotations

import uuid as uuid_lib
from dataclasses import dataclass, field
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    EntityType,
    LifecycleState,
    RegistryIdentityError,
    ValidationResult,
)


@dataclass
class IdentityHistoryRecord:
    uuid: str
    old_human_id: str
    new_human_id: Optional[str]
    tick: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "uuid": self.uuid,
            "old_human_id": self.old_human_id,
            "new_human_id": self.new_human_id,
            "tick": self.tick,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IdentityHistoryRecord":
        return cls(
            uuid=str(data["uuid"]),
            old_human_id=str(data["old_human_id"]),
            new_human_id=data.get("new_human_id"),
            tick=int(data.get("tick", 0)),
            reason=str(data.get("reason", "")),
        )


@dataclass
class RegisteredObject:
    identity: EntityIdentity
    obj: Any
    lifecycle_state: LifecycleState = LifecycleState.ACTIVE


@dataclass(frozen=True)
class RelocationResult:
    appliance_uuid: str
    old_human_id: str
    new_human_id: str
    child_renames: dict[str, tuple[str, str]]  # child_uuid -> (old_id, new_id)


class ObjectRegistry:
    """Central identity, lifecycle, and parent-child authority for all simulation entities."""

    VALID_PARENT_TYPES: dict[EntityType, set[Optional[EntityType]]] = {
        EntityType.SUPPLY: {None},
        EntityType.DISTRIBUTION_BOARD: {None, EntityType.DISTRIBUTION_BOARD},
        EntityType.ROOM: {None},
        EntityType.CIRCUIT: {EntityType.ROOM},
        EntityType.NODE: {
            None,
            EntityType.SUPPLY,
            EntityType.DISTRIBUTION_BOARD,
            EntityType.CIRCUIT,
            EntityType.APPLIANCE,
            EntityType.MCB,
        },
        EntityType.CONNECTION: {None, EntityType.DISTRIBUTION_BOARD, EntityType.CIRCUIT},
        EntityType.MCB: {None, EntityType.CIRCUIT, EntityType.DISTRIBUTION_BOARD},
        EntityType.APPLIANCE: {EntityType.CIRCUIT},
        EntityType.SENSOR: {
            EntityType.APPLIANCE,
            EntityType.ROOM,
            EntityType.CIRCUIT,
            EntityType.SUPPLY,
            EntityType.DISTRIBUTION_BOARD,
        },
        EntityType.ACTUATOR: {EntityType.APPLIANCE},
        EntityType.FAULT: {None},
    }

    def __init__(self) -> None:
        self._objects_by_uuid: dict[str, RegisteredObject] = {}
        self._uuid_by_human_id: dict[str, str] = {}
        self._objects_by_type: dict[EntityType, dict[str, RegisteredObject]] = {
            t: {} for t in EntityType
        }
        self._children_by_parent_uuid: dict[str, set[str]] = {}
        self._id_counters: dict[str, int] = {}
        self._retired_human_ids: set[str] = set()
        self._historical_identities: dict[str, list[IdentityHistoryRecord]] = {}

    def _next_counter(self, scope_key: str) -> int:
        val = self._id_counters.get(scope_key, 0) + 1
        self._id_counters[scope_key] = val
        return val

    def _format_id(
        self, entity_type: EntityType, parent_human_id: Optional[str], num: int
    ) -> str:
        if entity_type == EntityType.ROOM:
            return f"R{num:02d}"
        if entity_type == EntityType.CIRCUIT:
            return f"{parent_human_id}-C{num:02d}"
        if entity_type == EntityType.APPLIANCE:
            return f"{parent_human_id}-A{num:02d}"
        if entity_type == EntityType.SENSOR:
            return f"{parent_human_id}-S{num:02d}"
        if entity_type == EntityType.ACTUATOR:
            return f"{parent_human_id}-X{num:02d}"
        if entity_type == EntityType.FAULT:
            return f"FLT-{num:06d}"
        if entity_type == EntityType.DISTRIBUTION_BOARD:
            return f"DB{num:02d}"
        if entity_type == EntityType.MCB:
            return f"MCB-{parent_human_id}" if parent_human_id else f"MCB-{num:03d}"
        if entity_type == EntityType.SUPPLY:
            return f"SUP-{num:02d}"
        if entity_type == EntityType.NODE:
            return f"ND-{num:04d}"
        if entity_type == EntityType.CONNECTION:
            return f"ED-{num:04d}"
        return f"ENT-{num:04d}"

    def allocate_id(
        self,
        entity_type: EntityType,
        parent_uuid: Optional[str] = None,
        *,
        preferred_human_id: Optional[str] = None,
        model_version: str = "1.0.0",
    ) -> EntityIdentity:
        parent_human_id: Optional[str] = None
        if parent_uuid is not None:
            parent_rec = self._objects_by_uuid.get(parent_uuid)
            if parent_rec is None:
                raise RegistryIdentityError(
                    f"Parent UUID '{parent_uuid}' not found when allocating {entity_type.value}"
                )
            parent_human_id = parent_rec.identity.human_id

        if preferred_human_id is not None:
            if (
                preferred_human_id in self._uuid_by_human_id
                or preferred_human_id in self._retired_human_ids
            ):
                raise RegistryIdentityError(
                    f"Human ID '{preferred_human_id}' is already in use or retired"
                )
            human_id = preferred_human_id
            # Bump counter if preferred_human_id has a trailing numeric suffix
            scope_key = f"{entity_type.value}:{parent_human_id or 'ROOT'}"
            digits = ""
            for ch in reversed(human_id):
                if ch.isdigit():
                    digits = ch + digits
                else:
                    break
            if digits:
                self._id_counters[scope_key] = max(
                    self._id_counters.get(scope_key, 0), int(digits)
                )
        else:
            scope_key = f"{entity_type.value}:{parent_human_id or 'ROOT'}"
            while True:
                num = self._next_counter(scope_key)
                candidate = self._format_id(entity_type, parent_human_id, num)
                if (
                    candidate not in self._uuid_by_human_id
                    and candidate not in self._retired_human_ids
                ):
                    human_id = candidate
                    break

        return EntityIdentity(
            human_id=human_id,
            uuid=str(uuid_lib.uuid4()),
            entity_type=entity_type,
            parent_uuid=parent_uuid,
            model_version=model_version,
        )

    def register(
        self,
        obj: Any,
        identity: EntityIdentity,
        lifecycle_state: LifecycleState = LifecycleState.ACTIVE,
    ) -> None:
        if identity.uuid in self._objects_by_uuid:
            raise RegistryIdentityError(
                f"Duplicate UUID '{identity.uuid}'", component_id=identity.human_id
            )
        if identity.human_id in self._uuid_by_human_id:
            raise RegistryIdentityError(
                f"Duplicate human_id '{identity.human_id}'",
                component_id=identity.human_id,
            )
        if identity.human_id in self._retired_human_ids:
            raise RegistryIdentityError(
                f"Cannot reuse retired human_id '{identity.human_id}'",
                component_id=identity.human_id,
            )

        parent_type: Optional[EntityType] = None
        if identity.parent_uuid is not None:
            parent_rec = self._objects_by_uuid.get(identity.parent_uuid)
            if parent_rec is None:
                raise RegistryIdentityError(
                    f"Unknown parent_uuid '{identity.parent_uuid}' for '{identity.human_id}'",
                    component_id=identity.human_id,
                )
            parent_type = parent_rec.identity.entity_type

        allowed = self.VALID_PARENT_TYPES.get(identity.entity_type, {None})
        if parent_type not in allowed:
            raise RegistryIdentityError(
                f"Invalid parent type {parent_type} for {identity.entity_type.value} '{identity.human_id}'",
                component_id=identity.human_id,
            )

        rec = RegisteredObject(
            identity=identity, obj=obj, lifecycle_state=lifecycle_state
        )
        self._objects_by_uuid[identity.uuid] = rec
        self._uuid_by_human_id[identity.human_id] = identity.uuid
        self._objects_by_type[identity.entity_type][identity.uuid] = rec
        if identity.parent_uuid is not None:
            self._children_by_parent_uuid.setdefault(identity.parent_uuid, set()).add(
                identity.uuid
            )

    def get_by_id(self, human_id: str) -> Any:
        uid = self._uuid_by_human_id.get(human_id)
        if uid is None:
            raise RegistryIdentityError(
                f"Unknown human_id '{human_id}'", component_id=human_id
            )
        return self._objects_by_uuid[uid].obj

    def get_by_uuid(self, uid: str) -> Any:
        rec = self._objects_by_uuid.get(uid)
        if rec is None:
            raise RegistryIdentityError(f"Unknown UUID '{uid}'", component_id=uid)
        return rec.obj

    def get_record(self, id_or_uuid: str) -> RegisteredObject:
        if id_or_uuid in self._objects_by_uuid:
            return self._objects_by_uuid[id_or_uuid]
        uid = self._uuid_by_human_id.get(id_or_uuid)
        if uid is not None and uid in self._objects_by_uuid:
            return self._objects_by_uuid[uid]
        raise RegistryIdentityError(
            f"Unknown entity identifier '{id_or_uuid}'", component_id=id_or_uuid
        )

    def resolve_identifier(self, id_or_uuid: str) -> EntityIdentity:
        return self.get_record(id_or_uuid).identity

    def get_all_by_type(self, entity_type: EntityType) -> list[Any]:
        recs = list(self._objects_by_type.get(entity_type, {}).values())
        recs.sort(key=lambda r: r.identity.human_id)
        return [r.obj for r in recs if r.lifecycle_state != LifecycleState.ARCHIVED]

    def get_children_uuids(self, parent_uuid: str) -> list[str]:
        return sorted(self._children_by_parent_uuid.get(parent_uuid, set()))

    def relocate_appliance(
        self,
        appliance_uuid: str,
        new_circuit_uuid: str,
        new_node_uuid: str,
        tick: int = 0,
    ) -> RelocationResult:
        rec = self._objects_by_uuid.get(appliance_uuid)
        if rec is None or rec.identity.entity_type != EntityType.APPLIANCE:
            raise RegistryIdentityError(f"Appliance '{appliance_uuid}' not found")
        circuit_rec = self._objects_by_uuid.get(new_circuit_uuid)
        if circuit_rec is None or circuit_rec.identity.entity_type != EntityType.CIRCUIT:
            raise RegistryIdentityError(f"Target circuit '{new_circuit_uuid}' not found")

        old_identity = rec.identity
        old_parent_uuid = old_identity.parent_uuid
        if old_parent_uuid and old_parent_uuid in self._children_by_parent_uuid:
            self._children_by_parent_uuid[old_parent_uuid].discard(appliance_uuid)

        # Retire old human ID and allocate new location-encoded ID preserving UUID
        self._uuid_by_human_id.pop(old_identity.human_id, None)
        self._retired_human_ids.add(old_identity.human_id)

        new_circuit_human_id = circuit_rec.identity.human_id
        scope_key = f"{EntityType.APPLIANCE.value}:{new_circuit_human_id}"
        while True:
            num = self._next_counter(scope_key)
            candidate = self._format_id(EntityType.APPLIANCE, new_circuit_human_id, num)
            if (
                candidate not in self._uuid_by_human_id
                and candidate not in self._retired_human_ids
            ):
                new_human_id = candidate
                break

        new_identity = EntityIdentity(
            human_id=new_human_id,
            uuid=old_identity.uuid,
            entity_type=EntityType.APPLIANCE,
            parent_uuid=new_circuit_uuid,
            model_version=old_identity.model_version,
        )
        rec.identity = new_identity
        self._uuid_by_human_id[new_human_id] = appliance_uuid
        self._children_by_parent_uuid.setdefault(new_circuit_uuid, set()).add(
            appliance_uuid
        )
        self._historical_identities.setdefault(appliance_uuid, []).append(
            IdentityHistoryRecord(
                uuid=appliance_uuid,
                old_human_id=old_identity.human_id,
                new_human_id=new_human_id,
                tick=tick,
                reason="relocated",
            )
        )

        # Update appliance object attributes
        app_obj = rec.obj
        app_obj.identity = new_identity
        app_obj.circuit_uuid = new_circuit_uuid
        app_obj.room_uuid = circuit_rec.obj.room_uuid
        app_obj.terminal_node_uuid = new_node_uuid

        # Rename child sensors and actuators while preserving their UUIDs
        child_renames: dict[str, tuple[str, str]] = {}
        for child_uid in sorted(self._children_by_parent_uuid.get(appliance_uuid, set())):
            child_rec = self._objects_by_uuid[child_uid]
            child_old_id = child_rec.identity.human_id
            self._uuid_by_human_id.pop(child_old_id, None)
            self._retired_human_ids.add(child_old_id)
            c_scope = f"{child_rec.identity.entity_type.value}:{new_human_id}"
            while True:
                c_num = self._next_counter(c_scope)
                c_cand = self._format_id(
                    child_rec.identity.entity_type, new_human_id, c_num
                )
                if (
                    c_cand not in self._uuid_by_human_id
                    and c_cand not in self._retired_human_ids
                ):
                    c_new_id = c_cand
                    break
            c_new_ident = EntityIdentity(
                human_id=c_new_id,
                uuid=child_uid,
                entity_type=child_rec.identity.entity_type,
                parent_uuid=appliance_uuid,
                model_version=child_rec.identity.model_version,
            )
            child_rec.identity = c_new_ident
            child_rec.obj.identity = c_new_ident
            if hasattr(child_rec.obj, "parent_id"):
                child_rec.obj.parent_id = new_human_id
            self._uuid_by_human_id[c_new_id] = child_uid
            self._historical_identities.setdefault(child_uid, []).append(
                IdentityHistoryRecord(
                    uuid=child_uid,
                    old_human_id=child_old_id,
                    new_human_id=c_new_id,
                    tick=tick,
                    reason="parent_relocated",
                )
            )
            child_renames[child_uid] = (child_old_id, c_new_id)

        return RelocationResult(
            appliance_uuid=appliance_uuid,
            old_human_id=old_identity.human_id,
            new_human_id=new_human_id,
            child_renames=child_renames,
        )

    def remove(self, uid: str, cascade: bool = False, tick: int = 0) -> list[str]:
        rec = self._objects_by_uuid.get(uid)
        if rec is None:
            raise RegistryIdentityError(f"Cannot remove unknown UUID '{uid}'")
        children = list(self._children_by_parent_uuid.get(uid, set()))
        active_children = [
            c
            for c in children
            if c in self._objects_by_uuid
            and self._objects_by_uuid[c].lifecycle_state != LifecycleState.ARCHIVED
        ]
        if active_children and not cascade:
            raise RegistryIdentityError(
                f"Cannot remove '{rec.identity.human_id}' while {len(active_children)} child entities exist (use cascade=True)",
                component_id=rec.identity.human_id,
            )

        removed_uuids: list[str] = []
        for child_uid in active_children:
            removed_uuids.extend(self.remove(child_uid, cascade=True, tick=tick))

        rec.lifecycle_state = LifecycleState.ARCHIVED
        old_id = rec.identity.human_id
        self._uuid_by_human_id.pop(old_id, None)
        self._retired_human_ids.add(old_id)
        self._objects_by_type[rec.identity.entity_type].pop(uid, None)
        if rec.identity.parent_uuid and rec.identity.parent_uuid in self._children_by_parent_uuid:
            self._children_by_parent_uuid[rec.identity.parent_uuid].discard(uid)
        self._historical_identities.setdefault(uid, []).append(
            IdentityHistoryRecord(
                uuid=uid,
                old_human_id=old_id,
                new_human_id=None,
                tick=tick,
                reason="removed",
            )
        )
        removed_uuids.append(uid)
        return removed_uuids

    def validate_integrity(self) -> ValidationResult:
        errors: list[str] = []
        for uid, rec in self._objects_by_uuid.items():
            if rec.lifecycle_state == LifecycleState.ARCHIVED:
                continue
            if self._uuid_by_human_id.get(rec.identity.human_id) != uid:
                errors.append(
                    f"ID/UUID mismatch for {rec.identity.human_id} ({uid})"
                )
            if rec.identity.parent_uuid is not None:
                parent = self._objects_by_uuid.get(rec.identity.parent_uuid)
                if parent is None or parent.lifecycle_state == LifecycleState.ARCHIVED:
                    errors.append(
                        f"Dangling parent_uuid {rec.identity.parent_uuid} on {rec.identity.human_id}"
                    )
        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def get_hierarchy_snapshot(self) -> dict[str, Any]:
        by_type: dict[str, list[dict[str, Any]]] = {}
        for etype in EntityType:
            items = []
            for rec in sorted(
                self._objects_by_type[etype].values(),
                key=lambda r: r.identity.human_id,
            ):
                if rec.lifecycle_state == LifecycleState.ARCHIVED:
                    continue
                items.append(
                    {
                        "human_id": rec.identity.human_id,
                        "uuid": rec.identity.uuid,
                        "parent_uuid": rec.identity.parent_uuid,
                        "state": rec.lifecycle_state.value,
                        "model_version": rec.identity.model_version,
                    }
                )
            by_type[etype.value] = items
        return {
            "entities": by_type,
            "retired_human_id_count": len(self._retired_human_ids),
        }

    def serialize_metadata(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "id_counters": dict(self._id_counters),
            "retired_human_ids": sorted(self._retired_human_ids),
            "historical_identities": {
                uid: [r.to_dict() for r in recs]
                for uid, recs in sorted(self._historical_identities.items())
            },
            "identities": {
                uid: rec.identity.to_dict()
                for uid, rec in sorted(self._objects_by_uuid.items())
                if rec.lifecycle_state != LifecycleState.ARCHIVED
            },
        }

    def restore_metadata(self, data: dict[str, Any]) -> None:
        self._id_counters = {
            str(k): int(v) for k, v in data.get("id_counters", {}).items()
        }
        self._retired_human_ids = set(data.get("retired_human_ids", []))
        self._historical_identities = {
            str(uid): [IdentityHistoryRecord.from_dict(r) for r in recs]
            for uid, recs in data.get("historical_identities", {}).items()
        }
