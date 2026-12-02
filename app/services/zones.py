import math


def distance_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def match_org(conn, lat, lng):
    orgs = conn.execute("SELECT org_id, center_lat, center_lng, radius_km FROM organizations").fetchall()
    if not orgs:
        return None
    ranked = sorted(orgs, key=lambda o: distance_km(lat, lng, o["center_lat"], o["center_lng"]))
    for org in ranked:
        if distance_km(lat, lng, org["center_lat"], org["center_lng"]) <= org["radius_km"]:
            return org["org_id"]
    return ranked[0]["org_id"]
