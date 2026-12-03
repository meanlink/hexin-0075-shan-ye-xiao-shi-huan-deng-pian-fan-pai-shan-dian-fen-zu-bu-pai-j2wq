from core.errors import DomainError
from domain import scans
from domain.contracts import ArchiveIn


def sign(conn, scan, body: ArchiveIn, actor):
    if scan["status"]!="mapped":
        raise DomainError(409,"A stable, unarchived map is required for filing")
    latest=conn.execute(
        "SELECT * FROM retake_proofs WHERE scan_id=%s ORDER BY recorded_at DESC,code DESC LIMIT 1",(scan["id"],),
    ).fetchone()
    if latest is None or latest["code"]!=body.proof_code or latest["verdict"]!="pass":
        raise DomainError(409,"The latest same-frame proof must pass both reference and flash checks")
    if latest["generation"]!=scan["map_generation"]:
        carry=conn.execute("SELECT 1 FROM proof_carries WHERE proof_code=%s AND scan_id=%s AND to_generation=%s",
                           (latest["code"],scan["id"],scan["map_generation"])).fetchone()
        if carry is None:
            raise DomainError(409,"The latest proof belongs to a superseded map and was not carried over")
    if latest["recorder"]==actor:
        raise DomainError(409,"The proof recorder cannot also sign the archive card")
    conn.execute("INSERT INTO archive_retake_cards(scan_id,proof_code,signed_by,archive_label) VALUES (%s,%s,%s,%s)",
                 (scan["id"],body.proof_code,actor,body.archive_label))
    conn.execute("UPDATE contact_scans SET status='archived' WHERE id=%s",(scan["id"],))
    return scans.detail(conn,scan["id"])
