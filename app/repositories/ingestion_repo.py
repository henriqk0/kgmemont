"""Ingestion repository — maps rex payload to Neo4j graph mutations.

Follows the ordered execution pipeline defined in
.claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

from app.ontology.registry import NODE_LABELS
from app.repositories.base import BaseRepository
from app.schemas.ingestion import AssociationSchema

# Labels the ingestion pipeline may instantiate. Every label interpolated into a
# Cypher query is checked against this registry-derived whitelist before use.
_ALLOWED_LABELS = frozenset(NODE_LABELS)


def _ensure_allowed_label(label: str, context: str) -> None:
    if label not in _ALLOWED_LABELS:
        raise ValueError(
            f"Label '{label}' is not registered in the ontology; cannot build '{context}'."
        )


class IngestionRepository(BaseRepository):
    """Handles all Cypher operations for the rex ingestion pipeline."""

    # -- Domain narrative & requirements -------------------------------------

    async def merge_domain_narrative(self, narrative: str) -> None:
        await self.run_query(
            "MERGE (n:DomainNarrative {name: 'domain'}) "
            "SET n.narrative = $narrative",
            {"narrative": narrative},
        )

    async def merge_functional_requirement(
        self,
        code: str,
        description: str,
        objective: str,
        priority: str,
        actor_name: str,
    ) -> None:
        await self.run_query(
            "MERGE (fr:FunctionalRequirement {code: $code}) "
            "SET fr.description = $description, "
            "fr.objective = $objective, "
            "fr.priority = $priority, "
            "fr.actor_name = $actor_name",
            {
                "code": code,
                "description": description,
                "objective": objective,
                "priority": priority,
                "actor_name": actor_name,
            },
        )

    async def merge_business_rule(self, code: str, description: str) -> None:
        await self.run_query(
            "MERGE (br:BusinessRule {code: $code}) "
            "SET br.description = $description",
            {"code": code, "description": description},
        )

    async def link_depends_on(self, from_code: str, to_code: str) -> None:
        await self.run_query(
            "MATCH (a:FunctionalRequirement {code: $from_code}) "
            "MATCH (b:FunctionalRequirement {code: $to_code}) "
            "MERGE (a)-[:DEPENDS_ON {minCardinality: 0, maxCardinality: '*'}]->(b)",
            {"from_code": from_code, "to_code": to_code},
        )

    async def link_applies(self, fr_code: str, br_code: str) -> None:
        await self.run_query(
            "MATCH (a:FunctionalRequirement {code: $fr_code}) "
            "MATCH (b:BusinessRule {code: $br_code}) "
            "MERGE (a)-[:APPLIES {minCardinality: 0, maxCardinality: '*'}]->(b)",
            {"fr_code": fr_code, "br_code": br_code},
        )

    # -- Class model ----------------------------------------------------------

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
        _ensure_allowed_label(child_label, "INHERITS child")
        _ensure_allowed_label(parent_label, "INHERITS parent")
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

    async def merge_class_attribute(self, attr_name: str, class_name: str) -> None:
        await self.run_query(
            "MATCH (c:Class {name: $class_name}) "
            "MERGE (a:ClassAttribute {owner: $class_name, name: $attr_name}) "
            "MERGE (a)-[:BELONGS_TO {minCardinality: 1, maxCardinality: '*'}]->(c)",
            {"attr_name": attr_name, "class_name": class_name},
        )

    async def merge_valued_by(
        self, attr_name: str, owner: str, type_name: str, type_label: str
    ) -> None:
        _ensure_allowed_label(type_label, "VALUED_BY target")
        await self.run_query(
            "MATCH (a:ClassAttribute {owner: $owner, name: $attr_name}) "
            f"MATCH (t:{type_label} {{name: $type_name}}) "
            "MERGE (a)-[:VALUED_BY {minCardinality: 1, maxCardinality: '1'}]->(t)",
            {"attr_name": attr_name, "owner": owner, "type_name": type_name},
        )

    async def merge_relation_and_references(self, assoc: AssociationSchema) -> None:
        src = assoc.src
        tgt = assoc.tgt
        identifier = f"{src.class_name}->{tgt.class_name}"
        src_ref_id = f"{identifier}:src"
        tgt_ref_id = f"{identifier}:tgt"
        src_max = str(src.class_max) if src.class_max is not None else "*"
        tgt_max = str(tgt.class_max) if tgt.class_max is not None else "*"
        await self.run_query(
            "MATCH (src:Class {name: $src_name}) "
            "MATCH (tgt:Class {name: $tgt_name}) "
            "MERGE (r:Relation {identifier: $identifier}) "
            "MERGE (ref_src:RelationClassReference {identifier: $src_ref_id}) "
            "SET ref_src.min = $src_min, ref_src.max = $src_max_str "
            "MERGE (ref_tgt:RelationClassReference {identifier: $tgt_ref_id}) "
            "SET ref_tgt.min = $tgt_min, ref_tgt.max = $tgt_max_str "
            "MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: '1'}]->(ref_src) "
            "MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: '1'}]->(ref_tgt) "
            "MERGE (ref_src)-[:REFERS_TO {minCardinality: 1, maxCardinality: '1'}]->(src) "
            "MERGE (ref_tgt)-[:REFERS_TO {minCardinality: 1, maxCardinality: '1'}]->(tgt)",
            {
                "identifier": identifier,
                "src_ref_id": src_ref_id,
                "tgt_ref_id": tgt_ref_id,
                "src_name": src.class_name,
                "tgt_name": tgt.class_name,
                "src_min": src.class_min,
                "tgt_min": tgt.class_min,
                "src_max_str": src_max,
                "tgt_max_str": tgt_max,
            },
        )

    # -- Use case model -------------------------------------------------------

    async def merge_use_case(self, name: str) -> None:
        await self.run_query(
            "MERGE (uc:UseCase {name: $name})",
            {"name": name},
        )

    async def merge_actor(self, name: str, description: str) -> None:
        await self.run_query(
            "MERGE (a:Actor {name: $name}) "
            "ON CREATE SET a.description = $description "
            "ON MATCH SET a.description = coalesce(a.description, $description)",
            {"name": name, "description": description},
        )

    async def merge_event(self, name: str) -> None:
        await self.run_query(
            "MERGE (e:Event {name: $name})",
            {"name": name},
        )

    async def merge_step(
        self, code: str, step_code: str, description: str, action_label: str | None = None
    ) -> None:
        label = action_label or "Action"
        _ensure_allowed_label(label, "Step action label")
        await self.run_query(
            "MERGE (s:Step {code: $code}) "
            "SET s.step_code = $step_code, s.description = $description "
            f"SET s:{label}",
            {"code": code, "step_code": step_code, "description": description},
        )

    async def link_use_case_to_event(self, uc_name: str, event_name: str) -> None:
        await self.run_query(
            "MATCH (uc:UseCase {name: $uc_name}) "
            "MATCH (e:Event {name: $event_name}) "
            "MERGE (uc)-[:HAS_EVENT {minCardinality: 1, maxCardinality: '*'}]->(e)",
            {"uc_name": uc_name, "event_name": event_name},
        )

    async def link_actor_to_event(self, actor_name: str, event_name: str) -> None:
        await self.run_query(
            "MATCH (a:Actor {name: $actor_name}) "
            "MATCH (e:Event {name: $event_name}) "
            "MERGE (a)-[:TRIGGERS {minCardinality: 1, maxCardinality: '*'}]->(e)",
            {"actor_name": actor_name, "event_name": event_name},
        )

    async def link_satisfies(self, event_name: str, fr_code: str) -> None:
        await self.run_query(
            "MATCH (e:Event {name: $event_name}) "
            "MATCH (fr:FunctionalRequirement {code: $fr_code}) "
            "MERGE (e)-[:SATISFIES {minCardinality: 1, maxCardinality: '*'}]->(fr)",
            {"event_name": event_name, "fr_code": fr_code},
        )

    async def link_event_to_step(self, event_name: str, step_code: str) -> None:
        await self.run_query(
            "MATCH (e:Event {name: $event_name}) "
            "MATCH (s:Step {code: $step_code}) "
            "MERGE (e)-[:HAS_STEP {minCardinality: 1, maxCardinality: '*'}]->(s)",
            {"event_name": event_name, "step_code": step_code},
        )

    async def link_next_step(self, from_code: str, to_code: str) -> None:
        await self.run_query(
            "MATCH (a:Step {code: $from_code}) "
            "MATCH (b:Step {code: $to_code}) "
            "MERGE (a)-[:NEXT_STEP {minCardinality: 0, maxCardinality: '*'}]->(b)",
            {"from_code": from_code, "to_code": to_code},
        )

    async def link_target_class(self, step_code: str, class_name: str) -> None:
        await self.run_query(
            "MATCH (s:Step {code: $step_code}) "
            "MATCH (c:Class {name: $class_name}) "
            "MERGE (s)-[:TARGETS_CLASS {minCardinality: 0, maxCardinality: '*'}]->(c)",
            {"step_code": step_code, "class_name": class_name},
        )

    async def link_target_attribute(self, step_code: str, class_name: str, attr_name: str) -> None:
        await self.run_query(
            "MATCH (s:Step {code: $step_code}) "
            "MATCH (a:ClassAttribute {owner: $class_name, name: $attr_name}) "
            "MERGE (s)-[:TARGETS_ATTRIBUTE {minCardinality: 0, maxCardinality: '*'}]->(a)",
            {"step_code": step_code, "class_name": class_name, "attr_name": attr_name},
        )
