"""Ingestion repository — maps rex payload to Neo4j graph mutations.

Follows the ordered execution pipeline defined in
.claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

from app.repositories.base import BaseRepository
from app.schemas.ingestion import AssociationSchema


class IngestionRepository(BaseRepository):
    """Handles all Cypher operations for the rex ingestion pipeline."""

    async def merge_class_node(self, name: str) -> None:
        await self.run_query(
            "MERGE (c:Class {name: $name})",
            {"name": name},
        )

    async def merge_enum_node(self, name: str) -> None:
        await self.run_query(
            "MERGE (e:Enum {name: $name})",
            {"name": name},
        )

    async def merge_primitive_type_node(self, name: str) -> None:
        await self.run_query(
            "MERGE (p:PrimitiveType {name: $name})",
            {"name": name},
        )

    async def merge_class_mask_node(self, name: str) -> None:
        await self.run_query(
            "MERGE (m:ClassMask {name: $name})",
            {"name": name},
        )

    async def merge_inherits(
        self, child_name: str, child_label: str, parent_label: str, parent_name: str | None = None
    ) -> None:
        if parent_name:
            await self.run_query(
                f"MATCH (child:{child_label} {{name: $child_name}}) "
                f"MATCH (parent:{parent_label} {{name: $parent_name}}) "
                "MERGE (child)-[:INHERITS {minCardinality: 1, maxCardinality: '1'}]->(parent)",
                {"child_name": child_name, "parent_name": parent_name},
            )
        else:
            await self.run_query(
                f"MATCH (child:{child_label} {{name: $child_name}}) "
                f"MATCH (parent:{parent_label}) "
                "MERGE (child)-[:INHERITS {minCardinality: 1, maxCardinality: '1'}]->(parent)",
                {"child_name": child_name},
            )

    async def merge_class_attribute(
        self, attr_name: str, class_name: str, class_label: str
    ) -> None:
        await self.run_query(
            f"MATCH (c:{class_label} {{name: $class_name}}) "
            "MERGE (a:ClassAttribute {name: $attr_name}) "
            "MERGE (a)-[:BELONGS_TO {minCardinality: 1, maxCardinality: '*'}]->(c)",
            {"attr_name": attr_name, "class_name": class_name},
        )

    async def merge_valued_by(self, attr_name: str, type_name: str, type_label: str) -> None:
        await self.run_query(
            "MATCH (a:ClassAttribute {name: $attr_name}) "
            f"MATCH (t:{type_label} {{name: $type_name}}) "
            "MERGE (a)-[:VALUED_BY {minCardinality: 1, maxCardinality: '1'}]->(t)",
            {"attr_name": attr_name, "type_name": type_name},
        )

    async def merge_relation_and_references(self, assoc: AssociationSchema) -> None:
        src = assoc.src
        tgt = assoc.tgt
        src_max = str(src.class_max) if src.class_max is not None else "*"
        tgt_max = str(tgt.class_max) if tgt.class_max is not None else "*"
        await self.run_query(
            "MATCH (src:Class {name: $src_name}) "
            "MATCH (tgt:Class {name: $tgt_name}) "
            "MERGE (r:Relation) "
            "MERGE (ref_src:RelationClassReference {min: $src_min, max: $src_max_str}) "
            "MERGE (ref_tgt:RelationClassReference {min: $tgt_min, max: $tgt_max_str}) "
            "MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: '1'}]->(ref_src) "
            "MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: '1'}]->(ref_tgt) "
            "MERGE (ref_src)-[:REFERS_TO {minCardinality: 1, maxCardinality: '1'}]->(src) "
            "MERGE (ref_tgt)-[:REFERS_TO {minCardinality: 1, maxCardinality: '1'}]->(tgt)",
            {
                "src_name": src.class_name,
                "tgt_name": tgt.class_name,
                "src_min": src.class_min,
                "tgt_min": tgt.class_min,
                "src_max_str": src_max,
                "tgt_max_str": tgt_max,
            },
        )

    async def merge_use_case(self, identifier: str, name: str) -> None:
        await self.run_query(
            "MERGE (uc:UseCase {identifier: $identifier, name: $name})",
            {"identifier": identifier, "name": name},
        )

    async def merge_actor(self, identifier: str, name: str, description: str) -> None:
        await self.run_query(
            "MERGE (a:Actor {identifier: $identifier}) "
            "ON CREATE SET a.name = $name, a.description = $description "
            "ON MATCH SET a.name = coalesce(a.name, $name), a.description = coalesce(a.description, $description)",
            {"identifier": identifier, "name": name, "description": description},
        )

    async def merge_event(self, identifier: str, name: str) -> None:
        await self.run_query(
            "MERGE (e:Event {identifier: $identifier, name: $name})",
            {"identifier": identifier, "name": name},
        )

    async def merge_event_step(
        self,
        step_code: str,
        description: str,
        category: str | None,
        class_name: str | None,
        next_step: str | None,
    ) -> None:
        await self.run_query(
            "MERGE (s:Step {step_code: $step_code, description: $description}) "
            "ON CREATE SET s.category = $category, s.class_name = $class_name, "
            "s.next_step = $next_step "
            "ON MATCH SET s.category = coalesce(s.category, $category), "
            "s.class_name = coalesce(s.class_name, $class_name), "
            "s.next_step = coalesce(s.next_step, $next_step)",
            {
                "step_code": step_code,
                "description": description,
                "category": category,
                "class_name": class_name,
                "next_step": next_step,
            },
        )

    async def link_use_case_to_event(self, uc_identifier: str, event_identifier: str) -> None:
        await self.run_query(
            "MATCH (uc:UseCase {identifier: $uc_id}) "
            "MATCH (e:Event {identifier: $event_id}) "
            "MERGE (uc)-[:HAS_EVENT {minCardinality: 1, maxCardinality: '*'}]->(e)",
            {"uc_id": uc_identifier, "event_id": event_identifier},
        )

    async def link_actor_to_event(self, actor_identifier: str, event_identifier: str) -> None:
        await self.run_query(
            "MATCH (a:Actor {identifier: $actor_id}) "
            "MATCH (e:Event {identifier: $event_id}) "
            "MERGE (a)-[:TRIGGERS {minCardinality: 1, maxCardinality: '*'}]->(e)",
            {"actor_id": actor_identifier, "event_id": event_identifier},
        )

    async def link_event_to_step(
        self, event_identifier: str, step_code: str, description: str
    ) -> None:
        await self.run_query(
            "MATCH (e:Event {identifier: $event_id}) "
            "MATCH (s:Step {step_code: $step_code, description: $step_desc}) "
            "MERGE (e)-[:HAS_STEP {minCardinality: 1, maxCardinality: '*'}]->(s)",
            {"event_id": event_identifier, "step_code": step_code, "step_desc": description},
        )
