from hashlib import sha256
import json

from core.errors import DomainError
from core.jobs import enqueue
from domain import scans
from domain.contracts import SupplementIn
from domain.grouping import points_digest

MAX_POINTS = 80


def record(conn, scan, body: SupplementIn, actor):
    if scan["status"] == "queued":
        raise DomainError(409, "The first flash map is still being computed")
    if scan["status"] == "archived":
        raise DomainError(409, "The archived scan is sealed; record missed flashes on a new scan")
    digest = sha256(json.dumps([p.model_dump() for p in body.points],
                               sort_keys=True).encode()).hexdigest()
    existing = conn.execute("SELECT * FROM scan_supplements WHERE scan_id=%s AND code=%s",
                            (scan["id"], body.code)).fetchone()
    if existing is not None:
        if existing["digest"] != digest:
            raise DomainError(409, "Supplement code was already filed with different points")
        return {"scan_id": scan["id"], "code": body.code, "job_id": existing["job_id"],
                "first_position": existing["first_position"], "point_count": existing["point_count"],
                "duplicate": True}
    points = scans.points(conn, scan["id"])
    if len(points) + len(body.points) > MAX_POINTS:
        raise DomainError(409, "A contact scan holds at most 80 flash points")
    first = points[-1]["position"] + 1 if points else 1
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO flash_points(scan_id,position,x,y,gap_ms,dwell_ms) VALUES (%s,%s,%s,%s,%s,%s)",
            [(scan["id"], first + offset, p.x, p.y, p.gap_ms, p.dwell_ms)
             for offset, p in enumerate(body.points)],
        )
    full = scans.points(conn, scan["id"])
    job = enqueue(conn, "remap_projection_flashes", {"scan_id": scan["id"], "digest": points_digest(full)})
    conn.execute("UPDATE contact_scans SET remap_job_id=%s WHERE id=%s", (job["id"], scan["id"]))
    conn.execute(
        "INSERT INTO scan_supplements(scan_id,code,digest,point_count,first_position,job_id,recorder) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (scan["id"], body.code, digest, len(body.points), first, job["id"], actor),
    )
    return {"scan_id": scan["id"], "code": body.code, "job_id": job["id"],
            "first_position": first, "point_count": len(body.points), "duplicate": False}
