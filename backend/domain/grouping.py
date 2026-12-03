from hashlib import sha256
import json

from domain import scans, spectral

SEPARATION_MIN = 0.35
STABILITY_MIN = 0.75


def points_digest(points):
    return sha256(json.dumps(points, sort_keys=True).encode()).hexdigest()


def store_map(conn, item, generation, points, labels):
    groups = {}
    for point, group in zip(points, labels, strict=True):
        groups.setdefault(group, []).append(point)
    output = []
    for group, members in sorted(groups.items()):
        x = [p["x"] for p in members]
        y = [p["y"] for p in members]
        output.append({"region": group, "count": len(members), "bounds": [min(x), max(x), min(y), max(y)]})
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO flash_clusters(scan_id,generation,cluster_no,point_count,x_min,x_max,y_min,y_max) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            [(item, generation, g["region"], g["count"], *g["bounds"]) for g in output],
        )
        cursor.executemany(
            "INSERT INTO flash_assignments(scan_id,generation,position,cluster_no) VALUES (%s,%s,%s,%s)",
            [(item, generation, p["position"], label) for p, label in zip(points, labels, strict=True)],
        )
    return output


def map_regions(conn, item):
    row = scans.scan(conn, item, lock=True)
    if row["status"] != "queued":
        return {"state": row["status"], "processed": False}
    points = scans.points(conn, item)
    try:
        labels, separation, stability = spectral.fit(points)
    except ValueError as error:
        conn.execute("UPDATE contact_scans SET status='unstable' WHERE id=%s", (item,))
        return {"state": "unstable", "reason": str(error)}
    output = store_map(conn, item, 1, points, labels)
    state = "mapped" if separation >= SEPARATION_MIN and stability >= STABILITY_MIN else "unstable"
    digest = points_digest(points)
    conn.execute("UPDATE contact_scans SET status=%s,fit_stability=%s,fit_digest=%s WHERE id=%s",
                 (state, stability, digest, item))
    return {"state": state, "method": "RBF spectral clustering and perturbed rerun", "groups": output,
            "stability": round(stability, 6), "silhouette": round(separation, 6), "digest": digest}
