from domain import scans, spectral
from domain.grouping import SEPARATION_MIN, STABILITY_MIN, points_digest, store_map


def assigned_positions(conn, item, generation, cluster_no):
    rows = conn.execute(
        "SELECT position FROM flash_assignments WHERE scan_id=%s AND generation=%s AND cluster_no=%s",
        (item, generation, cluster_no),
    ).fetchall()
    return {row["position"] for row in rows}


def generation_groups(conn, item, generation):
    rows = conn.execute(
        "SELECT cluster_no,position FROM flash_assignments WHERE scan_id=%s AND generation=%s",
        (item, generation),
    ).fetchall()
    groups = {}
    for row in rows:
        groups.setdefault(row["cluster_no"], set()).add(row["position"])
    return groups


def strip_clear(conn, item, frame_code, control_code):
    control = conn.execute("SELECT x_left,x_right FROM control_strips WHERE frame_code=%s AND code=%s",
                           (frame_code, control_code)).fetchone()
    if control is None:
        return False
    conflict = conn.execute("SELECT 1 FROM flash_points WHERE scan_id=%s AND x BETWEEN %s AND %s LIMIT 1",
                            (item, control["x_left"], control["x_right"])).fetchone()
    return conflict is None


def carry_proofs(conn, item, to_generation):
    groups = generation_groups(conn, item, to_generation)
    carried = []
    proofs = conn.execute("SELECT * FROM retake_proofs WHERE scan_id=%s ORDER BY code", (item,)).fetchall()
    for proof in proofs:
        original = assigned_positions(conn, item, proof["generation"], proof["cluster_no"])
        if not original:
            continue
        match = [no for no, positions in groups.items() if positions == original]
        if len(match) != 1 or not strip_clear(conn, item, proof["frame_code"], proof["control_code"]):
            continue
        conn.execute(
            "INSERT INTO proof_carries(proof_code,scan_id,to_generation,to_cluster_no) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT (proof_code,scan_id,to_generation) DO NOTHING",
            (proof["code"], item, to_generation, match[0]),
        )
        carried.append({"proof_code": proof["code"], "from_cluster_no": proof["cluster_no"],
                        "to_cluster_no": match[0]})
    return carried


def remap_regions(conn, item, expected_digest):
    row = scans.scan(conn, item, lock=True)
    if row["status"] == "archived":
        conn.execute("UPDATE contact_scans SET remap_job_id=NULL WHERE id=%s", (item,))
        return {"state": "sealed", "processed": False,
                "reason": "Archive card signed first; the original map stays sealed"}
    if row["status"] not in ("mapped", "unstable"):
        return {"state": row["status"], "processed": False}
    points = scans.points(conn, item)
    digest = points_digest(points)
    if digest != expected_digest:
        return {"state": "stale", "processed": False,
                "reason": "A newer supplement changed the point set; only the latest remap may swap the map"}
    try:
        labels, separation, stability = spectral.fit(points)
    except ValueError as error:
        conn.execute("UPDATE contact_scans SET remap_job_id=NULL WHERE id=%s", (item,))
        return {"state": "unstable", "processed": False, "reason": str(error)}
    if separation < SEPARATION_MIN or stability < STABILITY_MIN:
        conn.execute("UPDATE contact_scans SET remap_job_id=NULL WHERE id=%s", (item,))
        return {"state": "unstable", "processed": False, "stability": round(stability, 6),
                "silhouette": round(separation, 6), "digest": digest,
                "reason": "Latest supplement did not settle; the previous map stays in effect"}
    generation = row["map_generation"] + 1
    output = store_map(conn, item, generation, points, labels)
    carried = carry_proofs(conn, item, generation)
    selected = row["selected_cluster"]
    if selected is not None:
        before = assigned_positions(conn, item, row["map_generation"], selected)
        match = [no for no, positions in generation_groups(conn, item, generation).items()
                 if before and positions == before]
        selected = match[0] if len(match) == 1 else None
    conn.execute(
        "UPDATE contact_scans SET status='mapped',map_generation=%s,selected_cluster=%s,"
        "fit_stability=%s,fit_digest=%s,remap_job_id=NULL WHERE id=%s",
        (generation, selected, stability, digest, item),
    )
    return {"state": "remapped", "processed": True, "generation": generation, "groups": output,
            "carried_proofs": carried, "stability": round(stability, 6),
            "silhouette": round(separation, 6), "digest": digest}
