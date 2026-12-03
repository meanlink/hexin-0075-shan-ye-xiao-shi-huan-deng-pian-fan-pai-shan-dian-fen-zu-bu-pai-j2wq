from core.errors import DomainError
from domain.grouping import map_regions
from domain.remap import remap_regions


def run(conn,kind,payload):
    if kind=="map_projection_flashes":
        return map_regions(conn,payload["scan_id"])
    if kind=="remap_projection_flashes":
        return remap_regions(conn,payload["scan_id"],payload["digest"])
    raise DomainError(400,"Unknown worker calculation")
