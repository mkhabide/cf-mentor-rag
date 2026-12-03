"""Qdrant access layer: create the collection, store chunks, search, fetch editorials."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from qdrant_client import QdrantClient, models


def point_id(chunk_id: str) -> str:
    """Qdrant needs int or UUID ids. A UUID made from chunk_id is stable,
    so loading the same chunk again overwrites it instead of duplicating it."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


@dataclass
class SearchHit:
    score: float
    payload: dict


class QdrantStore:
    def __init__(self, url: str, collection: str, vector_name: str, dim: int):
        self.client = QdrantClient(url=url)
        self.collection = collection
        self.vector_name = vector_name
        self.dim = dim

    # ---- setup ------------------------------------------------------------

    def create_collection(self, recreate: bool = False) -> None:
        exists = self.client.collection_exists(self.collection)
        if exists and recreate:
            self.client.delete_collection(self.collection)
            exists = False
        if not exists:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config={
                    self.vector_name: models.VectorParams(size=self.dim, distance=models.Distance.COSINE)
                },
            )
            # indexes on the fields we filter by
            for field, schema in [
                ("problem_id", models.PayloadSchemaType.KEYWORD),
                ("type", models.PayloadSchemaType.KEYWORD),
                ("tags", models.PayloadSchemaType.KEYWORD),
                ("rating", models.PayloadSchemaType.INTEGER),
            ]:
                self.client.create_payload_index(self.collection, field_name=field, field_schema=schema)

    def count(self) -> int:
        return self.client.count(self.collection, exact=True).count

    # ---- write ------------------------------------------------------------

    def upsert(self, chunks: list[dict], vectors: list[list[float]]) -> None:
        points = [
            models.PointStruct(id=point_id(c["chunk_id"]), vector={self.vector_name: v}, payload=c)
            for c, v in zip(chunks, vectors)
        ]
        self.client.upsert(self.collection, points=points, wait=True)

    # ---- read -------------------------------------------------------------

    def search_statements(
        self,
        vector: list[float],
        k: int = 5,
        rating_min: int | None = None,
        rating_max: int | None = None,
        tags: list[str] | None = None,
    ) -> list[SearchHit]:
        must: list = [models.FieldCondition(key="type", match=models.MatchValue(value="statement"))]
        if rating_min is not None or rating_max is not None:
            must.append(models.FieldCondition(key="rating", range=models.Range(gte=rating_min, lte=rating_max)))
        if tags:
            must.append(models.FieldCondition(key="tags", match=models.MatchAny(any=tags)))

        res = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            using=self.vector_name,
            query_filter=models.Filter(must=must),
            limit=k,
            with_payload=True,
        )
        return [SearchHit(score=p.score, payload=p.payload) for p in res.points]

    def get_editorials(self, problem_ids: list[str]) -> dict[str, list[dict]]:
        """All editorial chunks of the given problems, ordered by part."""
        if not problem_ids:
            return {}
        flt = models.Filter(must=[
            models.FieldCondition(key="type", match=models.MatchValue(value="editorial")),
            models.FieldCondition(key="problem_id", match=models.MatchAny(any=problem_ids)),
        ])
        result: dict[str, list[dict]] = {pid: [] for pid in problem_ids}
        offset = None
        while True:
            points, offset = self.client.scroll(
                self.collection, scroll_filter=flt, limit=256, offset=offset,
                with_payload=True, with_vectors=False,
            )
            for p in points:
                result[p.payload["problem_id"]].append(p.payload)
            if offset is None:
                break
        for parts in result.values():
            parts.sort(key=lambda c: c.get("part", 0))
        return result