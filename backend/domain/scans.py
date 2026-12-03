from core.errors import DomainError


def scan(conn,item,*,lock=False):
    sql="SELECT * FROM contact_scans WHERE id=%s"
    if lock:
        sql+=" FOR UPDATE"
    row=conn.execute(sql,(item,)).fetchone()
    if row is None:
        raise DomainError(404,"Slide contact scan not found")
    return row


def points(conn,item):
    return conn.execute("SELECT position,x,y,gap_ms,dwell_ms FROM flash_points WHERE scan_id=%s ORDER BY position",
                        (item,)).fetchall()


def detail(conn,item):
    row=scan(conn,item)
    row["clusters"]=conn.execute(
        "SELECT * FROM flash_clusters WHERE scan_id=%s AND generation=%s ORDER BY cluster_no",
        (item,row["map_generation"])).fetchall()
    proofs=conn.execute("SELECT * FROM retake_proofs WHERE scan_id=%s ORDER BY code LIMIT 30",(item,)).fetchall()
    carries=conn.execute(
        "SELECT * FROM proof_carries WHERE scan_id=%s ORDER BY proof_code,to_generation",(item,)).fetchall()
    trail={}
    for carry in carries:
        trail.setdefault(carry["proof_code"],[]).append(
            {"to_generation":carry["to_generation"],"to_cluster_no":carry["to_cluster_no"],
             "carried_at":carry["carried_at"]})
    for proof in proofs:
        history=trail.get(proof["code"],[])
        proof["carries"]=history
        current=[entry for entry in history if entry["to_generation"]==row["map_generation"]]
        proof["carried_cluster_no"]=current[-1]["to_cluster_no"] if current else None
    row["proofs"]=proofs
    row["supplements"]=conn.execute(
        "SELECT code,point_count,first_position,job_id,recorder,recorded_at FROM scan_supplements "
        "WHERE scan_id=%s ORDER BY recorded_at,code",(item,)).fetchall()
    row["archive"]=conn.execute("SELECT * FROM archive_retake_cards WHERE scan_id=%s",(item,)).fetchone()
    return row
